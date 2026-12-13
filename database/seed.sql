-- TURF FC — initial seed (idempotent: safe to run many times). Run AFTER the migrations.
-- Creates the player registry and ONE draft session with the three auction squads. No scores, no fixtures, no history.
-- Team captains are recorded by name only (captain_is_playing = false). Edit in Admin → Sessions / Auction & Squads.

insert into players (name, preferred_position) values
  ('AISHIK', null), ('HRITTIK', null), ('Bhaswar', null), ('Sanjeev 2nd friend', null), ('DEEPAK', null),
  ('DEBU', null), ('YASH', null), ('Kundan', null), ('Roshan', null), ('ABHIGYAN', null),
  ('ALIMPAN', null), ('MOITRA', null), ('SANJIV GK', 'GK'), ('sata', null), ('Neelabha', null)
on conflict (lower(trim(name))) do nothing;

insert into sessions (id, name, session_date, venue, start_time, status)
values ('00000000-0000-4000-8000-000000000001', 'Matchday 1 (Draft)', current_date, 'TBC', '17:00', 'draft')
on conflict (id) do nothing;

insert into teams (session_id, team_name, captain_name, primary_colour, secondary_colour, sort_order) values
  ('00000000-0000-4000-8000-000000000001', 'Team Dimpy',   'Dimpy',   '#3B82F6', '#F4F7F2', 0),
  ('00000000-0000-4000-8000-000000000001', 'Team Rongeet', 'Rongeet', '#EF4444', '#F4F7F2', 1),
  ('00000000-0000-4000-8000-000000000001', 'Team Soham',   'Soham',   '#F5C451', '#090F0C', 2)
on conflict (session_id, team_name) do nothing;

insert into squads (session_id, team_id, player_id, auction_price, assigned_position)
select '00000000-0000-4000-8000-000000000001', t.id, p.id, v.price, p.preferred_position
from (values
  ('Team Rongeet','AISHIK',30), ('Team Rongeet','HRITTIK',1), ('Team Rongeet','Bhaswar',35),
  ('Team Rongeet','Sanjeev 2nd friend',35), ('Team Rongeet','DEEPAK',19),
  ('Team Dimpy','DEBU',36), ('Team Dimpy','YASH',3), ('Team Dimpy','Kundan',66),
  ('Team Dimpy','Roshan',7), ('Team Dimpy','ABHIGYAN',7),
  ('Team Soham','ALIMPAN',48), ('Team Soham','MOITRA',65), ('Team Soham','SANJIV GK',1),
  ('Team Soham','sata',3), ('Team Soham','Neelabha',3)
) as v(team, player, price)
join teams t on t.session_id = '00000000-0000-4000-8000-000000000001' and t.team_name = v.team
join players p on lower(trim(p.name)) = lower(trim(v.player))
where not exists (select 1 from squads q where q.session_id = '00000000-0000-4000-8000-000000000001' and q.player_id = p.id);
-- (NOT EXISTS rather than ON CONFLICT: BEFORE-INSERT validation triggers fire even when a conflict would skip the row.)
