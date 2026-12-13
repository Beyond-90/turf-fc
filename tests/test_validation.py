from datetime import datetime

from services.fixtures import Timing
from services.timeutil import IST
from services.validation import validate_match_entry, validate_session_config

SQUAD = {"p1": "H", "p2": "H", "p3": "A"}


def entry(**kw):
    base = dict(home_team_id="H", away_team_id="A", status="full_time", home_score=2, away_score=1, stats=[], squad_by_player=SQUAD)
    base.update(kw)
    return validate_match_entry(**base)


def S(pid, tid, **kw):
    return {"player_id": pid, "team_id": tid, "goals": 0, "assists": 0, "yellow_cards": 0, "red_cards": 0, **kw}


def test_valid():
    assert entry(stats=[S("p1", "H", goals=2), S("p3", "A", goals=1)]) == []
    assert entry(stats=[S("p1", "H", goals=1)]) == []  # unattributed goal allowed


def test_goals_exceed_score():
    assert any("exceed" in e for e in entry(stats=[S("p1", "H", goals=2), S("p2", "H", goals=1)]))


def test_player_must_belong_to_squad_and_match():
    assert entry(stats=[S("p3", "H")])
    assert entry(stats=[S("p1", "X")])


def test_negative_and_duplicates():
    assert entry(stats=[S("p1", "H", goals=-1)])
    assert entry(stats=[S("p1", "H"), S("p1", "H")])
    assert entry(home_score=-1)


def test_scheduled_cannot_have_scores_and_zero_zero_is_valid():
    assert entry(status="scheduled")
    assert entry(status="full_time", home_score=0, away_score=0) == []
    assert entry(status="scheduled", home_score=None, away_score=None) == []


def test_clean_sheet_requires_no_goals_conceded():
    assert entry(stats=[S("p1", "H", clean_sheet=True)])
    assert entry(home_score=2, away_score=0, stats=[S("p1", "H", clean_sheet=True)]) == []


def test_penalties():
    assert entry(stage="final", home_score=1, away_score=1, home_pens=4, away_pens=3) == []
    assert entry(stage="final", home_score=2, away_score=1, home_pens=4, away_pens=3)
    assert entry(stage="league", home_score=1, away_score=1, home_pens=4, away_pens=3)
    assert entry(stage="final", home_score=1, away_score=1, home_pens=3, away_pens=3)


def test_session_config_warns_when_over_time():
    t = Timing(start=datetime(2026, 1, 1, 17, tzinfo=IST), booking_minutes=180)
    errs, warns = validate_session_config("x", [{"team_name": "A"}, {"team_name": "B"}, {"team_name": "C"}], t, 6, True, 120)
    assert not errs and warns
    errs, _ = validate_session_config("", [{"team_name": "A"}, {"team_name": "a"}], t, 2, True, 120)
    assert len(errs) == 2
