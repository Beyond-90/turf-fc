"""Small HTML/SVG building blocks. Everything user-supplied is escaped. Output is compacted (no indentation)
because Streamlit's markdown treats 4-space-indented lines as code blocks."""
from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]


def esc(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def compact(s: str) -> str:
    return "".join(line.strip() for line in s.strip().splitlines())


def render(markup: str) -> None:
    st.markdown(compact(markup), unsafe_allow_html=True)


@st.cache_resource(show_spinner=False)
def _css() -> str:
    return (ROOT / "assets" / "styles.css").read_text()


def inject_css() -> None:
    css = _css()
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def section(title: str, sub: str = "") -> None:
    render(f'<div class="sh"><h2>{esc(title)}</h2><span class="sub">{esc(sub)}</span></div>')


def tile(value, label, lime=False) -> str:
    return f'<div class="tile"><div class="v num{" lime" if lime else ""}">{esc(value)}</div><div class="l">{esc(label)}</div></div>'


def tiles(items: list[tuple], cls: str = "") -> None:
    render(f'<div class="grid {cls}">' + "".join(tile(*i) for i in items) + "</div>")


def pill(text: str, kind: str = "") -> str:
    return f'<span class="pill {kind}">{esc(text)}</span>'


def banner(text: str, kind: str = "") -> None:
    render(f'<div class="banner {kind}">{esc(text)}</div>')


def form_dots(form: list[str]) -> str:
    if not form:
        return '<span class="muted">–</span>'
    return '<span class="form">' + "".join(f"<i class='{x}'>{x}</i>" for x in form) + "</span>"


# ----- SVG icons (original, lightweight) -----
def icon(kind: str, size: int = 22) -> str:
    s = size
    paths = {
        "trophy": f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="#F5C451" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M8 4h8v6a4 4 0 0 1-8 0V4z" fill="#F5C451" fill-opacity=".25"/><path d="M8 6H4v1a4 4 0 0 0 4 4M16 6h4v1a4 4 0 0 1-4 4M12 14v4M8 21h8M9.5 18h5"/></svg>',
        "ball": f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="#F4F7F2" stroke-width="1.6" stroke-linejoin="round"><circle cx="12" cy="12" r="9.5"/><path d="M12 7.5l3.8 2.8-1.4 4.4H9.6L8.2 10.3z" fill="#F4F7F2"/><path d="M12 7.5V2.6M15.8 10.3l4.6-1.5M14.4 14.7l2.9 3.9M9.6 14.7l-2.9 3.9M8.2 10.3L3.6 8.8"/></svg>',
        "boot": f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="#C5F43D" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M3 15l1-9h4l1 3 7 2c3 .8 5 2 5 4v1H3z" fill="#C5F43D" fill-opacity=".2"/><path d="M7 19v-3M11 19v-3M15 19v-3"/></svg>',
        "assist": f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="#22C55E" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="6" cy="17" r="2.5"/><circle cx="18" cy="7" r="2.5"/><path d="M8 15.5C11 13 13 11 15.8 8.6M14 7.2l2.2 0 0 2.2"/></svg>',
        "shirt": f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="#16251D" stroke="#F4F7F2" stroke-width="1.6" stroke-linejoin="round"><path d="M8 3L3 6l2 4 2-1v12h10V9l2 1 2-4-5-3a4 4 0 0 1-8 0z"/></svg>',
        "glove": f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="#F4F7F2" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M7 21v-6L5 11V6m3 5V4m3 7V3m3 8V4m3 9l-2 3v5H7"/></svg>',
        "coin": f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="#F5C451" stroke-width="1.8"><circle cx="12" cy="12" r="9" fill="#F5C451" fill-opacity=".2"/><path d="M12 7v10M9.5 9.5h4a1.5 1.5 0 0 1 0 3h-3a1.5 1.5 0 0 0 0 3h4.5" stroke-linecap="round"/></svg>',
        "yellow": f'<svg width="{s}" height="{s}" viewBox="0 0 24 24"><rect x="6" y="3" width="12" height="18" rx="2" fill="#FACC15" transform="rotate(8 12 12)"/></svg>',
        "red": f'<svg width="{s}" height="{s}" viewBox="0 0 24 24"><rect x="6" y="3" width="12" height="18" rx="2" fill="#EF4444" transform="rotate(8 12 12)"/></svg>',
    }
    return paths.get(kind, "")


def card_icon(kind: str) -> str:
    return f'<span class="kcard {"y" if kind == "yellow" else "r"}"></span>'


PITCH_SVG = ('<svg class="pitch" viewBox="0 0 400 220" preserveAspectRatio="xMidYMid slice" fill="none" stroke="#C5F43D" stroke-opacity=".28" stroke-width="1.5">'
             '<rect x="10" y="10" width="380" height="200" rx="4"/><path d="M200 10v200"/><circle cx="200" cy="110" r="32"/><circle cx="200" cy="110" r="2" fill="#C5F43D"/>'
             '<rect x="10" y="60" width="52" height="100"/><rect x="10" y="85" width="20" height="50"/><rect x="338" y="60" width="52" height="100"/><rect x="370" y="85" width="20" height="50"/></svg>')
