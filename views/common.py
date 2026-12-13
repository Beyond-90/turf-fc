"""Shared view helpers: data loading with friendly failure handling, session picking, admin gating."""
from __future__ import annotations

import streamlit as st

from components.ui import banner, render
from services import database as db
from services.statistics import Dataset
from services.timeutil import fmt_date, now_ist, parse_date, parse_ts


def load():
    """Return (snapshot, Dataset). Shows a clear error and stops the page if the database is unavailable."""
    if not db.is_configured():
        render('<div class="banner warn"><b>Database not configured.</b> Add <code>SUPABASE_URL</code> and '
               '<code>SUPABASE_ANON_KEY</code> to <code>.streamlit/secrets.toml</code> (local) or the app\'s Secrets (Streamlit Cloud). '
               'See the README → “Supabase setup”.</div>')
        st.stop()
    try:
        snap = db.load_snapshot()
    except db.DatabaseError as e:
        render(f'<div class="banner err"><b>Can\'t reach the database.</b> {e}<br>No data is shown rather than showing stale or temporary data.</div>')
        if st.button("Try again", key="retry_db"):
            db.clear_cache()
            st.rerun()
        st.stop()
    return snap, Dataset.from_snapshot(snap)


def setting(snap: dict, key: str, default):
    for r in snap.get("app_settings", []):
        if r["key"] == key:
            return r["value"]
    return default


def refresh_bar(snap: dict) -> None:
    ts = parse_ts(snap.get("fetched_at"))
    with st.container(key="refreshbar"):
        c1, c2 = st.columns([2.2, 1])
        c1.markdown(f'<span class="muted" style="font-size:.72rem">Updated {ts.strftime("%-I:%M:%S %p") if ts else "—"} IST</span>',
                    unsafe_allow_html=True)
        if c2.button("⟳ Refresh", key=f"refresh_{st.session_state.get('_nav', '')}", use_container_width=True):
            db.clear_cache()
            st.rerun()


def featured_session(ds: Dataset) -> dict | None:
    """Ongoing > nearest upcoming > latest draft > latest completed."""
    ss = list(ds.sessions.values())
    if not ss:
        return None
    today = now_ist().date()
    by_date = lambda s: parse_date(s["session_date"])  # noqa: E731
    ongoing = [s for s in ss if s["status"] == "ongoing"]
    if ongoing:
        return max(ongoing, key=by_date)
    upcoming = sorted([s for s in ss if s["status"] == "upcoming"], key=lambda s: abs((by_date(s) - today).days))
    if upcoming:
        return upcoming[0]
    drafts = [s for s in ss if s["status"] == "draft"]
    if drafts:
        return max(drafts, key=by_date)
    done = [s for s in ss if s["status"] == "completed"]
    return max(done, key=by_date) if done else max(ss, key=by_date)


def session_label(s: dict) -> str:
    return f"{s['name']} · {fmt_date(s['session_date'])}"


def pick_session(ds: Dataset, key: str, default_id: str | None = None, include_cancelled=False) -> dict | None:
    ss = sorted(ds.sessions.values(), key=lambda s: (parse_date(s["session_date"]), s["created_at"]), reverse=True)
    if not include_cancelled:
        ss = [s for s in ss if s["status"] != "cancelled"] or ss
    if not ss:
        return None
    ids = [s["id"] for s in ss]
    default_id = default_id if default_id in ids else ids[0]
    if key not in st.session_state or st.session_state[key] not in ids:
        st.session_state[key] = default_id
    sid = st.selectbox("Session", ids, key=key, format_func=lambda i: session_label(ds.sessions[i]), label_visibility="collapsed")
    return ds.sessions[sid]


def admin_only_notice() -> bool:
    if not db.is_admin_signed_in():
        banner("Administrator sign-in required (More → Admin & Settings).", "warn")
        return False
    return True


def empty_state(title: str, text: str) -> None:
    render(f'<div class="card" style="text-align:center;padding:1.4rem"><div class="brand" style="font-size:1.6rem">{title}</div>'
           f'<div class="muted" style="margin-top:.3rem">{text}</div></div>')


def run_write(fn, success: str) -> bool:
    """Run a write, show a clear success/failure message. Returns True on success."""
    try:
        fn()
    except db.ConflictError as e:
        st.error(f"⚠️ Conflict — nothing was saved. {e}")
        return False
    except db.DatabaseError as e:
        st.error(f"❌ Not saved. {e}")
        return False
    st.toast(success, icon="✅")
    return True
