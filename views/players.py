from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from components.player_card import mini_player_html, player_card
from components.ui import esc, icon, render, section, tiles
from services.statistics import Dataset, leaderboard, player_history, player_totals
from services.timeutil import fmt_date
from .common import empty_state, load, refresh_bar

PLOT = dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#F4F7F2", family="Inter, sans-serif"),
            margin=dict(l=8, r=8, t=30, b=8), height=260, legend=dict(orientation="h", y=1.15))


def render_players() -> None:
    snap, ds = load()
    refresh_bar(snap)
    sel = st.session_state.get("pl_selected")
    if sel and sel in ds.players:
        return _profile(ds, sel)
    section("Players", f"{len(ds.players)} registered")
    if not ds.players:
        empty_state("No players yet", "Add players in Admin & Settings.")
        return
    q = st.text_input("Search", placeholder="Search players…", key="pl_search", label_visibility="collapsed")
    show_inactive = st.toggle("Include inactive players", key="pl_inactive")
    tot = player_totals(ds)
    players = sorted(ds.players.values(), key=lambda p: p["name"].lower())
    players = [p for p in players if (show_inactive or p.get("is_active", True)) and q.lower() in (p["name"] + (p.get("nickname") or "")).lower()]
    if not players:
        st.caption("No players match.")
    cols = st.columns(2)
    for i, p in enumerate(players):
        t = tot[p["id"]]
        team = None
        for sq in ds.squads:
            if sq["player_id"] == p["id"]:
                team = ds.teams.get(sq["team_id"]) if ds.sessions[sq["session_id"]]["status"] in ("draft", "upcoming", "ongoing") else team
        with cols[i % 2]:
            render(mini_player_html(p, f'{p.get("preferred_position") or "—"} · {t["appearances"]} apps · {t["goals"]} G · {t["assists"]} A', team))
            if st.button("View profile", key=f"pl_{p['id']}", use_container_width=True):
                st.session_state["pl_selected"] = p["id"]
                st.rerun()


def _profile(ds: Dataset, pid: str) -> None:
    p = ds.players[pid]
    if st.button("← All players", key="pl_back"):
        st.session_state.pop("pl_selected", None)
        st.rerun()
    t = player_totals(ds)[pid]
    h = player_history(ds, pid)
    boot = leaderboard(ds, "goals")
    is_boot = bool(boot) and boot[0]["rank"] == 1 and any(r["player_id"] == pid and r["rank"] == 1 for r in boot)
    player_card(p, t, h["current_team"], t["tournament_wins"], is_boot)

    section("Career")
    tiles([(t["appearances"], "Appearances"), (t["goals"], "Goals", True), (t["assists"], "Assists", True),
           (f"{t['goals_per_match']:.2f}", "Goals / match"), (f"{t['assists_per_match']:.2f}", "Assists / match"),
           (t["wins"], "Wins"), (f"{t['win_pct']:.0f}%", "Win %"), (t["tournament_wins"], "Tournament wins"),
           (t["yellow_cards"], "Yellow cards"), (t["red_cards"], "Red cards"), (t["clean_sheets"], "Clean sheets"),
           (t["highest_price"] or "—", "Highest price")], "g3")
    render(f'<div class="muted" style="font-size:.78rem;margin-top:.4rem">Average auction price: <b style="color:var(--text)">{t["avg_price"]:.1f}</b> credits over {t["sessions_in_squad"]} squad(s). '
           'All numbers are calculated from recorded matches only.</div>')

    if h["sessions"]:
        section("By session")
        names = [s["session"]["name"] for s in h["sessions"]]
        fig = go.Figure()
        fig.add_bar(x=names, y=[s["goals"] for s in h["sessions"]], name="Goals", marker_color="#C5F43D")
        fig.add_bar(x=names, y=[s["assists"] for s in h["sessions"]], name="Assists", marker_color="#22C55E")
        fig.update_layout(barmode="group", **PLOT)
        fig.update_xaxes(gridcolor="rgba(255,255,255,.06)")
        fig.update_yaxes(gridcolor="rgba(255,255,255,.06)", dtick=1, rangemode="tozero")
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        for s in reversed(h["sessions"]):
            trophy = icon("trophy", 16) if s["trophy"] else ""
            render(f'<div class="ev"><span class="muted" style="width:5.2rem">{fmt_date(s["session"]["session_date"])}</span><b>{esc(s["team"] or "—")}</b>{trophy}'
                   f'<span class="muted" style="font-size:.78rem">{s["apps"]} apps · {s["goals"]}G {s["assists"]}A · {s["yellow"]}Y {s["red"]}R</span>'
                   f'<span style="margin-left:auto;color:var(--gold)" class="num">{s["price"]} cr</span></div>')

    section("Recent matches")
    if not h["recent"]:
        st.caption("No completed matches yet.")
    for r in h["recent"][:8]:
        col = {"W": "var(--pitch)", "D": "var(--muted)", "L": "var(--red)"}[r["result"]]
        render(f'<div class="ev"><span style="color:{col};font-family:var(--head);font-weight:800;width:1.2rem">{r["result"]}</span><span>{esc(r["team"])} {esc(r["score"])} {esc(r["opponent"])}</span>'
               f'<span class="muted" style="margin-left:auto;font-size:.8rem">{r["goals"]}G {r["assists"]}A{" 🟨" * r["yellow"]}{" 🟥" * r["red"]}</span></div>')
