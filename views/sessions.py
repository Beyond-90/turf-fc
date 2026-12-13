from __future__ import annotations

import pandas as pd
import streamlit as st

from components.match_card import match_card
from components.standings import standings
from components.team_crest import crest, jersey
from components.ui import card_icon, esc, icon, pill, render, section, tile
from services import database as db
from services.statistics import Dataset, completed_rows, session_summary
from services.timeutil import fmt_date, parse_date
from services.tournament import compute_standings
from .common import empty_state, load, refresh_bar, run_write


def _card(ds: Dataset, sm: dict) -> str:
    s = sm["session"]
    teams = sm["teams"]
    crests = "".join(crest(t, 28) for t in teams)
    champ = ds.teams.get(sm["champion_id"]) if sm["champion_id"] else None
    champ_html = (f'<div style="display:flex;align-items:center;gap:.4rem;margin:.4rem 0">{icon("trophy", 20)}<b style="color:var(--gold)">{esc(champ["team_name"])}</b>'
                  f'<span class="muted">{esc(sm["final_score"] or "")}</span></div>') if champ else ""
    ts, ta = sm["top_scorer"], sm["top_assist"]
    top = ""
    if ts["players"] or ta["players"]:
        top = (f'<div class="muted" style="font-size:.78rem">⚽ {esc(" / ".join(ts["players"]) or "—")} ({ts["value"]}) · '
               f'🅰️ {esc(" / ".join(ta["players"]) or "—")} ({ta["value"]})</div>')
    return (f'<div class="card"><div style="display:flex;justify-content:space-between;align-items:flex-start;gap:.5rem"><div>'
            f'<div style="font-family:var(--head);font-weight:800;font-size:1.35rem;text-transform:uppercase;line-height:1.05">{esc(s["name"])}</div>'
            f'<div class="muted" style="font-size:.8rem">{fmt_date(s["session_date"])} · {esc(s["venue"] or "Venue TBC")}</div></div>'
            f'{pill(s["status"], "ft" if s["status"] == "completed" else "")}</div>'
            f'<div style="display:flex;gap:.3rem;margin:.5rem 0">{crests}</div>{champ_html}'
            f'<div class="muted" style="font-size:.78rem;margin-bottom:.2rem">{sm["matches_played"]}/{sm["matches_total"]} matches · {sm["goals"]} goals</div>{top}</div>')


def render_sessions() -> None:
    snap, ds = load()
    refresh_bar(snap)
    sel = st.session_state.get("ses_selected")
    if sel and sel in ds.sessions:
        return _detail(ds, sel)
    section("Sessions", "match history")
    if not ds.sessions:
        empty_state("No sessions yet", "Create the first one in Admin & Settings.")
        return
    summaries = {sid: session_summary(ds, sid) for sid in ds.sessions}
    years = sorted({ds.year_of(sid) for sid in ds.sessions if ds.year_of(sid)}, reverse=True)
    venues = sorted({s["venue"] for s in ds.sessions.values() if s["venue"]})
    champs = sorted({ds.teams[sm["champion_id"]]["team_name"] for sm in summaries.values() if sm["champion_id"]})
    with st.expander("Filters"):
        c1, c2 = st.columns(2)
        year = c1.selectbox("Year", ["All"] + years, key="f_year")
        venue = c2.selectbox("Venue", ["All"] + venues, key="f_venue")
        champ = c1.selectbox("Champion", ["All"] + champs, key="f_champ")
        dr = c2.date_input("Date range", value=(), key="f_dates")
    out = []
    for sid, s in ds.sessions.items():
        d = parse_date(s["session_date"])
        sm = summaries[sid]
        if year != "All" and d.year != year:
            continue
        if venue != "All" and s["venue"] != venue:
            continue
        if champ != "All" and not (sm["champion_id"] and ds.teams[sm["champion_id"]]["team_name"] == champ):
            continue
        if isinstance(dr, tuple) and len(dr) == 2 and not (dr[0] <= d <= dr[1]):
            continue
        out.append(sm)
    out.sort(key=lambda sm: (parse_date(sm["session"]["session_date"]), sm["session"]["created_at"]), reverse=True)
    if not out:
        st.caption("No sessions match these filters.")
    for sm in out:
        render(_card(ds, sm))
        if st.button("Open session", key=f"open_{sm['session']['id']}", use_container_width=True):
            st.session_state["ses_selected"] = sm["session"]["id"]
            st.rerun()


def _detail(ds: Dataset, sid: str) -> None:
    s = ds.sessions[sid]
    sm = session_summary(ds, sid)
    teams = {t["id"]: t for t in sm["teams"]}
    if st.button("← All sessions", key="ses_back"):
        st.session_state.pop("ses_selected", None)
        st.rerun()
    render(_card(ds, sm))
    if s["status"] == "completed":
        render('<div class="banner">🔒 Completed sessions are read-only.</div>')
        if db.is_admin_signed_in():
            ok = st.checkbox("I want to reopen this session to correct results", key=f"reopen_ok_{sid}")
            if st.button("Reopen for corrections", disabled=not ok, key=f"reopen_{sid}"):
                if run_write(lambda: db.rpc("reopen_session", {"p_session": sid}), "Session reopened"):
                    st.rerun()
    tabs = st.tabs(["Squads", "Fixtures", "Table & final", "Players", "Cards", "Awards"])
    matches = ds.session_matches(sid)
    squads = ds.session_squads(sid)

    with tabs[0]:
        for t in sm["teams"]:
            q = [x for x in squads if x["team_id"] == t["id"]]
            spent = sum(x["auction_price"] for x in q)
            items = "".join(f'<div class="jersey">{jersey(t, "", 28)}<span class="jn">{esc(ds.players[x["player_id"]]["name"])}</span><span class="pr">{x["auction_price"]}</span></div>' for x in q)
            render(f'<div class="squad"><div class="hd">{crest(t, 36)}<div class="tt">{esc(t["team_name"])}</div></div>'
                   f'<div class="muted" style="font-size:.8rem;margin-bottom:.4rem">Captain: {esc(t.get("captain_name") or "—")} · spent {spent} / {s["auction_budget"]}</div>'
                   f'<div class="pgrid">{items or "<span class=muted>No players</span>"}</div></div>')
    with tabs[1]:
        if not matches:
            st.caption("No fixtures were generated for this session.")
        for m in matches:
            match_card(m, teams, list(teams), s["half_duration"])
            if st.button("Open in Match Centre", key=f"hist_{m['id']}"):
                st.session_state["mc_session"] = sid
                st.session_state["mc_selected"] = m["id"]
                st.query_params["p"] = "matches"
                st.rerun()
    with tabs[2]:
        if matches:
            standings(compute_standings(sm["teams"], matches), teams)
        if sm["champion_id"]:
            render(f'<div class="champ"><span class="ico">{icon("trophy", 40)}</span><div class="big">{esc(teams[sm["champion_id"]]["team_name"])}</div>'
                   f'<div class="muted">Final {esc(sm["final_score"] or "")} · Runner-up: {esc(teams[sm["runner_up_id"]]["team_name"]) if sm["runner_up_id"] else "—"}</div></div>')
    rows = completed_rows(ds, session_id=sid)
    with tabs[3]:
        agg: dict = {}
        for r in rows:
            a = agg.setdefault(r["player_id"], {"Player": ds.players[r["player_id"]]["name"], "Team": r["team_name"], "Apps": 0, "G": 0, "A": 0, "YC": 0, "RC": 0, "CS": 0})
            a["Apps"] += 1; a["G"] += r["goals"]; a["A"] += r["assists"]; a["YC"] += r["yellow_cards"]; a["RC"] += r["red_cards"]
            a["CS"] += 1 if r.get("clean_sheet") else 0
        if agg:
            st.dataframe(pd.DataFrame(agg.values()).sort_values(["G", "A"], ascending=False), hide_index=True, use_container_width=True)
        else:
            st.caption("No player statistics recorded yet.")
    with tabs[4]:
        carded = [r for r in rows if r["yellow_cards"] or r["red_cards"]]
        if not carded:
            st.caption("No cards recorded.")
        for r in carded:
            m = ds.matches[r["match_id"]]
            render(f'<div class="ev">{card_icon("yellow") * r["yellow_cards"]}{card_icon("red") * r["red_cards"]}<b>{esc(ds.players[r["player_id"]]["name"])}</b>'
                   f'<span class="muted">{esc(r["team_name"])} · match #{m["match_number"]}{" (dismissed)" if r.get("dismissed") else ""}</span></div>')
        st.caption("Each card belongs to its match only; nothing carries forward.")
    with tabs[5]:
        aw = []
        if sm["champion_id"]:
            aw.append(("Champions", teams[sm["champion_id"]]["team_name"], "trophy"))
        if sm["top_scorer"]["players"]:
            aw.append(("Golden Boot", f'{" / ".join(sm["top_scorer"]["players"])} ({sm["top_scorer"]["value"]})', "boot"))
        if sm["top_assist"]["players"]:
            aw.append(("Playmaker", f'{" / ".join(sm["top_assist"]["players"])} ({sm["top_assist"]["value"]})', "assist"))
        table = compute_standings(sm["teams"], matches) if matches else []
        if table and any(r["P"] for r in table):
            best = max(table, key=lambda r: r["GF"])
            aw.append(("Best attack", f'{best["team_name"]} ({best["GF"]} goals)', "ball"))
            tight = min(table, key=lambda r: r["GA"])
            aw.append(("Best defence", f'{tight["team_name"]} ({tight["GA"]} conceded)', "glove"))
        if not aw:
            st.caption("Awards appear once results are in.")
        render('<div class="grid">' + "".join(f'<div class="tile">{icon(i, 26)}<div class="l">{esc(t)}</div><div style="font-weight:700;margin-top:.2rem">{esc(v)}</div></div>' for t, v, i in aw) + "</div>")
