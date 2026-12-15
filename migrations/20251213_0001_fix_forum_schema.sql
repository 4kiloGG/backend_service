-- Fix forum schema mismatches with the API
-- Date: 2025-12-13
--
-- 1. forum_comments.parent_comment_id -> parent_id (services/forum.py uses parent_id)
-- 2. forum_posts.category CHECK now accepts all values in schemas/forum.py
--    (general, spiritual, academic, help, course, recording)
--
-- Idempotent: safe to run more than once.

-- 1. Column rename ---------------------------------------------------------
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name = 'forum_comments'
      AND column_name = 'parent_comment_id'
  ) AND NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name = 'forum_comments'
      AND column_name = 'parent_id'
  ) THEN
    ALTER TABLE public.forum_comments RENAME COLUMN parent_comment_id TO parent_id;
  END IF;
END $$;

-- Index that follows the renamed column
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public' AND c.relname = 'forum_comments_parent_idx'
  ) AND NOT EXISTS (
    SELECT 1 FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public' AND c.relname = 'forum_comments_parent_id_idx'
  ) THEN
    ALTER INDEX public.forum_comments_parent_idx RENAME TO forum_comments_parent_id_idx;
  END IF;
END $$;
CREATE INDEX IF NOT EXISTS forum_comments_parent_id_idx
  ON public.forum_comments (parent_id);

-- 2. Category CHECK --------------------------------------------------------
DO $$
DECLARE
  con record;
BEGIN
  FOR con IN
    SELECT c.conname
    FROM pg_constraint c
    JOIN pg_class t ON t.oid = c.conrelid
    JOIN pg_namespace n ON n.oid = t.relnamespace
    WHERE n.nspname = 'public'
      AND t.relname = 'forum_posts'
      AND c.contype = 'c'
      AND pg_get_constraintdef(c.oid) ILIKE '%category%'
  LOOP
    EXECUTE format('ALTER TABLE public.forum_posts DROP CONSTRAINT %I', con.conname);
  END LOOP;
END $$;

ALTER TABLE public.forum_posts
  ADD CONSTRAINT forum_posts_category_check
  CHECK (category IN ('general','spiritual','academic','help','course','recording'));

-- End of migration
