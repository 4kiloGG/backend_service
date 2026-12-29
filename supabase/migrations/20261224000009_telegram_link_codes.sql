-- One-time codes that link a student's Telegram chat (t.me/<bot>?start=<code>).
-- Only a hash of each code is stored; codes expire after 15 minutes and work once.
create table if not exists public.telegram_link_codes (
    id uuid primary key default gen_random_uuid(),
    student_id uuid not null references public.students(id) on delete cascade,
    code_hash text not null unique,
    expires_at timestamptz not null,
    used_at timestamptz,
    created_at timestamptz not null default now()
);

create index if not exists telegram_link_codes_student_idx on public.telegram_link_codes (student_id);

alter table public.telegram_link_codes enable row level security;

drop policy if exists telegram_link_codes_service_role_all on public.telegram_link_codes;
create policy telegram_link_codes_service_role_all
    on public.telegram_link_codes for all to service_role using (true) with check (true);

-- A Telegram chat belongs to one student at a time.
create unique index if not exists students_telegram_chat_id_unique
    on public.students (telegram_chat_id) where telegram_chat_id is not null;
