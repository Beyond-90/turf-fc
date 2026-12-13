"""DEV/TEST ONLY. Runs the app's database layer against a throw-away local PostgreSQL (pgserver) that has the real
migrations, seed and RPCs applied. It stands in for Supabase's HTTP layer so UI flows can be exercised without a cloud project.
Never imported by app code. Data is clearly marked "[TEST]" and lives in a temp directory.
"""
from __future__ import annotations

import json
import tempfile
import uuid
from pathlib import Path

import psycopg2

ROOT = Path(__file__).resolve().parents[1]
ADMIN_ID = str(uuid.uuid4())
STUB = """
create schema if not exists auth;
create table if not exists auth.users (id uuid primary key, email text, email_confirmed_at timestamptz default now());
create or replace function auth.uid() returns uuid language sql stable as
 $$ select nullif(nullif(current_setting('request.jwt.claims', true), '')::jsonb->>'sub','')::uuid $$;
do $$ begin
  if not exists (select 1 from pg_roles where rolname='anon') then create role anon nologin; end if;
  if not exists (select 1 from pg_roles where rolname='authenticated') then create role authenticated nologin; end if;
end $$;
grant usage on schema public, auth to anon, authenticated;
"""
TABLES = ["players", "sessions", "teams", "squads", "matches", "player_match_stats", "session_results", "app_settings"]
ORDER = {"session_results": "session_id", "app_settings": "key"}
DEV_EMAIL, DEV_PASSWORD = "dev-admin@example.test", "dev-only-password"

_state: dict = {}


def start(with_sample: bool = True):
    import pgserver
    if "conn" in _state:
        return _state["conn"]
    tmp = tempfile.mkdtemp(prefix="turf_dev_pg_")
    srv = pgserver.get_server(tmp, cleanup_mode="stop")
    conn = psycopg2.connect(srv.get_uri())
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute(STUB)
    cur.execute("alter default privileges in schema public grant all on tables to anon, authenticated; "
                "alter default privileges in schema public grant all on sequences to anon, authenticated")  # what Supabase does
    for f in sorted((ROOT / "database/migrations").glob("*.sql")):
        cur.execute(f.read_text())
    cur.execute("insert into auth.users values (%s,%s)", (ADMIN_ID, DEV_EMAIL))
    cur.execute("insert into admins (user_id,email) values (%s,%s)", (ADMIN_ID, DEV_EMAIL))
    cur.execute((ROOT / "database/seed.sql").read_text())
    _state.update(conn=conn, srv=srv)
    if with_sample:
        make_sample(conn)
    return conn


def as_admin(conn, sql, args=None, fetch=True):
    cur = conn.cursor()
    cur.execute("begin")
    try:
        cur.execute("set local role authenticated")
        cur.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps({"sub": ADMIN_ID, "email": DEV_EMAIL}),))
        cur.execute(sql, args)
        rows = cur.fetchall() if (fetch and cur.description) else []
        cur.execute("commit")
        return rows
    except Exception:
        cur.execute("rollback")
        raise


def make_sample(conn) -> None:
    """A completed, clearly-labelled TEST tournament next to the real draft seed session."""
    from services.fixtures import Timing, fixtures_to_payload, generate_fixtures
    from services.timeutil import combine_ist
    from datetime import date, time
    sid = as_admin(conn, "select create_session_with_teams(%s::jsonb, %s::jsonb)", (json.dumps({
        "name": "[TEST] Matchday 0", "session_date": "2026-01-10", "venue": "[TEST] Dummy Turf", "status": "ongoing", "auction_budget": 120}),
        json.dumps([{"team_name": "Test Alpha", "captain_name": "A", "primary_colour": "#3B82F6"},
                    {"team_name": "Test Bravo", "captain_name": "B", "primary_colour": "#EF4444"},
                    {"team_name": "Test Charlie", "captain_name": "C", "primary_colour": "#F5C451", "secondary_colour": "#090F0C"}])))[0][0]
    cur = conn.cursor()
    cur.execute("select id, team_name from teams where session_id=%s order by sort_order", (sid,))
    teams = cur.fetchall()
    ids = [t[0] for t in teams]
    cur.execute("select id from players order by name limit 15")
    pl = [r[0] for r in cur.fetchall()]
    for i, tid in enumerate(ids):
        for j in range(4):
            as_admin(conn, "insert into squads (session_id, team_id, player_id, auction_price) values (%s,%s,%s,%s)", (sid, tid, pl[i * 4 + j], 10 + j * 5), fetch=False)
    fx = generate_fixtures([str(i) for i in ids], Timing(start=combine_ist(date(2026, 1, 10), time(17, 0))), "double_round_robin_final", True)
    as_admin(conn, "select replace_fixtures(%s, %s::jsonb)", (sid, json.dumps(fixtures_to_payload(fx))))
    cur.execute("select id, version, home_team_id, away_team_id, match_number from matches where session_id=%s order by match_number", (sid,))
    scores = [(2, 1), (0, 0), (1, 3), (1, 0), (2, 2)]
    for (mid, ver, h, a, n), (hs, as_) in zip(cur.fetchall()[:5], scores):
        cur.execute("select player_id from squads where team_id=%s order by auction_price", (h,))
        hp = [r[0] for r in cur.fetchall()]
        cur.execute("select player_id from squads where team_id=%s order by auction_price", (a,))
        ap = [r[0] for r in cur.fetchall()]
        stats = [{"player_id": str(hp[0]), "team_id": str(h), "goals": hs, "assists": 0, "yellow_cards": 1 if n == 1 else 0},
                 {"player_id": str(hp[1]), "team_id": str(h), "goals": 0, "assists": 1 if hs else 0},
                 {"player_id": str(ap[0]), "team_id": str(a), "goals": as_, "red_cards": 1 if n == 3 else 0}]
        as_admin(conn, "select save_match_result(%s,%s,'full_time',%s,%s,null,null,%s::jsonb)", (mid, ver, hs, as_, json.dumps(stats)))


def snapshot() -> dict:
    conn = start()
    cur = conn.cursor()
    snap = {}
    for t in TABLES:
        cur.execute(f"select coalesce(json_agg(x order by x.{ORDER.get(t, 'id')}), '[]'::json) from {t} x")
        snap[t] = cur.fetchone()[0]
    from datetime import datetime, timezone
    snap["fetched_at"] = datetime.now(timezone.utc).isoformat()
    return snap


def patch_database_module() -> None:
    """Replace the network functions of services.database with local-Postgres equivalents."""
    import streamlit as st
    from services import database as db
    from psycopg2 import sql as psql
    conn = start()

    def jarg(v):
        return json.dumps(v) if isinstance(v, (dict, list)) else v

    def translate(e: Exception):
        msg = str(e).strip().split("\nCONTEXT")[0]
        if "CONFLICT" in msg:
            return db.ConflictError(msg.split("CONFLICT:", 1)[-1].strip())
        code = getattr(e, "pgcode", None)
        if code == "42501" or "Not authorised" in msg:
            return db.NotAuthorisedError("You do not have permission to do that. Sign in as an administrator.")
        if code == "23505":
            return db.DatabaseError("That already exists (duplicate).")
        return db.DatabaseError(msg.replace("ERROR:", "").strip())

    def need_admin():
        if not db.is_admin_signed_in():
            raise db.NotAuthorisedError("Administrator sign-in required.")

    snapshot_fn = lambda: snapshot()  # noqa: E731
    snapshot_fn.clear = lambda: None
    db.load_snapshot = snapshot_fn
    db.is_configured = lambda: True

    def sign_in(email, password, invite_code=None):
        if (email.strip(), password) != (DEV_EMAIL, DEV_PASSWORD):
            raise db.DatabaseError("Incorrect email or password.")
        st.session_state[db.SESSION_KEY] = {"email": email.strip(), "access_token": "dev", "refresh_token": "dev", "expires_at": None}
    db.sign_in = sign_in

    def rpc(name, params):
        need_admin()
        try:
            keys = list(params)
            q = f"select {name}(" + ", ".join(f"{k} => %s" for k in keys) + ")"
            rows = as_admin(conn, q, [jarg(params[k]) for k in keys])
            return rows[0][0] if rows else None
        except psycopg2.Error as e:
            raise translate(e) from e
    db.rpc = rpc

    def run(sqlq, args):
        need_admin()
        try:
            return as_admin(conn, sqlq, args, fetch=False)
        except psycopg2.Error as e:
            raise translate(e) from e

    def insert(table, row):
        rows = row if isinstance(row, list) else [row]
        for r in rows:
            cols = list(r)
            run(psql.SQL("insert into {} ({}) values ({})").format(psql.Identifier(table), psql.SQL(",").join(map(psql.Identifier, cols)),
                                                                    psql.SQL(",").join(psql.Placeholder() * len(cols))).as_string(conn), [jarg(r[c]) for c in cols])
    db.insert = insert

    def update(table, match, values):
        sets = psql.SQL(",").join(psql.SQL("{}=%s").format(psql.Identifier(k)) for k in values)
        where = psql.SQL(" and ").join(psql.SQL("{}=%s").format(psql.Identifier(k)) for k in match)
        run(psql.SQL("update {} set {} where {}").format(psql.Identifier(table), sets, where).as_string(conn), [jarg(v) for v in values.values()] + list(match.values()))
    db.update = update

    def delete(table, match):
        where = psql.SQL(" and ").join(psql.SQL("{}=%s").format(psql.Identifier(k)) for k in match)
        run(psql.SQL("delete from {} where {}").format(psql.Identifier(table), where).as_string(conn), list(match.values()))
    db.delete = delete

    def upsert(table, row, on_conflict):
        cols = list(row)
        run(psql.SQL("insert into {t} ({c}) values ({v}) on conflict ({k}) do update set {s}").format(
            t=psql.Identifier(table), c=psql.SQL(",").join(map(psql.Identifier, cols)), v=psql.SQL(",").join(psql.Placeholder() * len(cols)),
            k=psql.Identifier(on_conflict), s=psql.SQL(",").join(psql.SQL("{0}=excluded.{0}").format(psql.Identifier(c)) for c in cols)).as_string(conn),
            [jarg(row[c]) for c in cols])
    db.upsert = upsert

    def audit(limit=200):
        need_admin()
        cur = conn.cursor()
        cur.execute("select coalesce(json_agg(x), '[]'::json) from (select * from audit_logs order by id desc limit %s) x", (limit,))
        return cur.fetchone()[0]
    db.fetch_audit_logs = audit

    def admins():
        need_admin()
        cur = conn.cursor()
        cur.execute("select coalesce(json_agg(x), '[]'::json) from (select * from admins order by created_at) x")
        return cur.fetchone()[0]
    db.fetch_admins = admins

    def allowlist():
        need_admin()
        cur = conn.cursor()
        cur.execute("select coalesce(json_agg(x), '[]'::json) from (select * from admin_allowlist order by email) x")
        return cur.fetchone()[0]
    db.fetch_allowlist = allowlist
