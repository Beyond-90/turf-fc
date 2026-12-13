from services.statistics import (Dataset, hall_of_fame, leaderboard, overall_stats, player_history, player_totals, podium,
                                 rank_with_ties, session_summary)


def build():
    players = [{"id": p, "name": p.upper(), "is_active": True} for p in ("a", "b", "c")]
    sessions = [{"id": "s1", "name": "S1", "session_date": "2026-01-10", "status": "completed"},
                {"id": "s2", "name": "S2", "session_date": "2027-02-01", "status": "ongoing"}]
    teams = [{"id": "s1X", "session_id": "s1", "team_name": "Team X", "sort_order": 0},
             {"id": "s1Y", "session_id": "s1", "team_name": "Team Y", "sort_order": 1},
             {"id": "s2X", "session_id": "s2", "team_name": "Team X", "sort_order": 0},
             {"id": "s2Y", "session_id": "s2", "team_name": "Team Y", "sort_order": 1}]
    squads = [{"id": "q1", "session_id": "s1", "team_id": "s1X", "player_id": "a", "auction_price": 30},
              {"id": "q2", "session_id": "s1", "team_id": "s1Y", "player_id": "b", "auction_price": 10},
              {"id": "q3", "session_id": "s1", "team_id": "s1Y", "player_id": "c", "auction_price": 5},
              # player a changes team in session 2
              {"id": "q4", "session_id": "s2", "team_id": "s2Y", "player_id": "a", "auction_price": 50},
              {"id": "q5", "session_id": "s2", "team_id": "s2X", "player_id": "b", "auction_price": 20}]
    def match(i, sid, h, a, hs, as_, status="full_time", stage="league", hp=None, ap=None, n=1):
        return {"id": i, "session_id": sid, "match_number": n, "match_stage": stage, "home_team_id": h, "away_team_id": a,
                "home_score": hs, "away_score": as_, "status": status, "home_penalty_score": hp, "away_penalty_score": ap,
                "scheduled_start": f"2026-01-10T1{n}:00:00+00:00"}
    matches = [match("m1", "s1", "s1X", "s1Y", 2, 1, n=1),
               match("m2", "s1", "s1X", "s1Y", 1, 1, stage="final", hp=4, ap=3, n=2),
               match("m3", "s2", "s2X", "s2Y", 0, 0, n=1),
               match("m4", "s2", "s2X", "s2Y", None, None, status="scheduled", n=2)]
    def st(i, m, p, t, **k):
        return {"id": i, "match_id": m, "player_id": p, "team_id": t, "appeared": True, "goals": 0, "assists": 0,
                "yellow_cards": 0, "red_cards": 0, "dismissed": False, "clean_sheet": None, **k}
    stats = [st("1", "m1", "a", "s1X", goals=2, yellow_cards=1), st("2", "m1", "b", "s1Y", goals=1, red_cards=1, dismissed=True),
             st("3", "m1", "c", "s1Y", assists=1),
             st("4", "m2", "a", "s1X", goals=1), st("5", "m2", "b", "s1Y", goals=1),
             st("6", "m3", "a", "s2Y", clean_sheet=True), st("7", "m3", "b", "s2X", clean_sheet=True)]
    results = [{"session_id": "s1", "champion_team_id": "s1X", "runner_up_team_id": "s1Y"}]
    return Dataset.from_snapshot({"players": players, "sessions": sessions, "teams": teams, "squads": squads, "matches": matches,
                                  "player_match_stats": stats, "session_results": results})


def test_career_totals_aggregate_across_sessions_and_teams():
    t = player_totals(build())
    a = t["a"]
    assert (a["appearances"], a["goals"], a["yellow_cards"], a["clean_sheets"]) == (3, 3, 1, 1)
    assert a["wins"] == 2 and a["draws"] == 1 and a["losses"] == 0   # final won on pens counts as a win; goals do not include pens
    assert round(a["goals_per_match"], 2) == 1.0 and round(a["win_pct"], 1) == 66.7
    assert a["tournament_wins"] == 1 and a["highest_price"] == 50 and a["avg_price"] == 40
    assert t["b"]["red_cards"] == 1 and t["b"]["dismissals"] == 1


def test_penalties_not_in_goals():
    ds = build()
    assert sum(t["goals"] for t in player_totals(ds).values()) == 5   # 2+1 (m1) + 1+1 (final regular time); not 4+3 pens
    assert overall_stats(ds)["goals"] == 3 + 2 + 0


def test_unplayed_match_is_ignored():
    ds = build()
    assert overall_stats(ds)["matches"] == 3


def test_cards_are_per_match_not_carried_forward():
    ds = build()
    red_rows = [r for r in ds.stats if r["red_cards"]]
    assert len(red_rows) == 1 and red_rows[0]["match_id"] == "m1"
    # b appears again in later matches with no card: historical total retained, no implicit suspension
    assert player_totals(ds)["b"]["appearances"] == 3 and player_totals(ds)["b"]["red_cards"] == 1


def test_filters():
    ds = build()
    assert player_totals(ds, session_id="s1")["a"]["appearances"] == 2
    assert player_totals(ds, year=2027)["a"]["appearances"] == 1
    assert player_totals(ds, team_name="Team X")["a"]["appearances"] == 2


def test_leaderboard_ties_are_not_broken_randomly():
    ds = build()
    lb = leaderboard(ds, "goals")
    assert [(r["name"], r["rank"], r["goals"]) for r in lb] == [("A", 1, 3), ("B", 2, 2)]
    r = rank_with_ties([{"name": "x", "v": 3}, {"name": "y", "v": 3}, {"name": "z", "v": 1}], "v")
    assert [x["rank"] for x in r] == [1, 1, 3]
    assert len(podium(r)) == 3
    assert [x["rank"] for x in podium(rank_with_ties([{"name": n, "v": 3} for n in "abcd"], "v"))] == [1, 1, 1, 1]


def test_min_appearance_threshold_for_rates():
    ds = build()
    assert leaderboard(ds, "goals_per_match", min_appearances=4, rate=True) == []
    assert leaderboard(ds, "goals_per_match", min_appearances=3, rate=True)[0]["name"] == "A"


def test_session_summary_and_hall_of_fame():
    ds = build()
    s = session_summary(ds, "s1")
    assert s["champion_id"] == "s1X" and s["final_score"] == "1–1 (4–3 pens)" and s["goals"] == 5
    assert s["top_scorer"]["players"] == ["A"] and s["top_assist"]["players"] == ["C"]
    h = hall_of_fame(ds, 1)
    assert h["top_scorer"][0]["name"] == "A" and h["most_wins"][0]["name"] == "A"


def test_player_history_keeps_team_changes():
    h = player_history(build(), "a")
    assert [s["team"] for s in h["sessions"]] == ["Team X", "Team Y"]
    assert [s["price"] for s in h["sessions"]] == [30, 50]
    assert h["sessions"][0]["trophy"] and not h["sessions"][1]["trophy"]
    assert h["current_team"] == "Team Y"
