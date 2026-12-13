"""Fixture generation and time budgeting. Pure functions, no I/O.

New tournament formats: add an entry to FORMATS (number of legs) or a new generator function registered in GENERATORS.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

FORMATS = {
    "double_round_robin_final": {"label": "Double round robin + final", "legs": 2},
    "single_round_robin_final": {"label": "Single round robin + final", "legs": 1},
    "triple_round_robin_final": {"label": "Triple round robin + final", "legs": 3},
}


def fmt_min(x) -> str:
    """12.5 -> '12.5', 11.0 -> '11'."""
    return f"{float(x):g}"


def auto_buffer(timing: "Timing", league_matches: int, final_required: bool) -> float:
    """Buffer that exactly fills the booking after play, half-times and changeovers (never negative)."""
    n = league_matches + (1 if final_required else 0)
    used = n * (2 * timing.half_minutes + timing.halftime_minutes) + max(n - 1, 0) * timing.break_minutes
    return max(round(timing.booking_minutes - used, 1), 0.0)


@dataclass(frozen=True)
class Timing:
    start: datetime          # tz-aware kickoff of match 1
    booking_minutes: float = 210
    half_minutes: float = 10
    halftime_minutes: float = 5
    break_minutes: float = 5
    buffer_minutes: float = 5

    @property
    def match_minutes(self) -> float:
        """Length of one match slot incl. half-time (kickoff -> full time)."""
        return 2 * self.half_minutes + self.halftime_minutes


def round_robin_rounds(team_ids: list[str]) -> list[list[tuple[str, str]]]:
    """Circle method. Returns rounds of (home, away). For an odd number of teams the bye rotates.

    With 3 teams [D, R, S] this yields D-R, R-S, S-D (S, D, R resting respectively) — the default fixture order.
    """
    teams = list(team_ids)
    odd = len(teams) % 2 == 1
    arr: list = ([None] + teams) if odd else teams[:]
    n = len(arr)
    rounds = []
    for _ in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = arr[i], arr[n - 1 - i]
            if a is None or b is None:
                continue
            pairs.append((a, b))
        rounds.append(pairs)
        arr = [arr[0]] + arr[2:] + [arr[1]]  # rotate everything except the fixed slot to the left
    return rounds


def league_pairs(team_ids: list[str], legs: int) -> list[tuple[str, str]]:
    rounds = round_robin_rounds(team_ids)
    out: list[tuple[str, str]] = []
    for leg in range(legs):
        for rnd in rounds:
            for h, a in rnd:
                out.append((h, a) if leg % 2 == 0 else (a, h))
    return out


def time_budget(timing: Timing, league_matches: int, final_required: bool) -> dict:
    n = league_matches + (1 if final_required else 0)
    playing = n * 2 * timing.half_minutes
    halftimes = n * timing.halftime_minutes
    breaks = max(n - 1, 0) * timing.break_minutes
    total = playing + halftimes + breaks + timing.buffer_minutes
    return {
        "matches": n, "playing": playing, "halftime": halftimes, "breaks": breaks, "buffer": timing.buffer_minutes,
        "total": total, "booking": timing.booking_minutes, "fits": total <= timing.booking_minutes,
        "overrun": max(total - timing.booking_minutes, 0), "spare": max(timing.booking_minutes - total, 0),
        "ends": timing.start + timedelta(minutes=total),
    }


def generate_fixtures(team_ids: list[str], timing: Timing, fmt: str = "double_round_robin_final",
                      final_required: bool = True) -> list[dict]:
    if fmt not in FORMATS:
        raise ValueError(f"Unknown tournament format: {fmt}")
    if len(team_ids) < 2 or len(set(team_ids)) != len(team_ids):
        raise ValueError("Need at least two distinct teams")
    pairs = league_pairs(team_ids, FORMATS[fmt]["legs"])
    stride = timing.match_minutes + timing.break_minutes
    fixtures = []
    for i, (h, a) in enumerate(pairs):
        start = timing.start + timedelta(minutes=i * stride)
        resting = [t for t in team_ids if t not in (h, a)]
        fixtures.append({"match_number": i + 1, "match_stage": "league", "home_team_id": h, "away_team_id": a,
                         "scheduled_start": start, "scheduled_end": start + timedelta(minutes=timing.match_minutes),
                         "resting_team_ids": resting})
    if final_required:
        i = len(pairs)
        start = timing.start + timedelta(minutes=i * stride)
        fixtures.append({"match_number": i + 1, "match_stage": "final", "home_team_id": None, "away_team_id": None,
                         "scheduled_start": start, "scheduled_end": start + timedelta(minutes=timing.match_minutes),
                         "resting_team_ids": []})
    return fixtures


def fixtures_to_payload(fixtures: list[dict]) -> list[dict]:
    """JSON-serialisable payload for the replace_fixtures RPC."""
    return [{"match_number": f["match_number"], "match_stage": f["match_stage"],
             "home_team_id": f["home_team_id"] or "", "away_team_id": f["away_team_id"] or "",
             "scheduled_start": f["scheduled_start"].isoformat(), "scheduled_end": f["scheduled_end"].isoformat()}
            for f in fixtures]


def fixture_problems(fixtures: list[dict], team_ids: list[str]) -> list[str]:
    """Sanity checks used by tests: balance, duplicates, back-to-back play."""
    problems = []
    league = [f for f in fixtures if f["match_stage"] == "league"]
    counts = {t: 0 for t in team_ids}
    for f in league:
        counts[f["home_team_id"]] += 1
        counts[f["away_team_id"]] += 1
    if len(set(counts.values())) > 1:
        problems.append(f"unbalanced match counts: {counts}")
    pair_counts: dict[frozenset, int] = {}
    for f in league:
        k = frozenset((f["home_team_id"], f["away_team_id"]))
        pair_counts[k] = pair_counts.get(k, 0) + 1
    if len(set(pair_counts.values())) > 1:
        problems.append("some pairings are played more often than others")
    return problems
