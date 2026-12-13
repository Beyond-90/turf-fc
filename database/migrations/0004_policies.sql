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
