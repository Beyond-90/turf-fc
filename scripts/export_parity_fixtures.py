"""Export golden test vectors from the Python domain logic so the TypeScript port can be verified against it.
Run:  python scripts/export_parity_fixtures.py   ->  web/src/__fixtures__/parity.json
"""
from __future__ import annotations

import json
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.fixtures import FORMATS, Timing, auto_buffer, generate_fixtures, time_budget  # noqa: E402
from services.roster import parse_roster, match_player  # noqa: E402
from services.statistics import Dataset, hall_of_fame, leaderboard, overall_stats, player_totals, session_summary, LEADERBOARDS  # noqa: E402
from services.timeutil import IST  # noqa: E402
from services.tournament import compute_standings, qualification, league_progress  # noqa: E402
from services.validation import validate_match_entry  # noqa: E402

rnd = random.Random(20261213)
out: dict = {}

# ---- fixtures
cases = []
for n in (2, 3, 4, 5):
    for fmt in FORMATS:
        for final in (True, False):
            ids = [f"t{i}" for i in range(n)]
            tm = Timing(start=datetime(2026, 12, 13, 17, 0, tzinfo=IST), booking_minutes=210, half_minutes=11, halftime_minutes=1.5, break_minutes=3, buffer_minutes=5)
            fx = generate_fixtures(ids, tm, fmt, final)
            nl = len([f for f in fx if f["match_stage"] == "league"])
            cases.append({"teams": ids, "fmt": fmt, "final": final, "timing": {"start": tm.start.isoformat(), "booking": 210, "half": 11, "halftime": 1.5, "break": 3, "buffer": 5},
                          "fixtures": [{"n": f["match_number"], "stage": f["match_stage"], "home": f["home_team_id"], "away": f["away_team_id"],
                                        "start": f["scheduled_start"].isoformat(), "end": f["scheduled_end"].isoformat(), "rest": f["resting_team_ids"]} for f in fx],
                          "auto_buffer": auto_buffer(tm, nl, final),
                          "budget": {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in time_budget(tm, nl, final).items()}})
out["fixtures"] = cases

# ---- standings (random leagues, lots of ties)
def scenario():
    n = rnd.choice([3, 3, 4, 5])
    teams = [{"id": f"t{i}", "team_name": f"Team {chr(65 + i)}", "sort_order": i, "tiebreak_rank": rnd.choice([None, None, None, 1, 2, 3])} for i in range(n)]
    matches, num = [], 1
    legs = rnd.choice([1, 2])
    for _ in range(legs):
        for i in range(n):
            for j in range(i + 1, n):
                st = rnd.choices(["full_time", "scheduled", "live", "cancelled"], [8, 1, 1, 1])[0]
                hs, as_ = (rnd.randint(0, 3), rnd.randint(0, 3)) if st == "full_time" else (None, None)
                matches.append({"id": f"m{num}", "match_number": num, "match_stage": "league", "home_team_id": f"t{i}", "away_team_id": f"t{j}",
                                "status": st, "home_score": hs, "away_score": as_})
                num += 1
    return teams, matches

st_cases = []
for _ in range(250):
    teams, matches = scenario()
    rows = compute_standings(teams, matches)
    q = qualification(rows, matches)
    st_cases.append({"teams": teams, "matches": matches,
                     "rows": [{k: r[k] for k in ("team_id", "rank", "P", "W", "D", "L", "GF", "GA", "GD", "Pts", "form", "unresolved", "decided_by")} for r in rows],
                     "qual": {"status": q["status"], "finalists": q.get("finalists"), "tied": q.get("tied")},
                     "progress": league_progress(matches)})
out["standings"] = st_cases

# ---- statistics dataset
players = [{"id": f"p{i}", "name": n, "is_active": i != 7} for i, n in enumerate(["Aman", "Bobby", "Chirag", "Dev", "Eshan", "Farhan", "Gopal", "Hari", "Ishan", "Jay", "Kabir", "Lalit"])]
sessions, teams, squads, matches, stats, results = [], [], [], [], [], []
mid = 0
for si in range(4):
    sid = f"s{si}"
    sessions.append({"id": sid, "name": f"S{si}", "session_date": f"202{5 + si // 2}-0{1 + si}-1{si}", "status": "completed" if si < 3 else "ongoing", "created_at": f"2025-01-0{si + 1}T00:00:00Z",
                     "venue": "V", "auction_budget": 120})
    tids = []
    for ti in range(3):
        tid = f"s{si}t{ti}"
        tids.append(tid)
        teams.append({"id": tid, "session_id": sid, "team_name": f"{sid}-T{ti}", "sort_order": ti, "tiebreak_rank": None})
    pool = players[:]
    rnd.shuffle(pool)
    for k, p in enumerate(pool[:9]):
        squads.append({"id": f"q{si}{k}", "session_id": sid, "team_id": tids[k % 3], "player_id": p["id"], "auction_price": rnd.randint(0, 60), "assigned_position": None})
    sq = [q for q in squads if q["session_id"] == sid]
    ms = []
    pairs = [(0, 1), (1, 2), (2, 0), (0, 1), (1, 2), (2, 0)]
    for num, (a, b) in enumerate(pairs, 1):
        mid += 1
        played = not (si == 3 and num > 2)
        m = {"id": f"m{mid}", "session_id": sid, "match_number": num, "match_stage": "league", "home_team_id": tids[a], "away_team_id": tids[b],
             "status": "full_time" if played else "scheduled", "home_score": rnd.randint(0, 3) if played else None, "away_score": rnd.randint(0, 3) if played else None,
             "scheduled_start": f"2025-0{1 + si}-1{si}T1{num}:00:00+00:00"}
        matches.append(m); ms.append(m)
        if played:
            for q in sq:
                if q["team_id"] in (m["home_team_id"], m["away_team_id"]) and rnd.random() < 0.85:
                    own = m["home_score"] if q["team_id"] == m["home_team_id"] else m["away_score"]
                    stats.append({"id": f"st{len(stats)}", "match_id": m["id"], "player_id": q["player_id"], "team_id": q["team_id"],
                                  "goals": rnd.randint(0, own), "assists": rnd.randint(0, 2), "yellow_cards": rnd.randint(0, 1), "red_cards": 1 if rnd.random() < .05 else 0,
                                  "clean_sheet": True if rnd.random() < .1 else None, "is_goalkeeper": False, "dismissed": False})
    if si < 3:
        mid += 1
        f = {"id": f"m{mid}", "session_id": sid, "match_number": 7, "match_stage": "final", "home_team_id": tids[0], "away_team_id": tids[1], "status": "full_time",
             "home_score": 2, "away_score": 2, "home_penalty_score": 4, "away_penalty_score": 3, "scheduled_start": f"2025-0{1 + si}-1{si}T20:00:00+00:00"}
        matches.append(f)
        results.append({"session_id": sid, "champion_team_id": tids[0], "runner_up_team_id": tids[1], "completed_at": f"2025-0{1 + si}-2{si}T00:00:00Z"})
snap = {"players": players, "sessions": sessions, "teams": teams, "squads": squads, "matches": matches, "player_match_stats": stats, "session_results": results}
ds = Dataset.from_snapshot(snap)
tot = player_totals(ds)
keys = ["appearances", "goals", "assists", "yellow_cards", "red_cards", "clean_sheets", "wins", "draws", "losses", "goals_per_match", "assists_per_match", "win_pct", "tournament_wins", "highest_price", "avg_price", "sessions_in_squad"]
lbs = {}
for _id, _t, key, rate, _f, _i in LEADERBOARDS:
    lbs[_id] = [{"player_id": r["player_id"], "rank": r["rank"], "value": r["value"]} for r in leaderboard(ds, key, tot, 3, rate)]
summ = {}
for sid in ds.sessions:
    s = session_summary(ds, sid)
    summ[sid] = {"matches_played": s["matches_played"], "matches_total": s["matches_total"], "goals": s["goals"], "champion_id": s["champion_id"], "runner_up_id": s["runner_up_id"],
                 "final_score": s["final_score"], "top_scorer": s["top_scorer"], "top_assist": s["top_assist"]}
hof = hall_of_fame(ds, 3)
out["stats"] = {"snapshot": snap, "totals": {pid: {k: t[k] for k in keys} for pid, t in tot.items()}, "leaderboards": lbs, "summaries": summ,
                "overall": overall_stats(ds), "hof": {k: [r["player_id"] for r in v] for k, v in hof.items()},
                "scoped": {"session": {pid: t["goals"] for pid, t in player_totals(ds, session_id="s1").items()},
                           "year": {pid: t["goals"] for pid, t in player_totals(ds, year=2026).items()}}}

# ---- roster
registry = [{"id": "r1", "name": "AISHIK", "preferred_position": None}, {"id": "r2", "name": "Bhaswar", "preferred_position": "MID"}, {"id": "r3", "name": "SANJIV GK", "preferred_position": "GK"},
            {"id": "r4", "name": "Kundan", "preferred_position": None}, {"id": "r5", "name": "Alimpan", "preferred_position": None}]
texts = ["Team 1 - black\nRongeet\naishik\nbhaswar\nYash\nsanjeev gk friend\n\nTeam 2- Red\nDimpy\nkundan 66\nroshan - 7\nDebu (36)\n\nTeam 3 blue\nSoham\nAlimpan\n1. moitra\n- sata\n",
         "Team A\nZed\nMax 2nd\nTeam B\nQ\nQ\nAmy keeper\n", "nonsense\nnothing"]
out["roster"] = {"registry": registry, "cases": [{"text": t, "teams": parse_roster(t, registry)} for t in texts],
                 "match": [{"name": n, "id": (match_player(n, registry) or {}).get("id")} for n in ["aishik", "Sanjeev gk", "bhasvar", "KUNDAN", "Zed", "alimpan 2nd"]]}

# ---- validation
vc = []
sq = {"a": "H", "b": "H", "c": "A"}
for args in [("H", "A", "full_time", 2, 1, [{"player_id": "a", "team_id": "H", "goals": 2, "assists": 0, "yellow_cards": 0, "red_cards": 0}], sq, "league"),
             ("H", "A", "full_time", 1, 1, [{"player_id": "a", "team_id": "H", "goals": 2}], sq, "league"),
             ("H", "A", "scheduled", 1, 0, [], sq, "league"), ("H", "A", "full_time", -1, 0, [], sq, "league"),
             ("H", "A", "full_time", 1, 0, [{"player_id": "c", "team_id": "A", "clean_sheet": True}], sq, "league"),
             ("H", "A", "full_time", 1, 1, [], sq, "final", 4, 4), ("H", "A", "full_time", 1, 1, [], sq, "final", 5, 4), ("H", "A", "live", 1, 0, [{"player_id": "x", "team_id": "H"}], sq, "league")]:
    vc.append({"args": list(args), "errors": validate_match_entry(args[0], args[1], args[2], args[3], args[4], args[5], args[6], args[7], *(args[8:10] if len(args) > 8 else [None, None]))})
out["validation"] = vc

dest = ROOT / "web/src/__fixtures__/parity.json"
dest.parent.mkdir(parents=True, exist_ok=True)
dest.write_text(json.dumps(out, default=str))
print("wrote", dest, dest.stat().st_size, "bytes")
