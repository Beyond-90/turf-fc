from __future__ import annotations

import streamlit as st

from components.ui import esc, icon, render, section
from services.statistics import LEADERBOARDS, Dataset, leaderboard, player_totals, podium
from services.timeutil import fmt_date
from .common import empty_state, load, refresh_bar, setting

FMT = {"int": lambda v: f"{v:.0f}", "2dp": lambda v: f"{v:.2f}", "1dp": lambda v: f"{v:.1f}", "pct": lambda v: f"{v:.0f}%"}


def _podium(rows: list[dict], fmt) -> str:
    top = podium(rows)
    if not top:
        return ""
    cards = []
    for r in top[:3] if len(top) <= 3 else top[:6]:
        cards.append(f'<div class="pod r{r["rank"]}"><div class="medal">{r["rank"]}</div><div class="nm">{esc(r["name"])}</div><div class="val">{fmt(r["value"])}</div></div>')
    # visual order: 2nd, 1st, 3rd when there is exactly one of each
    ranks = [r["rank"] for r in top]
    if len(top) == 3 and ranks == [1, 2, 3]:
        cards = [cards[1], cards[0], cards[2]]
    cols = min(len(cards), 3)
    return f'<div class="podium" style="grid-template-columns:repeat({cols},1fr)">{"".join(cards)}</div>'


def render_leaderboards() -> None:
    snap, ds = load()
    refresh_bar(snap)
    section("Leaderboards", "ties are shared, never random")
    default_min = int(setting(snap, "min_appearances", 3))
    c1, c2 = st.columns(2)
    scope = c1.selectbox("Period", ["All time", "Session", "Calendar year", "Team"], key="lb_scope")
    kw: dict = {}
    if scope == "Session":
        ids = sorted(ds.sessions, key=lambda i: ds.sessions[i]["session_date"], reverse=True)
        kw["session_id"] = c2.selectbox("Session", ids, key="lb_session", format_func=lambda i: f'{ds.sessions[i]["name"]} · {fmt_date(ds.sessions[i]["session_date"])}')
    elif scope == "Calendar year":
        ys = sorted({ds.year_of(i) for i in ds.sessions}, reverse=True)
        kw["year"] = c2.selectbox("Year", ys, key="lb_year") if ys else None
    elif scope == "Team":
        names = sorted({t["team_name"] for t in ds.teams.values()})
        kw["team_name"] = c2.selectbox("Team", names, key="lb_team") if names else None
    min_apps = st.number_input("Minimum appearances for rate-based boards", 0, 50, default_min, key="lb_min")
    totals = player_totals(ds, **kw)

    tab_boards, tab_hof = st.tabs(["Leaderboards", "Hall of Fame"])
    with tab_boards:
        if not any(t["appearances"] for t in totals.values()):
            empty_state("No stats yet", "Leaderboards fill automatically from completed matches.")
        for _id, title, key, rate, fmt, ic in LEADERBOARDS:
            rows = leaderboard(ds, key, totals, min_apps, rate)
            with st.expander(title + (f"  ·  min {min_apps} apps" if rate else ""), expanded=_id in ("golden_boot", "playmaker")):
                if not rows:
                    st.caption("Nobody qualifies yet." if rate else "Nothing recorded yet.")
                    continue
                f = FMT[fmt]
                render(f'<div style="text-align:center;margin-bottom:.2rem">{icon(ic, 26)}</div>' + _podium(rows, f))
                shown = {r["player_id"] for r in podium(rows)}
                rest = [r for r in rows if r["player_id"] not in shown][:12]
                render("".join(f'<div class="lrow"><span class="rk">{r["rank"]}</span><span class="nm">{esc(r["name"])}</span><span class="vv">{f(r["value"])}</span></div>' for r in rest))
    with tab_hof:
        rows = [r for r in leaderboard(ds, "tournament_wins", player_totals(ds)) ]
        if not rows:
            empty_state("The Hall of Fame awaits", "Players join it by winning tournaments.")
        for r in rows:
            render(f'<div class="card" style="display:flex;align-items:center;gap:.7rem">{icon("trophy", 32)}<div style="flex:1"><div style="font-family:var(--head);font-weight:800;font-size:1.3rem;text-transform:uppercase">{esc(r["name"])}</div>'
                   f'<div class="muted" style="font-size:.78rem">{r["appearances"]} apps · {r["goals"]} goals · {r["assists"]} assists</div></div>'
                   f'<div class="lime num" style="font-family:var(--head);font-weight:800;font-size:2rem">{r["tournament_wins"]}×</div></div>')
