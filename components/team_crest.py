"""Original team shield: configurable colours + initials."""
from __future__ import annotations

from .ui import esc


def initials(name: str) -> str:
    n = name.strip()
    if n.lower().startswith("team "):
        n = n[5:]
    parts = n.split()
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return n[:3].upper() or "?"


def _lum(hexc: str) -> float:
    h = hexc.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def crest(team: dict | None, size: int = 44) -> str:
    if not team:
        return (f'<svg class="crest" width="{size}" height="{size}" viewBox="0 0 48 56"><path d="M24 2l20 6v18c0 14-9 24-20 28C13 50 4 40 4 26V8z" '
                f'fill="#1B2E24" stroke="#94A39A" stroke-dasharray="3 3" stroke-width="2"/><text x="24" y="36" text-anchor="middle" font-family="Barlow Condensed,Oswald,Impact,sans-serif" font-weight="800" font-size="22" fill="#94A39A">?</text></svg>')
    p, s = team.get("primary_colour") or "#C5F43D", team.get("secondary_colour") or "#090F0C"
    txt = "#0b1408" if _lum(p) > 0.55 else "#F4F7F2"
    return (f'<svg class="crest" width="{size}" height="{size * 56 // 48}" viewBox="0 0 48 56" role="img" aria-label="{esc(team["team_name"])} crest">'
            f'<path d="M24 2l20 6v18c0 14-9 24-20 28C13 50 4 40 4 26V8z" fill="{esc(p)}" stroke="{esc(s)}" stroke-width="3"/>'
            f'<path d="M24 2l20 6v8H4V8z" fill="{esc(s)}" fill-opacity=".28"/>'
            f'<text x="24" y="37" text-anchor="middle" font-family="Barlow Condensed,Oswald,Impact,sans-serif" font-weight="800" font-size="19" letter-spacing="1" fill="{txt}">{esc(initials(team["team_name"]))}</text></svg>')


def jersey(team: dict | None, label: str = "", size: int = 38) -> str:
    p = (team or {}).get("primary_colour") or "#22C55E"
    s = (team or {}).get("secondary_colour") or "#090F0C"
    txt = "#0b1408" if _lum(p) > 0.55 else "#F4F7F2"
    return (f'<svg class="crest" width="{size}" height="{size}" viewBox="0 0 48 48"><path d="M16 4L4 10l4 11 6-2v25h20V19l6 2 4-11L32 4c-1 4-4 6-8 6s-7-2-8-6z" fill="{esc(p)}" stroke="{esc(s)}" stroke-width="2.2" stroke-linejoin="round"/>'
            f'<text x="24" y="33" text-anchor="middle" font-family="Barlow Condensed,Oswald,Impact,sans-serif" font-weight="800" font-size="15" fill="{txt}">{esc(label)[:3]}</text></svg>')
