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
