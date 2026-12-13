"""Input validation shared by the UI (mirrors the database checks so users get friendly messages before a round-trip)."""
from __future__ import annotations

from .fixtures import time_budget, Timing

VALID_STATUS = {"scheduled", "live", "half_time", "full_time", "cancelled"}


def _is_nonneg_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def validate_match_entry(home_team_id, away_team_id, status, home_score, away_score, stats: list[dict],
                         squad_by_player: dict[str, str], stage="league", home_pens=None, away_pens=None) -> list[str]:
    """stats: [{player_id, team_id, goals, assists, yellow_cards, red_cards, clean_sheet}] — only players who appeared.
    squad_by_player: player_id -> team_id for this session."""
    errors: list[str] = []
    if status not in VALID_STATUS:
        return [f"Unknown status '{status}'."]
    if status in ("scheduled", "cancelled"):
        if home_score is not None or away_score is not None or stats:
            errors.append(f"A {status} match cannot have a score or player statistics.")
        return errors
    if not (_is_nonneg_int(home_score) and _is_nonneg_int(away_score)):
        return ["Scores must be whole numbers, zero or more."]
    goals = {home_team_id: 0, away_team_id: 0}
    seen = set()
    for s in stats:
        pid, tid = s["player_id"], s["team_id"]
        if pid in seen:
            errors.append("A player appears twice in the statistics.")
        seen.add(pid)
        if tid not in goals:
            errors.append("A player is not in either participating team.")
            continue
        if squad_by_player.get(pid) != tid:
            errors.append("A player does not belong to that team's squad for this session.")
        for k in ("goals", "assists", "yellow_cards", "red_cards"):
            if not _is_nonneg_int(s.get(k, 0)):
                errors.append(f"{k.replace('_', ' ').title()} must be a whole number, zero or more.")
        goals[tid] += s.get("goals", 0) if _is_nonneg_int(s.get("goals", 0)) else 0
        if s.get("clean_sheet") is True:
            conceded = away_score if tid == home_team_id else home_score
            if conceded > 0:
                errors.append("A clean sheet cannot be recorded when the team conceded.")
    if goals[home_team_id] > home_score:
        errors.append(f"Home players' goals ({goals[home_team_id]}) exceed the home score ({home_score}).")
    if goals[away_team_id] > away_score:
        errors.append(f"Away players' goals ({goals[away_team_id]}) exceed the away score ({away_score}).")
    if home_pens is not None or away_pens is not None:
        if stage != "final":
            errors.append("Penalty shootouts only apply to the final.")
        elif status != "full_time" or home_score != away_score:
            errors.append("Penalties are only for a drawn, full-time final.")
        elif not (_is_nonneg_int(home_pens) and _is_nonneg_int(away_pens)) or home_pens == away_pens:
            errors.append("Penalty scores must be whole numbers and cannot be level.")
    return errors


def validate_session_config(name: str, teams: list[dict], timing: Timing, n_league: int, final_required: bool,
                            budget: int) -> tuple[list[str], list[str]]:
    """Returns (errors, warnings)."""
    errors, warnings = [], []
    if not name.strip():
        errors.append("Session name is required.")
    names = [t["team_name"].strip().lower() for t in teams]
    if len(teams) < 2:
        errors.append("At least two teams are required.")
    if any(not n for n in names):
        errors.append("Every team needs a name.")
    if len(set(names)) != len(names):
        errors.append("Team names must be unique.")
    if budget < 0:
        errors.append("Auction budget cannot be negative.")
    tb = time_budget(timing, n_league, final_required)
    if not tb["fits"]:
        warnings.append(f"This format needs {tb['total']} min but the booking is {tb['booking']} min "
                        f"({tb['overrun']} min over). Shorten matches/breaks or extend the booking.")
    return errors, warnings
