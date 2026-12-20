-- Extensions (id generation)
create extension if not exists "pgcrypto";

-- Enums
do $$
begin
	if not exists (select 1 from pg_type where typname = 'resource_type') then
		create type resource_type as enum ('academic', 'spiritual_book', 'song');
	end if;
	if not exists (select 1 from pg_type where typname = 'academic_doc_type') then
		create type academic_doc_type as enum ('book', 'exam_paper', 'other');
	end if;
end $$;

-- Helper: touch updated_at
create or replace function public.set_updated_at()
returns trigger language plpgsql as $$
begin
	new.updated_at = now();
	return new;
end $$;

-- Tables
create table if not exists public.resources (
	id uuid primary key default gen_random_uuid(),
	type resource_type not null,
	title text not null,
	description text,
	author text,
	year int, 

	-- songs-only fields
	media_url text,
	lyrics_text text,

	created_by uuid references auth.users(id),
	created_at timestamptz not null default now(),
	updated_at timestamptz not null default now()
);

comment on table public.resources is 'Unified resources: academic docs, spiritual books, songs (external link + lyrics).';
comment on column public.resources.media_url is 'External media link (e.g., YouTube) for songs only.';
comment on column public.resources.lyrics_text is 'Plain-text lyrics for songs.';

-- Enforce valid song fields (songs must have media_url + lyrics; non-songs must not)
alter table public.resources
  drop constraint if exists resources_song_fields_required;
alter table public.resources
  add constraint resources_song_fields_required check (
    (type <> 'song' and media_url is null and lyrics_text is null)
    or
    (type = 'song' and media_url is not null and length(trim(coalesce(lyrics_text, ''))) > 0 and media_url ~* '^(https?|rtsp)://')
  );

create table if not exists public.resource_assets (
	id uuid primary key default gen_random_uuid(),
	resource_id uuid not null references public.resources(id) on delete cascade,
	kind text not null check (kind in ('pdf','doc','image')),
	storage_path text not null,
	mime text,
	bytes bigint,
	checksum text,
	created_at timestamptz not null default now()
);

comment on table public.resource_assets is 'Binary assets for resources (not used for songs).';

create table if not exists public.academic_meta (
	resource_id uuid primary key references public.resources(id) on delete cascade,
	academic_type academic_doc_type not null,
	course_code text,
	department text,
	semester text,
	academic_year text,
	exam_type text
);

comment on table public.academic_meta is 'Extra metadata for academic resources only.';

-- Enforce that academic_meta rows only attach to academic resources
create or replace function public.academic_meta_enforce_type()
returns trigger language plpgsql as $$
declare
	rtype resource_type;
begin
	select type into rtype from public.resources where id = new.resource_id;
	if rtype is distinct from 'academic' then
		raise exception 'academic_meta requires resources.type=academic (got %)', rtype;
	end if;
	return new;
end $$;

drop trigger if exists trg_academic_meta_enforce_type on public.academic_meta;
create trigger trg_academic_meta_enforce_type
	before insert or update on public.academic_meta
	for each row execute function public.academic_meta_enforce_type();

-- Triggers: updated_at
drop trigger if exists trg_resources_updated_at on public.resources;
create trigger trg_resources_updated_at
	before update on public.resources
	for each row execute function public.set_updated_at();

-- Indexes
create index if not exists idx_resources_type on public.resources (type);
create index if not exists idx_resources_year on public.resources (year);
create index if not exists idx_resource_assets_resource_id on public.resource_assets (resource_id);

-- Row Level Security (RLS)
alter table public.resources enable row level security;
alter table public.resource_assets enable row level security;
alter table public.academic_meta enable row level security;

-- Open read access (no published/featured gating)
drop policy if exists resources_select_all on public.resources;
create policy resources_select_all on public.resources
	for select
	to anon, authenticated
	using (true);

drop policy if exists resource_assets_select_all on public.resource_assets;
create policy resource_assets_select_all on public.resource_assets
	for select
	to anon, authenticated
	using (exists (
		select 1 from public.resources r
		where r.id = resource_assets.resource_id
	));

drop policy if exists academic_meta_select_all on public.academic_meta;
create policy academic_meta_select_all on public.academic_meta
	for select
	to anon, authenticated
	using (exists (
		select 1 from public.resources r
		where r.id = academic_meta.resource_id
	));

-- Note: Admin writes must use service role (no insert/update/delete policies defined here).
-- Note: Admin writes must use service role (no insert/update/delete policies defined here).
