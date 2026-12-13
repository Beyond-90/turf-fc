# TURF FC — React frontend

Vite + React + TypeScript, talking straight to Supabase (anon key + the signed-in admin's JWT; Row Level Security enforces every write).
The Streamlit app in the repo root is the previous frontend; this one replaces it. The database is unchanged except migration `0008_realtime.sql`.

## Run locally
```bash
cd web
cp .env.example .env      # VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY (public values; never the service_role key)
npm install
npm run dev               # http://localhost:5173
npm test                  # parity tests against the Python logic + UI tests
npm run build             # type-check + production build into dist/
```

## Deploy (free, no card, never sleeps) — Cloudflare Pages
1. Run `database/migrations/0008_realtime.sql` once in the Supabase SQL Editor (live updates between devices).
2. Cloudflare dashboard → Workers & Pages → Create → Pages → connect the GitHub repo.
3. Root directory `web`, build command `npm run build`, output directory `dist`.
4. Environment variables: `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`.
5. In Supabase → Authentication → URL Configuration add the Pages URL as the Site URL (needed for sign-up confirmation emails).
Netlify and Vercel work the same way (`public/_redirects` handles deep links on Cloudflare/Netlify).

## Why it's fast
* The app runs in the browser: taps change local state instantly; nothing round-trips to a server.
* Last data is cached on the device and shown immediately, then refreshed in the background.
* Supabase Realtime pushes changes to every open device (60 s polling is only a fallback).
* Admin login lives in the browser (auto-refreshing session), so refreshing the page keeps you signed in.
* Pages are code-split; first load is ~146 KB gzipped. Installable as a PWA.

## Correctness
`src/domain/*` is a TypeScript port of `services/*.py`. `scripts/export_parity_fixtures.py` exports golden vectors from the Python code
(fixtures, 250 random leagues for standings/tie-breaks, statistics, roster parsing, validation) and `src/domain/parity.test.ts` requires identical results.
Regenerate after changing Python logic: `python scripts/export_parity_fixtures.py`.

## Not carried over
The shared "team passcode" login (it needed a server holding a secret). Personal accounts, invite links and the pre-approved email list all work as before.
