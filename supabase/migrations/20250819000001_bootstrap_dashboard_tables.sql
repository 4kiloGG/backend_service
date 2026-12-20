-- Tables that were first created in the Supabase dashboard and never had a migration.
-- Rebuilt from how the code reads and writes them, so a fresh database can be built from migrations alone.
create table if not exists public.announcements (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  body text not null,
  created_by uuid,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.events (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  description text,
  starts_at timestamptz not null,
  ends_at timestamptz,
  location text,
  created_at timestamptz not null default now(),
  updated_at timestamptz default now()
);

create table if not exists public.attendance (
  id uuid primary key default gen_random_uuid(),
  student_id uuid not null references public.students(id) on delete cascade,
  course_id uuid,
  event_id uuid references public.events(id) on delete cascade,
  "timestamp" timestamptz not null default now(),
  method text not null default 'qr',
  recorded_by uuid
);
