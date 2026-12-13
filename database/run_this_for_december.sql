-- ===== 0001_schema.sql =====
-- TURF FC — migration 0001: core schema
-- Run migrations in order in the Supabase SQL editor (or via psql). Safe to run once; later changes go in new files.

create table if not exists players (
  id                 uuid primary key default gen_random_uuid(),
  name               text not null check (length(trim(name)) > 0),
  nickname           text,
  preferred_position text check (preferred_position in ('GK','DEF','MID','FWD')),
  jersey_number      int  check (jersey_number between 0 and 99),
  profile_image_url  text,
  is_active          boolean not null default true,
  created_at         timestamptz not null default now()
);
create unique index if not exists players_name_uq on players (lower(trim(name)));

create table if not exists sessions (
  id                  uuid primary key default gen_random_uuid(),
  name                text not null check (length(trim(name)) > 0),
  session_date        date not null,
  venue               text not null default '',
  start_time          time not null default '17:00',
  booking_duration    int  not null default 210 check (booking_duration > 0),
  tournament_format   text not null default 'double_round_robin_final',
  number_of_teams     int  not null default 3 check (number_of_teams between 2 and 8),
  half_duration       int  not null default 10 check (half_duration > 0),
  halftime_duration   int  not null default 5  check (halftime_duration >= 0),
  match_break_duration int not null default 5  check (match_break_duration >= 0),
  buffer_duration     int  not null default 5  check (buffer_duration >= 0),
  auction_budget      int  not null default 120 check (auction_budget >= 0),
  final_required      boolean not null default true,
  status              text not null default 'draft'
                      check (status in ('draft','upcoming','ongoing','completed','cancelled')),
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);
create index if not exists sessions_date_idx on sessions (session_date);

create table if not exists teams (
  id               uuid primary key default gen_random_uuid(),
  session_id       uuid not null references sessions(id) on delete cascade,
  team_name        text not null check (length(trim(team_name)) > 0),
  captain_id       uuid references players(id) on delete set null,
  captain_name     text,
  captain_is_playing boolean not null default false,
  primary_colour   text not null default '#C5F43D' check (primary_colour ~ '^#[0-9A-Fa-f]{6}$'),
  secondary_colour text not null default '#090F0C' check (secondary_colour ~ '^#[0-9A-Fa-f]{6}$'),
  crest_configuration jsonb not null default '{}'::jsonb,
  sort_order       int not null default 0,
  tiebreak_rank    int check (tiebreak_rank > 0),   -- admin-confirmed tie-break decision (1 = best)
  unique (session_id, team_name),
  unique (id, session_id)
);
create index if not exists teams_session_idx on teams (session_id);

create table if not exists squads (
  id               uuid primary key default gen_random_uuid(),
  session_id       uuid not null,
  team_id          uuid not null,
  player_id        uuid not null references players(id) on delete restrict,
  auction_price    int  not null default 0 check (auction_price >= 0),
  assigned_position text check (assigned_position in ('GK','DEF','MID','FWD')),
  is_captain       boolean not null default false,
  foreign key (team_id, session_id) references teams(id, session_id) on delete cascade,
  unique (session_id, player_id),                  -- a player is on ONE team per session
  unique (session_id, player_id, team_id)          -- FK target for player_match_stats
);
create index if not exists squads_team_idx on squads (team_id);
create index if not exists squads_player_idx on squads (player_id);

create table if not exists matches (
  id               uuid primary key default gen_random_uuid(),
  session_id       uuid not null,
  match_number     int  not null check (match_number > 0),
  match_stage      text not null default 'league' check (match_stage in ('league','final')),
  home_team_id     uuid,
  away_team_id     uuid,
  scheduled_start  timestamptz,
  scheduled_end    timestamptz,
  actual_start     timestamptz,
  actual_end       timestamptz,
  halftime_start   timestamptz,
  second_half_start timestamptz,
  home_score       int check (home_score >= 0),    -- NULL = not played (distinct from a 0-0 draw)
  away_score       int check (away_score >= 0),
  home_penalty_score int check (home_penalty_score >= 0),
  away_penalty_score int check (away_penalty_score >= 0),
  status           text not null default 'scheduled'
                   check (status in ('scheduled','live','half_time','full_time','cancelled')),
  winner_team_id   uuid,
  version          int not null default 1,
  updated_at       timestamptz not null default now(),
  foreign key (session_id) references sessions(id) on delete cascade,
  foreign key (home_team_id, session_id) references teams(id, session_id),
  foreign key (away_team_id, session_id) references teams(id, session_id),
  foreign key (winner_team_id, session_id) references teams(id, session_id),
  unique (session_id, match_number),
  unique (id, session_id),
  check (home_team_id is null or away_team_id is null or home_team_id <> away_team_id),
  check (match_stage = 'final' or (home_team_id is not null and away_team_id is not null)),
  check ((home_score is null) = (away_score is null)),
  check (status not in ('live','half_time','full_time') or home_score is not null),
  check ((home_penalty_score is null) = (away_penalty_score is null)),
  check (home_penalty_score is null or match_stage = 'final')
);
create index if not exists matches_session_idx on matches (session_id);
create index if not exists matches_home_idx on matches (home_team_id);
create index if not exists matches_away_idx on matches (away_team_id);
create index if not exists matches_start_idx on matches (scheduled_start);
create unique index if not exists matches_one_final_uq on matches (session_id) where match_stage = 'final';

create table if not exists player_match_stats (
  id          uuid primary key default gen_random_uuid(),
  match_id    uuid not null,
  session_id  uuid not null,
  player_id   uuid not null,
  team_id     uuid not null,
  appeared    boolean not null default true,
  goals       int not null default 0 check (goals >= 0),
  assists     int not null default 0 check (assists >= 0),
  yellow_cards int not null default 0 check (yellow_cards >= 0),
  red_cards   int not null default 0 check (red_cards >= 0),
  dismissed   boolean not null default false,
  clean_sheet boolean,                              -- NULL = not recorded
  updated_at  timestamptz not null default now(),
  foreign key (match_id, session_id) references matches(id, session_id) on delete cascade,
  foreign key (session_id, player_id, team_id) references squads(session_id, player_id, team_id) on delete restrict,
  unique (match_id, player_id),
  check (appeared or (goals = 0 and assists = 0 and yellow_cards = 0 and red_cards = 0 and not dismissed))
);
create index if not exists pms_match_idx on player_match_stats (match_id);
create index if not exists pms_player_idx on player_match_stats (player_id);
create index if not exists pms_team_idx on player_match_stats (team_id);
create index if not exists pms_session_idx on player_match_stats (session_id);

create table if not exists session_results (
  session_id       uuid primary key,
  champion_team_id uuid not null,
  runner_up_team_id uuid,
  completed_at     timestamptz not null default now(),
  foreign key (session_id) references sessions(id) on delete cascade,
  foreign key (champion_team_id, session_id) references teams(id, session_id),
  foreign key (runner_up_team_id, session_id) references teams(id, session_id)
);

create table if not exists admins (
  user_id    uuid primary key references auth.users(id) on delete cascade,
  email      text,
  created_at timestamptz not null default now()
);

create table if not exists app_settings (
  key        text primary key,
  value      jsonb not null,
  updated_at timestamptz not null default now()
);

create table if not exists audit_logs (
  id               bigint generated always as identity primary key,
  administrator_id uuid,
  administrator_email text,
  action           text not null,
  table_name       text not null,
  affected_record  text,
  previous_value   jsonb,
  updated_value    jsonb,
  "timestamp"      timestamptz not null default now()
);
create index if not exists audit_ts_idx on audit_logs ("timestamp" desc);

-- ===== 0002_functions.sql =====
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

-- ===== 0003_views.sql =====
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

-- ===== 0004_policies.sql =====
-- TURF FC — migration 0004: Row Level Security.
-- Public (anon) = read-only. Writes need an authenticated user listed in `admins`.

do $$
declare t text;
begin
  foreach t in array array['players','sessions','teams','squads','matches','player_match_stats','session_results','app_settings'] loop
    execute format('alter table %I enable row level security', t);
    execute format('drop policy if exists "public read" on %I', t);
    execute format('create policy "public read" on %I for select to anon, authenticated using (true)', t);
    execute format('drop policy if exists "admin write" on %I', t);
    execute format('create policy "admin write" on %I for all to authenticated using (is_admin()) with check (is_admin())', t);
  end loop;
end $$;

alter table admins enable row level security;
drop policy if exists "admins read" on admins;
create policy "admins read" on admins for select to authenticated using (is_admin());

alter table audit_logs enable row level security;
drop policy if exists "audit read" on audit_logs;
create policy "audit read" on audit_logs for select to authenticated using (is_admin());
-- no insert/update/delete policy on audit_logs: only the SECURITY DEFINER trigger writes to it.

-- Defence in depth: anon cannot even attempt writes.
revoke insert, update, delete, truncate on all tables in schema public from anon;
revoke all on admins, audit_logs from anon;

-- RPCs: authenticated only (each also checks is_admin()).
do $$
declare f text;
begin
  foreach f in array array[
    'create_session_with_teams(jsonb,jsonb)', 'duplicate_session(uuid,text,date,boolean)', 'replace_fixtures(uuid,jsonb)',
    'save_match_result(uuid,int,text,int,int,int,int,jsonb)', 'set_match_status(uuid,int,text)',
    'set_final_teams(uuid,uuid,uuid,boolean)', 'complete_session(uuid,uuid,uuid)', 'reopen_session(uuid)'] loop
    execute format('revoke execute on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $$;
grant execute on function is_admin() to anon, authenticated;

insert into app_settings (key, value) values ('min_appearances', '3'::jsonb) on conflict (key) do nothing;

-- ===== 0005_admin_invites.sql =====
-- TURF FC — migration 0005: owner allow-list + shareable admin invite codes.
-- Flow: a person signs up (Supabase Auth, email confirmed) -> app calls claim_admin_access(code) -> becomes admin if
-- (a) their confirmed email is on admin_allowlist, or (b) the code is a valid, unused, unexpired invite created by an admin.
-- Codes are single-use and stored only as SHA-256 hashes.

create table if not exists admin_allowlist (email text primary key check (email = lower(email)));
create table if not exists admin_invites (
  id          uuid primary key default gen_random_uuid(),
  code_hash   text not null unique,
  note        text,
  created_by  uuid,
  created_at  timestamptz not null default now(),
  expires_at  timestamptz not null,
  used_by     uuid,
  used_at     timestamptz
);
alter table admin_allowlist enable row level security;
alter table admin_invites enable row level security;
drop policy if exists "admin all" on admin_allowlist;
create policy "admin all" on admin_allowlist for all to authenticated using (is_admin()) with check (is_admin());
drop policy if exists "admin all" on admin_invites;
create policy "admin all" on admin_invites for all to authenticated using (is_admin()) with check (is_admin());
revoke all on admin_allowlist, admin_invites from anon;

create or replace function create_admin_invite(p_days int default 7, p_note text default null) returns text
language plpgsql as $$
declare code text := replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '');
begin
  if not is_admin() then raise exception 'Not authorised' using errcode = '42501'; end if;
  insert into admin_invites (code_hash, note, created_by, expires_at)
  values (encode(sha256(convert_to(code, 'utf8')), 'hex'), p_note, auth.uid(), now() + make_interval(days => greatest(p_days, 1)));
  return code;   -- shown once; only the hash is stored
end $$;

create or replace function claim_admin_access(p_code text default null) returns boolean
language plpgsql security definer set search_path = public as $$
declare u record; inv admin_invites;
begin
  select id, email, email_confirmed_at into u from auth.users where id = auth.uid();
  if not found then raise exception 'Not authorised' using errcode = '42501'; end if;
  if exists (select 1 from admins where user_id = u.id) then return true; end if;
  if u.email_confirmed_at is null then raise exception 'Please confirm your email address first.'; end if;
  if exists (select 1 from admin_allowlist where email = lower(u.email)) then
    insert into admins (user_id, email) values (u.id, u.email) on conflict do nothing;
    return true;
  end if;
  if p_code is not null and length(trim(p_code)) > 0 then
    select * into inv from admin_invites
     where code_hash = encode(sha256(convert_to(trim(p_code), 'utf8')), 'hex') and used_at is null and expires_at > now() for update;
    if found then
      insert into admins (user_id, email) values (u.id, u.email) on conflict do nothing;
      update admin_invites set used_by = u.id, used_at = now() where id = inv.id;
      return true;
    end if;
  end if;
  raise exception 'This account is not an administrator and the invite code is invalid, used or expired.';
end $$;

revoke execute on function create_admin_invite(int, text), claim_admin_access(text) from public, anon;
grant execute on function create_admin_invite(int, text), claim_admin_access(text) to authenticated;

-- ===== 0006_goalkeeper.sql =====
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

-- ===== 0007_fractional_minutes_and_bulk.sql =====
-- TURF FC — migration 0007: fractional minutes (e.g. 1.5 min half-time), atomic "create whole tournament", bulk squad edit.

alter table sessions
  alter column half_duration type numeric(5,1),
  alter column halftime_duration type numeric(5,1),
  alter column match_break_duration type numeric(5,1),
  alter column buffer_duration type numeric(5,1);

-- Create session + teams + (new or existing) players + squads + fixtures in ONE transaction.
-- p_teams: [{team_name, captain_name, captain_is_playing, primary_colour, secondary_colour,
--            players:[{name, player_id?, price, position, is_captain}]}]
-- p_fixtures: [{match_number, match_stage, home_idx, away_idx, scheduled_start, scheduled_end}]  (idx = position in p_teams, 0-based; null for TBD final)
create or replace function create_session_full(p_session jsonb, p_teams jsonb, p_fixtures jsonb default '[]'::jsonb) returns uuid
language plpgsql as $$
declare sid uuid; t jsonb; p jsonb; f jsonb; i int := 0; tid uuid; pid uuid; tids uuid[] := '{}'; pname text; pos text;
begin
  if not is_admin() then raise exception 'Not authorised' using errcode = '42501'; end if;
  insert into sessions (name, session_date, venue, start_time, booking_duration, tournament_format, number_of_teams,
                        half_duration, halftime_duration, match_break_duration, buffer_duration, auction_budget, final_required, status)
  values (p_session->>'name', (p_session->>'session_date')::date, coalesce(p_session->>'venue',''),
          coalesce((p_session->>'start_time')::time, '17:00'), coalesce((p_session->>'booking_duration')::int, 210),
          coalesce(p_session->>'tournament_format','double_round_robin_final'), jsonb_array_length(p_teams),
          coalesce((p_session->>'half_duration')::numeric, 10), coalesce((p_session->>'halftime_duration')::numeric, 5),
          coalesce((p_session->>'match_break_duration')::numeric, 5), coalesce((p_session->>'buffer_duration')::numeric, 5),
          coalesce((p_session->>'auction_budget')::int, 120), coalesce((p_session->>'final_required')::boolean, true),
          coalesce(p_session->>'status','draft'))
  returning id into sid;
  for t in select * from jsonb_array_elements(p_teams) loop
    insert into teams (session_id, team_name, captain_name, captain_is_playing, primary_colour, secondary_colour, sort_order)
    values (sid, t->>'team_name', t->>'captain_name', coalesce((t->>'captain_is_playing')::boolean, false),
            coalesce(t->>'primary_colour','#C5F43D'), coalesce(t->>'secondary_colour','#F4F7F2'), i)
    returning id into tid;
    tids := tids || tid;
    i := i + 1;
    for p in select * from jsonb_array_elements(coalesce(t->'players', '[]'::jsonb)) loop
      pname := trim(p->>'name');
      pid := nullif(p->>'player_id','')::uuid;
      pos := nullif(p->>'position','');
      if pid is null then
        select id into pid from players where lower(trim(name)) = lower(pname);
        if pid is null then
          insert into players (name, preferred_position) values (pname, pos) returning id into pid;
        end if;
      end if;
      insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain)
      values (sid, tid, pid, coalesce((p->>'price')::int, 0), pos, coalesce((p->>'is_captain')::boolean, false));
    end loop;
  end loop;
  for f in select * from jsonb_array_elements(coalesce(p_fixtures, '[]'::jsonb)) loop
    insert into matches (session_id, match_number, match_stage, home_team_id, away_team_id, scheduled_start, scheduled_end)
    values (sid, (f->>'match_number')::int, f->>'match_stage',
            case when f->>'home_idx' is null then null else tids[(f->>'home_idx')::int + 1] end,
            case when f->>'away_idx' is null then null else tids[(f->>'away_idx')::int + 1] end,
            (f->>'scheduled_start')::timestamptz, (f->>'scheduled_end')::timestamptz);
  end loop;
  return sid;
end $$;

-- Apply many squad edits at once (team moves, prices, positions, captain flag, removals) atomically.
-- Prices of touched rows are zeroed first so swaps between full teams don't trip the per-row budget check;
-- the final row applied per team is checked against the full budget.
create or replace function update_squad_rows(p_session uuid, p_rows jsonb) returns int
language plpgsql as $$
declare r jsonb; n int := 0;
begin
  if not is_admin() then raise exception 'Not authorised' using errcode = '42501'; end if;
  for r in select * from jsonb_array_elements(p_rows) loop
    if coalesce((r->>'remove')::boolean, false) then
      delete from squads where id = (r->>'id')::uuid and session_id = p_session;
    else
      update squads set auction_price = 0 where id = (r->>'id')::uuid and session_id = p_session;
    end if;
  end loop;
  for r in select * from jsonb_array_elements(p_rows) loop
    continue when coalesce((r->>'remove')::boolean, false);
    update squads set team_id = (r->>'team_id')::uuid, auction_price = (r->>'auction_price')::int,
           assigned_position = nullif(r->>'assigned_position',''), is_captain = coalesce((r->>'is_captain')::boolean, false)
     where id = (r->>'id')::uuid and session_id = p_session;
    n := n + 1;
  end loop;
  return n;
end $$;

revoke execute on function create_session_full(jsonb,jsonb,jsonb), update_squad_rows(uuid,jsonb) from public, anon;
grant execute on function create_session_full(jsonb,jsonb,jsonb), update_squad_rows(uuid,jsonb) to authenticated;

-- ===== 0008_realtime.sql =====
-- TURF FC — migration 0008: publish data tables to Supabase Realtime so the React app updates instantly.
-- Safe to re-run; does nothing on plain Postgres (no supabase_realtime publication).
do $$
declare t text;
begin
  if exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    foreach t in array array['players','sessions','teams','squads','matches','player_match_stats','session_results','app_settings'] loop
      if not exists (select 1 from pg_publication_tables where pubname = 'supabase_realtime' and schemaname = 'public' and tablename = t) then
        execute format('alter publication supabase_realtime add table public.%I', t);
      end if;
    end loop;
  end if;
end $$;

-- ===== bootstrap_owner.sql =====
-- Run once after the migrations. The owner becomes admin automatically the first time they sign in
-- with this (email-confirmed) address. Add more owners the same way, lower-case.
insert into admin_allowlist (email) values ('soham.dutta1234@gmail.com') on conflict do nothing;

-- ===== seed.sql (only runs when the database has no sessions yet) =====
do $seed$ begin
  if not exists (select 1 from sessions) then
    execute $seed_sql$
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

    $seed_sql$;
  end if;
end $seed$;

-- ===== december_tournament.sql =====
-- ======================================================================================
-- RESET + CREATE "December Tournament" (2026-12-13).   *** DESTRUCTIVE: deletes ALL sessions, squads, matches, stats and
-- any player not in today's list. Intended for the one-off switch from placeholder data. Do not re-run once real results exist. ***
-- Prices: unchanged for players who stayed in the same team; moved/new players (Yash, Deepak, Amandeep, captains) = 0 (TBC).
-- Timing: 11 min halves, 1.5 min half-time, 3 min between matches, buffer 27.5 min => exactly 210 min. Kick-off 17:00 IST (edit in Admin if different).
-- ======================================================================================
begin;
delete from player_match_stats; delete from session_results; delete from matches; delete from squads; delete from teams; delete from sessions;
delete from players where lower(trim(name)) not in ('rongeet', 'aishik', 'bhaswar', 'amandeep', 'hrittik', 'yash', 'dimpy', 'deepak', 'debu', 'abhigyan', 'kundan', 'roshan', 'soham', 'moitra', 'sata', 'neelabha', 'sanjiv gk', 'alimpan');
insert into players (name, preferred_position) values ('Rongeet', null), ('Amandeep', null), ('Dimpy', null), ('Soham', null) on conflict (lower(trim(name))) do nothing;
update players set preferred_position = 'GK' where lower(name) = 'sanjiv gk';
insert into sessions (id, name, session_date, venue, start_time, booking_duration, tournament_format, number_of_teams, half_duration, halftime_duration, match_break_duration, buffer_duration, auction_budget, final_required, status) values ('95bb1737-41df-4127-b5f8-4211293a60fc', 'December Tournament', '2026-12-13', 'TBC', '17:00', 210, 'double_round_robin_final', 3, 11, 1.5, 3, 27.5, 120, true, 'ongoing');
insert into teams (id, session_id, team_name, captain_name, captain_is_playing, primary_colour, secondary_colour, sort_order) values ('a3650066-0862-43cf-b628-38a8fc62c82f', '95bb1737-41df-4127-b5f8-4211293a60fc', 'Team Rongeet', 'Rongeet', true, '#111827', '#F4F7F2', 0);
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', 'a3650066-0862-43cf-b628-38a8fc62c82f', id, 0, null, true from players where lower(trim(name)) = 'rongeet';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', 'a3650066-0862-43cf-b628-38a8fc62c82f', id, 30, null, false from players where lower(trim(name)) = 'aishik';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', 'a3650066-0862-43cf-b628-38a8fc62c82f', id, 35, null, false from players where lower(trim(name)) = 'bhaswar';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', 'a3650066-0862-43cf-b628-38a8fc62c82f', id, 0, null, false from players where lower(trim(name)) = 'amandeep';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', 'a3650066-0862-43cf-b628-38a8fc62c82f', id, 1, null, false from players where lower(trim(name)) = 'hrittik';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', 'a3650066-0862-43cf-b628-38a8fc62c82f', id, 0, null, false from players where lower(trim(name)) = 'yash';
insert into teams (id, session_id, team_name, captain_name, captain_is_playing, primary_colour, secondary_colour, sort_order) values ('3dbce3a7-a509-444f-955c-45314b973cc2', '95bb1737-41df-4127-b5f8-4211293a60fc', 'Team Dimpy', 'Dimpy', true, '#EF4444', '#F4F7F2', 1);
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', '3dbce3a7-a509-444f-955c-45314b973cc2', id, 0, null, true from players where lower(trim(name)) = 'dimpy';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', '3dbce3a7-a509-444f-955c-45314b973cc2', id, 0, null, false from players where lower(trim(name)) = 'deepak';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', '3dbce3a7-a509-444f-955c-45314b973cc2', id, 36, null, false from players where lower(trim(name)) = 'debu';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', '3dbce3a7-a509-444f-955c-45314b973cc2', id, 7, null, false from players where lower(trim(name)) = 'abhigyan';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', '3dbce3a7-a509-444f-955c-45314b973cc2', id, 66, null, false from players where lower(trim(name)) = 'kundan';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', '3dbce3a7-a509-444f-955c-45314b973cc2', id, 7, null, false from players where lower(trim(name)) = 'roshan';
insert into teams (id, session_id, team_name, captain_name, captain_is_playing, primary_colour, secondary_colour, sort_order) values ('eeb4cc44-07a0-49b0-ac74-8704fedf6be8', '95bb1737-41df-4127-b5f8-4211293a60fc', 'Team Soham', 'Soham', true, '#3B82F6', '#F4F7F2', 2);
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', 'eeb4cc44-07a0-49b0-ac74-8704fedf6be8', id, 0, null, true from players where lower(trim(name)) = 'soham';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', 'eeb4cc44-07a0-49b0-ac74-8704fedf6be8', id, 65, null, false from players where lower(trim(name)) = 'moitra';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', 'eeb4cc44-07a0-49b0-ac74-8704fedf6be8', id, 3, null, false from players where lower(trim(name)) = 'sata';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', 'eeb4cc44-07a0-49b0-ac74-8704fedf6be8', id, 3, null, false from players where lower(trim(name)) = 'neelabha';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', 'eeb4cc44-07a0-49b0-ac74-8704fedf6be8', id, 1, 'GK', false from players where lower(trim(name)) = 'sanjiv gk';
insert into squads (session_id, team_id, player_id, auction_price, assigned_position, is_captain) select '95bb1737-41df-4127-b5f8-4211293a60fc', 'eeb4cc44-07a0-49b0-ac74-8704fedf6be8', id, 48, null, false from players where lower(trim(name)) = 'alimpan';
insert into matches (session_id, match_number, match_stage, home_team_id, away_team_id, scheduled_start, scheduled_end) values ('95bb1737-41df-4127-b5f8-4211293a60fc', 1, 'league', 'a3650066-0862-43cf-b628-38a8fc62c82f', '3dbce3a7-a509-444f-955c-45314b973cc2', '2026-12-13T17:00:00+05:30', '2026-12-13T17:23:30+05:30');
insert into matches (session_id, match_number, match_stage, home_team_id, away_team_id, scheduled_start, scheduled_end) values ('95bb1737-41df-4127-b5f8-4211293a60fc', 2, 'league', '3dbce3a7-a509-444f-955c-45314b973cc2', 'eeb4cc44-07a0-49b0-ac74-8704fedf6be8', '2026-12-13T17:26:30+05:30', '2026-12-13T17:50:00+05:30');
insert into matches (session_id, match_number, match_stage, home_team_id, away_team_id, scheduled_start, scheduled_end) values ('95bb1737-41df-4127-b5f8-4211293a60fc', 3, 'league', 'eeb4cc44-07a0-49b0-ac74-8704fedf6be8', 'a3650066-0862-43cf-b628-38a8fc62c82f', '2026-12-13T17:53:00+05:30', '2026-12-13T18:16:30+05:30');
insert into matches (session_id, match_number, match_stage, home_team_id, away_team_id, scheduled_start, scheduled_end) values ('95bb1737-41df-4127-b5f8-4211293a60fc', 4, 'league', '3dbce3a7-a509-444f-955c-45314b973cc2', 'a3650066-0862-43cf-b628-38a8fc62c82f', '2026-12-13T18:19:30+05:30', '2026-12-13T18:43:00+05:30');
insert into matches (session_id, match_number, match_stage, home_team_id, away_team_id, scheduled_start, scheduled_end) values ('95bb1737-41df-4127-b5f8-4211293a60fc', 5, 'league', 'eeb4cc44-07a0-49b0-ac74-8704fedf6be8', '3dbce3a7-a509-444f-955c-45314b973cc2', '2026-12-13T18:46:00+05:30', '2026-12-13T19:09:30+05:30');
insert into matches (session_id, match_number, match_stage, home_team_id, away_team_id, scheduled_start, scheduled_end) values ('95bb1737-41df-4127-b5f8-4211293a60fc', 6, 'league', 'a3650066-0862-43cf-b628-38a8fc62c82f', 'eeb4cc44-07a0-49b0-ac74-8704fedf6be8', '2026-12-13T19:12:30+05:30', '2026-12-13T19:36:00+05:30');
insert into matches (session_id, match_number, match_stage, home_team_id, away_team_id, scheduled_start, scheduled_end) values ('95bb1737-41df-4127-b5f8-4211293a60fc', 7, 'final', null, null, '2026-12-13T19:39:00+05:30', '2026-12-13T20:02:30+05:30');
commit;
