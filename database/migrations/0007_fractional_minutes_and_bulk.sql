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
