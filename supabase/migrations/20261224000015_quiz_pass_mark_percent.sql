-- The quiz pass mark is a percentage of the quiz's points (0-100), no longer a number of points.
-- A mark above the quiz's total could never be reached, so it was meant as a percentage: keep it.
-- Converts once: the 0-100 rule below marks a table that is already converted.
do $$
begin
    if exists (
        select 1 from pg_constraint
        where conrelid = 'public.course_week_quizzes'::regclass
          and conname = 'course_week_quizzes_passing_score_check'
          and pg_get_constraintdef(oid) like '%100%'
    ) then
        return;
    end if;

    update public.course_week_quizzes q
    set passing_score = case
        when q.passing_score > totals.points then least(q.passing_score, 100)
        else greatest(1, q.passing_score * 100 / totals.points)  -- rounds down, so the same scores still pass
    end
    from (
        select z.id, coalesce(sum(p.points), 0) as points
        from public.course_week_quizzes z
        left join public.course_week_quiz_questions p on p.quiz_id = z.id
        group by z.id
    ) totals
    where totals.id = q.id and q.passing_score > 0;
end $$;

alter table public.course_week_quizzes drop constraint if exists course_week_quizzes_passing_score_check;
alter table public.course_week_quizzes
    add constraint course_week_quizzes_passing_score_check check (passing_score between 0 and 100);

comment on column public.course_week_quizzes.passing_score is 'Pass mark as a percentage of the quiz''s points, 0-100.';
