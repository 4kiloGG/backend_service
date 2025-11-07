-- Row Level Security policies for course curriculum tables
-- Generated on 2025-11-06
-- Relies on the helper function public.is_enrolled(course uuid) defined in earlier migrations.

-- Helper to check if caller is admin or course manager
create or replace function public.has_course_admin_role()
returns boolean language sql stable as $$
  select lower(coalesce(auth.jwt() ->> 'role', '')) in ('admin', 'course_manager');
$$;

-- Helper to determine whether the current user can view a course offering
create or replace function public.offering_is_visible(offering uuid)
returns boolean language sql stable as $$
  select public.has_course_admin_role()
         or public.is_enrolled((select course_id from course_offerings where id = offering limit 1));
$$;

-- Helper to determine whether a week is visible to the caller (published + enrolled)
create or replace function public.week_is_visible(week uuid)
returns boolean language sql stable as $$
  with data as (
    select cw.is_published,
           cw.released_at,
           co.course_id
    from course_weeks cw
    join course_offerings co on co.id = cw.offering_id
    where cw.id = week
    limit 1
  )
  select public.has_course_admin_role()
         or (
           exists(select 1 from data)
           and (select is_published from data)
           and (
             coalesce((select released_at from data) <= timezone('utc', now()), true)
           )
           and public.is_enrolled((select course_id from data))
         );
$$;

-- Helper to determine whether a session is visible
create or replace function public.session_is_visible(session uuid)
returns boolean language sql stable as $$
  with data as (
    select cs.week_id,
           cw.offering_id,
           co.course_id
    from course_chapter_sessions cs
    join course_weeks cw on cw.id = cs.week_id
    join course_offerings co on co.id = cw.offering_id
    where cs.id = session
    limit 1
  )
  select public.has_course_admin_role()
         or (
           exists(select 1 from data)
           and public.week_is_visible((select week_id from data))
         );
$$;

-- Helper to determine chapter visibility (any visible session)
create or replace function public.chapter_is_visible(chapter uuid)
returns boolean language sql stable as $$
  select public.has_course_admin_role()
         or exists (
           select 1
           from course_chapter_sessions cs
           where cs.chapter_id = chapter
             and public.session_is_visible(cs.id)
         );
$$;

-- Enable RLS on new tables
alter table if exists course_offerings enable row level security;
alter table if exists course_weeks enable row level security;
alter table if exists course_chapters enable row level security;
alter table if exists course_chapter_sessions enable row level security;
alter table if exists course_session_blocks enable row level security;
alter table if exists course_session_resources enable row level security;

-- Drop existing policies if re-running (idempotent)
drop policy if exists offerings_select on course_offerings;
drop policy if exists offerings_admin_all on course_offerings;
drop policy if exists weeks_select on course_weeks;
drop policy if exists weeks_admin_all on course_weeks;
drop policy if exists chapters_select on course_chapters;
drop policy if exists chapters_admin_all on course_chapters;
drop policy if exists sessions_select on course_chapter_sessions;
drop policy if exists sessions_admin_all on course_chapter_sessions;
drop policy if exists blocks_select on course_session_blocks;
drop policy if exists blocks_admin_all on course_session_blocks;
drop policy if exists resources_select on course_session_resources;
drop policy if exists resources_admin_all on course_session_resources;

-- course_offerings
create policy offerings_select on course_offerings
for select using (
  public.has_course_admin_role() or public.offering_is_visible(id)
);

create policy offerings_admin_all on course_offerings
for all using (public.has_course_admin_role()) with check (public.has_course_admin_role());

-- course_weeks
create policy weeks_select on course_weeks
for select using (
  public.has_course_admin_role() or public.week_is_visible(id)
);

create policy weeks_admin_all on course_weeks
for all using (public.has_course_admin_role()) with check (public.has_course_admin_role());

-- course_chapters
create policy chapters_select on course_chapters
for select using (
  public.has_course_admin_role() or public.chapter_is_visible(id)
);

create policy chapters_admin_all on course_chapters
for all using (public.has_course_admin_role()) with check (public.has_course_admin_role());

-- course_chapter_sessions
create policy sessions_select on course_chapter_sessions
for select using (
  public.has_course_admin_role() or public.session_is_visible(id)
);

create policy sessions_admin_all on course_chapter_sessions
for all using (public.has_course_admin_role()) with check (public.has_course_admin_role());

-- course_session_blocks
create policy blocks_select on course_session_blocks
for select using (
  public.has_course_admin_role() or public.session_is_visible(session_id)
);

create policy blocks_admin_all on course_session_blocks
for all using (public.has_course_admin_role()) with check (public.has_course_admin_role());

-- course_session_resources
create policy resources_select on course_session_resources
for select using (
  public.has_course_admin_role() or public.session_is_visible((
    select session_id from course_session_blocks where id = course_session_resources.block_id
  ))
);

create policy resources_admin_all on course_session_resources
for all using (public.has_course_admin_role()) with check (public.has_course_admin_role());
