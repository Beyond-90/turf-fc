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
