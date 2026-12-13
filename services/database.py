"""The ONLY module that talks to Supabase. Everything else works on plain dicts.

* Reads use the public anon key (RLS = read-only) and are cached for a few seconds.
* Writes use the signed-in administrator's JWT, so Postgres RLS / RPC checks run as that admin.
* There is deliberately NO fallback database: if Supabase is unreachable we raise DatabaseError and the UI says so.
"""
from __future__ import annotations

import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import streamlit as st

from .statistics import TABLES

READ_TTL_SECONDS = 15
PAGE = 1000
ORDER_BY = {"session_results": "session_id", "app_settings": "key"}


class DatabaseError(Exception):
    """Any failure talking to the database; message is safe to show to users."""


class ConflictError(DatabaseError):
    """Someone else changed the record first (optimistic locking)."""


class NotAuthorisedError(DatabaseError):
    pass


class NotConfiguredError(DatabaseError):
    pass


# ---------------------------------------------------------------- configuration
def _load_dotenv() -> None:
    """Tiny .env reader (KEY=VALUE lines) for local runs; real environment variables win."""
    f = Path(__file__).resolve().parents[1] / ".env"
    if not f.is_file():
        return
    for line in f.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def _secret(name: str) -> str | None:
    try:
        v = st.secrets.get(name)  # may raise if no secrets file exists
    except Exception:
        v = None
    return v or os.environ.get(name)


def is_configured() -> bool:
    return bool(_secret("SUPABASE_URL") and _secret("SUPABASE_ANON_KEY"))


def _new_client():
    from supabase import create_client
    url, key = _secret("SUPABASE_URL"), _secret("SUPABASE_ANON_KEY")
    if not (url and key):
        raise NotConfiguredError("Supabase is not configured. Add SUPABASE_URL and SUPABASE_ANON_KEY to Streamlit secrets.")
    if "service_role" in key.lower():
        raise NotConfiguredError("Refusing to start with a service-role key. Use the public anon key only.")
    return create_client(url, key)


@st.cache_resource(show_spinner=False)
def _public_client():
    return _new_client()


def _friendly(exc: Exception) -> DatabaseError:
    msg = getattr(exc, "message", None) or str(exc)
    code = getattr(exc, "code", None)
    if "CONFLICT" in msg:
        return ConflictError(msg.split("CONFLICT:", 1)[-1].strip())
    if code == "42501" or "Not authorised" in msg or "row-level security" in msg or "permission denied" in msg.lower():
        return NotAuthorisedError("You do not have permission to do that. Sign in as an administrator.")
    if code == "23505":
        return DatabaseError("That already exists (duplicate). A player can only be in one squad per session, and names must be unique.")
    if code == "23503":
        return DatabaseError("That record is still referenced by other data (for example squad players with recorded match statistics).")
    if code in ("P0001", "23514", "23502", "22P02", "22007"):
        return DatabaseError(msg)
    if any(s in msg.lower() for s in ("connect", "timeout", "timed out", "name or service", "network", "resolve")):
        return DatabaseError("Cannot reach the database right now. Check your connection and try again; nothing was saved.")
    return DatabaseError(f"Database error: {msg}")


# ---------------------------------------------------------------- reads (public, cached)
def _fetch_table(client, table: str) -> list[dict]:
    rows, start = [], 0
    order = ORDER_BY.get(table, "id")
    while True:
        batch = client.table(table).select("*").order(order).range(start, start + PAGE - 1).execute().data or []
        rows += batch
        if len(batch) < PAGE:
            return rows
        start += PAGE


@st.cache_data(ttl=READ_TTL_SECONDS, show_spinner=False)
def load_snapshot() -> dict:
    """All tables (the data set is small) + fetch timestamp. Cached briefly; cleared after every write."""
    try:
        client = _public_client()
        names = TABLES + ["app_settings"]
        with ThreadPoolExecutor(max_workers=len(names)) as pool:  # one round trip's worth of latency, not eight
            snap = dict(zip(names, pool.map(lambda t: _fetch_table(client, t), names)))
    except NotConfiguredError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _friendly(exc) from exc
    snap["fetched_at"] = datetime.now(timezone.utc).isoformat()
    return snap


def clear_cache() -> None:
    load_snapshot.clear()


# ---------------------------------------------------------------- admin session
SESSION_KEY = "_admin_auth"


def admin_session() -> dict | None:
    return st.session_state.get(SESSION_KEY)


def is_admin_signed_in() -> bool:
    return admin_session() is not None


def sign_up(email: str, password: str) -> str:
    """Create an account (no privileges). Returns a message to show. Admin rights only come from claim_admin_access()."""
    client = _new_client()
    try:
        res = client.auth.sign_up({"email": email.strip(), "password": password})
    except Exception as exc:  # noqa: BLE001
        raise DatabaseError(getattr(exc, "message", None) or str(exc)) from exc
    if res.session:
        return "Account created. You can sign in now."
    return "Account created. Check your email and click the confirmation link, then come back and sign in with your invite code."


def sign_in(email: str, password: str, invite_code: str | None = None) -> None:
    """Supabase Auth email+password; then verify (or claim) admin rights server-side."""
    _password_login(email.strip(), password, email.strip(), invite_code)


def _password_login(auth_email: str, password: str, display_email: str, invite_code: str | None = None) -> None:
    client = _new_client()
    try:
        res = client.auth.sign_in_with_password({"email": auth_email, "password": password})
    except Exception as exc:  # noqa: BLE001
        msg = str(exc).lower()
        if "invalid" in msg or "credentials" in msg:
            raise DatabaseError("Incorrect email or password.") from exc
        raise _friendly(exc) from exc
    s = res.session
    if not s:
        raise DatabaseError("Sign-in failed.")
    client.postgrest.auth(s.access_token)
    try:
        ok = client.rpc("is_admin").execute().data
    except Exception as exc:  # noqa: BLE001
        raise _friendly(exc) from exc
    if ok is not True:
        try:  # owner allow-list or a valid invite code turns this account into an admin
            client.rpc("claim_admin_access", {"p_code": (invite_code or "").strip() or None}).execute()
        except Exception as exc:  # noqa: BLE001
            raise DatabaseError(getattr(exc, "message", None) or "This account is not an administrator.") from exc
    st.session_state[SESSION_KEY] = {"access_token": s.access_token, "refresh_token": s.refresh_token,
                                     "expires_at": s.expires_at, "email": display_email}
    _remember(s.refresh_token)


# ---- optional "team passcode" login (internal use): everyone types their email + one shared passcode.
# Behind it sits ONE shared Supabase admin account whose credentials live only in the host's environment variables.
_FAILS: list[float] = []          # timestamps of recent wrong passcodes (process-wide)
_LOCK_AFTER, _WINDOW = 10, 600.0  # 10 wrong passcodes within 10 minutes -> locked for the rest of the window


def shared_login_enabled() -> bool:
    return bool(_secret("ADMIN_PASSCODE") and _secret("SHARED_ADMIN_EMAIL") and _secret("SHARED_ADMIN_PASSWORD"))


def sign_in_shared(email: str, passcode: str) -> None:
    import hmac
    import time
    if not shared_login_enabled():
        raise DatabaseError("Passcode sign-in is not set up.")
    em = email.strip().lower()
    if "@" not in em or "." not in em.split("@")[-1]:
        raise DatabaseError("Enter your email address.")
    now = time.time()
    _FAILS[:] = [t for t in _FAILS if now - t < _WINDOW]
    if len(_FAILS) >= _LOCK_AFTER:
        raise DatabaseError("Too many wrong passcodes. Try again in a few minutes.")
    if not hmac.compare_digest(passcode.encode(), str(_secret("ADMIN_PASSCODE")).encode()):
        _FAILS.append(now)
        time.sleep(1)
        raise DatabaseError("Wrong passcode.")
    _password_login(str(_secret("SHARED_ADMIN_EMAIL")), str(_secret("SHARED_ADMIN_PASSWORD")), em)


def sign_out() -> None:
    st.session_state.pop(SESSION_KEY, None)
    st.session_state["_cookie_op"] = ("", 0)  # forget the remembered login on this device


# ---- "stay signed in": the refresh token is remembered in a browser cookie (30 days) and used to restore the session
COOKIE = "turf_rt"
_COOKIE_DAYS = 30


def _remember(refresh_token: str) -> None:
    st.session_state["_cookie_op"] = (refresh_token, _COOKIE_DAYS * 86400)


def flush_cookie() -> None:
    """Write any pending cookie change to the browser. Call once at the end of every run (app.py)."""
    op = st.session_state.pop("_cookie_op", None)
    if op is None:
        return
    import json

    import streamlit.components.v1 as components
    value, max_age = op
    components.html(
        "<script>try{var d=window.parent.document;var sec=window.parent.location.protocol==='https:'?';Secure':'';"
        f"d.cookie={json.dumps(COOKIE)}+'='+encodeURIComponent({json.dumps(value)})+';path=/;max-age={max_age};SameSite=Lax'+sec;"
        "}catch(e){}</script>", height=0)


def restore_login() -> None:
    """On a fresh page load, silently sign the admin back in from the remembered cookie."""
    if SESSION_KEY in st.session_state or st.session_state.get("_restore_tried"):
        return
    st.session_state["_restore_tried"] = True
    try:
        rt = st.context.cookies.get(COOKIE)
    except Exception:  # noqa: BLE001
        rt = None
    if not rt:
        return
    try:
        client = _new_client()
        s = client.auth.refresh_session(rt).session
        client.postgrest.auth(s.access_token)
        if client.rpc("is_admin").execute().data is not True:
            raise NotAuthorisedError("not an admin")
        user = client.auth.get_user(s.access_token)
        email = getattr(getattr(user, "user", None), "email", "") or ""
    except Exception:  # noqa: BLE001  (expired/revoked token, network) -> just stay signed out
        st.session_state["_cookie_op"] = ("", 0)
        return
    st.session_state[SESSION_KEY] = {"access_token": s.access_token, "refresh_token": s.refresh_token,
                                     "expires_at": s.expires_at, "email": email}
    _remember(s.refresh_token)


def _admin_client():
    sess = admin_session()
    if not sess:
        raise NotAuthorisedError("Administrator sign-in required.")
    client = _new_client()
    if sess.get("expires_at") and sess["expires_at"] - 60 < datetime.now(timezone.utc).timestamp():
        try:
            res = client.auth.refresh_session(sess["refresh_token"])
            s = res.session
            sess.update(access_token=s.access_token, refresh_token=s.refresh_token, expires_at=s.expires_at)
            _remember(s.refresh_token)
        except Exception as exc:  # noqa: BLE001
            sign_out()
            raise NotAuthorisedError("Your session expired. Please sign in again.") from exc
    client.postgrest.auth(sess["access_token"])
    return client


def _run(fn):
    try:
        out = fn(_admin_client())
    except DatabaseError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _friendly(exc) from exc
    clear_cache()
    return out


# ---------------------------------------------------------------- writes (admin only)
def rpc(name: str, params: dict):
    return _run(lambda c: c.rpc(name, params).execute().data)


def insert(table: str, row: dict | list[dict]):
    return _run(lambda c: c.table(table).insert(row).execute().data)


def update(table: str, match: dict, values: dict):
    def go(c):
        q = c.table(table).update(values)
        for k, v in match.items():
            q = q.eq(k, v)
        data = q.execute().data
        if not data:
            raise DatabaseError("Nothing was updated (record missing or you lack permission).")
        return data
    return _run(go)


def delete(table: str, match: dict):
    def go(c):
        q = c.table(table).delete()
        for k, v in match.items():
            q = q.eq(k, v)
        return q.execute().data
    return _run(go)


def upsert(table: str, row: dict, on_conflict: str):
    return _run(lambda c: c.table(table).upsert(row, on_conflict=on_conflict).execute().data)


def fetch_audit_logs(limit: int = 200) -> list[dict]:
    try:
        return _admin_client().table("audit_logs").select("*").order("timestamp", desc=True).limit(limit).execute().data or []
    except DatabaseError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _friendly(exc) from exc


def fetch_admins() -> list[dict]:
    try:
        return _admin_client().table("admins").select("*").order("created_at").execute().data or []
    except DatabaseError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _friendly(exc) from exc


def fetch_allowlist() -> list[dict]:
    """Emails that become admin automatically (no invite code) once they sign up and confirm their email."""
    try:
        return _admin_client().table("admin_allowlist").select("*").order("email").execute().data or []
    except DatabaseError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _friendly(exc) from exc


def fetch_all_for_export(table: str) -> list[dict]:
    try:
        return _fetch_table(_public_client(), table)
    except Exception as exc:  # noqa: BLE001
        raise _friendly(exc) from exc
