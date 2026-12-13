# TURF FC — Implementation Plan

Working directory was empty at start (no earlier HTML planner found), so the tournament rules come from the spec.

## Architecture (3 layers, no extra servers)

```
Streamlit views/components  ──►  services (pure Python logic)  ──►  services/database.py  ──►  Supabase (Postgres + Auth + RLS)
   presentation only            fixtures, standings, stats,         only module that talks      single source of truth
                                auction, validation                  to the network
```

* **Reads**: anon key, `st.cache_data(ttl=15)`, one paginated snapshot of all (small) tables; cleared after every write.
* **Writes**: admin's Supabase-Auth JWT only. Anything multi-row/atomic goes through Postgres RPC functions
  (`save_match_result`, `replace_fixtures`, `set_final_teams`, `complete_session`, `create_session_with_teams`, `duplicate_session`).
* **Security is server-side**: RLS enabled on every table; public = `SELECT` only; writes require `is_admin()` (row in `admins`
  matching `auth.uid()`). The service-role key is never used by the app.
* **Derived data**: no editable aggregates. Career stats come from `player_match_stats` ⨝ `matches` (completed only), computed in
  `services/statistics.py` (filterable) and mirrored by SQL views (`v_player_career_stats`, `v_league_table`) for SQL access/exports.
* **Concurrency**: `matches.version` (bumped by trigger on every update). `save_match_result` requires the expected version, else raises `CONFLICT`.
* **Audit**: generic trigger writes every INSERT/UPDATE/DELETE on data tables into `audit_logs` with `auth.uid()`.

## Tables
players ─< squads >─ teams >─ sessions ─< matches ─< player_match_stats ; sessions ─1 session_results ; admins ; audit_logs ; app_settings.
Composite FKs force: a team/squad row belongs to the same session; a stat row's (session, player, team) must exist in `squads`;
`UNIQUE(session_id, player_id)` prevents double allocation; `UNIQUE(match_id, player_id)` prevents duplicate stats.

## Phases
1. Foundation: SQL migrations, seed, Supabase client, auth, design system, navigation.
2. Tournament core: sessions, fixtures, timings, score entry, standings, final, penalties, champion.
3. Players: registry, stats entry, cards, career stats, auction/squads.
4. Football UI: home, match centre, crests, player cards, leaderboards, history.
5. Testing & deployment: pytest (logic), real-Postgres SQL tests, README/backup docs.

## Acceptance criteria
Mirrors §23 of the brief. Each item is either covered by an automated test (pytest / SQL tests) or listed in README as a
**manual check requiring a live Supabase project** (cross-device sync, restart persistence, public-cannot-write over HTTP).
