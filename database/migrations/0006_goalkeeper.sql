-- TURF FC — migration 0006: record which player kept goal in each match (one per team per match).
-- Clean sheets are then derived by the app when a recorded goalkeeper's team conceded 0 in a finished match.
alter table player_match_stats add column if not exists is_goalkeeper boolean not null default false;

create or replace function save_match_result(
  p_match_id uuid, p_expected_version int, p_status text,
  p_home_score int, p_away_score int, p_home_pens int, p_away_pens int, p_stats jsonb
) returns matches language plpgsql as $$
declare
  m matches; s sessions; st jsonb; pid uuid; tid uuid;
  g int; a int; yc int; rc int; cs boolean; dism boolean;
  home_goals int := 0; away_goals int := 0; winner uuid;
  seen uuid[] := '{}'; gk_teams uuid[] := '{}';
begin
  if not is_admin() then raise exception 'Not authorised' using errcode = '42501'; end if;
  select * into m from matches where id = p_match_id for update;
  if not found then raise exception 'Match not found'; end if;
  if m.version <> p_expected_version then
    raise exception 'CONFLICT: this match was changed by someone else (now version %). Reload and try again.', m.version;
  end if;
  select * into s from sessions where id = m.session_id;
  if s.status = 'completed' then raise exception 'Session is completed and read-only. Reopen it to make corrections.'; end if;
  if p_status not in ('scheduled','live','half_time','full_time','cancelled') then raise exception 'Invalid status %', p_status; end if;
  if m.home_team_id is null or m.away_team_id is null then raise exception 'Teams for this match are not decided yet'; end if;

  if p_status in ('scheduled','cancelled') then
    if p_home_score is not null or p_away_score is not null or jsonb_array_length(coalesce(p_stats,'[]')) > 0 then
      raise exception 'A % match cannot have a score or player statistics', p_status;
    end if;
  else
    if p_home_score is null or p_away_score is null then raise exception 'Both scores are required'; end if;
    if p_home_score < 0 or p_away_score < 0 then raise exception 'Scores cannot be negative'; end if;
  end if;

  if p_home_pens is not null or p_away_pens is not null then
    if m.match_stage <> 'final' then raise exception 'Penalty shootouts only apply to the final'; end if;
    if p_home_pens is null or p_away_pens is null or p_home_pens < 0 or p_away_pens < 0 then raise exception 'Both penalty scores are required (non-negative)'; end if;
    if p_status <> 'full_time' or p_home_score <> p_away_score then raise exception 'Penalties only apply to a drawn, full-time final'; end if;
    if p_home_pens = p_away_pens then raise exception 'A penalty shootout cannot end level'; end if;
  end if;

  -- validate stats
  for st in select * from jsonb_array_elements(coalesce(p_stats, '[]'::jsonb)) loop
    pid := (st->>'player_id')::uuid; tid := (st->>'team_id')::uuid;
    if pid = any(seen) then raise exception 'Duplicate player in statistics payload'; end if;
    seen := seen || pid;
    if tid not in (m.home_team_id, m.away_team_id) then raise exception 'Player is not in a participating team'; end if;
    g := coalesce((st->>'goals')::int, 0); a := coalesce((st->>'assists')::int, 0);
    yc := coalesce((st->>'yellow_cards')::int, 0); rc := coalesce((st->>'red_cards')::int, 0);
    if g < 0 or a < 0 or yc < 0 or rc < 0 then raise exception 'Statistics must be non-negative'; end if;
    cs := nullif(st->>'clean_sheet','')::boolean;
    if cs is true and ((tid = m.home_team_id and p_away_score > 0) or (tid = m.away_team_id and p_home_score > 0)) then
      raise exception 'A clean sheet cannot be recorded when the team conceded';
    end if;
    if tid = m.home_team_id then home_goals := home_goals + g; else away_goals := away_goals + g; end if;
    if coalesce((st->>'is_goalkeeper')::boolean, false) then
      if tid = any(gk_teams) then raise exception 'Only one goalkeeper per team per match'; end if;
      gk_teams := gk_teams || tid;
    end if;
  end loop;
  if home_goals > coalesce(p_home_score, 0) or away_goals > coalesce(p_away_score, 0) then
    raise exception 'Individual goals (% / %) exceed the team score (% / %)', home_goals, away_goals, p_home_score, p_away_score;
  end if;

  -- replace the stats set (no duplicates possible: unique(match_id, player_id))
  delete from player_match_stats where match_id = p_match_id and not (player_id = any(seen));
  update player_match_stats set is_goalkeeper = false where match_id = p_match_id;
  for st in select * from jsonb_array_elements(coalesce(p_stats, '[]'::jsonb)) loop
    rc := coalesce((st->>'red_cards')::int, 0);
    dism := coalesce((st->>'dismissed')::boolean, false) or rc > 0;
    insert into player_match_stats (match_id, session_id, player_id, team_id, appeared, goals, assists, yellow_cards, red_cards, dismissed, clean_sheet, is_goalkeeper)
    values (p_match_id, m.session_id, (st->>'player_id')::uuid, (st->>'team_id')::uuid, true,
            coalesce((st->>'goals')::int,0), coalesce((st->>'assists')::int,0), coalesce((st->>'yellow_cards')::int,0), rc,
            dism, nullif(st->>'clean_sheet','')::boolean, coalesce((st->>'is_goalkeeper')::boolean, false))
    on conflict (match_id, player_id) do update set
      team_id = excluded.team_id, appeared = true, goals = excluded.goals, assists = excluded.assists,
      yellow_cards = excluded.yellow_cards, red_cards = excluded.red_cards, dismissed = excluded.dismissed,
      clean_sheet = excluded.clean_sheet, is_goalkeeper = excluded.is_goalkeeper;
  end loop;

  if p_status = 'full_time' then
    if p_home_score > p_away_score then winner := m.home_team_id;
    elsif p_away_score > p_home_score then winner := m.away_team_id;
    elsif p_home_pens is not null then winner := case when p_home_pens > p_away_pens then m.home_team_id else m.away_team_id end;
    else winner := null; end if;
  end if;

  update matches set status = p_status, home_score = p_home_score, away_score = p_away_score,
         home_penalty_score = p_home_pens, away_penalty_score = p_away_pens, winner_team_id = winner
   where id = p_match_id returning * into m;
  return m;
end $$;

revoke execute on function save_match_result(uuid,int,text,int,int,int,int,jsonb) from public, anon;
grant execute on function save_match_result(uuid,int,text,int,int,int,int,jsonb) to authenticated;
