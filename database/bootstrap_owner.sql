-- Run once after the migrations. The owner becomes admin automatically the first time they sign in
-- with this (email-confirmed) address. Add more owners the same way, lower-case.
insert into admin_allowlist (email) values ('soham.dutta1234@gmail.com') on conflict do nothing;
