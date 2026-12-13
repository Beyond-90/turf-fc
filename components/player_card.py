"""EA-FC-inspired player card. Shows real calculated numbers only — no invented ratings."""
from __future__ import annotations

from .team_crest import jersey
from .ui import esc, icon, pill, render


def initials(name: str) -> str:
    parts = name.replace(".", " ").split()
    return (parts[0][0] + (parts[1][0] if len(parts) > 1 else "")).upper() if parts else "?"


def avatar_html(p: dict) -> str:
    if p.get("profile_image_url"):
        return f'<img class="avatar" src="{esc(p["profile_image_url"])}" alt="{esc(p["name"])}" loading="lazy"/>'
    return f'<div class="avatar">{esc(initials(p["name"]))}</div>'


def player_card_html(p: dict, t: dict, team_name: str | None, trophies: int = 0, golden_boot: bool = False) -> str:
    badges = ""
    if trophies:
        badges += f'<span class="pill gold">{icon("trophy", 14)} {trophies}× champion</span>'
    if golden_boot:
        badges += f'<span class="pill ft">{icon("boot", 14)} Golden Boot</span>'
    if not p.get("is_active", True):
        badges += '<span class="pill">Inactive</span>'
    jn = f'#{p["jersey_number"]}' if p.get("jersey_number") is not None else ""
    nick = f'<div class="muted" style="font-size:.85rem">“{esc(p["nickname"])}”</div>' if p.get("nickname") else ""
    return (f'<div class="pcard"><div style="display:flex;justify-content:space-between;align-items:flex-start"><div>'
            f'<div class="pos">{esc(p.get("preferred_position") or "—")}</div><div class="jn">{esc(jn)}</div></div>'
            f'{avatar_html(p)}<div style="text-align:right" class="muted"><div style="font-size:.7rem;text-transform:uppercase;letter-spacing:.08em">Current team</div>'
            f'<div style="font-weight:700;color:var(--text)">{esc(team_name or "—")}</div></div></div>'
            f'<div class="pname">{esc(p["name"])}</div>{nick}'
            f'<div class="stats"><div><b>{t["appearances"]}</b><span>Apps</span></div><div><b>{t["goals"]}</b><span>Goals</span></div>'
            f'<div><b>{t["assists"]}</b><span>Assists</span></div><div><b>{t["wins"]}</b><span>Wins</span></div></div>'
            f'<div class="badges">{badges}</div></div>')


def player_card(*a, **k) -> None:
    render(player_card_html(*a, **k))


def mini_player_html(p: dict, sub: str, team: dict | None = None) -> str:
    return (f'<div class="mini">{jersey(team, p.get("jersey_number") if p.get("jersey_number") is not None else initials(p["name"]), 36)}'
            f'<div class="t"><div class="n">{esc(p["name"])}</div><div class="s">{esc(sub)}</div></div></div>')
