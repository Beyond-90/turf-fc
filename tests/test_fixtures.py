from datetime import datetime

from services.fixtures import Timing, fixture_problems, generate_fixtures, time_budget
from services.timeutil import IST

START = datetime(2026, 1, 10, 17, 0, tzinfo=IST)
T = Timing(start=START)
D, R, S = "dimpy", "rongeet", "soham"


def test_three_team_double_round_robin_default_schedule():
    fx = generate_fixtures([D, R, S], T)
    league = [f for f in fx if f["match_stage"] == "league"]
    assert len(league) == 6 and len(fx) == 7
    assert [(f["home_team_id"], f["away_team_id"]) for f in league] == [(D, R), (R, S), (S, D), (R, D), (S, R), (D, S)]
    # each team plays exactly four league matches; nobody plays back-to-back more than needed
    for t in (D, R, S):
        assert sum(t in (f["home_team_id"], f["away_team_id"]) for f in league) == 4
    assert fixture_problems(fx, [D, R, S]) == []
    times = [(f["scheduled_start"].strftime("%H:%M"), f["scheduled_end"].strftime("%H:%M")) for f in fx]
    assert times == [("17:00", "17:25"), ("17:30", "17:55"), ("18:00", "18:25"), ("18:30", "18:55"),
                     ("19:00", "19:25"), ("19:30", "19:55"), ("20:00", "20:25")]
    final = fx[-1]
    assert final["match_stage"] == "final" and final["home_team_id"] is None  # teams decided by standings


def test_default_time_budget_is_exactly_210():
    b = time_budget(T, 6, True)
    assert (b["playing"], b["halftime"], b["breaks"], b["buffer"], b["total"]) == (140, 35, 30, 5, 210)
    assert b["fits"] and b["overrun"] == 0
    assert b["ends"].strftime("%H:%M") == "20:30"


def test_overrun_is_flagged():
    b = time_budget(Timing(start=START, half_minutes=12), 6, True)
    assert not b["fits"] and b["overrun"] > 0


def test_no_final_and_other_sizes():
    fx = generate_fixtures([D, R, S], T, final_required=False)
    assert len(fx) == 6
    teams = list("ABCD")
    fx4 = generate_fixtures(teams, T, "double_round_robin_final")
    assert len([f for f in fx4 if f["match_stage"] == "league"]) == 12
    assert fixture_problems(fx4, teams) == []
    fx_single = generate_fixtures(teams, T, "single_round_robin_final")
    assert len([f for f in fx_single if f["match_stage"] == "league"]) == 6
    teams5 = list("ABCDE")
    fx5 = generate_fixtures(teams5, T, "single_round_robin_final")
    assert fixture_problems(fx5, teams5) == []
    pairs = {frozenset((f["home_team_id"], f["away_team_id"])) for f in fx5 if f["match_stage"] == "league"}
    assert len(pairs) == 10  # no duplicate pairing
