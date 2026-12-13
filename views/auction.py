from __future__ import annotations

import streamlit as st

from components.team_crest import crest, jersey
from components.ui import esc, render, section
from services import database as db
from services.auction import team_budget, unallocated_pool, validate_allocation
from services.timeutil import fmt_date
from .common import empty_state, featured_session, load, pick_session, refresh_bar, run_write

POSITIONS = ["", "GK", "DEF", "MID", "FWD"]


def _panel(ds, s, t, squads) -> None:
    b = team_budget(squads, t["id"], s["auction_budget"])
    q = [x for x in squads if x["team_id"] == t["id"]]
    items = "".join(f'<div class="jersey">{jersey(t, ds.players[x["player_id"]].get("jersey_number") if ds.players[x["player_id"]].get("jersey_number") is not None else "", 30)}'
                    f'<span class="jn">{esc(ds.players[x["player_id"]]["name"])}'
                    f'{" <span class=muted>(" + esc(x["assigned_position"]) + ")</span>" if x.get("assigned_position") else ""}{" ©" if x.get("is_captain") else ""}</span>'
                    f'<span class="pr">{x["auction_price"]}</span></div>' for x in q)
    render(f'<div class="squad"><div class="hd">{crest(t, 40)}<div><div class="tt">{esc(t["team_name"])}</div>'
           f'<div class="muted" style="font-size:.76rem">Captain: {esc(t.get("captain_name") or "—")}'
           f'{" (playing)" if t.get("captain_is_playing") else " (not in squad)"}</div></div></div>'
           f'<div style="display:flex;justify-content:space-between;font-size:.85rem"><span>Budget used <b class="num">{b["spent"]} / {b["budget"]}</b></span>'
           f'<span>Remaining <b class="num" style="color:{"var(--red)" if b["over"] else "var(--lime)"}">{b["remaining"]}</b></span><span>Players <b class="num">{b["players"]}</b></span></div>'
           f'<div class="bar"><i class="{"over" if b["over"] else ""}" style="width:{b["pct"]:.0f}%"></i></div>'
           f'<div class="pgrid" style="margin-top:.5rem">{items or "<span class=muted>No players acquired</span>"}</div></div>')


def render_auction() -> None:
    snap, ds = load()
    refresh_bar(snap)
    section("Auction & Squads")
    feat = featured_session(ds)
    s = pick_session(ds, "au_session", feat["id"] if feat else None)
    if not s:
        empty_state("No sessions yet", "Create a session first.")
        return
    teams = ds.session_teams(s["id"])
    squads = ds.session_squads(s["id"])
    render(f'<div class="muted" style="font-size:.8rem;margin-bottom:.3rem">{fmt_date(s["session_date"], True)} · budget {s["auction_budget"]} credits per team · status {esc(s["status"])}</div>')
    for t in teams:
        _panel(ds, s, t, squads)
    pool = unallocated_pool(list(ds.players.values()), squads, s["id"])
    section("Unallocated pool", f"{len(pool)} active players")
    render('<div class="pgrid">' + "".join(f'<div class="mini"><div class="t"><div class="n">{esc(p["name"])}</div><div class="s">{esc(p.get("preferred_position") or "—")}</div></div></div>' for p in pool) + "</div>"
           if pool else '<span class="muted">Everyone is allocated.</span>')

    if not db.is_admin_signed_in():
        return
    st.divider()
    section("Manage squads", "admin")
    if s["status"] == "completed":
        st.info("Completed session — reopen it from Sessions to change squads.")
        return
    if s["status"] in ("ongoing",):
        st.warning("This session is ongoing. Squad changes affect lineups; players with recorded stats cannot be removed.")
    name = {t["id"]: t["team_name"] for t in teams}
    with st.form("add_player_form", clear_on_submit=True):
        st.markdown("**Add player to a team**")
        pid = st.selectbox("Player", [p["id"] for p in pool], format_func=lambda i: ds.players[i]["name"]) if pool else None
        team_id = st.selectbox("Team", list(name), format_func=name.get)
        c1, c2 = st.columns(2)
        price = c1.number_input("Auction price", 0, 10000, 0, step=1)
        pos = c2.selectbox("Position", POSITIONS)
        cap = st.checkbox("This player is the captain")
        if st.form_submit_button("Add to squad", type="primary", use_container_width=True) and pid:
            errs = validate_allocation(squads, s["id"], pid, team_id, int(price), s["auction_budget"])
            if errs:
                for e in errs:
                    st.error(e)
            elif run_write(lambda: db.insert("squads", {"session_id": s["id"], "team_id": team_id, "player_id": pid, "auction_price": int(price),
                                                        "assigned_position": pos or None, "is_captain": cap}), "Player added"):
                st.rerun()
    if squads:
        _squad_editor(s["id"])


@st.fragment
def _squad_editor(sid: str) -> None:
    """One table for everything: change team (transfer), price, position, captain, or tick Remove. Saved atomically."""
    import pandas as pd
    from services.statistics import Dataset
    ds = Dataset.from_snapshot(db.load_snapshot())
    s = ds.sessions[sid]
    teams = ds.session_teams(sid)
    tname = {t["id"]: t["team_name"] for t in teams}
    tid_by_name = {v: k for k, v in tname.items()}
    rows = [x for x in ds.session_squads(sid)]
    rows.sort(key=lambda x: (list(tname).index(x["team_id"]) if x["team_id"] in tname else 99, -x["auction_price"]))
    df = pd.DataFrame([{"Player": ds.players[x["player_id"]]["name"], "Team": tname.get(x["team_id"], "?"), "Price": int(x["auction_price"]),
                        "Position": x.get("assigned_position") or "", "GK": x.get("assigned_position") == "GK", "Captain": bool(x.get("is_captain")), "Remove": False} for x in rows],
                      index=[x["id"] for x in rows])
    st.markdown("**Edit squads** — change a cell, then Save. Tick GK once for a team's regular goalkeeper; pick another Team to transfer; tick Remove to drop a player.")
    ver = st.session_state.setdefault("se_ver", 0)
    edited = st.data_editor(df, key=f"se_{sid}_{ver}", use_container_width=True, num_rows="fixed", column_config={
        "Player": st.column_config.TextColumn(disabled=True),
        "Team": st.column_config.SelectboxColumn(options=list(tid_by_name), required=True),
        "Price": st.column_config.NumberColumn(min_value=0, step=1, format="%d"),
        "Position": st.column_config.SelectboxColumn(options=POSITIONS),
        "GK": st.column_config.CheckboxColumn(help="Team's regular goalkeeper — pre-selected in every match"),
        "Captain": st.column_config.CheckboxColumn(), "Remove": st.column_config.CheckboxColumn()})
    over = False
    summary = []
    for t in teams:
        e = edited[(edited["Team"] == t["team_name"]) & (~edited["Remove"])]
        spent = int(e["Price"].sum())
        over |= spent > s["auction_budget"]
        summary.append(f'<span class="pill {"warn" if spent > s["auction_budget"] else "ft"}">{esc(t["team_name"])}: {spent}/{s["auction_budget"]} · {len(e)} players</span>')
    render('<div style="display:flex;gap:.3rem;flex-wrap:wrap;margin:.3rem 0">' + "".join(summary) + "</div>")
    if over:
        st.error("A team is over budget — fix prices before saving.")
    if st.button("Save squad changes", type="primary", use_container_width=True, disabled=over, key=f"se_save_{sid}"):
        changed = []
        for sq_id in df.index:
            a, b = df.loc[sq_id], edited.loc[sq_id]
            if not a.equals(b):
                pos = b["Position"] or None
                if b["GK"] and not a["GK"]:
                    pos = "GK"
                elif a["GK"] and not b["GK"] and pos == "GK":
                    pos = None
                changed.append({"id": sq_id, "team_id": tid_by_name[b["Team"]], "auction_price": int(b["Price"]),
                                "assigned_position": pos, "is_captain": bool(b["Captain"]), "remove": bool(b["Remove"])})
        if not changed:
            st.info("No changes to save.")
        elif run_write(lambda: db.rpc("update_squad_rows", {"p_session": sid, "p_rows": changed}), f"{len(changed)} change(s) saved"):
            st.session_state["se_ver"] = ver + 1
            st.rerun(scope="app")
