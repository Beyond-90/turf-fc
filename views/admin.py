from __future__ import annotations

from datetime import time as dtime

import streamlit as st

from components.ui import banner, esc, render, section
from services import database as db
from services import export
from services.fixtures import FORMATS, Timing, fixtures_to_payload, generate_fixtures, time_budget
from services.statistics import Dataset
from services.timeutil import combine_ist, fmt_time, now_ist, parse_date, parse_time
from services.tournament import SESSION_STATUSES
from services.validation import validate_session_config
from .common import featured_session, load, pick_session, run_write, setting

DEFAULT_TEAMS = [("Team Dimpy", "#3B82F6"), ("Team Rongeet", "#EF4444"), ("Team Soham", "#F5C451"), ("Team 4", "#22C55E"),
                 ("Team 5", "#A855F7"), ("Team 6", "#F97316"), ("Team 7", "#06B6D4"), ("Team 8", "#EC4899")]
POSITIONS = ["", "GK", "DEF", "MID", "FWD"]


def _login() -> None:
    section("Administrator", "sign in")
    st.caption("Viewing never needs a login. Admins sign in; new admins create an account using an invite link from an existing admin.")
    invite = st.query_params.get("invite", "")
    t_in, t_up = st.tabs(["Sign in", "Create account"])
    with t_in:
        with st.form("login"):
            email = st.text_input("Email", autocomplete="username")
            pw = st.text_input("Password", type="password", autocomplete="current-password")
            code = st.text_input("Invite code (first sign-in of a new admin only)", value=invite)
            if st.form_submit_button("Sign in", type="primary", use_container_width=True):
                try:
                    db.sign_in(email, pw, code)
                except db.DatabaseError as e:
                    st.error(str(e))
                else:
                    st.query_params.pop("invite", None)
                    st.rerun()
    with t_up:
        if invite:
            banner("You have an invite code — create your account, confirm your email, then sign in on the other tab.", "ok")
        with st.form("signup"):
            email = st.text_input("Email", key="su_email")
            pw = st.text_input("Choose a password (min 8 characters)", type="password", key="su_pw")
            if st.form_submit_button("Create account", use_container_width=True):
                if len(pw) < 8:
                    st.error("Password must be at least 8 characters.")
                else:
                    try:
                        st.success(db.sign_up(email, pw))
                    except db.DatabaseError as e:
                        st.error(str(e))
        st.caption("An account alone gives no access; admin rights need the owner's approval or a valid invite code.")


def _app_url() -> str:
    try:
        return str(st.context.url).split("?")[0]
    except Exception:  # noqa: BLE001
        return "https://YOUR-APP-URL"


def _team_admins(snap: dict) -> None:
    section("Admins", "who can edit")
    me = (db.admin_session() or {}).get("email", "").lower()
    try:
        admins = db.fetch_admins()
    except db.DatabaseError as e:
        st.error(str(e))
        return
    for a in admins:
        c1, c2 = st.columns([3, 1])
        c1.markdown(f'<div class="entry-name">{esc(a.get("email") or a["user_id"])}</div>', unsafe_allow_html=True)
        if (a.get("email") or "").lower() != me and c2.button("Remove", key=f"rm_{a['user_id']}", use_container_width=True):
            if run_write(lambda: db.delete("admins", {"user_id": a["user_id"]}), "Admin removed"):
                st.rerun()
    st.markdown("**Invite a new admin**")
    st.caption("Creates a single-use link, valid for the chosen days. Send it to the person; they create an account from it, confirm their email, then sign in.")
    days = st.number_input("Valid for (days)", 1, 30, 7, key="inv_days")
    note = st.text_input("Note (who is it for?)", key="inv_note")
    if st.button("Create invite link", type="primary", use_container_width=True):
        try:
            code = db.rpc("create_admin_invite", {"p_days": int(days), "p_note": note or None})
            st.session_state["_last_invite"] = code
        except db.DatabaseError as e:
            st.error(str(e))
    if st.session_state.get("_last_invite"):
        link = f'{_app_url()}?p=admin&invite={st.session_state["_last_invite"]}'
        st.success("Copy this link now — it is shown only once:")
        st.code(link, language=None)


def _timing(s: dict) -> Timing:
    return Timing(start=combine_ist(parse_date(s["session_date"]), parse_time(s["start_time"])), booking_minutes=s["booking_duration"],
                  half_minutes=s["half_duration"], halftime_minutes=s["halftime_duration"], break_minutes=s["match_break_duration"],
                  buffer_minutes=s["buffer_duration"])


def _budget_table(tb: dict) -> None:
    render(f'<div class="card"><div class="grid g4" style="grid-template-columns:repeat(2,1fr)">'
           f'<div><span class="muted">Playing</span><br><b class="num">{tb["playing"]} min</b></div><div><span class="muted">Half-time breaks</span><br><b class="num">{tb["halftime"]} min</b></div>'
           f'<div><span class="muted">Match changeovers</span><br><b class="num">{tb["breaks"]} min</b></div><div><span class="muted">Buffer</span><br><b class="num">{tb["buffer"]} min</b></div></div>'
           f'<div style="margin-top:.5rem">Total <b class="num lime">{tb["total"]} min</b> of {tb["booking"]} min booked · ends {fmt_time(tb["ends"])}</div></div>')
    if not tb["fits"]:
        banner(f"⚠️ Exceeds the booking by {tb['overrun']} minutes. Shorten matches/breaks or extend the booking.", "err")
    else:
        banner(f"✅ Fits the booking ({tb['spare']} min spare).", "ok")


def _create_session(ds: Dataset) -> None:
    with st.expander("➕ Create a new session"):
        n = st.number_input("Number of teams", 2, 8, 3, key="new_n")
        with st.form("create_session"):
            name = st.text_input("Session name", placeholder="Matchday 2")
            c1, c2 = st.columns(2)
            date = c1.date_input("Date", now_ist().date())
            venue = c2.text_input("Turf / venue")
            start = c1.time_input("Booking start", dtime(17, 0), step=300)
            booking = c2.number_input("Booking duration (min)", 30, 600, 210, step=5)
            fmt = st.selectbox("Tournament format", list(FORMATS), format_func=lambda k: FORMATS[k]["label"])
            c3, c4 = st.columns(2)
            half = c3.number_input("Half length (min)", 1, 45, 10)
            ht = c4.number_input("Half-time (min)", 0, 30, 5)
            brk = c3.number_input("Break between matches (min)", 0, 30, 5)
            buf = c4.number_input("Additional buffer (min)", 0, 60, 5)
            c5, c6 = st.columns(2)
            budget = c5.number_input("Auction budget per team", 0, 10000, 120)
            final = c6.checkbox("Final required", True)
            status = st.selectbox("Status", SESSION_STATUSES, index=0)
            st.markdown("**Teams**")
            teams = []
            for i in range(int(n)):
                a, b, c = st.columns([2, 2, 1])
                tn = a.text_input(f"Team {i + 1} name", DEFAULT_TEAMS[i][0], key=f"nt_name_{i}")
                cap = b.text_input("Captain", key=f"nt_cap_{i}")
                col = c.color_picker("Colour", DEFAULT_TEAMS[i][1], key=f"nt_col_{i}")
                play = st.checkbox("Captain also plays", key=f"nt_play_{i}")
                teams.append({"team_name": tn.strip(), "captain_name": cap.strip() or None, "captain_is_playing": play, "primary_colour": col})
            go = st.form_submit_button("Create session", type="primary", use_container_width=True)
        if go:
            timing = Timing(start=combine_ist(date, start), booking_minutes=int(booking), half_minutes=int(half), halftime_minutes=int(ht),
                            break_minutes=int(brk), buffer_minutes=int(buf))
            n_league = len(generate_fixtures([str(i) for i in range(len(teams))], timing, fmt, False))
            errs, warns = validate_session_config(name, teams, timing, n_league, final, int(budget))
            for e in errs:
                st.error(e)
            for w in warns:
                st.warning(w)
            if not errs and run_write(lambda: db.rpc("create_session_with_teams", {"p_session": {
                    "name": name.strip(), "session_date": str(date), "venue": venue.strip(), "start_time": start.strftime("%H:%M"),
                    "booking_duration": int(booking), "tournament_format": fmt, "half_duration": int(half), "halftime_duration": int(ht),
                    "match_break_duration": int(brk), "buffer_duration": int(buf), "auction_budget": int(budget), "final_required": final,
                    "status": status}, "p_teams": teams}), "Session created"):
                st.rerun()


def _manage_session(ds: Dataset, s: dict) -> None:
    sid = s["id"]
    locked = s["status"] == "completed"
    if locked:
        banner("This session is completed (read-only). Reopen it from Sessions to change anything.", "warn")
    with st.form(f"edit_{sid}"):
        st.markdown("**Session settings**")
        name = st.text_input("Name", s["name"])
        c1, c2 = st.columns(2)
        date = c1.date_input("Date", parse_date(s["session_date"]))
        venue = c2.text_input("Venue", s["venue"])
        start = c1.time_input("Booking start", parse_time(s["start_time"]), step=300)
        booking = c2.number_input("Booking (min)", 30, 600, s["booking_duration"], step=5)
        fmt = st.selectbox("Format", list(FORMATS), index=list(FORMATS).index(s["tournament_format"]) if s["tournament_format"] in FORMATS else 0,
                           format_func=lambda k: FORMATS[k]["label"])
        c3, c4 = st.columns(2)
        half = c3.number_input("Half (min)", 1, 45, s["half_duration"])
        ht = c4.number_input("Half-time (min)", 0, 30, s["halftime_duration"])
        brk = c3.number_input("Break (min)", 0, 30, s["match_break_duration"])
        buf = c4.number_input("Buffer (min)", 0, 60, s["buffer_duration"])
        budget = c3.number_input("Auction budget", 0, 10000, s["auction_budget"])
        final = c4.checkbox("Final required", s["final_required"])
        status = st.selectbox("Status", SESSION_STATUSES, index=SESSION_STATUSES.index(s["status"]))
        save = st.form_submit_button("Save session", type="primary", use_container_width=True, disabled=locked)
    if save and run_write(lambda: db.update("sessions", {"id": sid}, {
            "name": name.strip(), "session_date": str(date), "venue": venue.strip(), "start_time": start.strftime("%H:%M"),
            "booking_duration": int(booking), "tournament_format": fmt, "half_duration": int(half), "halftime_duration": int(ht),
            "match_break_duration": int(brk), "buffer_duration": int(buf), "auction_budget": int(budget), "final_required": final, "status": status}),
            "Session saved"):
        st.rerun()

    teams = ds.session_teams(sid)
    st.markdown("**Teams**")
    for t in teams:
        with st.expander(t["team_name"]):
            with st.form(f"team_{t['id']}"):
                a, b = st.columns(2)
                tn = a.text_input("Team name", t["team_name"])
                cap = b.text_input("Captain", t.get("captain_name") or "")
                c1, c2, c3 = st.columns(3)
                p1 = c1.color_picker("Primary", t["primary_colour"])
                p2 = c2.color_picker("Secondary", t["secondary_colour"])
                play = c3.checkbox("Captain plays", t.get("captain_is_playing", False))
                if st.form_submit_button("Save team", use_container_width=True, disabled=locked):
                    if run_write(lambda: db.update("teams", {"id": t["id"]}, {"team_name": tn.strip(), "captain_name": cap.strip() or None,
                                                                              "primary_colour": p1, "secondary_colour": p2, "captain_is_playing": play}), "Team saved"):
                        st.rerun()

    st.markdown("**Fixtures & time budget**")
    league_n = len(generate_fixtures([t["id"] for t in teams], _timing(s), s["tournament_format"], False)) if len(teams) >= 2 else 0
    _budget_table(time_budget(_timing(s), league_n, s["final_required"]))
    matches = ds.session_matches(sid)
    if len(teams) >= 2:
        fx = generate_fixtures([t["id"] for t in teams], _timing(s), s["tournament_format"], s["final_required"])
        tname = {t["id"]: t["team_name"] for t in teams}
        render('<div class="card">' + "".join(
            f'<div class="ev"><span class="muted" style="width:3.2rem">{"Final" if f["match_stage"] == "final" else "#" + str(f["match_number"])}</span>'
            f'<span>{esc(tname.get(f["home_team_id"], "Rank 1"))} vs {esc(tname.get(f["away_team_id"], "Rank 2"))}</span>'
            f'<span class="muted" style="margin-left:auto">{fmt_time(f["scheduled_start"])}–{fmt_time(f["scheduled_end"])}</span></div>' for f in fx) + "</div>")
        played = any(m["status"] != "scheduled" or m["home_score"] is not None for m in matches)
        label = "Regenerate fixtures" if matches else "Generate fixtures"
        if played:
            st.caption("Fixtures already have results and can't be regenerated.")
        elif st.button(label, key=f"gen_{sid}", type="primary", use_container_width=True, disabled=locked):
            if run_write(lambda: db.rpc("replace_fixtures", {"p_session": sid, "p_matches": fixtures_to_payload(fx)}), f"{len(fx)} fixtures saved"):
                st.rerun()

    with st.expander("Duplicate as template"):
        st.caption("Copies settings, teams and (optionally) squads. Scores, fixtures and statistics are never copied.")
        with st.form(f"dup_{sid}"):
            nn = st.text_input("New session name", f"{s['name']} (copy)")
            nd = st.date_input("New date", now_ist().date())
            sq = st.checkbox("Copy squads and auction prices")
            if st.form_submit_button("Duplicate", use_container_width=True):
                if run_write(lambda: db.rpc("duplicate_session", {"p_source": sid, "p_name": nn.strip(), "p_date": str(nd), "p_copy_squads": sq}), "Session duplicated"):
                    st.rerun()


def _players(ds: Dataset) -> None:
    with st.expander("➕ Add player"):
        with st.form("add_player", clear_on_submit=True):
            c1, c2 = st.columns(2)
            name = c1.text_input("Name")
            nick = c2.text_input("Nickname")
            pos = c1.selectbox("Preferred position", POSITIONS)
            jn = c2.number_input("Jersey number (-1 = none)", -1, 99, -1)
            img = st.text_input("Profile picture URL (optional)")
            if st.form_submit_button("Add player", type="primary", use_container_width=True):
                if not name.strip():
                    st.error("Name is required.")
                elif run_write(lambda: db.insert("players", {"name": name.strip(), "nickname": nick.strip() or None, "preferred_position": pos or None,
                                                              "jersey_number": None if jn < 0 else int(jn), "profile_image_url": img.strip() or None}), "Player added"):
                    st.rerun()
    if not ds.players:
        return
    pid = st.selectbox("Edit player", sorted(ds.players, key=lambda i: ds.players[i]["name"].lower()), format_func=lambda i: ds.players[i]["name"], key="ap_edit")
    p = ds.players[pid]
    with st.form(f"edit_player_{pid}"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Name", p["name"])
        nick = c2.text_input("Nickname", p.get("nickname") or "")
        pos = c1.selectbox("Position", POSITIONS, index=POSITIONS.index(p.get("preferred_position") or ""))
        jn = c2.number_input("Jersey (-1 = none)", -1, 99, p["jersey_number"] if p.get("jersey_number") is not None else -1)
        img = st.text_input("Profile picture URL", p.get("profile_image_url") or "")
        active = st.checkbox("Active", p.get("is_active", True))
        if st.form_submit_button("Save player", type="primary", use_container_width=True):
            if run_write(lambda: db.update("players", {"id": pid}, {"name": name.strip(), "nickname": nick.strip() or None, "preferred_position": pos or None,
                                                                   "jersey_number": None if jn < 0 else int(jn), "profile_image_url": img.strip() or None, "is_active": active}), "Player saved"):
                st.rerun()
    st.caption("Players are never deleted — mark them inactive instead, so career history stays intact.")


def _exports(ds: Dataset) -> None:
    st.caption("CSV downloads reflect the live database.")
    for label, fn in export.EXPORTS.items():
        df = fn(ds)
        st.download_button(f"⬇ {label} (CSV)", export.to_csv(df), file_name=label.lower().replace(" ", "_") + ".csv", mime="text/csv",
                           key=f"dl_{label}", use_container_width=True, disabled=df.empty)
    st.download_button("⬇ Complete workbook (Excel)", export.to_excel(ds), file_name="turf_fc_complete.xlsx", key="dl_xlsx", use_container_width=True,
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _audit() -> None:
    try:
        logs = db.fetch_audit_logs(150)
    except db.DatabaseError as e:
        st.error(str(e))
        return
    if not logs:
        st.caption("No changes recorded yet.")
    for r in logs:
        who = r.get("administrator_email") or ("system" if not r.get("administrator_id") else str(r["administrator_id"])[:8])
        with st.expander(f'{r["timestamp"][:19].replace("T", " ")} · {r["action"]} {r["table_name"]} · {who}'):
            st.json({"record": r.get("affected_record"), "before": r.get("previous_value"), "after": r.get("updated_value")}, expanded=False)


def render_admin() -> None:
    snap, ds = load()
    if not db.is_admin_signed_in():
        _login()
        return
    sess = db.admin_session()
    c1, c2 = st.columns([3, 1])
    c1.markdown(f'<div class="banner ok" style="margin:0">Signed in as <b>{esc(sess["email"])}</b></div>', unsafe_allow_html=True)
    if c2.button("Sign out", use_container_width=True):
        db.sign_out()
        st.rerun()
    tabs = st.tabs(["Sessions", "Players", "Admins", "Settings", "Export", "Audit", "Backup"])
    with tabs[0]:
        _create_session(ds)
        feat = featured_session(ds)
        s = pick_session(ds, "ad_session", feat["id"] if feat else None, include_cancelled=True)
        if s:
            _manage_session(ds, s)
    with tabs[1]:
        _players(ds)
    with tabs[2]:
        _team_admins(snap)
    with tabs[3]:
        cur = int(setting(snap, "min_appearances", 3))
        v = st.number_input("Minimum appearances for rate-based leaderboards", 0, 50, cur)
        if st.button("Save setting", type="primary") and run_write(lambda: db.upsert("app_settings", {"key": "min_appearances", "value": int(v)}, "key"), "Setting saved"):
            st.rerun()
        st.caption("Timezone: Asia/Kolkata. Public data refreshes every ~15 s; use ⟳ Refresh for an instant reload.")
    with tabs[4]:
        _exports(ds)
    with tabs[5]:
        _audit()
    with tabs[6]:
        st.markdown(
            "**Backups** (see README → *Backup & restore* for details)\n\n"
            "1. Use the **Export** tab for CSV/Excel snapshots after every session.\n"
            "2. Run `scripts/backup.py` (needs the database connection string, kept outside GitHub) for a full SQL dump.\n"
            "3. Supabase's own daily backups are a bonus, not the only copy.")
