-- Move the RLS helper functions out of the API-exposed public schema. Policies reference them by
-- object id, so they keep working; signed-in users can still evaluate them inside policies but can
-- no longer call them as /rest/v1/rpc endpoints.
create schema if not exists private;
revoke all on schema private from public, anon;
grant usage on schema private to authenticated;

alter function public.current_teacher_id() set schema private;
alter function public.current_school_id() set schema private;
alter function public.is_principal() set schema private;
