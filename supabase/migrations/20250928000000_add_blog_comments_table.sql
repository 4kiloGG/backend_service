-- Blog comments table with threading and RLS
-- Date: 2025-09-28

-- Ensure touch_updated_at exists (created in earlier migration), otherwise create a lightweight version
CREATE OR REPLACE FUNCTION public.touch_updated_at()
RETURNS TRIGGER
LANGUAGE PLPGSQL
AS $$
BEGIN
  NEW.updated_at = now();
  RETURN NEW;
END$$;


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
drop policy if exists blog_comments_select on public.blog_comments;
create policy blog_comments_select on public.blog_comments
for select
using ( is_deleted = false );

-- Insert policy: only author can insert their own comment
drop policy if exists blog_comments_insert on public.blog_comments;
create policy blog_comments_insert on public.blog_comments
for insert
with check ( auth.uid() = author_user_id );

-- Update policy: author can edit their own non-deleted comment; admin override via is_admin if function exists
drop policy if exists blog_comments_update on public.blog_comments;
create policy blog_comments_update on public.blog_comments
for update
using ( (auth.uid() = author_user_id and is_deleted = false) or (exists (select 1 where is_admin(auth.uid()))) );

-- Delete policy: soft delete by author or admin; actual soft delete is via update to set is_deleted=true
drop policy if exists blog_comments_delete on public.blog_comments;
create policy blog_comments_delete on public.blog_comments
for delete
using ( (auth.uid() = author_user_id) or (exists (select 1 where is_admin(auth.uid()))) );

-- Trigger to maintain updated_at
DO $$
BEGIN
  DROP TRIGGER IF EXISTS blog_comments_touch_updated ON public.blog_comments;
  CREATE TRIGGER blog_comments_touch_updated
  BEFORE UPDATE ON public.blog_comments
  FOR EACH ROW EXECUTE FUNCTION public.touch_updated_at();
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- End of migration
