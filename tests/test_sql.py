"""Integration tests for the SQL layer against a REAL throw-away PostgreSQL (via `pgserver`).

Supabase's `auth` schema and roles are stubbed. This validates constraints, RLS, RPCs, optimistic
locking and views. It does NOT test Supabase's HTTP layer (PostgREST/GoTrue) — see README manual checks.
"""
import json
import tempfile
import uuid
from pathlib import Path

import pytest

pgserver = pytest.importorskip("pgserver")
psycopg2 = pytest.importorskip("psycopg2")

ROOT = Path(__file__).resolve().parents[1]
ADMIN = str(uuid.uuid4())
STRANGER = str(uuid.uuid4())
SID = "00000000-0000-4000-8000-000000000001"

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


@pytest.fixture(scope="module")
def db():
    tmp = tempfile.mkdtemp(prefix="turf_pg_")
    srv = pgserver.get_server(tmp, cleanup_mode="stop")
    uri = srv.get_uri()
    conn = psycopg2.connect(uri)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute(STUB)
    cur.execute("alter default privileges in schema public grant all on tables to anon, authenticated; "
                "alter default privileges in schema public grant all on sequences to anon, authenticated")  # what Supabase does
    for f in sorted((ROOT / "database/migrations").glob("*.sql")):
        cur.execute(f.read_text())
    cur.execute("insert into auth.users values (%s,'admin@x.test'),(%s,'stranger@x.test')", (ADMIN, STRANGER))
    cur.execute("insert into admins (user_id,email) values (%s,'admin@x.test')", (ADMIN,))
    seed = (ROOT / "database/seed.sql").read_text()
    cur.execute(seed)
    cur.execute(seed)  # idempotent
    yield conn
    conn.close()
    srv.cleanup()


class As:
    """Run SQL as a given role/user (like PostgREST does)."""

    def __init__(self, conn, role, uid=None):
        self.conn, self.role, self.uid = conn, role, uid

    def q(self, sql, args=None):
        cur = self.conn.cursor()
        cur.execute("begin")
        try:
            cur.execute(f"set local role {self.role}")
            claims = json.dumps({"sub": self.uid, "email": "admin@x.test"}) if self.uid else ""
            cur.execute("select set_config('request.jwt.claims', %s, true)", (claims,))
            cur.execute(sql, args)
            rows = cur.fetchall() if cur.description else []
            cur.execute("commit")
            return rows
        except Exception:
            cur.execute("rollback")
            raise


@pytest.fixture(scope="module")
def admin(db):
    return As(db, "authenticated", ADMIN)


@pytest.fixture(scope="module")
def anon(db):
    return As(db, "anon")


@pytest.fixture(scope="module")
def stranger(db):
    return As(db, "authenticated", STRANGER)


def sql(db, s, a=None):
    cur = db.cursor()
    cur.execute(s, a)
    return cur.fetchall() if cur.description else []


def test_seed_is_idempotent_and_correct(db):
    assert sql(db, "select count(*) from players")[0][0] == 15
    assert sql(db, "select count(*) from sessions")[0][0] == 1
    assert sql(db, "select count(*) from matches")[0][0] == 0  # no fabricated results
    rows = dict(sql(db, "select t.team_name, sum(auction_price) from squads s join teams t on t.id=s.team_id group by 1"))
    assert rows == {"Team Rongeet": 120, "Team Dimpy": 119, "Team Soham": 120}


def test_public_cannot_write(anon, stranger):
    assert anon.q("select count(*) from players")[0][0] == 15  # public read works
    for who in (anon, stranger):
        with pytest.raises(Exception):
            who.q("insert into players (name) values ('Hacker')")
        with pytest.raises(Exception):
            who.q("select save_match_result(gen_random_uuid(),1,'live',0,0,null,null,'[]')")
    # stranger (authenticated, not admin): RLS silently filters updates to 0 rows -> verify unchanged
    assert stranger.q("with u as (update players set name='x' returning 1) select count(*) from u")[0][0] == 0
    with pytest.raises(Exception):
        anon.q("select 1 from admins")


def test_audit_log_not_readable_by_public(anon, stranger, admin):
    with pytest.raises(Exception):
        anon.q("select * from audit_logs")
    assert stranger.q("select count(*) from audit_logs")[0][0] == 0
    assert admin.q("select count(*) from audit_logs")[0][0] >= 0


def test_squad_constraints(admin, db):
    pid = sql(db, "select id from players where name='AISHIK'")[0][0]
    other = sql(db, "select id from teams where team_name='Team Dimpy'")[0][0]
    with pytest.raises(Exception, match="duplicate key|Budget"):
        admin.q("insert into squads (session_id,team_id,player_id,auction_price) values (%s,%s,%s,0)", (SID, other, pid))
    # budget: Dimpy has 119 of 120, +2 must fail
    new = admin.q("insert into players (name) values ('Budget Test') returning id")[0][0]
    with pytest.raises(Exception, match="Budget exceeded"):
        admin.q("insert into squads (session_id,team_id,player_id,auction_price) values (%s,%s,%s,2)", (SID, other, new))
    admin.q("insert into squads (session_id,team_id,player_id,auction_price) values (%s,%s,%s,1)", (SID, other, new))
    admin.q("delete from squads where player_id=%s", (new,))
    admin.q("delete from players where id=%s", (new,))


def fixtures_payload(db):
    t = {n: i for i, n in sql(db, "select id, team_name from teams where session_id=%s", (SID,))}
    D, R, S = t["Team Dimpy"], t["Team Rongeet"], t["Team Soham"]
    pairs = [(D, R), (R, S), (S, D), (R, D), (S, R), (D, S)]
    ms = [{"match_number": i + 1, "match_stage": "league", "home_team_id": str(h), "away_team_id": str(a),
           "scheduled_start": f"2026-01-01T{17 + (i * 30) // 60:02d}:{(i * 30) % 60:02d}:00+05:30",
           "scheduled_end": f"2026-01-01T{17 + (i * 30 + 25) // 60:02d}:{(i * 30 + 25) % 60:02d}:00+05:30"} for i, (h, a) in enumerate(pairs)]
    ms.append({"match_number": 7, "match_stage": "final", "home_team_id": "", "away_team_id": "",
               "scheduled_start": "2026-01-01T20:00:00+05:30", "scheduled_end": "2026-01-01T20:25:00+05:30"})
    return ms, (D, R, S)


def test_full_tournament_flow(admin, db):
    ms, (D, R, S) = fixtures_payload(db)
    assert admin.q("select replace_fixtures(%s,%s)", (SID, json.dumps(ms)))[0][0] == 7
    # regenerate while unplayed is allowed (idempotent)
    assert admin.q("select replace_fixtures(%s,%s)", (SID, json.dumps(ms)))[0][0] == 7
    assert sql(db, "select count(*) from matches where home_score is null")[0][0] == 7  # unplayed != 0-0

    def mid(n):
        return sql(db, "select id, version from matches where session_id=%s and match_number=%s", (SID, n))[0]

    aishik = sql(db, "select id from players where name='AISHIK'")[0][0]
    deepak = sql(db, "select id from players where name='DEEPAK'")[0][0]
    debu = sql(db, "select id from players where name='DEBU'")[0][0]

    # Match 1: Dimpy 2-1 Rongeet
    m1, v = mid(1)
    stats = [{"player_id": str(debu), "team_id": str(D), "goals": 2, "assists": 0, "yellow_cards": 1},
             {"player_id": str(aishik), "team_id": str(R), "goals": 1, "assists": 0, "red_cards": 1},
             {"player_id": str(deepak), "team_id": str(R), "goals": 0, "assists": 1}]
    admin.q("select save_match_result(%s,%s,'full_time',2,1,null,null,%s)", (m1, v, json.dumps(stats)))

    # stale version -> CONFLICT, nothing overwritten
    with pytest.raises(Exception, match="CONFLICT"):
        admin.q("select save_match_result(%s,%s,'full_time',9,9,null,null,'[]')", (m1, v))
    assert sql(db, "select home_score from matches where id=%s", (m1,))[0][0] == 2

    # goals exceeding the team score are rejected
    _, v = mid(1)
    bad = [{"player_id": str(debu), "team_id": str(D), "goals": 3}]
    with pytest.raises(Exception, match="exceed"):
        admin.q("select save_match_result(%s,%s,'full_time',2,1,null,null,%s)", (m1, v, json.dumps(bad)))

    # editing again does NOT duplicate stats
    _, v = mid(1)
    admin.q("select save_match_result(%s,%s,'full_time',2,1,null,null,%s)", (m1, v, json.dumps(stats)))
    assert sql(db, "select count(*) from player_match_stats where match_id=%s", (m1,))[0][0] == 3
    assert sql(db, "select dismissed from player_match_stats where player_id=%s", (aishik,))[0][0] is True

    # player from a non-participating team is rejected
    soham_player = sql(db, "select id from players where name='MOITRA'")[0][0]
    _, v = mid(1)
    with pytest.raises(Exception):
        admin.q("select save_match_result(%s,%s,'full_time',2,1,null,null,%s)",
                (m1, v, json.dumps([{"player_id": str(soham_player), "team_id": str(S), "goals": 0}])))

    # Complete the remaining league games: 0-0 draws count as draws
    results = {2: (0, 0), 3: (1, 0), 4: (0, 2), 5: (1, 1), 6: (0, 3)}
    for n, (h, a) in results.items():
        mm, v = mid(n)
        admin.q("select save_match_result(%s,%s,'full_time',%s,%s,null,null,'[]')", (mm, v, h, a))
    tbl = {r[0]: r[1:] for r in sql(db, "select team_name, played, won, drawn, lost, goals_for, goals_against, points from v_league_table where session_id=%s", (SID,))}
    assert all(row[0] == 4 for row in tbl.values())  # each team plays 4
    assert sum(row[4] for row in tbl.values()) == 2 + 1 + sum(h + a for h, a in results.values())  # total GF == total goals

    # Final: set teams, draw 1-1, penalties 4-3
    admin.q("select set_final_teams(%s,%s,%s,false)", (SID, D, S))
    f, v = sql(db, "select id, version from matches where session_id=%s and match_stage='final'", (SID,))[0]
    with pytest.raises(Exception, match="Penalt"):
        admin.q("select save_match_result(%s,%s,'full_time',2,1,3,2,'[]')", (f, v))
    admin.q("select save_match_result(%s,%s,'full_time',1,1,4,3,'[]')", (f, v))
    row = sql(db, "select winner_team_id, home_penalty_score from matches where id=%s", (f,))[0]
    assert row[0] == D and row[1] == 4
    # penalties never count in the league view
    assert sql(db, "select sum(goals_for) from v_league_table where session_id=%s", (SID,))[0][0] == sum(h + a for h, a in [(2, 1)] + list(results.values()))

    # changing finalists requires explicit reset
    with pytest.raises(Exception, match="reset"):
        admin.q("select set_final_teams(%s,%s,%s,false)", (SID, D, R))
    admin.q("select set_final_teams(%s,%s,%s,true)", (SID, D, R))
    assert sql(db, "select status, home_score from matches where id=%s", (f,))[0] == ("scheduled", None)
    _, v = sql(db, "select id, version from matches where id=%s", (f,))[0]
    admin.q("select save_match_result(%s,%s,'full_time',2,0,null,null,'[]')", (f, v))

    # complete session -> read-only
    with pytest.raises(Exception, match="Champion"):
        admin.q("select complete_session(%s,%s,%s)", (SID, R, D))
    admin.q("select complete_session(%s,%s,%s)", (SID, D, R))
    _, v = mid(1)
    with pytest.raises(Exception, match="read-only"):
        admin.q("select save_match_result(%s,%s,'full_time',2,1,null,null,'[]')", (m1, v))
    with pytest.raises(Exception, match="read-only"):
        admin.q("update squads set auction_price = 1 where session_id=%s", (SID,))
    admin.q("select reopen_session(%s)", (SID,))
    assert sql(db, "select count(*) from session_results")[0][0] == 0
    assert sql(db, "select status from sessions where id=%s", (SID,))[0][0] == "ongoing"

    # career view: Aishik's red card retained historically; stats come from matches
    r = sql(db, "select appearances, goals, red_cards, yellow_cards from v_player_career_stats where player_id=%s", (aishik,))[0]
    assert r == (1, 1, 1, 0)
    # cards do not carry forward: match 4 has no card rows for anyone
    assert sql(db, "select count(*) from player_match_stats where match_id=%s", (mid(4)[0],))[0][0] == 0
    # audit trail recorded the admin
    assert sql(db, "select count(*) from audit_logs where administrator_id=%s", (ADMIN,))[0][0] > 10


def test_player_can_change_team_between_sessions(admin, db):
    new_sid = admin.q("select duplicate_session(%s,'Matchday 2',current_date,true)", (SID,))[0][0]
    assert sql(db, "select count(*) from matches where session_id=%s", (new_sid,))[0][0] == 0  # no fixtures/scores copied
    assert sql(db, "select count(*) from player_match_stats where session_id=%s", (new_sid,))[0][0] == 0
    assert sql(db, "select count(*) from squads where session_id=%s", (new_sid,))[0][0] == 15
    # move AISHIK to another team in the new session; career stats stay on the same player id
    aishik = sql(db, "select id from players where name='AISHIK'")[0][0]
    soham = sql(db, "select id from teams where session_id=%s and team_name='Team Soham'", (new_sid,))[0][0]
    admin.q("update squads set team_id=%s, auction_price=0 where session_id=%s and player_id=%s", (soham, new_sid, aishik))
    assert sql(db, "select count(distinct team_id) from squads where player_id=%s", (aishik,))[0][0] == 2
    assert sql(db, "select appearances from v_player_career_stats where player_id=%s", (aishik,))[0][0] == 1
    # original session squad untouched
    assert sql(db, "select t.team_name from squads s join teams t on t.id=s.team_id where s.session_id=%s and s.player_id=%s", (SID, aishik))[0][0] == "Team Rongeet"


def test_admin_invites_and_owner_allowlist(db, admin):
    newbie, owner, nope = (str(uuid.uuid4()) for _ in range(3))
    sql(db, "insert into auth.users (id,email) values (%s,'new@x.test'),(%s,'Owner@X.test'),(%s,'nope@x.test')", (newbie, owner, nope))
    sql(db, "insert into admin_allowlist (email) values ('owner@x.test')")
    sql(db, "insert into auth.users (id,email,email_confirmed_at) values (gen_random_uuid(),'unconf@x.test',null)")
    # strangers cannot create invites or claim without a code
    with pytest.raises(Exception, match="Not authorised"):
        As(db, "authenticated", newbie).q("select create_admin_invite(7)")
    with pytest.raises(Exception, match="invalid"):
        As(db, "authenticated", newbie).q("select claim_admin_access('guess')")
    with pytest.raises(Exception):
        As(db, "anon").q("select claim_admin_access('x')")
    # owner (allow-listed, confirmed) becomes admin on claim
    assert As(db, "authenticated", owner).q("select claim_admin_access(null)")[0][0] is True
    # admin creates a single-use code; only its hash is stored
    code = admin.q("select create_admin_invite(7,'for newbie')")[0][0]
    assert sql(db, "select count(*) from admin_invites where code_hash=%s", (code,))[0][0] == 0
    assert As(db, "authenticated", newbie).q("select claim_admin_access(%s)", (code,))[0][0] is True
    assert sql(db, "select count(*) from admins where user_id=%s", (newbie,))[0][0] == 1
    with pytest.raises(Exception, match="invalid"):
        As(db, "authenticated", nope).q("select claim_admin_access(%s)", (code,))   # single use
    # expired codes fail
    code2 = admin.q("select create_admin_invite(1)")[0][0]
    sql(db, "update admin_invites set expires_at = now() - interval '1 minute' where used_at is null")
    with pytest.raises(Exception, match="invalid"):
        As(db, "authenticated", nope).q("select claim_admin_access(%s)", (code2,))
    # the new admin can now write
    assert As(db, "authenticated", newbie).q("insert into players (name) values ('Invited Admin Test') returning 1")


def test_setup_script_can_be_run_again_on_an_existing_database(db):
    """Regression: re-running setup_everything.sql failed with 'cannot change name of view column' once a later migration had
    added a column (is_goalkeeper) to a table selected with s.* in a view."""
    for f in sorted((ROOT / "database/migrations").glob("*.sql")):
        db.cursor().execute(f.read_text())
    db.cursor().execute((ROOT / "database/bootstrap_owner.sql").read_text())
    db.cursor().execute((ROOT / "database/seed.sql").read_text())
    assert sql(db, "select count(*) from v_player_career_stats")[0][0] == sql(db, "select count(*) from players")[0][0]
    assert sql(db, "select count(*) from v_league_table")[0][0] == sql(db, "select count(*) from teams")[0][0]
    assert any(c[0] == "is_goalkeeper" for c in sql(db, "select column_name from information_schema.columns where table_name='v_completed_player_stats'"))


def test_setup_scripts_never_load_sample_data_into_a_database_that_has_sessions(db):
    """Regression: the sample draft squads blew the budget check on a live database (and would have re-added deleted players)."""
    before = (sql(db, "select count(*) from players")[0][0], sql(db, "select count(*) from squads")[0][0], sql(db, "select count(*) from sessions")[0][0])
    for name in ("setup_everything.sql", "upgrade_existing_database.sql"):
        db.cursor().execute((ROOT / "database" / name).read_text())
    assert (sql(db, "select count(*) from players")[0][0], sql(db, "select count(*) from squads")[0][0], sql(db, "select count(*) from sessions")[0][0]) == before
