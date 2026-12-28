-- ClassAct schema. The FastAPI backend writes with the service role; browsers only ever read,
-- and Row Level Security decides what they can see:
--   a teacher sees their own lessons, rehearsals and reports;
--   a principal also sees every teacher, rehearsal and term score in their own school.

create table public.schools (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  city text,
  kind text,
  created_at timestamptz not null default now()
);

create table public.teachers (
  id uuid primary key default gen_random_uuid(),
  user_id uuid unique references auth.users (id) on delete set null,
  school_id uuid references public.schools (id) on delete cascade,
  full_name text not null,
  subject text,
  role text not null default 'teacher' check (role in ('teacher', 'principal')),
  email text unique,
  created_at timestamptz not null default now()
);
create index teachers_school_idx on public.teachers (school_id);

create table public.lessons (
  id text primary key,
  owner_id uuid references auth.users (id) on delete set null,
  source_hash text not null,
  title text not null,
  subject text,
  grade text,
  pack jsonb not null,
  created_at timestamptz not null default now()
);
create index lessons_source_hash_idx on public.lessons (source_hash);

create table public.rehearsals (
  id text primary key,
  lesson_id text references public.lessons (id) on delete set null,
  teacher_id uuid references public.teachers (id) on delete set null,
  school_id uuid references public.schools (id) on delete set null,
  subject text,
  lesson_title text,
  started_at timestamptz not null,
  ended_at timestamptz,
  overall numeric(5, 1),
  band text check (band in ('Ready', 'Nearly', 'Practise')),
  english_ratio numeric(4, 3),
  wpm numeric(6, 1),
  questions_asked integer not null default 0,
  questions_answered numeric(5, 1) not null default 0,
  lifeline_uses integer not null default 0,
  metrics jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);
create index rehearsals_school_started_idx on public.rehearsals (school_id, started_at);
create index rehearsals_teacher_idx on public.rehearsals (teacher_id);

create table public.reports (
  rehearsal_id text primary key references public.rehearsals (id) on delete cascade,
  rubric_version text not null,
  overall numeric(5, 1) not null,
  band text not null,
  report jsonb not null,
  created_at timestamptz not null default now()
);

create table public.turns (
  id bigint generated always as identity primary key,
  rehearsal_id text not null references public.rehearsals (id) on delete cascade,
  idx integer not null,
  speaker text not null,
  text text not null,
  intent text,
  at timestamptz not null,
  unique (rehearsal_id, idx)
);

create table public.term_scores (
  id bigint generated always as identity primary key,
  rehearsal_id text not null references public.rehearsals (id) on delete cascade,
  teacher_id uuid references public.teachers (id) on delete set null,
  school_id uuid references public.schools (id) on delete set null,
  term text not null,
  attempts integer not null default 1,
  accuracy numeric(5, 1) not null,
  weak_phonemes jsonb not null default '[]'::jsonb
);
create index term_scores_school_idx on public.term_scores (school_id);
create index term_scores_rehearsal_idx on public.term_scores (rehearsal_id);

-- Helpers read the caller's own teacher row. security definer so policies on teachers
-- don't recurse; search_path pinned so they can't be hijacked.
create function public.current_teacher_id() returns uuid
language sql stable security definer set search_path = ''
as $$ select id from public.teachers where user_id = (select auth.uid()) $$;

create function public.current_school_id() returns uuid
language sql stable security definer set search_path = ''
as $$ select school_id from public.teachers where user_id = (select auth.uid()) $$;

create function public.is_principal() returns boolean
language sql stable security definer set search_path = ''
as $$ select exists (
  select 1 from public.teachers where user_id = (select auth.uid()) and role = 'principal'
) $$;

revoke all on function public.current_teacher_id() from public, anon;
revoke all on function public.current_school_id() from public, anon;
revoke all on function public.is_principal() from public, anon;
grant execute on function public.current_teacher_id() to authenticated;
grant execute on function public.current_school_id() to authenticated;
grant execute on function public.is_principal() to authenticated;

alter table public.schools enable row level security;
alter table public.teachers enable row level security;
alter table public.lessons enable row level security;
alter table public.rehearsals enable row level security;
alter table public.reports enable row level security;
alter table public.turns enable row level security;
alter table public.term_scores enable row level security;

create policy "members read their school" on public.schools
  for select to authenticated using (id = (select public.current_school_id()));

create policy "read self, principals read their school" on public.teachers
  for select to authenticated using (
    user_id = (select auth.uid())
    or ((select public.is_principal()) and school_id = (select public.current_school_id()))
  );

create policy "owners read their lessons" on public.lessons
  for select to authenticated using (owner_id = (select auth.uid()));

create policy "read own, principals read their school" on public.rehearsals
  for select to authenticated using (
    teacher_id = (select public.current_teacher_id())
    or ((select public.is_principal()) and school_id = (select public.current_school_id()))
  );

-- Visible exactly when the parent rehearsal is visible (RLS applies inside the subquery).
create policy "follow rehearsal visibility" on public.reports
  for select to authenticated using (exists (select 1 from public.rehearsals r where r.id = rehearsal_id));

create policy "follow rehearsal visibility" on public.turns
  for select to authenticated using (exists (select 1 from public.rehearsals r where r.id = rehearsal_id));

create policy "read own, principals read their school" on public.term_scores
  for select to authenticated using (
    teacher_id = (select public.current_teacher_id())
    or ((select public.is_principal()) and school_id = (select public.current_school_id()))
  );

-- No insert/update/delete policies: all writes go through the backend's service role.
revoke insert, update, delete on all tables in schema public from anon, authenticated;
