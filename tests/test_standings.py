from services.tournament import compute_standings, final_state, is_played, match_winner, qualification

TEAMS = [{"id": "D", "team_name": "Team Dimpy", "sort_order": 0}, {"id": "R", "team_name": "Team Rongeet", "sort_order": 1},
         {"id": "S", "team_name": "Team Soham", "sort_order": 2}]


def m(n, h, a, hs=None, as_=None, status=None, stage="league", hp=None, ap=None):
    status = status or ("full_time" if hs is not None else "scheduled")
    return {"id": f"m{n}", "match_number": n, "match_stage": stage, "home_team_id": h, "away_team_id": a,
            "home_score": hs, "away_score": as_, "status": status, "home_penalty_score": hp, "away_penalty_score": ap}


def test_unplayed_is_not_a_draw_but_00_is():
    unplayed = m(1, "D", "R")
    assert not is_played(unplayed)
    st = compute_standings(TEAMS, [unplayed])
    assert all(r["P"] == 0 and r["D"] == 0 for r in st)
    st = compute_standings(TEAMS, [m(1, "D", "R", 0, 0)])
    row = {r["team_id"]: r for r in st}
    assert row["D"]["D"] == 1 and row["D"]["Pts"] == 1 and row["R"]["Pts"] == 1 and row["S"]["P"] == 0


def test_live_matches_do_not_count():
    st = compute_standings(TEAMS, [m(1, "D", "R", 3, 0, status="live")])
    assert all(r["P"] == 0 for r in st)


def full_league():
    return [m(1, "D", "R", 2, 1), m(2, "R", "S", 0, 0), m(3, "S", "D", 1, 3),
            m(4, "R", "D", 0, 2), m(5, "S", "R", 1, 1), m(6, "D", "S", 0, 3)]


def test_standings_points_gd_gf():
    st = compute_standings(TEAMS, full_league())
    by = {r["team_id"]: r for r in st}
    assert (by["D"]["P"], by["D"]["W"], by["D"]["D"], by["D"]["L"], by["D"]["GF"], by["D"]["GA"]) == (4, 3, 0, 1, 7, 5)
    assert (by["S"]["GF"], by["S"]["GA"], by["S"]["GD"]) == (5, 4, 1)
    pts = {"D": 9, "R": 2, "S": 5}
    assert {k: v["Pts"] for k, v in by.items()} == pts
    assert [r["team_id"] for r in st] == ["D", "S", "R"]
    assert all(r["P"] == 4 for r in st)
    assert by["D"]["form"] == ["W", "W", "W", "L"]


def test_final_never_affects_league():
    base = compute_standings(TEAMS, full_league())
    with_final = compute_standings(TEAMS, full_league() + [m(7, "D", "S", 9, 0, stage="final")])
    assert base == with_final


def test_goal_difference_then_goals_scored_decide_equal_points():
    # D and R both 4 pts: R has the better goal difference
    ms = [m(1, "D", "R", 0, 0), m(2, "R", "S", 3, 0), m(3, "S", "D", 0, 1)]
    st = compute_standings(TEAMS, ms)
    assert [r["team_id"] for r in st] == ["R", "D", "S"]
    assert (st[0]["Pts"], st[1]["Pts"], st[0]["GD"], st[1]["GD"]) == (4, 4, 3, 1)
    # equal points and GD: more goals scored wins
    ms = [m(1, "D", "R", 0, 0), m(2, "R", "S", 1, 0), m(3, "S", "D", 1, 2)]
    st = compute_standings(TEAMS, ms)
    assert (st[0]["team_id"], st[0]["GF"], st[1]["GF"], st[0]["GD"], st[1]["GD"]) == ("D", 2, 1, 1, 1)


def test_head_to_head_breaks_equal_points_gd_and_gf():
    ms = [m(1, "D", "R", 0, 0), m(2, "R", "S", 1, 0), m(3, "S", "D", 0, 1),
          m(4, "R", "D", 1, 0), m(5, "S", "R", 1, 0), m(6, "D", "S", 1, 0)]
    st = compute_standings(TEAMS, ms)
    assert [(r["team_id"], r["Pts"], r["GD"], r["GF"]) for r in st] == [("R", 7, 1, 2), ("D", 7, 1, 2), ("S", 3, -2, 1)]
    assert st[0]["decided_by"] == "head_to_head" and not any(r["unresolved"] for r in st)  # D listed first by sort_order, but R wins h2h


def test_three_way_tie_is_unresolved_until_admin_decides():
    ms = [m(1, "D", "R", 1, 0), m(2, "R", "S", 1, 0), m(3, "S", "D", 1, 0),
          m(4, "R", "D", 1, 0), m(5, "S", "R", 1, 0), m(6, "D", "S", 1, 0)]
    # each team: 2W 2L, GF=2 GA=2 -> perfectly level, h2h also level
    st = compute_standings(TEAMS, ms)
    assert all(r["unresolved"] for r in st)
    q = qualification(st, ms)
    assert q["status"] == "tie" and q["finalists"] is None
    decided = [{**t, "tiebreak_rank": {"D": 2, "R": 1, "S": 3}[t["id"]]} for t in TEAMS]
    st2 = compute_standings(decided, ms)
    assert [r["team_id"] for r in st2] == ["R", "D", "S"] and not any(r["unresolved"] for r in st2)
    assert st2[0]["decided_by"] == "admin"
    assert qualification(st2, ms) == {"status": "ready", "finalists": ["R", "D"], "message": "Finalists confirmed"}


def test_partial_tie_must_be_resolved_only_if_it_straddles_the_cut():
    # R and S tie for 2nd/3rd (equal in everything) -> must be resolved; top team clear
    ms = [m(1, "D", "R", 1, 0), m(2, "R", "S", 0, 0), m(3, "S", "D", 0, 1),
          m(4, "R", "D", 0, 1), m(5, "S", "R", 0, 0), m(6, "D", "S", 1, 0)]
    st = compute_standings(TEAMS, ms)
    assert st[0]["team_id"] == "D"
    assert st[1]["unresolved"] and st[2]["unresolved"]
    assert qualification(st, ms)["status"] == "tie"


def test_qualification_pending_until_all_six_played():
    ms = full_league()
    ms[5] = m(6, "D", "S")  # unplayed
    st = compute_standings(TEAMS, ms)
    q = qualification(st, ms)
    assert q["status"] == "pending" and "5/6" in q["message"]
    st = compute_standings(TEAMS, full_league())
    assert qualification(st, full_league())["finalists"] == ["D", "S"]


def test_final_state_and_reset_confirmation():
    ms = full_league()
    q = qualification(compute_standings(TEAMS, ms), ms)
    empty_final = {"home_team_id": None, "away_team_id": None, "status": "scheduled", "home_score": None}
    assert final_state(empty_final, q) == {"action": "set", "home": "D", "away": "S"}
    ok = {**empty_final, "home_team_id": "S", "away_team_id": "D"}
    assert final_state(ok, q)["action"] == "none"
    stale_played = {"home_team_id": "D", "away_team_id": "R", "status": "full_time", "home_score": 1}
    assert final_state(stale_played, q)["action"] == "confirm_reset"   # needs explicit confirmation
    stale_unplayed = {"home_team_id": "D", "away_team_id": "R", "status": "scheduled", "home_score": None}
    assert final_state(stale_unplayed, q)["action"] == "update"


def test_penalties_decide_winner_but_are_not_goals():
    f = m(7, "D", "S", 1, 1, stage="final", hp=3, ap=4)
    assert match_winner(f) == "S"
    assert match_winner(m(7, "D", "S", 2, 1, stage="final", hp=None, ap=None)) == "D"
    assert match_winner(m(1, "D", "R", 1, 1)) is None  # league draw
    assert f["home_score"] + f["away_score"] == 2
