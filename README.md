---
title: TURF FC
emoji: ⚽
colorFrom: green
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

# TURF FC ⚽ — football tournament & player records

Mobile-first app for our turf sessions: sessions, auction squads, fixtures, live scores, player stats, leaderboards and permanent history.

**Frontend: React + TypeScript (`web/`)** — fast, installable, live-synced, hosted free on Cloudflare Pages (no card, never sleeps).
**Backend: Supabase** (Postgres + Auth + Row Level Security + Realtime). The browser talks to Supabase directly; there is no app server.
The previous Streamlit frontend (`app.py`, `views/`, `services/`) is still in the repo as the legacy version (sections 3b/3 below) and its Python logic is what the React port is tested against.

Everyone with the URL can *view*. Only signed-in administrators can *change* anything — enforced by the database (RLS), not by hiding buttons.

## 1. Supabase setup (one-off, ~5 min)
1. Create a free project at supabase.com.
2. **SQL Editor** → paste the whole of `database/setup_everything.sql` → Run. It contains all migrations, the owner allow-list and sample data (players + a draft session) that is loaded **only if the database has no sessions yet**. It is safe to run again.
   **Already have data?** Run `database/upgrade_existing_database.sql` instead: the same migrations and owner allow-list, never any sample data. Use it whenever you pull updates.
3. **Authentication → Providers → Email**: keep *Confirm email* **ON** (important: the owner allow-list trusts confirmed emails) and sign-ups **ON** (new admins join through invite links; an account alone has zero privileges because of Row Level Security).
4. The owner (`soham.dutta1234@gmail.com`, see `database/bootstrap_owner.sql`) opens the app → Admin → *Create account* → confirms the email → *Sign in*. The first sign-in makes them an administrator automatically.
5. **Project Settings → API**: only the *Project URL* and the **anon public** key go into the app. Never use the `service_role` key — the app refuses to start with it.

### Adding more admins (invite link)
Admin → **Admins** tab → *Create invite link* → send the link. The person opens it, creates an account, confirms their email, then signs in (the invite code is pre-filled). Links are single-use, expire (default 7 days) and only a hash is stored. Admins can remove other admins from the same tab.

### Creating a tournament (fast path)
Admin → Sessions → **Create a new tournament**: set name/date/format and timings (fractions like 1.5 min work; "Fill the rest of the booking as buffer" keeps you at exactly your booking length), then **paste the team list** (a "Team 1 - black" line, then names; first name = captain = team name; optional prices like "Kundan 66"). Players are matched to the registry (case/spelling tolerant) and new ones are created. A live schedule preview shows before you click Create. Everything (session, teams, players, squads, fixtures) is created in one atomic step.
Squads afterwards: More → Auction & Squads → **Edit squads** table (transfer, price, position, captain, remove — saved atomically).

## 2. Run locally

### React app (recommended) — needs Node 18+
```bash
cd web
cp .env.example .env     # set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY (Project Settings → API; anon *public* key only). .env is git-ignored.
npm install
npm run dev              # http://localhost:5173  (open it on your phone via the "Network" URL Vite prints, same Wi-Fi)
```
Other commands: `npm test` (38 tests) · `npm run build` (type-check + production build in `web/dist`) · `npm run preview` (serve the build at :4173).
Before the first run, make sure the database is up to date: Supabase → SQL Editor → run `database/upgrade_existing_database.sql` (a brand-new project uses `setup_everything.sql`). It includes migration 0007 (decimal minutes, create-tournament function) and 0008 (live updates between devices).

### Legacy Streamlit app
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # fill in URL + anon key (file is git-ignored)
streamlit run app.py
```

## 3a. Deploy the React app on Cloudflare Pages (free, no card, never sleeps)
1. Cloudflare dashboard → **Workers & Pages → Create → Pages → Connect to Git** → pick the repo and the `react-frontend` branch (or `main` once merged).
2. Build settings: **Root directory** `web` · **Build command** `npm run build` · **Build output directory** `dist`.
3. **Environment variables**: `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` (public values; never the `service_role` key).
4. Deploy. Then Supabase → **Authentication → URL Configuration**: set *Site URL* to the new `https://<project>.pages.dev` address so confirmation emails link back correctly.
5. Netlify/Vercel work the same way (`web/public/_redirects` handles deep links on Cloudflare/Netlify).

## 3b. Deploy on Hugging Face Spaces (free, no card, no badge)
1. huggingface.co → sign up → **New Space** → SDK **Docker** (blank) → Public.
2. Space **Settings → Variables and secrets → New secret**: `SUPABASE_URL` and `SUPABASE_ANON_KEY`.
3. Push the code: `git remote add hf https://huggingface.co/spaces/<you>/turf-fc && git push hf main` (use a *write* access token as the password).
4. Your link is `https://<you>-turf-fc.hf.space`. It sleeps after ~2 days idle and wakes by itself when opened (≈1 min).

## 3. Deploy (GitHub → Streamlit Community Cloud)
1. Push this folder to a GitHub repo (`.gitignore` already excludes secrets).
2. share.streamlit.io → *New app* → pick the repo, main file `app.py`.
3. *Advanced settings → Secrets*: paste `SUPABASE_URL = "..."` and `SUPABASE_ANON_KEY = "..."`.
4. Share the resulting URL with the group.

## 4. Using it
* **Admin & Settings** (bottom nav → More): sign in, create/duplicate sessions, edit teams, generate fixtures (the default 3-team double round-robin + final fits exactly 210 min: 140 play + 35 half-time + 30 changeovers + 5 buffer).
* **Auction & Squads**: allocate players, prices, budget checks (admin tools at the bottom).
* **Matches → Match details**: *Enter score & player stats* (set the score and status, pick each side's goalkeeper, then tabs for Goals, Assists, Yellow, Red; big +/− buttons). Everyone in both squads counts as having played, and there is no match clock. A goalkeeper gets a clean sheet automatically when their team concedes 0. Saves are atomic and use optimistic locking — if someone else edited the match you get a conflict message, nothing is overwritten.
* When all six league games are in, **Set final** appears (tie-break UI if teams are inseparable). Penalties never count as goals. **Complete session** crowns the champion; completed sessions are read-only until explicitly reopened (Sessions → open → *Reopen for corrections*).
* Cards are per-match only: no carry-over, no automatic suspensions.
* Rules: Pts → GD → GF → head-to-head → admin tie-break; never alphabetical.
* React app: admin login is remembered on the device (auto-refreshing Supabase session), so reloads keep you signed in; use *Sign out* on shared devices. (The legacy Streamlit app signed you out on reload.)

## 5. Backup & restore
* **Quick**: Admin → Export (CSV per table / full Excel) after every session.
* **Scripted**: `SUPABASE_URL=… SUPABASE_ANON_KEY=… python scripts/backup.py` → timestamped JSON+CSV in `backups/` (git-ignored). Keep copies outside Supabase (Drive, etc.).
* **Full dump** (incl. audit log): Supabase → Project Settings → Database → connection string, then `pg_dump "$DB_URL" --no-owner -Fc -f turf.dump`.
* **Restore**: new Supabase project → run migrations 0001–0004 → `pg_restore --data-only --no-owner -d "$DB_URL" turf.dump` (or re-insert from the JSON/CSV in dependency order: players, sessions, teams, squads, matches, player_match_stats, session_results, app_settings) → re-create admins (step 5).
* Supabase's own backups are a bonus, not the plan.

## 6. Tests
```bash
# React app
cd web && npm test            # parity with the Python logic (250 random leagues etc.) + UI tests (match entry, 12-hour picker, create tournament)
# Python / database
pip install -r requirements-dev.txt
python -m pytest -q
# after changing anything in services/*.py, refresh the golden vectors the React tests compare against:
python scripts/export_parity_fixtures.py
```
* `test_fixtures/standings/statistics/auction/validation`: pure business logic.
* `test_sql.py`: the real migrations, seed, RLS, RPCs, optimistic locking against a throw-away **local Postgres** (`pgserver`) with Supabase's `auth` schema stubbed.
* `test_ui.py`: renders every page and drives admin flows via Streamlit AppTest, on that local Postgres with clearly-labelled `[TEST]` data (`scripts/devdb.py` is dev/test only and is never used by the app).
* Preview with fake data: `streamlit run scripts/dev_preview.py` (login `dev-admin@example.test` / `dev-only-password`).

## 7. Not verified yet — needs your live Supabase project
These cannot be proven locally; please tick them off after deploying:
- [ ] Owner sign-up → email confirmation → sign-in makes you admin; an invite link works exactly once; a random account stays read-only.
- [ ] With the anon key only (e.g. `curl` PostgREST `POST /rest/v1/players`) writes are rejected (RLS is tested on local Postgres roles, not over HTTP).
- [ ] A score saved on one phone appears on another within a second or two (needs migration 0008; otherwise within 60 s or after ⟳ Refresh).
- [ ] Data survives closing the browser / restarting the app.
- [ ] Run `database/upgrade_existing_database.sql` after pulling updates (adds migrations 0006–0008). Never run sample data on a live database — `setup_everything.sql` skips it automatically when sessions exist.
- [ ] Layout check on a real iPhone Safari / Android Chrome (verified in headless Chromium at 360, 390 and 1280 px: no horizontal overflow).
- [ ] Web fonts load (Barlow Condensed/Inter from Google Fonts; falls back to system fonts if blocked).

## Layout
`web/` React app (`src/domain` logic, `src/pages`, `src/components`, `src/data` Supabase + auth) · legacy Streamlit: `app.py` router · `views/` pages · `components/` HTML/SVG UI · `services/` logic (`database.py` is the only network code) · `database/` migrations + seed · `assets/styles.css` · `tests/` · `scripts/` backup & dev tools. Design notes: `IMPLEMENTATION_PLAN.md`.

## Team passcode login (internal use)

Optional. Set `ADMIN_PASSCODE`, `SHARED_ADMIN_EMAIL`, `SHARED_ADMIN_PASSWORD` as environment variables (never in the repo) and run
`database/make_shared_admin.sql` once. Admins then sign in with just their email + the team passcode. Trade-offs: anyone who knows the
passcode can edit or delete data, and the audit log records the shared account rather than the individual (the typed email is shown in the app only).
10 wrong passcodes in 10 minutes lock sign-in for the rest of that window.
