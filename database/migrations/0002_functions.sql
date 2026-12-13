-- TURF FC — migration 0002: triggers and RPC functions
-- All RPCs are SECURITY INVOKER and check is_admin() themselves; RLS applies on top.

create or replace function is_admin() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.admins where user_id = auth.uid());
$$;

-- ---------- generic audit trigger ----------
create or replace function audit_row() returns trigger
language plpgsql security definer set search_path = public as $$
declare
  rec jsonb;
  claims jsonb := coalesce(nullif(current_setting('request.jwt.claims', true), ''), '{}')::jsonb;
begin
  rec := to_jsonb(case when tg_op = 'DELETE' then old else new end);
  insert into audit_logs (administrator_id, administrator_email, action, table_name, affected_record, previous_value, updated_value)
  values (auth.uid(), claims->>'email', tg_op, tg_table_name,
          coalesce(rec->>'id', rec->>'session_id', rec->>'key'),
          case when tg_op in ('UPDATE','DELETE') then to_jsonb(old) end,
          case when tg_op in ('INSERT','UPDATE') then to_jsonb(new) end);
  return null;
end $$;

do $$
declare t text;
begin
  foreach t in array array['players','sessions','teams','squads','matches','player_match_stats','session_results','app_settings','admins'] loop
    execute format('drop trigger if exists audit_%1$s on %1$I', t);
    execute format('create trigger audit_%1$s after insert or update or delete on %1$I for each row execute function audit_row()', t);
  end loop;
end $$;

-- ---------- updated_at ----------
create or replace function touch_updated_at() returns trigger language plpgsql as $$
begin new.updated_at := now(); return new; end $$;
drop trigger if exists sessions_touch on sessions;
create trigger sessions_touch before update on sessions for each row execute function touch_updated_at();
drop trigger if exists pms_touch on player_match_stats;
create trigger pms_touch before update on player_match_stats for each row execute function touch_updated_at();

-- ---------- matches: version bump + timer timestamps ----------
create or replace function matches_before_update() returns trigger language plpgsql as $$
begin
  new.version := old.version + 1;
  new.updated_at := now();
  if new.status is distinct from old.status then
    if new.status = 'scheduled' then
      new.actual_start := null; new.actual_end := null; new.halftime_start := null; new.second_half_start := null;
    elsif new.status = 'live' then
      if old.status = 'half_time' then new.second_half_start := coalesce(new.second_half_start, now());
      else new.actual_start := coalesce(new.actual_start, now()); end if;
      new.actual_end := null;
    elsif new.status = 'half_time' then
      new.actual_start := coalesce(new.actual_start, now());
      new.halftime_start := coalesce(new.halftime_start, now());
    elsif new.status = 'full_time' then
      new.actual_start := coalesce(new.actual_start, now());
      new.actual_end := coalesce(new.actual_end, now());
    end if;
  end if;
  return new;
end $$;
drop trigger if exists matches_bu on matches;
create trigger matches_bu before update on matches for each row execute function matches_before_update();

-- ---------- stats: team must be one of the two teams in the match ----------
create or replace function pms_validate() returns trigger language plpgsql as $$
declare m matches;
begin
  select * into m from matches where id = new.match_id;
  if new.team_id is distinct from m.home_team_id and new.team_id is distinct from m.away_team_id then
    raise exception 'Player stats team does not belong to this match';
  end if;
  return new;
end $$;
drop trigger if exists pms_validate_trg on player_match_stats;
create trigger pms_validate_trg before insert or update on player_match_stats for each row execute function pms_validate();

-- ---------- squads: budget + completed-session protection ----------
create or replace function squads_validate() returns trigger language plpgsql as $$
declare s sessions; spent int; sid uuid := coalesce(new.session_id, old.session_id);
begin
  select * into s from sessions where id = sid;
  if s.status = 'completed' then
    raise exception 'Session "%" is completed and read-only. Reopen it to change squads.', s.name;
  end if;
  if tg_op <> 'DELETE' then
    select coalesce(sum(auction_price), 0) into spent from squads
      where team_id = new.team_id and id is distinct from new.id;
    if spent + new.auction_price > s.auction_budget then
      raise exception 'Budget exceeded: team would spend % of % credits', spent + new.auction_price, s.auction_budget;
    end if;
    return new;
  end if;
  return old;
end $$;
drop trigger if exists squads_validate_trg on squads;
create trigger squads_validate_trg before insert or update or delete on squads for each row execute function squads_validate();

-- ---------- RPC: create session + teams atomically ----------
create or replace function create_session_with_teams(p_session jsonb, p_teams jsonb) returns uuid
language plpgsql as $$
declare sid uuid; t jsonb; i int := 0;
begin
  if not is_admin() then raise exception 'Not authorised' using errcode = '42501'; end if;
  insert into sessions (name, session_date, venue, start_time, booking_duration, tournament_format, number_of_teams,
                        half_duration, halftime_duration, match_break_duration, buffer_duration, auction_budget,
                        final_required, status)
  values (p_session->>'name', (p_session->>'session_date')::date, coalesce(p_session->>'venue',''),
          coalesce((p_session->>'start_time')::time, '17:00'), coalesce((p_session->>'booking_duration')::int, 210),
          coalesce(p_session->>'tournament_format','double_round_robin_final'),
          jsonb_array_length(p_teams),
          coalesce((p_session->>'half_duration')::int, 10), coalesce((p_session->>'halftime_duration')::int, 5),
          coalesce((p_session->>'match_break_duration')::int, 5), coalesce((p_session->>'buffer_duration')::int, 5),
          coalesce((p_session->>'auction_budget')::int, 120), coalesce((p_session->>'final_required')::boolean, true),
          coalesce(p_session->>'status','draft'))
  returning id into sid;
  for t in select * from jsonb_array_elements(p_teams) loop
    insert into teams (session_id, team_name, captain_name, captain_is_playing, primary_colour, secondary_colour, sort_order)
    values (sid, t->>'team_name', t->>'captain_name', coalesce((t->>'captain_is_playing')::boolean, false),
            coalesce(t->>'primary_colour', '#C5F43D'), coalesce(t->>'secondary_colour', '#090F0C'), i);
    i := i + 1;
  end loop;
  return sid;
end $$;

-- ---------- RPC: duplicate a session as a template (no scores / stats / fixtures) ----------
create or replace function duplicate_session(p_source uuid, p_name text, p_date date, p_copy_squads boolean default false)
returns uuid language plpgsql as $$
declare s sessions; sid uuid; t teams; newt uuid;
begin
  if not is_admin() then raise exception 'Not authorised' using errcode = '42501'; end if;
  select * into s from sessions where id = p_source;
  if not found then raise exception 'Source session not found'; end if;
  insert into sessions (name, session_date, venue, start_time, booking_duration, tournament_format, number_of_teams,
                        half_duration, halftime_duration, match_break_duration, buffer_duration, auction_budget, final_required, status)
  values (p_name, p_date, s.venue, s.start_time, s.booking_duration, s.tournament_format, s.number_of_teams,
          s.half_duration, s.halftime_duration, s.match_break_duration, s.buffer_duration, s.auction_budget, s.final_required, 'draft')
  returning id into sid;
  for t in select * from teams where session_id = p_source order by sort_order loop
    insert into teams (session_id, team_name, captain_id, captain_name, captain_is_playing, primary_colour, secondary_colour, crest_configuration, sort_order)
    values (sid, t.team_name, t.captain_id, t.captain_name, t.captain_is_playing, t.primary_colour, t.secondary_colour, t.crest_configuration, t.sort_order)
    returning id into newt;
    if p_copy_squads then
      insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain)
      select sid, newt, player_id, auction_price, assigned_position, is_captain from squads where team_id = t.id;
    end if;
  end loop;
  return sid;
end $$;

-- ---------- RPC: replace unplayed fixtures ----------
create or replace function replace_fixtures(p_session uuid, p_matches jsonb) returns int
language plpgsql as $$
declare m jsonb; n int := 0;
begin
  if not is_admin() then raise exception 'Not authorised' using errcode = '42501'; end if;
  if exists (select 1 from sessions where id = p_session and status = 'completed') then
    raise exception 'Session is completed and read-only';
  end if;
  if exists (select 1 from matches where session_id = p_session and (status <> 'scheduled' or home_score is not null)) then
    raise exception 'Fixtures already have results; they cannot be regenerated';
  end if;
  if exists (select 1 from player_match_stats where session_id = p_session) then
    raise exception 'Fixtures already have player statistics; they cannot be regenerated';
  end if;
  delete from matches where session_id = p_session;
  for m in select * from jsonb_array_elements(p_matches) loop
    insert into matches (session_id, match_number, match_stage, home_team_id, away_team_id, scheduled_start, scheduled_end)
    values (p_session, (m->>'match_number')::int, m->>'match_stage',
            nullif(m->>'home_team_id','')::uuid, nullif(m->>'away_team_id','')::uuid,
            (m->>'scheduled_start')::timestamptz, (m->>'scheduled_end')::timestamptz);
    n := n + 1;
  end loop;
  return n;
end $$;

-- ---------- RPC: save a match result + player stats atomically with optimistic locking ----------
create or replace function save_match_result(
  p_match_id uuid, p_expected_version int, p_status text,
  p_home_score int, p_away_score int, p_home_pens int, p_away_pens int, p_stats jsonb
) returns matches language plpgsql as $$
declare
  m matches; s sessions; st jsonb; pid uuid; tid uuid;
  g int; a int; yc int; rc int; cs boolean; dism boolean;
  home_goals int := 0; away_goals int := 0; winner uuid;
  seen uuid[] := '{}';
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
  end loop;
  if home_goals > coalesce(p_home_score, 0) or away_goals > coalesce(p_away_score, 0) then
    raise exception 'Individual goals (% / %) exceed the team score (% / %)', home_goals, away_goals, p_home_score, p_away_score;
  end if;

  -- replace the stats set (no duplicates possible: unique(match_id, player_id))
  delete from player_match_stats where match_id = p_match_id and not (player_id = any(seen));
  for st in select * from jsonb_array_elements(coalesce(p_stats, '[]'::jsonb)) loop
    rc := coalesce((st->>'red_cards')::int, 0);
    dism := coalesce((st->>'dismissed')::boolean, false) or rc > 0;
    insert into player_match_stats (match_id, session_id, player_id, team_id, appeared, goals, assists, yellow_cards, red_cards, dismissed, clean_sheet)
    values (p_match_id, m.session_id, (st->>'player_id')::uuid, (st->>'team_id')::uuid, true,
            coalesce((st->>'goals')::int,0), coalesce((st->>'assists')::int,0), coalesce((st->>'yellow_cards')::int,0), rc,
            dism, nullif(st->>'clean_sheet','')::boolean)
    on conflict (match_id, player_id) do update set
      team_id = excluded.team_id, appeared = true, goals = excluded.goals, assists = excluded.assists,
      yellow_cards = excluded.yellow_cards, red_cards = excluded.red_cards, dismissed = excluded.dismissed,
      clean_sheet = excluded.clean_sheet;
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

-- ---------- RPC: timer / status only ----------
create or replace function set_match_status(p_match_id uuid, p_expected_version int, p_status text) returns matches
language plpgsql as $$
declare m matches;
begin
  if not is_admin() then raise exception 'Not authorised' using errcode = '42501'; end if;
  select * into m from matches where id = p_match_id for update;
  if not found then raise exception 'Match not found'; end if;
  if m.version <> p_expected_version then
    raise exception 'CONFLICT: this match was changed by someone else (now version %). Reload and try again.', m.version;
  end if;
  if exists (select 1 from sessions where id = m.session_id and status = 'completed') then
    raise exception 'Session is completed and read-only';
  end if;
  if p_status in ('live','half_time') and m.home_score is null then
    update matches set home_score = 0, away_score = 0, status = p_status where id = p_match_id returning * into m;
  elsif p_status = 'full_time' then
    raise exception 'Use the score entry screen to finish a match';
  elsif p_status = 'scheduled' and (m.home_score is not null) then
    raise exception 'Clear the result in score entry before resetting to scheduled';
  else
    update matches set status = p_status where id = p_match_id returning * into m;
  end if;
  return m;
end $$;

-- ---------- RPC: set the final's teams (optionally resetting an existing final result) ----------
create or replace function set_final_teams(p_session uuid, p_home uuid, p_away uuid, p_reset boolean default false)
returns matches language plpgsql as $$
declare m matches; played boolean;
begin
  if not is_admin() then raise exception 'Not authorised' using errcode = '42501'; end if;
  if exists (select 1 from sessions where id = p_session and status = 'completed') then
    raise exception 'Session is completed and read-only';
  end if;
  select * into m from matches where session_id = p_session and match_stage = 'final' for update;
  if not found then raise exception 'This session has no final fixture'; end if;
  played := m.status <> 'scheduled' or m.home_score is not null
            or exists (select 1 from player_match_stats where match_id = m.id);
  if played and not p_reset then
    raise exception 'The final already has a result/statistics. Confirm the reset to change finalists.';
  end if;
  if played then
    delete from player_match_stats where match_id = m.id;
    update matches set status = 'scheduled', home_score = null, away_score = null,
           home_penalty_score = null, away_penalty_score = null, winner_team_id = null where id = m.id;
  end if;
  update matches set home_team_id = p_home, away_team_id = p_away where id = m.id returning * into m;
  return m;
end $$;

-- ---------- RPC: complete / reopen a session ----------
create or replace function complete_session(p_session uuid, p_champion uuid, p_runner_up uuid) returns void
language plpgsql as $$
declare s sessions; f matches;
begin
  if not is_admin() then raise exception 'Not authorised' using errcode = '42501'; end if;
  select * into s from sessions where id = p_session for update;
  if not found then raise exception 'Session not found'; end if;
  if exists (select 1 from matches where session_id = p_session and status not in ('full_time','cancelled')) then
    raise exception 'All matches must be finished (or cancelled) before completing the session';
  end if;
  if s.final_required then
    select * into f from matches where session_id = p_session and match_stage = 'final';
    if not found or f.status <> 'full_time' or f.winner_team_id is null then
      raise exception 'The final must be finished with a winner before completing the session';
    end if;
    if f.winner_team_id <> p_champion then raise exception 'Champion does not match the final winner'; end if;
  end if;
  insert into session_results (session_id, champion_team_id, runner_up_team_id)
  values (p_session, p_champion, p_runner_up)
  on conflict (session_id) do update set champion_team_id = excluded.champion_team_id,
        runner_up_team_id = excluded.runner_up_team_id, completed_at = now();
  update sessions set status = 'completed' where id = p_session;
end $$;

create or replace function reopen_session(p_session uuid) returns void
language plpgsql as $$
begin
  if not is_admin() then raise exception 'Not authorised' using errcode = '42501'; end if;
  delete from session_results where session_id = p_session;
  update sessions set status = 'ongoing' where id = p_session;
end $$;
