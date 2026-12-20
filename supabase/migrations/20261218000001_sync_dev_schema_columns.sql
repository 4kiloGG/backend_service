-- Idempotent dev schema sync for columns/defaults applied during smoke testing.
alter table public.events
  add column if not exists title text,
  add column if not exists description text,
  add column if not exists starts_at timestamptz,
  add column if not exists ends_at timestamptz,
  add column if not exists location text,
  add column if not exists image_path text,
  add column if not exists image_alt text,
  add column if not exists created_at timestamptz default now(),
  add column if not exists updated_at timestamptz default now();

alter table public.announcements
  add column if not exists tags text[],
  add column if not exists created_by uuid,
  add column if not exists image_path text,
  add column if not exists image_alt text,
  add column if not exists created_at timestamptz default now(),
  add column if not exists updated_at timestamptz default now();

alter table public.attendance
  add column if not exists course_id uuid,
  add column if not exists course_offering_id uuid,
  add column if not exists event_id uuid,
  add column if not exists week_id uuid,
  add column if not exists "timestamp" timestamptz default now(),
  add column if not exists method text,
  add column if not exists recorded_by uuid;

alter table public.recording_comments
  add column if not exists parent_id uuid references public.recording_comments(id) on delete cascade;

do $$
begin
  if exists (
    select 1 from information_schema.columns
    where table_schema = 'public' and table_name = 'events' and column_name = 'id' and data_type = 'uuid'
  ) then
    execute 'alter table public.events alter column id set default gen_random_uuid()';
  end if;

  if exists (
    select 1 from information_schema.columns
    where table_schema = 'public' and table_name = 'announcements' and column_name = 'id' and data_type = 'uuid'
  ) then
    execute 'alter table public.announcements alter column id set default gen_random_uuid()';
  end if;

  if exists (
    select 1 from information_schema.columns
    where table_schema = 'public' and table_name = 'attendance' and column_name = 'id' and data_type = 'uuid'
  ) then
    execute 'alter table public.attendance alter column id set default gen_random_uuid()';
  end if;
end $$;

notify pgrst, 'reload schema';
