"""Persistent bottom navigation (a styled st.radio) + deep-linkable page via ?p="""
from __future__ import annotations

import streamlit as st

PAGES = {
    "home": "Home", "matches": "Matches", "sessions": "Sessions", "players": "Players", "leaders": "Leaders", "more": "More",
}
ICONS = {"home": ":material/home:", "matches": ":material/sports_soccer:", "sessions": ":material/calendar_month:",
         "players": ":material/groups:", "leaders": ":material/emoji_events:", "more": ":material/menu:"}
SECONDARY = {"auction": "Auction & Squads", "admin": "Admin & Settings"}


def current_page() -> str:
    p = st.query_params.get("p", "home")
    return p if p in PAGES or p in SECONDARY else "home"


def go(page: str) -> None:
    st.query_params["p"] = page
    st.session_state["_nav_sync"] = "more" if page in SECONDARY else page


def bottom_nav() -> str:
    page = current_page()
    active = "more" if page in SECONDARY else page

    def on_change():
        choice = st.session_state["_nav"]
        st.query_params["p"] = "auction" if choice == "more" else choice

    # keep widget state in sync with the URL (deep links, back/forward)
    if st.session_state.get("_nav") != active:
        st.session_state["_nav"] = active
    with st.container(key="bottomnav"):
        st.radio("Navigate", list(PAGES), key="_nav", horizontal=True, label_visibility="collapsed",
                 format_func=lambda k: f"{ICONS[k]} {PAGES[k]}", on_change=on_change)
    return current_page()
