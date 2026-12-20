-- Date: 2025-09-28

-- NOTE:
-- 1) We intentionally avoid FK constraints on user_id/target_id to match existing patterns
--    (e.g., blog_posts.author_user_id has no FK). This keeps migrations decoupled from auth tables.
-- 2) Backend enforces existence checks per target via service-layer logic.

-- Enum types for stricter domain modeling
do $$ begin
  create type public.reaction_target_type as enum ('blog_post','forum_post','forum_comment','recording_comment');
exception when duplicate_object then null; end $$;

do $$ begin
  create type public.reaction_type as enum (
    'like','love','haha','wow','sad','angry','clap','pray','thanks','thumbs_down',
    'fire','rocket','celebrate','confused','disagree'
  );
exception when duplicate_object then null; end $$;

create table if not exists public.reactions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  target_type public.reaction_target_type not null,
  target_id uuid not null,
  reaction public.reaction_type not null,
  created_at timestamptz not null default now(),
  constraint reactions_unique_user_target unique (user_id, target_type, target_id)
);

-- Indexes to speed up summaries and user lookups
create index if not exists reactions_target_idx on public.reactions (target_type, target_id);
create index if not exists reactions_user_idx on public.reactions (user_id);

-- RLS policies (follow existing style; service role will bypass)
alter table public.reactions enable row level security;

-- Anyone authenticated can read reactions (adjust as needed)
drop policy if exists reactions_select on public.reactions;
create policy reactions_select on public.reactions
for select
using ( auth.uid() is not null );

-- Only the owner can insert their own reactions
drop policy if exists reactions_insert on public.reactions;
create policy reactions_insert on public.reactions
for insert
with check ( auth.uid() = user_id );

-- Disallow updates to keep reactions immutable; clients should DELETE then INSERT
-- (No update policy)

-- Only the owner can delete their own reactions
drop policy if exists reactions_delete on public.reactions;
create policy reactions_delete on public.reactions
for delete
using ( auth.uid() = user_id );

-- Optional: admin override can be added later mirroring forum/blog policies via is_admin(auth.uid())

-- End of migration
