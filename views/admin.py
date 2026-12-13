from __future__ import annotations

from datetime import time as dtime

import streamlit as st

from components.ui import banner, esc, render, section
from services import database as db
from services import export
from services.fixtures import FORMATS, Timing, auto_buffer, fixtures_to_payload, fmt_min, generate_fixtures, time_budget
from services.statistics import Dataset
from services.timeutil import combine_ist, fmt_time, now_ist, parse_date, parse_time
from services.tournament import SESSION_STATUSES
from services.roster import parse_roster, roster_problems
from services.validation import validate_session_config
from .common import featured_session, load, pick_session, run_write, setting

DEFAULT_TEAMS = [("Team Dimpy", "#3B82F6"), ("Team Rongeet", "#EF4444"), ("Team Soham", "#F5C451"), ("Team 4", "#22C55E"),
                 ("Team 5", "#A855F7"), ("Team 6", "#F97316"), ("Team 7", "#06B6D4"), ("Team 8", "#EC4899")]
POSITIONS = ["", "GK", "DEF", "MID", "FWD"]


def time_ampm(label: str, default: dtime, key: str, container=None) -> dtime:
    """12-hour time picker: hour, minute and AM/PM dropdowns (no typing, so no format errors)."""
    box = container or st
    box.caption(label)
    h24, mi = default.hour, default.minute
    c1, c2, c3 = box.columns([1, 1, 1])
    hour = c1.selectbox("Hour", list(range(1, 13)), index=((h24 % 12) or 12) - 1, key=f"{key}_h", label_visibility="collapsed")
    mins = sorted(set(range(0, 60, 5)) | {mi})
    minute = c2.selectbox("Minute", mins, index=mins.index(mi), format_func=lambda m: f"{m:02d}", key=f"{key}_m", label_visibility="collapsed")
    ampm = c3.selectbox("AM/PM", ["AM", "PM"], index=1 if h24 >= 12 else 0, key=f"{key}_p", label_visibility="collapsed")
    return dtime((hour % 12) + (12 if ampm == "PM" else 0), minute)


def _login() -> None:
    section("Administrator", "sign in")
    st.caption("Viewing never needs a login. Admins sign in; new admins create an account using an invite link from an existing admin.")
    invite = st.query_params.get("invite", "")
    if db.shared_login_enabled():
        with st.form("team_login"):
            st.markdown("**Team sign-in**")
            em = st.text_input("Your email", autocomplete="email", key="tl_email")
            code = st.text_input("Team passcode", type="password", key="tl_code")
            if st.form_submit_button("Sign in", type="primary", use_container_width=True):
                try:
                    db.sign_in_shared(em, code)
                except db.DatabaseError as e:
                    st.error(str(e))
                else:
                    st.rerun()
        st.caption("Or use a personal admin account:")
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
    st.markdown("**Add a permanent admin by email**")
    st.caption("No link or code needed and it never expires: this person becomes an admin as soon as they create an account with this exact email, "
               "confirm it, and sign in. Remove the email below to stop that.")
    try:
        allowed = [a["email"] for a in db.fetch_allowlist()]
    except db.DatabaseError:
        allowed = []
    with st.form("allow_add", clear_on_submit=True):
        new_email = st.text_input("Email address", placeholder="friend@gmail.com")
        if st.form_submit_button("Add as permanent admin", use_container_width=True):
            em = new_email.strip().lower()
            if "@" not in em or "." not in em.split("@")[-1]:
                st.error("Enter a valid email address.")
            elif em in allowed:
                st.info("That email is already on the list.")
            elif run_write(lambda: db.insert("admin_allowlist", {"email": em}), f"{em} will be an admin when they sign in"):
                st.rerun()
    for em in allowed:
        c1, c2 = st.columns([3, 1])
        c1.markdown(f'<div class="entry-name">{esc(em)} <span class="muted">· pre-approved</span></div>', unsafe_allow_html=True)
        if c2.button("Remove", key=f"al_{em}", use_container_width=True):
            if run_write(lambda: db.delete("admin_allowlist", {"email": em}), "Removed from the pre-approved list"):
                st.rerun()
    st.markdown("**Or invite with a one-time link**")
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
    return Timing(start=combine_ist(parse_date(s["session_date"]), parse_time(s["start_time"])), booking_minutes=float(s["booking_duration"]),
                  half_minutes=float(s["half_duration"]), halftime_minutes=float(s["halftime_duration"]), break_minutes=float(s["match_break_duration"]),
                  buffer_minutes=float(s["buffer_duration"]))


def _budget_table(tb: dict) -> None:
    render(f'<div class="card"><div class="grid g4" style="grid-template-columns:repeat(2,1fr)">'
           f'<div><span class="muted">Playing</span><br><b class="num">{fmt_min(tb["playing"])} min</b></div><div><span class="muted">Half-time breaks</span><br><b class="num">{fmt_min(tb["halftime"])} min</b></div>'
           f'<div><span class="muted">Match changeovers</span><br><b class="num">{fmt_min(tb["breaks"])} min</b></div><div><span class="muted">Buffer</span><br><b class="num">{fmt_min(tb["buffer"])} min</b></div></div>'
           f'<div style="margin-top:.5rem">Total <b class="num lime">{fmt_min(tb["total"])} min</b> of {fmt_min(tb["booking"])} min booked · ends {fmt_time(tb["ends"])}</div></div>')
    if not tb["fits"]:
        banner(f"⚠️ Exceeds the booking by {fmt_min(tb['overrun'])} minutes. Shorten matches/breaks or extend the booking.", "err")
    else:
        banner(f"✅ Fits the booking ({fmt_min(tb['spare'])} min spare).", "ok")


def _fx_preview(fx: list[dict], names: dict) -> None:
    render('<div class="card">' + "".join(
        f'<div class="ev"><span class="muted" style="width:3.2rem">{"Final" if f["match_stage"] == "final" else "#" + str(f["match_number"])}</span>'
        f'<span>{esc(names.get(f["home_team_id"], "Rank 1"))} vs {esc(names.get(f["away_team_id"], "Rank 2"))}</span>'
        f'<span class="muted" style="margin-left:auto">{fmt_time(f["scheduled_start"])}–{fmt_time(f["scheduled_end"])}</span></div>' for f in fx) + "</div>")


@st.fragment
def _create_session(ds: Dataset) -> None:
    """Create a whole tournament in one go. Live (non-form) widgets inside a fragment: previews update instantly without rerunning the page."""
    with st.expander("➕ Create a new tournament", expanded=not ds.sessions):
        name = st.text_input("Tournament name", placeholder="December Tournament", key="cs_name")
        c1, c2 = st.columns(2)
        date = c1.date_input("Date", now_ist().date(), key="cs_date")
        start = time_ampm("Booking start", dtime(17, 0), "cs_start", c2)
        venue = c1.text_input("Turf / venue", key="cs_venue")
        booking = c2.number_input("Booking length (min)", 30, 720, 210, step=5, key="cs_booking")

        st.markdown("**Format**")
        fmt = st.selectbox("Tournament format", list(FORMATS), format_func=lambda k: FORMATS[k]["label"], key="cs_fmt")
        final = st.checkbox("Play a final (top 2 after the league)", True, key="cs_final")
        c3, c4 = st.columns(2)
        half = c3.number_input("Each half (min)", 1.0, 45.0, 11.0, step=0.5, key="cs_half")
        ht = c4.number_input("Half-time (min)", 0.0, 30.0, 1.5, step=0.5, key="cs_ht")
        gap = c3.number_input("Gap between matches (min)", 0.0, 30.0, 3.0, step=0.5, key="cs_gap")
        auto = st.checkbox("Fill the rest of the booking as buffer", True, key="cs_auto")
        buf_in = st.number_input("Buffer (min)", 0.0, 120.0, 5.0, step=0.5, key="cs_buf", disabled=auto)
        c5, c6 = st.columns(2)
        budget = c5.number_input("Auction budget per team", 0, 10000, 120, key="cs_budget")
        status = c6.selectbox("Status", SESSION_STATUSES, index=SESSION_STATUSES.index("upcoming"), key="cs_status")

        st.markdown("**Teams & players**")
        mode = st.radio("How do you want to add them?", ["Paste the team list", "Type team names only"], horizontal=True, key="cs_mode", label_visibility="collapsed")
        teams: list[dict] = []
        if mode == "Paste the team list":
            st.caption("Paste like this — a line per team starting with “Team”, the colour after the dash, then players. **The first name is the captain** "
                       "(team name = captain). Optional price after a name: “Kundan 66”.")
            text = st.text_area("Team list", height=230, key="cs_roster", placeholder="Team 1 - black\nRongeet\naishik\nbhaswar\n\nTeam 2 - red\nDimpy\ndeepak\n...")
            reg = [{"id": p["id"], "name": p["name"], "preferred_position": p.get("preferred_position")} for p in ds.players.values()]
            parsed = parse_roster(text, reg) if text.strip() else []
            tag = format(abs(hash(text)) % 10**8, "x")
            for i, t in enumerate(parsed):
                with st.container(border=True):
                    a1, a2 = st.columns([3, 1])
                    t["team_name"] = a1.text_input("Team name", t["team_name"], key=f"cs_tn_{tag}_{i}").strip()
                    t["primary_colour"] = a2.color_picker("Shirt", t["primary_colour"], key=f"cs_tc_{tag}_{i}")
                    chips = "".join(f'<span class="pill {"" if p["matched"] else "gold"}" style="margin:2px">{"© " if p["is_captain"] else ""}{esc(p["name"])}'
                                    f'{"" if p["matched"] else " · new"}{" · " + str(p["price"]) + " cr" if p["price"] else ""}</span>' for p in t["players"])
                    render(f'<div>{chips}</div>')
                    t["captain_is_playing"] = st.checkbox("Captain also plays", True, key=f"cs_cp_{tag}_{i}")
                    if not t["captain_is_playing"]:
                        t["players"] = [p for p in t["players"] if not p["is_captain"]]
                teams.append(t)
            if parsed:
                st.caption("“new” players are added to the player registry automatically; existing ones are matched by name (spelling/case tolerant).")
        else:
            n = st.number_input("Number of teams", 2, 8, 3, key="cs_n")
            for i in range(int(n)):
                a1, a2, a3 = st.columns([2, 2, 1])
                tn = a1.text_input(f"Team {i + 1} name", DEFAULT_TEAMS[i][0], key=f"cs_mn_{i}")
                cap = a2.text_input("Captain", key=f"cs_mc_{i}")
                col = a3.color_picker("Shirt", DEFAULT_TEAMS[i][1], key=f"cs_mcol_{i}")
                teams.append({"team_name": tn.strip(), "captain_name": cap.strip() or None, "captain_is_playing": False,
                              "primary_colour": col, "secondary_colour": "#F4F7F2", "players": []})
            st.caption("Add players afterwards in More → Auction & Squads (or use the paste option above).")

        # ---- live schedule preview
        n_teams = len(teams)
        if n_teams >= 2 and len({t["team_name"].lower() for t in teams}) == n_teams:
            base = Timing(start=combine_ist(date, start), booking_minutes=float(booking), half_minutes=float(half), halftime_minutes=float(ht),
                          break_minutes=float(gap), buffer_minutes=0.0)
            n_league = len(generate_fixtures([str(i) for i in range(n_teams)], base, fmt, False))
            buf = auto_buffer(base, n_league, final) if auto else float(buf_in)
            timing = Timing(**{**base.__dict__, "buffer_minutes": buf})
            tb = time_budget(timing, n_league, final)
            st.markdown("**Schedule preview**")
            _budget_table(tb)
            fx = generate_fixtures([str(i) for i in range(n_teams)], timing, fmt, final)
            _fx_preview(fx, {str(i): t["team_name"] for i, t in enumerate(teams)})
        else:
            timing = fx = None
            st.caption("Add at least two uniquely named teams to see the schedule.")

        if st.button("Create tournament", type="primary", use_container_width=True, key="cs_go"):
            errs = [] if timing else ["Add at least two uniquely named teams."]
            errs += roster_problems(teams) if mode == "Paste the team list" and teams else []
            if timing:
                e2, warns = validate_session_config(name, teams, timing, n_league, final, int(budget))
                errs += e2
                for w in warns:
                    st.warning(w)
            for t in teams:
                spent = sum(p.get("price", 0) for p in t.get("players", []))
                if spent > budget:
                    errs.append(f"{t['team_name']}: prices total {spent}, over the {budget} budget.")
            for e in dict.fromkeys(errs):
                st.error(e)
            if not errs:
                payload_teams = [{**{k: t[k] for k in ("team_name", "captain_name", "captain_is_playing", "primary_colour", "secondary_colour") if k in t},
                                  "players": [{"name": p["name"], "player_id": p.get("player_id"), "price": p.get("price", 0), "position": p.get("position"),
                                               "is_captain": p["is_captain"]} for p in t.get("players", [])]} for t in teams]
                payload_fx = [{"match_number": f["match_number"], "match_stage": f["match_stage"],
                               "home_idx": int(f["home_team_id"]) if f["home_team_id"] is not None else None,
                               "away_idx": int(f["away_team_id"]) if f["away_team_id"] is not None else None,
                               "scheduled_start": f["scheduled_start"].isoformat(), "scheduled_end": f["scheduled_end"].isoformat()} for f in fx]
                session = {"name": name.strip(), "session_date": str(date), "venue": venue.strip(), "start_time": start.strftime("%H:%M"),
                           "booking_duration": int(booking), "tournament_format": fmt, "half_duration": float(half), "halftime_duration": float(ht),
                           "match_break_duration": float(gap), "buffer_duration": buf, "auction_budget": int(budget), "final_required": final, "status": status}
                holder = {}
                if run_write(lambda: holder.update(sid=db.rpc("create_session_full", {"p_session": session, "p_teams": payload_teams, "p_fixtures": payload_fx})),
                             "Tournament created"):
                    st.session_state["ad_session"] = holder["sid"]
                    st.session_state["mc_session"] = holder["sid"]
                    st.rerun(scope="app")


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
        start = time_ampm("Booking start", parse_time(s["start_time"]), f"ed_start_{sid}", c1)
        booking = c2.number_input("Booking (min)", 30, 600, s["booking_duration"], step=5)
        fmt = st.selectbox("Format", list(FORMATS), index=list(FORMATS).index(s["tournament_format"]) if s["tournament_format"] in FORMATS else 0,
                           format_func=lambda k: FORMATS[k]["label"])
        c3, c4 = st.columns(2)
        half = c3.number_input("Half (min)", 1.0, 45.0, float(s["half_duration"]), step=0.5)
        ht = c4.number_input("Half-time (min)", 0.0, 30.0, float(s["halftime_duration"]), step=0.5)
        brk = c3.number_input("Gap between matches (min)", 0.0, 30.0, float(s["match_break_duration"]), step=0.5)
        buf = c4.number_input("Buffer (min)", 0.0, 120.0, float(s["buffer_duration"]), step=0.5)
        autobuf = st.checkbox("Set buffer to fill the rest of the booking", False)
        budget = c3.number_input("Auction budget", 0, 10000, s["auction_budget"])
        final = c4.checkbox("Final required", s["final_required"])
        status = st.selectbox("Status", SESSION_STATUSES, index=SESSION_STATUSES.index(s["status"]))
        save = st.form_submit_button("Save session", type="primary", use_container_width=True, disabled=locked)
    if save:
        if autobuf:
            n_l = len(generate_fixtures([t["id"] for t in ds.session_teams(sid)], _timing(s), fmt, False)) if len(ds.session_teams(sid)) >= 2 else 0
            buf = auto_buffer(Timing(start=combine_ist(date, start), booking_minutes=float(booking), half_minutes=float(half), halftime_minutes=float(ht),
                                     break_minutes=float(brk), buffer_minutes=0.0), n_l, final)
        if run_write(lambda: db.update("sessions", {"id": sid}, {
                "name": name.strip(), "session_date": str(date), "venue": venue.strip(), "start_time": start.strftime("%H:%M"),
                "booking_duration": int(booking), "tournament_format": fmt, "half_duration": float(half), "halftime_duration": float(ht),
                "match_break_duration": float(brk), "buffer_duration": float(buf), "auction_budget": int(budget), "final_required": final, "status": status}),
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
        _fx_preview(fx, {t["id"]: t["team_name"] for t in teams})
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
    with st.expander("➕ Add many players at once"):
        st.caption("One name per line. Add “, GK” to mark a goalkeeper. Names already in the registry are skipped.")
        with st.form("bulk_players", clear_on_submit=True):
            txt = st.text_area("Players", height=140, placeholder="Amandeep\nRohit, GK")
            if st.form_submit_button("Add players", type="primary", use_container_width=True):
                have = {p["name"].strip().lower() for p in ds.players.values()}
                rows, seen = [], set()
                for line in txt.splitlines():
                    nm, _, pos = (x.strip() for x in line.partition(","))
                    if nm and nm.lower() not in have and nm.lower() not in seen:
                        seen.add(nm.lower())
                        rows.append({"name": nm, "preferred_position": "GK" if pos.upper() == "GK" else None})
                if not rows:
                    st.info("Nothing new to add.")
                elif run_write(lambda: db.insert("players", rows), f"{len(rows)} player(s) added"):
                    st.rerun()
    with st.expander("➕ Add one player (full details)"):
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
