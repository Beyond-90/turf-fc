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
from services import database as _db  # noqa: E402

_db.restore_login()


def _on_streamlit_cloud() -> bool:
    try:
        return str(st.context.url).split("/")[2].endswith("streamlit.app")
    except Exception:  # noqa: BLE001
        return False


if _on_streamlit_cloud():
    # Community Cloud overlays its own "Hosted with Streamlit" badge (outside our page, so CSS can't hide it).
    # Lift the nav above it and fill the strip underneath so nothing is covered.
    st.markdown('''<style>
    .st-key-bottomnav{bottom:58px!important;}
    .st-key-bottomnav::after{content:"";position:absolute;left:0;right:0;top:100%;height:60px;background:#090F0C;}
    .block-container{padding-bottom:calc(10.5rem + env(safe-area-inset-bottom))!important;}
    </style>''', unsafe_allow_html=True)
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

_db.flush_cookie()
