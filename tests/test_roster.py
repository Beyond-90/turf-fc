from services.fixtures import Timing, auto_buffer, generate_fixtures, time_budget
from services.roster import parse_roster, roster_problems
from services.timeutil import IST
from datetime import datetime

REG = [{"id": str(i), "name": n, "preferred_position": pos} for i, (n, pos) in enumerate(
    [("AISHIK", None), ("HRITTIK", None), ("Bhaswar", None), ("DEEPAK", None), ("DEBU", None), ("YASH", None), ("Kundan", None),
     ("Roshan", None), ("ABHIGYAN", None), ("ALIMPAN", None), ("MOITRA", None), ("SANJIV GK", "GK"), ("sata", None), ("Neelabha", None),
     ("Sanjeev 2nd friend", None)])]

TEXT = """Team 1 -black
Rongeet
aishik
bhaswar
amandeep
hrittik
Yash

Team 2- Red
Dimpy
Deepak
debu
abhigyan
kundan 
roshan

Team 3- blue
Soham
moitra
sata
neelabha
sanjiv friend gk
alimpan
"""


def test_parses_the_real_list():
    t = parse_roster(TEXT, REG)
    assert [x["team_name"] for x in t] == ["Team Rongeet", "Team Dimpy", "Team Soham"]
    assert [x["primary_colour"] for x in t] == ["#111827", "#EF4444", "#3B82F6"]
    assert [len(x["players"]) for x in t] == [6, 6, 6]
    assert all(x["players"][0]["is_captain"] and x["captain_is_playing"] for x in t)
    by = {p["name"]: p for x in t for p in x["players"]}
    assert by["AISHIK"]["matched"] and by["DEEPAK"]["matched"] and by["Kundan"]["matched"]   # case-insensitive
    assert not by["Amandeep"]["matched"] and not by["Rongeet"]["matched"]                   # genuinely new
    assert by["SANJIV GK"]["player_id"] == REG[11]["id"] and by["SANJIV GK"]["position"] == "GK"   # "sanjiv friend gk"
    assert roster_problems(t) == []


def test_problems():
    assert roster_problems(parse_roster("Team A - red\nx\ny", REG))                      # one team only
    dup = parse_roster("Team 1\nAlpha\nBob\n\nTeam 2\nBeta\nbob", REG)
    assert any("both" in e for e in roster_problems(dup))


def test_december_timing_fills_210_with_fractional_minutes():
    t = Timing(start=datetime(2026, 12, 13, 17, 0, tzinfo=IST), booking_minutes=210, half_minutes=11, halftime_minutes=1.5, break_minutes=3, buffer_minutes=0)
    buf = auto_buffer(t, 6, True)
    assert buf == 27.5
    full = Timing(start=t.start, booking_minutes=210, half_minutes=11, halftime_minutes=1.5, break_minutes=3, buffer_minutes=buf)
    b = time_budget(full, 6, True)
    assert b["total"] == 210 and b["fits"] and b["ends"].strftime("%H:%M") == "20:30"
    fx = generate_fixtures(["a", "b", "c"], full)
    assert fx[1]["scheduled_start"].strftime("%H:%M:%S") == "17:26:30"     # 23.5 + 3 min stride
    assert fx[-1]["scheduled_end"].strftime("%H:%M:%S") == "20:02:30"      # last match ends before the buffer
    assert len(generate_fixtures(list("abc"), full, "triple_round_robin_final")) == 10


def test_optional_prices_in_the_list():
    t = parse_roster("Team 1 - red\nAnna\nKundan 66\nDEBU - 36\nroshan (7)\nSanjeev 2nd friend", REG)
    got = {p["name"]: p["price"] for p in t[0]["players"]}
    assert got == {"Anna": 0, "Kundan": 66, "DEBU": 36, "Roshan": 7, "Sanjeev 2nd friend": 0}
