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
        st.markdown("**Edit, transfer or remove**")
        sq_id = st.selectbox("Squad member", [x["id"] for x in squads], key="au_edit",
                             format_func=lambda i: next(f'{ds.players[x["player_id"]]["name"]} — {name.get(x["team_id"], "?")} ({x["auction_price"]})' for x in squads if x["id"] == i))
        cur = next(x for x in squads if x["id"] == sq_id)
        with st.form(f"edit_squad_{sq_id}"):
            c1, c2 = st.columns(2)
            nt = c1.selectbox("Team", list(name), index=list(name).index(cur["team_id"]) if cur["team_id"] in name else 0, format_func=name.get)
            np_ = c2.number_input("Price", 0, 10000, int(cur["auction_price"]), step=1)
            pos = st.selectbox("Position", POSITIONS, index=POSITIONS.index(cur.get("assigned_position") or ""))
            cap = st.checkbox("Captain", value=bool(cur.get("is_captain")))
            c3, c4 = st.columns(2)
            save = c3.form_submit_button("Save changes", type="primary", use_container_width=True)
            remove = c4.form_submit_button("Remove from squad", use_container_width=True)
        if save:
            errs = validate_allocation(squads, s["id"], cur["player_id"], nt, int(np_), s["auction_budget"], editing_squad_id=sq_id)
            if errs:
                for e in errs:
                    st.error(e)
            elif run_write(lambda: db.update("squads", {"id": sq_id}, {"team_id": nt, "auction_price": int(np_), "assigned_position": pos or None, "is_captain": cap}), "Squad updated"):
                st.rerun()
        if remove and run_write(lambda: db.delete("squads", {"id": sq_id}), "Removed from squad"):
            st.rerun()
