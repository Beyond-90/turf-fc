"""TURF FC — entry point. Run with:  streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="TURF FC", page_icon="⚽", layout="wide", initial_sidebar_state="collapsed")

from components.navigation import SECONDARY, bottom_nav  # noqa: E402
from components.ui import inject_css  # noqa: E402
from views.admin import render_admin  # noqa: E402
from views.auction import render_auction  # noqa: E402
from views.home import render_home  # noqa: E402
from views.leaderboards import render_leaderboards  # noqa: E402
from views.match_centre import render_matches  # noqa: E402
from views.players import render_players  # noqa: E402
from views.sessions import render_sessions  # noqa: E402

inject_css()
page = bottom_nav()

if page in SECONDARY:
    def _switch():
        st.query_params["p"] = "auction" if st.session_state["_more"] == "Auction & Squads" else "admin"
    st.session_state["_more"] = SECONDARY[page]
    st.segmented_control("More", list(SECONDARY.values()), key="_more", on_change=_switch, label_visibility="collapsed")
    (render_auction if page == "auction" else render_admin)()
else:
    {"home": render_home, "matches": render_matches, "sessions": render_sessions,
     "players": render_players, "leaders": render_leaderboards}[page]()
