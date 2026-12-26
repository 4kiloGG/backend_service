-- Every event has an end and a QR live window; a student counts once per event (ticket 08).
-- Safe to run more than once.

alter table public.events add column if not exists qr_opens_at timestamptz;
alter table public.events add column if not exists qr_closes_at timestamptz;

-- Events saved without an end, or with an end not after the start, are treated as
-- lasting 3 hours (spec: Events).
update public.events
set ends_at = starts_at + interval '3 hours'
where ends_at is null or ends_at <= starts_at;

-- Default window: from 12 hours before the start until the end.
update public.events set qr_opens_at = starts_at - interval '12 hours' where qr_opens_at is null;
update public.events set qr_closes_at = ends_at where qr_closes_at is null or qr_closes_at > ends_at;
update public.events set qr_opens_at = starts_at - interval '12 hours' where qr_opens_at >= qr_closes_at;

-- Writers other than the API (dashboard, SQL) get the default window too.
create or replace function public.events_fill_qr_window()
returns trigger
language plpgsql
as $$
begin
    if new.qr_opens_at is null then
        new.qr_opens_at := new.starts_at - interval '12 hours';
    end if;
    if new.qr_closes_at is null then
        new.qr_closes_at := new.ends_at;
    end if;
    return new;
end;
$$;

drop trigger if exists events_fill_qr_window on public.events;
create trigger events_fill_qr_window
    before insert on public.events
    for each row execute function public.events_fill_qr_window();

alter table public.events alter column ends_at set not null;
alter table public.events alter column qr_opens_at set not null;
alter table public.events alter column qr_closes_at set not null;

alter table public.events drop constraint if exists events_ends_after_start;
alter table public.events add constraint events_ends_after_start check (ends_at > starts_at);
alter table public.events drop constraint if exists events_qr_window_order;
alter table public.events add constraint events_qr_window_order check (qr_opens_at < qr_closes_at);
alter table public.events drop constraint if exists events_qr_window_within_event;
alter table public.events add constraint events_qr_window_within_event check (qr_closes_at <= ends_at);

-- One counted record per student per event. Existing repeats stay as history,
-- pointing at the record that counts.
alter table public.attendance add column if not exists duplicate_of uuid;

with ranked as (
    select id,
           first_value(id) over (
               partition by student_id, event_id
               order by "timestamp", id
           ) as kept_id
    from public.attendance
    where event_id is not null
      and duplicate_of is null
)
update public.attendance a
set duplicate_of = r.kept_id
from ranked r
where a.id = r.id
  and r.id <> r.kept_id;

create unique index if not exists attendance_once_per_event
    on public.attendance (student_id, event_id)
    where event_id is not null and duplicate_of is null;

comment on column public.events.qr_opens_at is 'When the event QR starts being accepted; default 12 hours before the start.';
comment on column public.events.qr_closes_at is 'When the event QR stops being accepted; at the latest the end.';
comment on column public.attendance.duplicate_of is 'Set on a repeat event check-in from before one-per-event counting: the record that counts.';
