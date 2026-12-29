-- Forum and blog posts carry their comment count, kept by triggers (ticket 11).
-- A comment counts while visible: forum comments without deleted_at, blog comments
-- with is_deleted false. Safe to run more than once.

alter table public.forum_posts add column if not exists comment_count integer not null default 0;
alter table public.blog_posts add column if not exists comment_count integer not null default 0;

-- A change to the count alone isn't an edit: leave updated_at as it was.
drop trigger if exists forum_posts_touch_updated on public.forum_posts;
create trigger forum_posts_touch_updated
    before update on public.forum_posts
    for each row
    when ((to_jsonb(new) - 'comment_count' - 'updated_at') is distinct from (to_jsonb(old) - 'comment_count' - 'updated_at'))
    execute function public.touch_updated_at();

drop trigger if exists blog_posts_touch_updated on public.blog_posts;
create trigger blog_posts_touch_updated
    before update on public.blog_posts
    for each row
    when ((to_jsonb(new) - 'comment_count' - 'updated_at') is distinct from (to_jsonb(old) - 'comment_count' - 'updated_at'))
    execute function public.touch_updated_at();

-- Security definer: the count moves whoever wrote the comment, whatever their row rules.
create or replace function public.forum_comments_keep_count() returns trigger
language plpgsql security definer set search_path = public as $$
declare
    was_visible boolean := false;
    is_visible boolean := false;
begin
    if tg_op in ('UPDATE', 'DELETE') then
        was_visible := old.deleted_at is null;
    end if;
    if tg_op in ('INSERT', 'UPDATE') then
        is_visible := new.deleted_at is null;
    end if;
    if tg_op = 'UPDATE' and old.post_id = new.post_id and was_visible = is_visible then
        return null;
    end if;
    if was_visible then
        update public.forum_posts set comment_count = greatest(comment_count - 1, 0) where id = old.post_id;
    end if;
    if is_visible then
        update public.forum_posts set comment_count = comment_count + 1 where id = new.post_id;
    end if;
    return null;
end;
$$;

drop trigger if exists forum_comments_keep_count on public.forum_comments;
create trigger forum_comments_keep_count
    after insert or delete or update of deleted_at, post_id on public.forum_comments
    for each row execute function public.forum_comments_keep_count();

create or replace function public.blog_comments_keep_count() returns trigger
language plpgsql security definer set search_path = public as $$
declare
    was_visible boolean := false;
    is_visible boolean := false;
begin
    if tg_op in ('UPDATE', 'DELETE') then
        was_visible := not old.is_deleted;
    end if;
    if tg_op in ('INSERT', 'UPDATE') then
        is_visible := not new.is_deleted;
    end if;
    if tg_op = 'UPDATE' and old.post_id = new.post_id and was_visible = is_visible then
        return null;
    end if;
    if was_visible then
        update public.blog_posts set comment_count = greatest(comment_count - 1, 0) where id = old.post_id;
    end if;
    if is_visible then
        update public.blog_posts set comment_count = comment_count + 1 where id = new.post_id;
    end if;
    return null;
end;
$$;

drop trigger if exists blog_comments_keep_count on public.blog_comments;
create trigger blog_comments_keep_count
    after insert or delete or update of is_deleted, post_id on public.blog_comments
    for each row execute function public.blog_comments_keep_count();

-- Backfill (and repair on a re-run). Only rows whose count is wrong are touched.
update public.forum_posts p
set comment_count = c.n
from (
    select p2.id, count(fc.id) filter (where fc.deleted_at is null)::integer as n
    from public.forum_posts p2
    left join public.forum_comments fc on fc.post_id = p2.id
    group by p2.id
) c
where c.id = p.id and p.comment_count is distinct from c.n;

update public.blog_posts p
set comment_count = c.n
from (
    select p2.id, count(bc.id) filter (where not bc.is_deleted)::integer as n
    from public.blog_posts p2
    left join public.blog_comments bc on bc.post_id = p2.id
    group by p2.id
) c
where c.id = p.id and p.comment_count is distinct from c.n;

comment on column public.forum_posts.comment_count is 'Visible comments (deleted_at null); kept by forum_comments_keep_count.';
comment on column public.blog_posts.comment_count is 'Visible comments (is_deleted false); kept by blog_comments_keep_count.';
