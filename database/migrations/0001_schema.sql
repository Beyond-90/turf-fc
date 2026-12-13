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
