-- Re-allocate the draft "Matchday 1" squads (run in Supabase SQL editor; idempotent).
--   Team Rongeet (black): Rongeet(c), Aishik, Bhaswar, Amandeep, Hrittik, Yash
--   Team Dimpy   (red)  : Dimpy(c), Deepak, Debu, Abhigyan, Kundan, Roshan
--   Team Soham   (blue) : Soham(c), Moitra, Sata, Neelabha, Sanjiv GK, Alimpan
-- Prices: unchanged for players who stay in the same team; players who MOVED (Yash, Deepak) or are NEW (Amandeep, captains)
-- are set to 0 = "price TBC". Edit them in the app: More -> Auction & Squads -> Manage squads.
-- Fails safely (nothing changes) if the session is completed or already has recorded match stats for removed squad rows.

begin;
insert into players (name, preferred_position) values ('Amandeep', null), ('Dimpy', null), ('Rongeet', null), ('Soham', null)
on conflict (lower(trim(name))) do nothing;

update teams set primary_colour = '#111827', secondary_colour = '#F4F7F2', captain_name = 'Rongeet', captain_is_playing = true
 where session_id = '00000000-0000-4000-8000-000000000001' and team_name = 'Team Rongeet';
update teams set primary_colour = '#EF4444', secondary_colour = '#F4F7F2', captain_name = 'Dimpy', captain_is_playing = true
 where session_id = '00000000-0000-4000-8000-000000000001' and team_name = 'Team Dimpy';
update teams set primary_colour = '#3B82F6', secondary_colour = '#F4F7F2', captain_name = 'Soham', captain_is_playing = true
 where session_id = '00000000-0000-4000-8000-000000000001' and team_name = 'Team Soham';

delete from squads where session_id = '00000000-0000-4000-8000-000000000001';

insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain)
select '00000000-0000-4000-8000-000000000001', t.id, p.id, v.price,
       case when lower(p.name) = 'sanjiv gk' then 'GK' else p.preferred_position end, v.cap
from (values
  ('Team Rongeet','Rongeet',0,true), ('Team Rongeet','AISHIK',30,false), ('Team Rongeet','Bhaswar',35,false),
  ('Team Rongeet','Amandeep',0,false), ('Team Rongeet','HRITTIK',1,false), ('Team Rongeet','YASH',0,false),
  ('Team Dimpy','Dimpy',0,true), ('Team Dimpy','DEEPAK',0,false), ('Team Dimpy','DEBU',36,false),
  ('Team Dimpy','ABHIGYAN',7,false), ('Team Dimpy','Kundan',66,false), ('Team Dimpy','Roshan',7,false),
  ('Team Soham','Soham',0,true), ('Team Soham','MOITRA',65,false), ('Team Soham','sata',3,false),
  ('Team Soham','Neelabha',3,false), ('Team Soham','SANJIV GK',1,false), ('Team Soham','ALIMPAN',48,false)
) as v(team, player, price, cap)
join teams t on t.session_id = '00000000-0000-4000-8000-000000000001' and t.team_name = v.team
join players p on lower(trim(p.name)) = lower(trim(v.player));
commit;
