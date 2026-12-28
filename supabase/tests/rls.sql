-- Run after auth_stub.sql, the migration and seed.sql. Fails loudly if any visibility rule breaks.
\set ON_ERROR_STOP on
insert into auth.users values
  ('11111111-1111-1111-1111-111111111111', 'principal@demo.classact.app'),
  ('22222222-2222-2222-2222-222222222222', 'teacher01@demo.classact.app'),
  ('33333333-3333-3333-3333-333333333333', 'other@example.test');
update public.teachers set user_id = '11111111-1111-1111-1111-111111111111' where email = 'principal@demo.classact.app';
update public.teachers set user_id = '22222222-2222-2222-2222-222222222222' where email = 'teacher01@demo.classact.app';
insert into public.schools (id, name) values ('99999999-9999-9999-9999-999999999999', 'Other school');
insert into public.teachers (user_id, school_id, full_name, role, email)
values ('33333333-3333-3333-3333-333333333333', '99999999-9999-9999-9999-999999999999', 'Other principal', 'principal', 'other@example.test');

create function pg_temp.check_visibility(who text, role_name text, want_teachers int, want_rehearsals_min int, want_rehearsals_max int)
returns void language plpgsql as $$
declare t int; r int;
begin
  execute format('set local role %I', role_name);
  perform set_config('request.jwt.claim.sub', who, true);
  select count(*) into t from public.teachers;
  select count(*) into r from public.rehearsals;
  reset role;
  if t <> want_teachers or r < want_rehearsals_min or r > want_rehearsals_max then
    raise exception 'RLS check failed for % (%): teachers=% rehearsals=%', coalesce(nullif(who, ''), 'anon'), role_name, t, r;
  end if;
  raise notice 'ok % sees % teachers, % rehearsals', coalesce(nullif(who, ''), 'anon'), t, r;
end $$;

begin;
select pg_temp.check_visibility('11111111-1111-1111-1111-111111111111', 'authenticated', 31, 150, 1000); -- principal: whole school
select pg_temp.check_visibility('22222222-2222-2222-2222-222222222222', 'authenticated', 1, 1, 15);      -- teacher: self only
select pg_temp.check_visibility('33333333-3333-3333-3333-333333333333', 'authenticated', 1, 0, 0);       -- other school's principal
select pg_temp.check_visibility('', 'anon', 0, 0, 0);
commit;

do $$
begin
  set local role authenticated;
  perform set_config('request.jwt.claim.sub', '22222222-2222-2222-2222-222222222222', true);
  begin
    insert into public.schools (name) values ('should fail');
    raise exception 'RLS check failed: client insert was allowed';
  exception when insufficient_privilege then
    raise notice 'ok client writes are refused';
  end;
end $$;
