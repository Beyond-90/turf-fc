from __future__ import annotations

import streamlit as st

from components.match_card import match_card
from components.navigation import go
from components.standings import standings
from components.team_crest import crest
from components.ui import PITCH_SVG, esc, icon, pill, render, section, tiles
from services.statistics import Dataset, hall_of_fame, overall_stats, session_summary
from services.timeutil import fmt_date, fmt_time, parse_ts
from services.tournament import STATUS_LABELS, compute_standings, is_played
from .common import empty_state, featured_session, load, refresh_bar, setting


def _hero(ds: Dataset, s: dict | None) -> None:
    body = ""
    if s:
        matches = ds.session_matches(s["id"])
        nxt = next((m for m in matches if m["status"] in ("live", "half_time")), None) or next((m for m in matches if m["status"] == "scheduled"), None)
        md = f"Matchday · {esc(s['name'])}"
        meta = f"{fmt_date(s['session_date'], True)} · {esc(s['venue'] or 'Venue TBC')} · kickoff {fmt_time(parse_ts(nxt['scheduled_start'])) if nxt and nxt.get('scheduled_start') else str(s['start_time'])[:5]}"
        body = f'<div class="md">{md}</div><div class="meta">{meta}</div><div style="margin-bottom:.8rem">{pill(s["status"], "ft" if s["status"] == "ongoing" else "")}</div>'
    render(f'<div class="hero"><div class="pitch">{PITCH_SVG}</div><div class="brand">TURF <b>FC</b></div>'
           f'<div class="tag">Every Game. Every Goal. Every Legacy.</div>{body}</div>')
    if st.button("Open Match Centre →", type="primary", use_container_width=True, key="hero_mc"):
        go("matches")
        st.rerun()


def render_home() -> None:
    snap, ds = load()
    refresh_bar(snap)
    s = featured_session(ds)
    _hero(ds, s)

    o = overall_stats(ds)
    section("The numbers", "all completed matches")
    tiles([(o["sessions"], "Sessions"), (o["matches"], "Matches"), (o["goals"], "Goals", True),
           (o["players"], "Players"), (o["tournaments"], "Tournaments"), (f"{o['avg_goals']:.1f}", "Goals / match")], "g3")
    if o["matches"] == 0:
        render('<div class="muted" style="font-size:.78rem;margin:.4rem 0">No matches completed yet — everything here fills in automatically as results are entered.</div>')

    if s:
        matches = ds.session_matches(s["id"])
        teams = {t["id"]: t for t in ds.session_teams(s["id"])}
        if matches:
            section("Current matchday", s["name"])
            live = [m for m in matches if m["status"] in ("live", "half_time")]
            upcoming = [m for m in matches if m["status"] == "scheduled"]
            shown = live[:1] + upcoming[:3] if (live or upcoming) else matches[-2:]
            for m in shown:
                match_card(m, teams, list(teams), s["half_duration"])
            tm = [m for m in matches if m["match_stage"] == "league"]
            if tm:
                section("Standings")
                standings(compute_standings(ds.session_teams(s["id"]), matches), teams)
        else:
            empty_state("No fixtures yet", "An administrator can generate fixtures from Admin → Sessions.")

    champs = sorted((r for r in ds.results.values()), key=lambda r: r["completed_at"], reverse=True)
    section("Latest champions")
    if champs:
        r = champs[0]
        sm = session_summary(ds, r["session_id"])
        champ = ds.teams[r["champion_team_id"]]
        squad = [ds.players[q["player_id"]]["name"] for q in ds.session_squads(r["session_id"]) if q["team_id"] == champ["id"]]
        render(f'<div class="champ"><span class="ico">{icon("trophy", 54)}</span><div class="muted" style="font-size:.72rem;text-transform:uppercase;letter-spacing:.1em">{esc(sm["session"]["name"])} · {fmt_date(sm["session"]["session_date"])}</div>'
               f'<div style="display:flex;align-items:center;gap:.6rem;margin:.4rem 0">{crest(champ, 46)}<div class="big">{esc(champ["team_name"])}</div></div>'
               f'<div class="muted">Captain: <b style="color:var(--text)">{esc(champ.get("captain_name") or "—")}</b>'
               f'{" · Final " + esc(sm["final_score"]) if sm["final_score"] else ""}</div>'
               f'<div style="margin-top:.5rem;font-size:.85rem">{esc(" · ".join(squad)) or "Squad not recorded"}</div></div>')
    else:
        empty_state("No champions yet", "The first completed tournament will crown one here.")

    min_apps = int(setting(snap, "min_appearances", 3))
    h = hall_of_fame(ds, min_apps)
    section("Hall of Fame", f"rates need ≥ {min_apps} appearances")

    def fmt(rows, key, f="{:.0f}"):
        if not rows:
            return "—", ""
        return f.format(rows[0]["value"]), " / ".join(r["name"] for r in rows)

    items = [("Top scorer", "boot", *fmt(h["top_scorer"], "goals")), ("Assist leader", "assist", *fmt(h["assist_leader"], "assists")),
             ("Most tournament wins", "trophy", *fmt(h["most_wins"], "tw")), ("Most appearances", "shirt", *fmt(h["most_apps"], "apps")),
             ("Best goals / match", "boot", *fmt(h["best_gpm"], "gpm", "{:.2f}"))]
    cards = "".join(f'<div class="tile"><div style="display:flex;justify-content:space-between;align-items:center"><div class="l" style="margin:0">{t}</div>{icon(i, 20)}</div>'
                    f'<div class="v lime num" style="margin-top:.3rem">{esc(v)}</div><div class="muted" style="font-size:.8rem">{esc(n)}</div></div>' for t, i, v, n in items)
    render(f'<div class="grid g3">{cards}</div>')
