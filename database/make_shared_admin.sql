-- Team-passcode login: make ONE dedicated Supabase user an admin.
-- 1) Supabase dashboard -> Authentication -> Users -> Add user -> "Create new user"
--    email: e.g. team@turf-fc.example   password: a LONG random one   [x] Auto Confirm User
-- 2) Put that email/password in Render env vars SHARED_ADMIN_EMAIL / SHARED_ADMIN_PASSWORD (+ ADMIN_PASSCODE).
-- 3) Edit the email below and run this in the SQL Editor.
insert into admins (user_id, email)
select id, email from auth.users where lower(email) = lower('team@turf-fc.example')
on conflict do nothing;
select user_id, email from admins;
