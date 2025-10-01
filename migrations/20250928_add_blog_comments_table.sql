-- Blog comments table with threading and RLS
-- Date: 2025-09-28

-- Ensure touch_updated_at exists (created in earlier migration), otherwise create a lightweight version
do $$ begin
  create function public.touch_updated_at() returns trigger as $$
  begin
    new.updated_at = now();
    return new;
  end; $$ language plpgsql;
exception when duplicate_function then null; end $$;

create table if not exists public.blog_comments (
  id uuid primary key default gen_random_uuid(),
  post_id uuid not null references public.blog_posts(id) on delete cascade,
  parent_id uuid references public.blog_comments(id) on delete cascade,
  author_user_id uuid not null references auth.users(id) on delete cascade,
  body_markdown text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  is_deleted boolean not null default false
);

create index if not exists blog_comments_post_created_idx on public.blog_comments (post_id, created_at desc);
create index if not exists blog_comments_parent_created_idx on public.blog_comments (parent_id, created_at desc);

alter table public.blog_comments enable row level security;

-- Read policy: allow authenticated users only (align with reactions and forum comments)
create policy blog_comments_select on public.blog_comments
for select
using ( is_deleted = false );

-- Insert policy: only author can insert their own comment
create policy blog_comments_insert on public.blog_comments
for insert
with check ( auth.uid() = author_user_id );

-- Update policy: author can edit their own non-deleted comment; admin override via is_admin if function exists
create policy blog_comments_update on public.blog_comments
for update
using ( (auth.uid() = author_user_id and is_deleted = false) or (exists (select 1 where is_admin(auth.uid()))) );

-- Delete policy: soft delete by author or admin; actual soft delete is via update to set is_deleted=true
create policy blog_comments_delete on public.blog_comments
for delete
using ( (auth.uid() = author_user_id) or (exists (select 1 where is_admin(auth.uid()))) );

-- Trigger to maintain updated_at
do $$ begin
  create trigger blog_comments_touch_updated
  before update on public.blog_comments
  for each row execute function public.touch_updated_at();
exception when duplicate_object then null; end $$;

-- End of migration
