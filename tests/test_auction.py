from services.auction import team_budget, unallocated_pool, validate_allocation

SID = "s1"
SQ = [{"id": f"q{p}", "session_id": SID, "team_id": "R", "player_id": p, "auction_price": x}
      for p, x in [("a", 30), ("b", 1), ("c", 35), ("d", 35), ("e", 19)]]
SQ += [{"id": "2", "session_id": SID, "team_id": "D", "player_id": "z", "auction_price": 66}]


def test_budget_math_matches_brief():
    b = team_budget(SQ, "R", 120)
    assert (b["spent"], b["remaining"], b["players"], b["pct"]) == (120, 0, 5, 100.0) and not b["over"]


def test_over_budget_and_duplicate_player_blocked():
    errs = validate_allocation(SQ, SID, "new", "R", 1, 120)
    assert any("Over budget" in e for e in errs)
    assert validate_allocation(SQ, SID, "new", "D", 54, 120) == []
    assert any("already" in e for e in validate_allocation(SQ, SID, "a", "D", 1, 120))
    assert validate_allocation(SQ, SID, "a", "R", 30, 120, editing_squad_id="qa") == []
    assert validate_allocation(SQ, SID, "a", "R", 31, 120, editing_squad_id="qa")  # +1 over budget


def test_invalid_price():
    assert validate_allocation(SQ, SID, "n", "D", -5, 120)
    assert validate_allocation(SQ, SID, "n", "D", 2.5, 120)


def test_unallocated_pool():
    players = [{"id": i, "is_active": True} for i in "abz!"] + [{"id": "off", "is_active": False}]
    pool = unallocated_pool(players, SQ, SID)
    assert [p["id"] for p in pool] == ["!"]
