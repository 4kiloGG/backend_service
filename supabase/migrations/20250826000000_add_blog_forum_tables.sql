-- Blog & Forum initial schema + basic RLS policies
-- Date: 2025-08-26

-- Helper: optional is_admin() function (adjust logic to your roles table if different)
CREATE OR REPLACE FUNCTION public.is_admin(uid uuid)
RETURNS boolean AS $$
  SELECT EXISTS (
    SELECT 1 FROM students s
    WHERE s.user_id = uid AND s.role IN ('admin')
  );
$$ LANGUAGE sql STABLE;

-- BLOG TABLES ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.blog_posts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  slug text NOT NULL UNIQUE,
  title text NOT NULL,
  summary text,
  body_markdown text NOT NULL,
  hero_image_path text,
  images jsonb NOT NULL DEFAULT '[]', -- array of { path, alt, order }
  tags text[] NOT NULL DEFAULT '{}',
  author_user_id uuid NOT NULL,
  status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','published')),
  published_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);

CREATE INDEX IF NOT EXISTS blog_posts_status_published_at_idx ON public.blog_posts (status, published_at DESC);
CREATE INDEX IF NOT EXISTS blog_posts_created_at_idx ON public.blog_posts (created_at DESC);
CREATE INDEX IF NOT EXISTS blog_posts_tags_idx ON public.blog_posts USING gin (tags);

-- FORUM TABLES --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.forum_posts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  title text NOT NULL,
  body_markdown text NOT NULL,
  category text NOT NULL DEFAULT 'general' CHECK (category IN ('general','spiritual','academic','help')),
  images jsonb NOT NULL DEFAULT '[]', -- array of { path, alt, order }
  tags text[] NOT NULL DEFAULT '{}',
  author_user_id uuid NOT NULL,
  locked boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX IF NOT EXISTS forum_posts_category_created_at_idx ON public.forum_posts (category, created_at DESC);
CREATE INDEX IF NOT EXISTS forum_posts_created_at_idx ON public.forum_posts (created_at DESC);
CREATE INDEX IF NOT EXISTS forum_posts_tags_idx ON public.forum_posts USING gin (tags);

CREATE TABLE IF NOT EXISTS public.forum_comments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  post_id uuid NOT NULL REFERENCES public.forum_posts(id) ON DELETE CASCADE,
  parent_comment_id uuid REFERENCES public.forum_comments(id) ON DELETE CASCADE,
  depth int NOT NULL DEFAULT 0 CHECK (depth BETWEEN 0 AND 4),
  body_markdown text NOT NULL,
  author_user_id uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz
);
CREATE INDEX IF NOT EXISTS forum_comments_post_created_idx ON public.forum_comments (post_id, created_at);
CREATE INDEX IF NOT EXISTS forum_comments_parent_idx ON public.forum_comments (parent_comment_id);

-- BASIC RLS -----------------------------------------------------------------
ALTER TABLE public.blog_posts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.forum_posts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.forum_comments ENABLE ROW LEVEL SECURITY;

-- BLOG POLICIES
drop policy if exists blog_public_select on public.blog_posts;
CREATE POLICY blog_public_select ON public.blog_posts
FOR SELECT
USING ( deleted_at IS NULL AND (status = 'published') );

drop policy if exists blog_author_manage on public.blog_posts;
CREATE POLICY blog_author_manage ON public.blog_posts
FOR ALL
USING ( auth.uid() = author_user_id )
WITH CHECK ( auth.uid() = author_user_id );

drop policy if exists blog_admin_all on public.blog_posts;
CREATE POLICY blog_admin_all ON public.blog_posts
FOR ALL
USING ( is_admin(auth.uid()) )
WITH CHECK ( true );

-- FORUM POLICIES
drop policy if exists forum_public_select on public.forum_posts;
CREATE POLICY forum_public_select ON public.forum_posts
FOR SELECT
USING ( deleted_at IS NULL );

drop policy if exists forum_user_insert_post on public.forum_posts;
CREATE POLICY forum_user_insert_post ON public.forum_posts
FOR INSERT
WITH CHECK ( auth.uid() = author_user_id );

drop policy if exists forum_user_update_own_post on public.forum_posts;
CREATE POLICY forum_user_update_own_post ON public.forum_posts
FOR UPDATE
USING ( auth.uid() = author_user_id AND deleted_at IS NULL );

drop policy if exists forum_user_delete_own_post on public.forum_posts;
CREATE POLICY forum_user_delete_own_post ON public.forum_posts
FOR DELETE
USING ( auth.uid() = author_user_id AND deleted_at IS NULL );

drop policy if exists forum_admin_all_posts on public.forum_posts;
CREATE POLICY forum_admin_all_posts ON public.forum_posts
FOR ALL
USING ( is_admin(auth.uid()) )
WITH CHECK ( true );

-- FORUM COMMENTS POLICIES
drop policy if exists forum_public_select_comments on public.forum_comments;
CREATE POLICY forum_public_select_comments ON public.forum_comments
FOR SELECT
USING ( deleted_at IS NULL );

drop policy if exists forum_user_insert_comment on public.forum_comments;
CREATE POLICY forum_user_insert_comment ON public.forum_comments
FOR INSERT
WITH CHECK ( auth.uid() = author_user_id );

drop policy if exists forum_user_update_own_comment on public.forum_comments;
CREATE POLICY forum_user_update_own_comment ON public.forum_comments
FOR UPDATE
USING ( auth.uid() = author_user_id AND deleted_at IS NULL );

drop policy if exists forum_user_delete_own_comment on public.forum_comments;
CREATE POLICY forum_user_delete_own_comment ON public.forum_comments
FOR DELETE
USING ( auth.uid() = author_user_id AND deleted_at IS NULL );

drop policy if exists forum_admin_all_comments on public.forum_comments;
CREATE POLICY forum_admin_all_comments ON public.forum_comments
FOR ALL
USING ( is_admin(auth.uid()) )
WITH CHECK ( true );

-- Triggers to maintain updated_at (optional, lightweight)
CREATE OR REPLACE FUNCTION public.touch_updated_at() RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

drop trigger if exists blog_posts_touch_updated on public.blog_posts;
CREATE TRIGGER blog_posts_touch_updated
BEFORE UPDATE ON public.blog_posts
FOR EACH ROW EXECUTE FUNCTION public.touch_updated_at();

drop trigger if exists forum_posts_touch_updated on public.forum_posts;
CREATE TRIGGER forum_posts_touch_updated
BEFORE UPDATE ON public.forum_posts
FOR EACH ROW EXECUTE FUNCTION public.touch_updated_at();

drop trigger if exists forum_comments_touch_updated on public.forum_comments;
CREATE TRIGGER forum_comments_touch_updated
BEFORE UPDATE ON public.forum_comments
FOR EACH ROW EXECUTE FUNCTION public.touch_updated_at();

-- Images JSON structure / length constraints (dropped first so the migration can run again)
ALTER TABLE public.blog_posts DROP CONSTRAINT IF EXISTS blog_posts_images_is_array;
ALTER TABLE public.blog_posts ADD CONSTRAINT blog_posts_images_is_array
CHECK (jsonb_typeof(images) = 'array');

ALTER TABLE public.blog_posts DROP CONSTRAINT IF EXISTS blog_posts_images_len;
ALTER TABLE public.blog_posts ADD CONSTRAINT blog_posts_images_len
CHECK (jsonb_array_length(images) <= 12);

ALTER TABLE public.forum_posts DROP CONSTRAINT IF EXISTS forum_posts_images_is_array;
ALTER TABLE public.forum_posts ADD CONSTRAINT forum_posts_images_is_array
CHECK (jsonb_typeof(images) = 'array');

ALTER TABLE public.forum_posts DROP CONSTRAINT IF EXISTS forum_posts_images_len;
ALTER TABLE public.forum_posts ADD CONSTRAINT forum_posts_images_len
CHECK (jsonb_array_length(images) <= 6);

-- End of migration