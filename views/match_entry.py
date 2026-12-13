"""Admin score + player-stat entry, optimised for phones.

* Lives in an st.fragment: tapping +/- reruns only this block, not the whole app.
* Editor state is seeded from the database ONCE and remembers the match `version` it was loaded at; the save RPC rejects
  the write if someone else changed the match meanwhile (no silent overwrite).
"""
from __future__ import annotations

import streamlit as st

from components.team_crest import crest
from components.ui import esc, render
from services import database as db
from services.statistics import Dataset
from services.tournament import STATUS_LABELS
from services.validation import validate_match_entry
from .common import run_write

FIELDS = [("g", "Goals", "goals"), ("a", "Assists", "assists"), ("y", "Yellow cards", "yellow_cards"), ("r", "Red cards", "red_cards")]


def _k(mid, *parts) -> str:
    return "me_" + mid + "_" + "_".join(str(p) for p in parts)


def reset_editor(mid: str) -> None:
    for k in [k for k in st.session_state if k.startswith(f"me_{mid}_")]:
        del st.session_state[k]


def _bump(key: str, delta: int):
    st.session_state[key] = max(0, st.session_state.get(key, 0) + delta)


def _stepper(key: str, label: str | None = None, big: bool = False):
    c1, c2, c3 = st.columns([1, 1, 1])
    c1.button("−", key=key + "_m", on_click=_bump, args=(key, -1), use_container_width=True)
    c2.markdown(f'<div class="{"bigscore" if big else "entry-val"}">{st.session_state.get(key, 0)}</div>', unsafe_allow_html=True)
    c3.button("＋", key=key + "_p", on_click=_bump, args=(key, 1), use_container_width=True)


def _set_all_played(mid: str, pids: list[str], value: bool):
    for pid in pids:
        st.session_state[_k(mid, pid, "app")] = value


def _gk_changed(mid: str, tid: str):
    pid = st.session_state.get(_k(mid, "gk", tid))
    if pid:  # picking a goalkeeper means they played
        st.session_state[_k(mid, pid, "app")] = True


def _init(mid: str, m: dict, ds: Dataset, squads: list[dict]) -> None:
    if _k(mid, "base") in st.session_state:
        return
    st.session_state[_k(mid, "base")] = m["version"]          # version the editor was loaded at (for conflict detection)
    st.session_state[_k(mid, "hs")] = m["home_score"] or 0
    st.session_state[_k(mid, "as")] = m["away_score"] or 0
    st.session_state[_k(mid, "ph")] = m["home_penalty_score"] or 0
    st.session_state[_k(mid, "pa")] = m["away_penalty_score"] or 0
    st.session_state[_k(mid, "status")] = "full_time" if m["status"] == "scheduled" else m["status"]
    existing = {s["player_id"]: s for s in ds.stats if s["match_id"] == mid}
    for tid in (m["home_team_id"], m["away_team_id"]):
        gk = next((p for p, x in existing.items() if x["team_id"] == tid and x.get("is_goalkeeper")), None)
        if gk is None and not any(x["team_id"] == tid for x in existing.values()):
            # nothing recorded yet for this team: default to the squad's regular keeper (set once in Auction & Squads)
            gk = next((q["player_id"] for q in squads if q["team_id"] == tid and q.get("assigned_position") == "GK"), None)
        st.session_state[_k(mid, "gk", tid)] = gk
    for q in squads:
        s = existing.get(q["player_id"])
        pid = q["player_id"]
        st.session_state[_k(mid, pid, "app")] = bool(s) or pid in {st.session_state[_k(mid, "gk", t)] for t in (m["home_team_id"], m["away_team_id"])} - {None}
        st.session_state[_k(mid, pid, "g")] = s["goals"] if s else 0
        st.session_state[_k(mid, pid, "a")] = s["assists"] if s else 0
        st.session_state[_k(mid, pid, "y")] = s["yellow_cards"] if s else 0
        st.session_state[_k(mid, pid, "r")] = s["red_cards"] if s else 0


@st.fragment
def match_entry(mid: str) -> None:
    snap = db.load_snapshot()
    ds = Dataset.from_snapshot(snap)
    m = ds.matches.get(mid)
    if not m:
        st.error("Match not found.")
        return
    sess = ds.sessions[m["session_id"]]
    if sess["status"] == "completed":
        st.info("This session is completed and read-only. Reopen it from Sessions → (session) → Reopen for corrections.")
        return
    if not (m["home_team_id"] and m["away_team_id"]):
        st.info("The finalists aren't decided yet — finish the league matches (and any tie-break) first.")
        return
    home, away = ds.teams[m["home_team_id"]], ds.teams[m["away_team_id"]]
    squads = [q for q in ds.session_squads(m["session_id"]) if q["team_id"] in (home["id"], away["id"])]
    _init(mid, m, ds, squads)
    base = st.session_state[_k(mid, "base")]
    if m["version"] != base:
        st.warning(f"⚠️ This match was changed by someone else (version {base} → {m['version']}). "
                   "If you save now the server will reject it. Reload the latest data to continue.")
        if st.button("Reload latest values", key=_k(mid, "reload"), type="primary"):
            reset_editor(mid)
            st.rerun(scope="fragment")

    with st.container(key="entry"):
        c1, c2 = st.columns(2)
        for col, team, sk in ((c1, home, "hs"), (c2, away, "as")):
            with col:
                st.markdown(f'<div style="text-align:center">{crest(team, 40)}<div class="tn" style="font-family:var(--head);font-weight:700;text-transform:uppercase">{esc(team["team_name"])}</div></div>',
                            unsafe_allow_html=True)
                _stepper(_k(mid, sk), big=True)

        st.selectbox("Match status", list(STATUS_LABELS), key=_k(mid, "status"), format_func=STATUS_LABELS.get)
        status = st.session_state[_k(mid, "status")]
        hs, as_ = st.session_state[_k(mid, "hs")], st.session_state[_k(mid, "as")]

        pens = (None, None)
        if m["match_stage"] == "final" and status == "full_time" and hs == as_:
            st.markdown("**Penalty shootout** (not counted as goals)")
            p1, p2 = st.columns(2)
            with p1:
                _stepper(_k(mid, "ph"))
            with p2:
                _stepper(_k(mid, "pa"))
            pens = (st.session_state[_k(mid, "ph")], st.session_state[_k(mid, "pa")])

        st.markdown("##### Goalkeepers")
        g1, g2 = st.columns(2)
        for col, team in ((g1, home), (g2, away)):
            opts = [None] + [q["player_id"] for q in squads if q["team_id"] == team["id"]]
            col.selectbox(f'{team["team_name"]} GK', opts, key=_k(mid, "gk", team["id"]), format_func=lambda i: "— none —" if i is None else ds.players[i]["name"], placeholder="Select GK",
                          on_change=_gk_changed, args=(mid, team["id"]))
        st.caption("Pre-filled from the team's regular keeper (set once under Auction & Squads → Edit squads → GK); change here only if someone else keeps today. A recorded goalkeeper gets a clean sheet automatically when their team concedes 0 in a full-time match.")
        st.markdown("##### Players")
        tabs = st.tabs(["Played", "Goals", "Assists", "Yellow", "Red"])
        by_team = [(home, [q for q in squads if q["team_id"] == home["id"]]), (away, [q for q in squads if q["team_id"] == away["id"]])]

        def rows(tab, kind):
            with tab:
                for team, qs in by_team:
                    st.markdown(f'<div class="muted" style="font-size:.75rem;text-transform:uppercase;letter-spacing:.08em;margin:.4rem 0 .1rem">{esc(team["team_name"])}</div>',
                                unsafe_allow_html=True)
                    if not qs:
                        st.caption("No players in this squad yet.")
                    for q in qs:
                        pid = q["player_id"]
                        name = ds.players[pid]["name"]
                        if kind == "app":
                            is_gk = st.session_state.get(_k(mid, "gk", team["id"])) == pid
                            st.checkbox(name + (" 🧤" if is_gk else ""), key=_k(mid, pid, "app"))
                        else:
                            a, b = st.columns([1.3, 1.7])
                            played = st.session_state[_k(mid, pid, "app")]
                            a.markdown(f'<div class="entry-name">{esc(name)}{"" if played else " <span class=muted>(not marked played)</span>"}</div>', unsafe_allow_html=True)
                            with b:
                                _stepper(_k(mid, pid, kind))

        with tabs[0]:
            all_ids = [q["player_id"] for q in squads]
            b1, b2 = st.columns(2)
            b1.button("✅ All played", key=_k(mid, "allplay"), on_click=_set_all_played, args=(mid, all_ids, True), use_container_width=True)
            b2.button("Clear all", key=_k(mid, "noplay"), on_click=_set_all_played, args=(mid, all_ids, False), use_container_width=True)
        rows(tabs[0], "app")
        for tab, (code, _label, _f) in zip(tabs[1:5], FIELDS):
            rows(tab, code)

    # attribution summary
    def attributed(team):
        return sum(st.session_state[_k(mid, q["player_id"], "g")] for q in squads if q["team_id"] == team["id"])
    ah, aa = attributed(home), attributed(away)
    render(f'<div class="muted" style="font-size:.8rem">Goals attributed: {esc(home["team_name"])} {ah}/{hs} · {esc(away["team_name"])} {aa}/{as_} '
           f'(any remainder is saved as own/unattributed goals)</div>')

    if st.button("Save result", key=_k(mid, "save"), type="primary", use_container_width=True):
        stats, problems = [], []
        for q in squads:
            pid = q["player_id"]
            vals = {f: st.session_state[_k(mid, pid, c)] for c, _l, f in FIELDS}
            played = st.session_state[_k(mid, pid, "app")]
            if not played and any(vals.values()):
                problems.append(f"{ds.players[pid]['name']} has statistics but isn't marked as played.")
            is_gk = st.session_state.get(_k(mid, "gk", q["team_id"])) == pid
            if is_gk and not played:
                problems.append(f"{ds.players[pid]['name']} is the goalkeeper but isn't marked as played.")
            if played:
                conceded = as_ if q["team_id"] == home["id"] else hs
                stats.append({"player_id": pid, "team_id": q["team_id"], **vals, "is_goalkeeper": is_gk,
                              "clean_sheet": True if (is_gk and status == "full_time" and conceded == 0) else None})
        score = (hs, as_) if status not in ("scheduled", "cancelled") else (None, None)
        if status in ("scheduled", "cancelled") and (hs or as_ or stats):
            problems.append(f"A {STATUS_LABELS[status].lower()} match can't have scores or stats. Set the scores to 0 and untick players, or choose another status.")
        problems += validate_match_entry(home["id"], away["id"], status, score[0], score[1], stats if not problems else [],
                                         {q["player_id"]: q["team_id"] for q in squads}, m["match_stage"], pens[0], pens[1])
        if problems:
            for p in dict.fromkeys(problems):
                st.error(p)
            return
        ok = run_write(lambda: db.rpc("save_match_result", {
            "p_match_id": mid, "p_expected_version": base, "p_status": status, "p_home_score": score[0], "p_away_score": score[1],
            "p_home_pens": pens[0], "p_away_pens": pens[1], "p_stats": stats}), "Result saved")
        if ok:
            reset_editor(mid)
            st.rerun()  # full rerun so every page reflects the save
