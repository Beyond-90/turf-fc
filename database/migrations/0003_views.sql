-- TURF FC — migration 0003: derived statistics (views). Nothing here is independently editable.
-- Only matches with status 'full_time' count. Unplayed matches (NULL scores) never count as draws.

-- Views are dropped and recreated (not CREATE OR REPLACE) so this file stays re-runnable after later migrations add columns to the
-- tables they select from (s.* would otherwise change column order and Postgres refuses to replace the view).
drop view if exists v_player_career_stats;
drop view if exists v_completed_player_stats;
drop view if exists v_league_table;

create view v_completed_player_stats with (security_invoker = true) as
select s.*, m.match_stage, m.winner_team_id, m.home_team_id, m.away_team_id, m.home_score, m.away_score,
       m.scheduled_start, t.team_name, ss.session_date, ss.name as session_name
from player_match_stats s
join matches m on m.id = s.match_id and m.status = 'full_time'
join sessions ss on ss.id = s.session_id
join teams t on t.id = s.team_id
where s.appeared;

create view v_player_career_stats with (security_invoker = true) as
select p.id as player_id, p.name, p.nickname, p.preferred_position,
       count(c.id)                                         as appearances,
       coalesce(sum(c.goals), 0)                           as goals,
       coalesce(sum(c.assists), 0)                         as assists,
       coalesce(sum(c.yellow_cards), 0)                    as yellow_cards,
       coalesce(sum(c.red_cards), 0)                       as red_cards,
       count(*) filter (where c.clean_sheet is true)       as clean_sheets,
       count(*) filter (where c.winner_team_id = c.team_id) as wins,
       (select count(*) from session_results r join squads q on q.team_id = r.champion_team_id and q.player_id = p.id) as tournament_wins,
       (select max(auction_price) from squads q where q.player_id = p.id) as highest_auction_price,
       (select round(avg(auction_price), 2) from squads q where q.player_id = p.id) as average_auction_price
from players p
left join v_completed_player_stats c on c.player_id = p.id
group by p.id;

-- Raw league table (points, GD, GF). Head-to-head / admin tie-break ordering is applied in services/tournament.py.
create view v_league_table with (security_invoker = true) as
with r as (
  select session_id, home_team_id as team_id, home_score as gf, away_score as ga from matches
   where match_stage = 'league' and status = 'full_time'
  union all
  select session_id, away_team_id, away_score, home_score from matches
   where match_stage = 'league' and status = 'full_time'
)
select t.session_id, t.id as team_id, t.team_name,
       count(r.team_id)                                    as played,
       count(*) filter (where r.gf > r.ga)                 as won,
       count(*) filter (where r.gf = r.ga)                 as drawn,
       count(*) filter (where r.gf < r.ga)                 as lost,
       coalesce(sum(r.gf), 0)                              as goals_for,
       coalesce(sum(r.ga), 0)                              as goals_against,
       coalesce(sum(r.gf - r.ga), 0)                       as goal_difference,
       count(*) filter (where r.gf > r.ga) * 3 + count(*) filter (where r.gf = r.ga) as points
from teams t left join r on r.team_id = t.id and r.session_id = t.session_id
group by t.session_id, t.id, t.team_name;

grant select on v_completed_player_stats, v_player_career_stats, v_league_table to anon, authenticated;
