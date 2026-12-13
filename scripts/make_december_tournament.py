"""Generates database/december_tournament.sql: RESET all placeholder data and create the 'December Tournament'.
Uses the same roster parser + fixture generator as the app, so the schedule is identical to what 'Generate fixtures' makes."""
import sys, uuid
from datetime import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.fixtures import Timing, auto_buffer, generate_fixtures, time_budget  # noqa: E402
from services.roster import parse_roster  # noqa: E402
from services.timeutil import combine_ist, now_ist  # noqa: E402

ROSTER = """Team 1 - black
Rongeet
aishik
bhaswar
amandeep
hrittik
Yash

Team 2 - Red
Dimpy
Deepak
debu
abhigyan
kundan
roshan

Team 3 - blue
Soham
moitra
sata
neelabha
sanjiv friend gk
alimpan
"""
# Existing registry (as seeded) so names keep their original spelling.
REGISTRY = [(n, "GK" if n == "SANJIV GK" else None) for n in
            ["AISHIK", "HRITTIK", "Bhaswar", "Sanjeev 2nd friend", "DEEPAK", "DEBU", "YASH", "Kundan", "Roshan", "ABHIGYAN",
             "ALIMPAN", "MOITRA", "SANJIV GK", "sata", "Neelabha"]]
# Auction prices carried over for players who stay in the same team as before; moved/new players = 0 (price TBC).
PRICES = {"aishik": 30, "bhaswar": 35, "hrittik": 1, "debu": 36, "abhigyan": 7, "kundan": 66, "roshan": 7,
          "moitra": 65, "sata": 3, "neelabha": 3, "sanjiv gk": 1, "alimpan": 48}

q = lambda s: "'" + str(s).replace("'", "''") + "'"  # noqa: E731
reg = [{"id": n, "name": n, "preferred_position": p} for n, p in REGISTRY]
teams = parse_roster(ROSTER, reg)
date = now_ist().date()
timing = Timing(start=combine_ist(date, time(17, 0)), booking_minutes=210, half_minutes=11, halftime_minutes=1.5, break_minutes=3, buffer_minutes=0)
buffer = auto_buffer(timing, 6, True)
timing = Timing(**{**timing.__dict__, "buffer_minutes": buffer})
tb = time_budget(timing, 6, True)
assert tb["total"] == 210
sid = str(uuid.uuid4())
tids = [str(uuid.uuid4()) for _ in teams]
fx = generate_fixtures(tids, timing, "double_round_robin_final", True)

out = [f"""-- ======================================================================================
-- RESET + CREATE "December Tournament" ({date}).   *** DESTRUCTIVE: deletes ALL sessions, squads, matches, stats and
-- any player not in today's list. Intended for the one-off switch from placeholder data. Do not re-run once real results exist. ***
-- Prices: unchanged for players who stayed in the same team; moved/new players (Yash, Deepak, Amandeep, captains) = 0 (TBC).
-- Timing: 11 min halves, 1.5 min half-time, 3 min between matches, buffer {buffer:g} min => exactly 210 min. Kick-off 17:00 IST (edit in Admin if different).
-- ======================================================================================
begin;
delete from player_match_stats; delete from session_results; delete from matches; delete from squads; delete from teams; delete from sessions;"""]
names = [p["name"] for t in teams for p in t["players"]]
out.append("delete from players where lower(trim(name)) not in (" + ", ".join(q(n.lower()) for n in names) + ");")
out.append("insert into players (name, preferred_position) values " + ", ".join(
    f"({q(p['name'])}, {q(p['position']) if p['position'] else 'null'})" for t in teams for p in t["players"] if not p["matched"]) + " on conflict (lower(trim(name))) do nothing;")
out.append("update players set preferred_position = 'GK' where lower(name) = 'sanjiv gk';")
out.append(f"insert into sessions (id, name, session_date, venue, start_time, booking_duration, tournament_format, number_of_teams, half_duration, "
           f"halftime_duration, match_break_duration, buffer_duration, auction_budget, final_required, status) values "
           f"({q(sid)}, 'December Tournament', {q(date)}, 'TBC', '17:00', 210, 'double_round_robin_final', {len(teams)}, 11, 1.5, 3, {buffer:g}, 120, true, 'ongoing');")
for i, (t, tid) in enumerate(zip(teams, tids)):
    out.append(f"insert into teams (id, session_id, team_name, captain_name, captain_is_playing, primary_colour, secondary_colour, sort_order) values "
               f"({q(tid)}, {q(sid)}, {q(t['team_name'])}, {q(t['captain_name'])}, true, {q(t['primary_colour'])}, {q(t['secondary_colour'])}, {i});")
    for p in t["players"]:
        out.append(f"insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select {q(sid)}, {q(tid)}, id, "
                   f"{PRICES.get(p['name'].lower(), 0)}, {q(p['position']) if p['position'] else 'null'}, {str(p['is_captain']).lower()} from players where lower(trim(name)) = {q(p['name'].lower())};")
for f in fx:
    h = q(f["home_team_id"]) if f["home_team_id"] else "null"
    a = q(f["away_team_id"]) if f["away_team_id"] else "null"
    out.append(f"insert into matches (session_id, match_number, match_stage, home_team_id, away_team_id, scheduled_start, scheduled_end) values "
               f"({q(sid)}, {f['match_number']}, {q(f['match_stage'])}, {h}, {a}, {q(f['scheduled_start'].isoformat())}, {q(f['scheduled_end'].isoformat())});")
out.append("commit;")
(ROOT / "database" / "december_tournament.sql").write_text("\n".join(out) + "\n")
print(f"wrote december_tournament.sql  buffer={buffer:g}  matches={len(fx)}  ends={tb['ends'].strftime('%H:%M')}")
for f in fx:
    print(f["match_number"], f["match_stage"], f["scheduled_start"].strftime("%H:%M:%S"), "-", f["scheduled_end"].strftime("%H:%M:%S"))
