from __future__ import annotations

import streamlit as st

from components.match_card import match_card, match_card_html, match_clock
from components.standings import standings
from components.team_crest import crest
from components.ui import card_icon, esc, icon, pill, render, section
from services import database as db
from services.fixtures import Timing, time_budget
from services.statistics import Dataset
from services.timeutil import fmt_time, parse_ts
from services.tournament import (champion_and_runner_up, compute_standings, final_state, is_played, league_progress,
                                 qualification)
from .common import empty_state, featured_session, load, pick_session, refresh_bar, run_write
from .match_entry import match_entry, reset_editor


def _final_panel(ds: Dataset, s: dict, matches: list[dict], rows: list[dict]) -> None:
    """Qualification status, tie-break decision UI and final population (admin)."""
    final = next((m for m in matches if m["match_stage"] == "final"), None)
    if not final:
        return
    q = qualification(rows, matches)
    fs = final_state(final, q)
    admin = db.is_admin_signed_in()
    teams = {t["id"]: t for t in ds.session_teams(s["id"])}
    if q["status"] == "pending":
        render(f'<div class="banner">🏁 Final: {esc(q["message"])}. The top two qualify automatically after all league matches.</div>')
    elif q["status"] == "tie":
        render(f'<div class="banner warn"><b>Tie-break needed.</b> {esc(q["message"])} Nobody is chosen alphabetically.</div>')
        if admin and s["status"] != "completed":
            tied = q["tied"]
            st.caption("Rank the tied teams (1 = best) to confirm the administrator decision:")
            cols = st.columns(len(tied))
            picks = {}
            for c, tid in zip(cols, tied):
                picks[tid] = c.selectbox(teams[tid]["team_name"], list(range(1, len(tied) + 1)), key=f"tb_{tid}")
            if st.button("Confirm tie-break", type="primary", key="tb_save", use_container_width=True):
                if len(set(picks.values())) != len(picks):
                    st.error("Each tied team needs a different rank.")
                elif run_write(lambda: [db.update("teams", {"id": t}, {"tiebreak_rank": r}) for t, r in picks.items()], "Tie-break saved"):
                    st.rerun()
    if fs["action"] in ("set", "update") and admin and s["status"] != "completed":
        if st.button(f"Set final: {teams[fs['home']]['team_name']} vs {teams[fs['away']]['team_name']}", type="primary", key="set_final", use_container_width=True):
            if run_write(lambda: db.rpc("set_final_teams", {"p_session": s["id"], "p_home": fs["home"], "p_away": fs["away"], "p_reset": False}), "Final fixture set"):
                st.rerun()
    elif fs["action"] == "confirm_reset":
        render(f'<div class="banner err"><b>League results changed.</b> The finalists are now '
               f'{esc(teams[fs["home"]]["team_name"])} and {esc(teams[fs["away"]]["team_name"])}, but the final already has a result. '
               'Updating the final will <b>erase its score and player stats</b> (kept in the audit log).</div>')
        if admin and s["status"] != "completed":
            ok = st.checkbox("I understand — reset the final", key="reset_final_ok")
            if st.button("Reset final & update finalists", disabled=not ok, key="reset_final", use_container_width=True):
                if run_write(lambda: db.rpc("set_final_teams", {"p_session": s["id"], "p_home": fs["home"], "p_away": fs["away"], "p_reset": True}), "Final reset"):
                    reset_editor(final["id"])
                    st.rerun()
    champ, runner = champion_and_runner_up(final)
    if champ:
        render(f'<div class="champ"><span class="ico">{icon("trophy", 46)}</span><div class="muted" style="font-size:.72rem;text-transform:uppercase;letter-spacing:.1em">Champions</div>'
               f'<div style="display:flex;align-items:center;gap:.6rem;margin-top:.3rem">{crest(teams[champ], 44)}<div class="big">{esc(teams[champ]["team_name"])}</div></div>'
               f'<div class="muted" style="margin-top:.3rem">Runner-up: {esc(teams[runner]["team_name"])}</div></div>')
        if admin and s["status"] not in ("completed", "cancelled"):
            if st.button("🏆 Complete session", key="complete_sess", type="primary", use_container_width=True):
                if run_write(lambda: db.rpc("complete_session", {"p_session": s["id"], "p_champion": champ, "p_runner_up": runner}), "Session completed"):
                    st.rerun()


def _detail(ds: Dataset, s: dict, m: dict) -> None:
    teams = {t["id"]: t for t in ds.session_teams(s["id"])}
    if st.button("← All matches", key="mc_back"):
        st.session_state.pop("mc_selected", None)
        st.rerun()
    match_card(m, teams, list(teams), s["half_duration"])
    admin = db.is_admin_signed_in()

    if admin and s["status"] != "completed" and m["home_team_id"] and m["away_team_id"]:
        st.markdown("##### Match clock")
        st.caption("Timestamps are stored in the database, so the clock is correct on every device.")
        clock_box = st.container(key="clockrow")
        c = clock_box.columns(3)
        steps = [("▶ Kick off", "live", m["status"] == "scheduled"), ("⏸ Half-time", "half_time", m["status"] == "live"),
                 ("▶ 2nd half", "live", m["status"] == "half_time")]
        for col, (label, target, enabled) in zip(c, steps):
            if col.button(label, key=f"clock_{target}_{label}", disabled=not enabled, use_container_width=True):
                if run_write(lambda t=target: db.rpc("set_match_status", {"p_match_id": m["id"], "p_expected_version": m["version"], "p_status": t}), "Clock updated"):
                    reset_editor(m["id"])
                    st.rerun()
        with st.expander("⚽ Enter score & player stats", expanded=m["status"] in ("live", "half_time") or m["status"] == "scheduled"):
            match_entry(m["id"])

    section("Lineups")
    cols = st.columns(2)
    stats = {x["player_id"]: x for x in ds.stats if x["match_id"] == m["id"]}
    for col, tid in zip(cols, (m["home_team_id"], m["away_team_id"])):
        with col:
            if not tid:
                st.caption("To be decided")
                continue
            t = teams[tid]
            squad = [q for q in ds.session_squads(s["id"]) if q["team_id"] == tid]
            appeared = [q for q in squad if q["player_id"] in stats]
            rows = "".join(f'<div class="ev"><span>{esc(ds.players[q["player_id"]]["name"])}{" 🧤" if stats.get(q["player_id"], {}).get("is_goalkeeper") else ""}</span></div>' for q in (appeared or squad))
            note = "" if appeared else '<div class="muted" style="font-size:.7rem">Squad (appearances not recorded)</div>'
            render(f'<div class="card"><div style="display:flex;gap:.5rem;align-items:center">{crest(t, 28)}<b>{esc(t["team_name"])}</b></div>{note}{rows}</div>')

    section("Match events")
    if not stats:
        st.caption("No individual statistics recorded for this match.")
    else:
        def line(pred, fmt):
            out = []
            for pid, x in stats.items():
                v = pred(x)
                if v:
                    team = teams[x["team_id"]]
                    out.append(fmt(ds.players[pid]["name"], v, team))
            return out
        ev = []
        ev += line(lambda x: x["goals"], lambda n, v, t: f'<div class="ev">{icon("ball", 18)}<b>{esc(n)}</b> <span class="muted">{esc(t["team_name"])}</span><span style="margin-left:auto" class="num">×{v}</span></div>')
        ev += line(lambda x: x["assists"], lambda n, v, t: f'<div class="ev">{icon("assist", 18)}<b>{esc(n)}</b> <span class="muted">assist · {esc(t["team_name"])}</span><span style="margin-left:auto" class="num">×{v}</span></div>')
        ev += line(lambda x: x["yellow_cards"], lambda n, v, t: f'<div class="ev">{card_icon("yellow")}<b>{esc(n)}</b> <span class="muted">{esc(t["team_name"])}</span><span style="margin-left:auto" class="num">×{v}</span></div>')
        ev += line(lambda x: x["red_cards"], lambda n, v, t: f'<div class="ev">{card_icon("red")}<b>{esc(n)}</b> <span class="muted">{esc(t["team_name"])}</span><span style="margin-left:auto" class="num">×{v}</span></div>')
        ev += line(lambda x: x.get("clean_sheet"), lambda n, v, t: f'<div class="ev">{icon("glove", 18)}<b>{esc(n)}</b> <span class="muted">clean sheet</span></div>')
        render(f'<div class="card">{"".join(ev) or "<span class=muted>Nothing recorded beyond appearances.</span>"}</div>')
        if m["status"] == "full_time":
            hg = sum(x["goals"] for x in stats.values() if x["team_id"] == m["home_team_id"])
            ag = sum(x["goals"] for x in stats.values() if x["team_id"] == m["away_team_id"])
            if hg < m["home_score"] or ag < m["away_score"]:
                st.caption(f"Unattributed / own goals: {m['home_score'] - hg} home, {m['away_score'] - ag} away.")
        st.caption("Cards apply to this match only — they never carry forward and cause no suspensions.")


def render_matches() -> None:
    snap, ds = load()
    refresh_bar(snap)
    section("Match Centre")
    feat = featured_session(ds)
    s = pick_session(ds, "mc_session", feat["id"] if feat else None)
    if not s:
        empty_state("No sessions yet", "An administrator can create the first session in Admin & Settings.")
        return
    matches = ds.session_matches(s["id"])
    sel = st.session_state.get("mc_selected")
    if sel and sel in ds.matches and ds.matches[sel]["session_id"] == s["id"]:
        _detail(ds, s, ds.matches[sel])
        return
    if not matches:
        empty_state("No fixtures yet", "Generate fixtures in Admin → Sessions.")
        return
    teams = {t["id"]: t for t in ds.session_teams(s["id"])}
    tb = time_budget(Timing(
        start=parse_ts(matches[0]["scheduled_start"]) or parse_ts("2000-01-01T00:00:00+05:30"), booking_minutes=s["booking_duration"],
        half_minutes=s["half_duration"], halftime_minutes=s["halftime_duration"], break_minutes=s["match_break_duration"],
        buffer_minutes=s["buffer_duration"]), len([m for m in matches if m["match_stage"] == "league"]), any(m["match_stage"] == "final" for m in matches))
    if not tb["fits"]:
        render(f'<div class="banner warn">⏱ This format needs {tb["total"]} min but the booking is {tb["booking"]} min.</div>')

    @st.fragment(run_every="20s" if any(m["status"] in ("live", "half_time") for m in matches) else None)
    def list_matches():
        fresh = Dataset.from_snapshot(db.load_snapshot())
        for m in fresh.session_matches(s["id"]):
            match_card(m, teams, list(teams), s["half_duration"])
            if st.button("Match details", key=f"det_{m['id']}", use_container_width=True):
                st.session_state["mc_selected"] = m["id"]
                st.rerun()
    list_matches()

    rows = compute_standings(ds.session_teams(s["id"]), matches)
    prog = league_progress(matches)
    section("Standings", f"{prog['played']}/{prog['total']} league matches")
    standings(rows, teams)
    _final_panel(ds, s, matches, rows)
