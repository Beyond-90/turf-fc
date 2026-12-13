"""Career / session statistics derived from raw match records. Nothing here is stored or independently editable.

Rules: only matches with status 'full_time' count; only recorded appearances count (nothing is fabricated);
a 'win' is an appearance for the match winner (a final won on penalties counts as a win, but penalty goals never count as goals).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .timeutil import parse_date
from .tournament import champion_and_runner_up, is_played, match_winner

TABLES = ["players", "sessions", "teams", "squads", "matches", "player_match_stats", "session_results"]


@dataclass
class Dataset:
    players: dict = field(default_factory=dict)
    sessions: dict = field(default_factory=dict)
    teams: dict = field(default_factory=dict)
    squads: list = field(default_factory=list)
    matches: dict = field(default_factory=dict)
    stats: list = field(default_factory=list)
    results: dict = field(default_factory=dict)  # session_id -> result row

    @classmethod
    def from_snapshot(cls, snap: dict) -> "Dataset":
        g = lambda k: snap.get(k) or []  # noqa: E731
        return cls(players={p["id"]: p for p in g("players")}, sessions={s["id"]: s for s in g("sessions")},
                   teams={t["id"]: t for t in g("teams")}, squads=list(g("squads")),
                   matches={m["id"]: m for m in g("matches")}, stats=list(g("player_match_stats")),
                   results={r["session_id"]: r for r in g("session_results")})

    def session_matches(self, sid):
        return sorted((m for m in self.matches.values() if m["session_id"] == sid), key=lambda m: m["match_number"])

    def session_teams(self, sid):
        return sorted((t for t in self.teams.values() if t["session_id"] == sid),
                      key=lambda t: (t.get("sort_order", 0), t["team_name"]))

    def session_squads(self, sid):
        return [q for q in self.squads if q["session_id"] == sid]

    def year_of(self, sid):
        d = parse_date(self.sessions[sid]["session_date"])
        return d.year if d else None


def completed_rows(ds: Dataset, session_id=None, year=None, team_name=None) -> list[dict]:
    """One enriched row per recorded appearance in a completed match, with filters applied."""
    out = []
    for s in ds.stats:
        if not s.get("appeared", True):
            continue
        m = ds.matches.get(s["match_id"])
        if not m or not is_played(m):
            continue
        sid = m["session_id"]
        if session_id and sid != session_id:
            continue
        if year and ds.year_of(sid) != year:
            continue
        team = ds.teams.get(s["team_id"], {})
        if team_name and team.get("team_name") != team_name:
            continue
        winner = match_winner(m)
        out.append({**s, "session_id": sid, "match_stage": m["match_stage"], "team_name": team.get("team_name"),
                    "won": winner == s["team_id"],
                    "drawn": winner is None})
    return out


def _empty():
    return {"appearances": 0, "goals": 0, "assists": 0, "yellow_cards": 0, "red_cards": 0, "clean_sheets": 0,
            "wins": 0, "draws": 0, "losses": 0, "dismissals": 0}


def player_totals(ds: Dataset, session_id=None, year=None, team_name=None) -> dict[str, dict]:
    """player_id -> totals (+ derived rates, tournament wins, auction price stats). Includes players with 0 appearances."""
    tot = {pid: _empty() for pid in ds.players}
    for r in completed_rows(ds, session_id, year, team_name):
        t = tot.setdefault(r["player_id"], _empty())
        t["appearances"] += 1
        t["goals"] += r["goals"]
        t["assists"] += r["assists"]
        t["yellow_cards"] += r["yellow_cards"]
        t["red_cards"] += r["red_cards"]
        t["dismissals"] += 1 if r.get("dismissed") else 0
        t["clean_sheets"] += 1 if r.get("clean_sheet") is True else 0
        if r["won"]:
            t["wins"] += 1
        elif r["drawn"]:
            t["draws"] += 1
        else:
            t["losses"] += 1
    prices: dict[str, list[int]] = {}
    tw: dict[str, int] = {}
    for q in ds.squads:
        sid = q["session_id"]
        team = ds.teams.get(q["team_id"], {})
        if session_id and sid != session_id:
            continue
        if year and ds.year_of(sid) != year:
            continue
        if team_name and team.get("team_name") != team_name:
            continue
        if ds.sessions.get(sid, {}).get("status") == "cancelled":
            continue
        prices.setdefault(q["player_id"], []).append(q["auction_price"])
        res = ds.results.get(sid)
        if res and res["champion_team_id"] == q["team_id"]:
            tw[q["player_id"]] = tw.get(q["player_id"], 0) + 1
    for pid, t in tot.items():
        a = t["appearances"]
        t["goals_per_match"] = t["goals"] / a if a else 0.0
        t["assists_per_match"] = t["assists"] / a if a else 0.0
        t["win_pct"] = 100.0 * t["wins"] / a if a else 0.0
        t["tournament_wins"] = tw.get(pid, 0)
        p = prices.get(pid, [])
        t["highest_price"] = max(p) if p else 0
        t["avg_price"] = sum(p) / len(p) if p else 0.0
        t["sessions_in_squad"] = len(p)
    return tot


def rank_with_ties(rows: list[dict], key: str) -> list[dict]:
    """Competition ranking (1,1,3). Equal values share a rank — no random winner."""
    rows = sorted(rows, key=lambda r: (-r[key], r["name"].lower()))
    out, prev, rank = [], None, 0
    for i, r in enumerate(rows):
        if r[key] != prev:
            rank, prev = i + 1, r[key]
        out.append({**r, "rank": rank, "value": r[key]})
    return out


LEADERBOARDS = [
    # id, title, key, needs min appearances, number format, icon
    ("golden_boot", "Golden Boot", "goals", False, "int", "boot"),
    ("playmaker", "Playmaker", "assists", False, "int", "assist"),
    ("appearances", "Most Appearances", "appearances", False, "int", "shirt"),
    ("tournament_wins", "Most Tournament Wins", "tournament_wins", False, "int", "trophy"),
    ("gpm", "Goals per Match", "goals_per_match", True, "2dp", "boot"),
    ("apm", "Assists per Match", "assists_per_match", True, "2dp", "assist"),
    ("win_pct", "Win Percentage", "win_pct", True, "pct", "trophy"),
    ("clean_sheets", "Clean Sheets", "clean_sheets", False, "int", "glove"),
    ("yellow", "Yellow Cards", "yellow_cards", False, "int", "yellow"),
    ("red", "Red Cards", "red_cards", False, "int", "red"),
    ("price_high", "Highest Auction Price", "highest_price", False, "int", "coin"),
    ("price_avg", "Average Auction Price", "avg_price", False, "1dp", "coin"),
]


def leaderboard(ds: Dataset, key: str, totals: dict | None = None, min_appearances: int = 0, rate: bool = False,
                only_active: bool = False) -> list[dict]:
    totals = totals if totals is not None else player_totals(ds)
    rows = []
    for pid, t in totals.items():
        p = ds.players.get(pid)
        if not p or (only_active and not p.get("is_active", True)):
            continue
        if rate and t["appearances"] < min_appearances:
            continue
        if t[key] <= 0:
            continue
        rows.append({"player_id": pid, "name": p["name"], **t})
    return rank_with_ties(rows, key)


def podium(ranked: list[dict], max_rank: int = 3) -> list[dict]:
    """Everyone whose (tie-aware) rank is within the top `max_rank` places."""
    return [r for r in ranked if r["rank"] <= max_rank]


def session_summary(ds: Dataset, sid: str) -> dict:
    s = ds.sessions[sid]
    matches = ds.session_matches(sid)
    played = [m for m in matches if is_played(m)]
    final = next((m for m in matches if m["match_stage"] == "final"), None)
    res = ds.results.get(sid)
    champ_id = res["champion_team_id"] if res else None
    runner_id = res["runner_up_team_id"] if res else None
    if not res and final and is_played(final):
        champ_id, runner_id = champion_and_runner_up(final)
    goals = sum(m["home_score"] + m["away_score"] for m in played)
    by_p: dict[str, dict] = {}
    for r in completed_rows(ds, session_id=sid):
        d = by_p.setdefault(r["player_id"], {"goals": 0, "assists": 0})
        d["goals"] += r["goals"]
        d["assists"] += r["assists"]

    def top(k):
        best = max((v[k] for v in by_p.values()), default=0)
        return {"value": best, "players": [ds.players[p]["name"] for p, v in by_p.items() if v[k] == best and best > 0]}

    final_score = None
    if final and is_played(final):
        final_score = f"{final['home_score']}–{final['away_score']}"
        if final.get("home_penalty_score") is not None:
            final_score += f" ({final['home_penalty_score']}–{final['away_penalty_score']} pens)"
    return {"session": s, "teams": ds.session_teams(sid), "matches_total": len(matches), "matches_played": len(played),
            "goals": goals, "final": final, "champion_id": champ_id, "runner_up_id": runner_id,
            "top_scorer": top("goals"), "top_assist": top("assists"), "final_score": final_score}


def overall_stats(ds: Dataset) -> dict:
    played = [m for m in ds.matches.values() if is_played(m)]
    goals = sum(m["home_score"] + m["away_score"] for m in played)
    sessions_with_play = {m["session_id"] for m in played}
    return {"sessions": len(sessions_with_play), "matches": len(played), "goals": goals,
            "players": len(ds.players), "tournaments": len(ds.results),
            "avg_goals": goals / len(played) if played else 0.0}


def hall_of_fame(ds: Dataset, min_appearances: int = 3) -> dict:
    tot = player_totals(ds)

    def lead(key, rate=False):
        return [x for x in leaderboard(ds, key, tot, min_appearances, rate) if x["rank"] == 1]

    return {"top_scorer": lead("goals"), "assist_leader": lead("assists"), "most_wins": lead("tournament_wins"),
            "most_apps": lead("appearances"), "best_gpm": lead("goals_per_match", True)}


def player_history(ds: Dataset, pid: str) -> dict:
    """Session-wise performance, recent matches, teams, auction price history, trophies."""
    sessions = {}
    for q in ds.squads:
        if q["player_id"] != pid:
            continue
        sid = q["session_id"]
        res = ds.results.get(sid)
        sessions[sid] = {"session_id": sid, "session": ds.sessions[sid], "team": ds.teams.get(q["team_id"], {}).get("team_name"),
                         "team_id": q["team_id"], "price": q["auction_price"], "position": q.get("assigned_position"),
                         "apps": 0, "goals": 0, "assists": 0, "yellow": 0, "red": 0,
                         "trophy": bool(res and res["champion_team_id"] == q["team_id"])}
    recent = []
    for r in completed_rows(ds):
        if r["player_id"] != pid:
            continue
        sd = sessions.get(r["session_id"])
        if sd:
            sd["apps"] += 1
            sd["goals"] += r["goals"]
            sd["assists"] += r["assists"]
            sd["yellow"] += r["yellow_cards"]
            sd["red"] += r["red_cards"]
        m = ds.matches[r["match_id"]]
        home = m["home_team_id"] == r["team_id"]
        opp_id = m["away_team_id"] if home else m["home_team_id"]
        mine, theirs = (m["home_score"], m["away_score"]) if home else (m["away_score"], m["home_score"])
        recent.append({"match": m, "opponent": ds.teams.get(opp_id, {}).get("team_name", "?"), "team": r["team_name"],
                       "score": f"{mine}–{theirs}", "result": "W" if r["won"] else ("D" if r["drawn"] else "L"),
                       "goals": r["goals"], "assists": r["assists"], "yellow": r["yellow_cards"], "red": r["red_cards"],
                       "when": m.get("scheduled_start") or ""})
    recent.sort(key=lambda x: x["when"], reverse=True)
    ordered = sorted(sessions.values(), key=lambda s: s["session"]["session_date"])
    open_sessions = [s for s in ordered if s["session"]["status"] in ("draft", "upcoming", "ongoing")]
    return {"sessions": ordered, "recent": recent, "current_team": open_sessions[-1]["team"] if open_sessions else None}
