"""Scoreboard-style match card."""
from __future__ import annotations

from datetime import datetime

from services.timeutil import fmt_time, now_ist, parse_ts
from services.tournament import STATUS_LABELS, is_played
from .team_crest import crest
from .ui import esc, pill, render

STATUS_PILL = {"live": "live", "half_time": "ht", "full_time": "ft", "scheduled": "", "cancelled": ""}


def match_clock(m: dict, half_minutes: int = 10, now: datetime | None = None) -> str | None:
    """Elapsed match time derived from PERSISTED timestamps (not a browser countdown)."""
    now = now or now_ist()
    if m["status"] == "half_time":
        return "HT"
    if m["status"] != "live":
        return None
    start, second = parse_ts(m.get("actual_start")), parse_ts(m.get("second_half_start"))
    if second:
        secs = half_minutes * 60 + (now - second).total_seconds()
    elif start:
        secs = (now - start).total_seconds()
    else:
        return None
    secs = max(secs, 0)
    return f"{int(secs // 60)}:{int(secs % 60):02d}"


def _team_block(team: dict | None, placeholder: str) -> str:
    name = team["team_name"] if team else placeholder
    return f'<div class="team">{crest(team, 46)}<div class="tn">{esc(name)}</div></div>'


def match_card_html(m: dict, teams: dict, session_team_ids: list[str], half_minutes: int = 10) -> str:
    home, away = teams.get(m.get("home_team_id")), teams.get(m.get("away_team_id"))
    stage = "Final" if m["match_stage"] == "final" else "League"
    status = m["status"]
    start = parse_ts(m.get("scheduled_start"))
    clock = match_clock(m, half_minutes)
    label = STATUS_LABELS[status] + (f" · {clock}" if clock and status == "live" else "")
    has_score = m.get("home_score") is not None
    if has_score:
        hs, as_ = m["home_score"], m["away_score"]
        done = is_played(m)
        hw = done and (hs > as_)
        aw = done and (as_ > hs)
        mid = (f'<div class="score"><span class="{"win" if hw else ""}"><span class="pop">{hs}</span></span><span class="d">–</span>'
               f'<span class="{"win" if aw else ""}"><span class="pop">{as_}</span></span></div>')
        # winner highlight via class on container instead of inner
        mid = mid.replace('class="win"', 'class="win" style="color:var(--lime)"')
    else:
        mid = f'<div class="score vs">{esc(fmt_time(start)) if status != "cancelled" else "—"}</div>'
    pens = ""
    if m.get("home_penalty_score") is not None:
        pens = f'<div class="pens">Penalties {m["home_penalty_score"]}–{m["away_penalty_score"]} (not counted as goals)</div>'
    rest = ""
    if m["match_stage"] == "league" and len(session_team_ids) == 3:
        r = [teams[t]["team_name"] for t in session_team_ids if t not in (m["home_team_id"], m["away_team_id"]) and t in teams]
        if r:
            rest = f'<div class="rest">Resting: {esc(r[0])}</div>'
    time_txt = f"{fmt_time(start)}" if start else ""
    return (f'<div class="mc {"live" if status == "live" else ""}"><div class="top"><span>#{m["match_number"]} · {stage} · {esc(time_txt)}</span>'
            f'{pill(label, STATUS_PILL[status])}</div><div class="row">{_team_block(home, "Rank 1")}{mid}{_team_block(away, "Rank 2")}</div>{pens}{rest}</div>')


def match_card(m, teams, session_team_ids, half_minutes=10) -> None:
    render(match_card_html(m, teams, session_team_ids, half_minutes))
