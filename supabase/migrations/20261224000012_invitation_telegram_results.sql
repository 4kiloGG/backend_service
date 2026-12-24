-- Each course invitation keeps its Telegram result, since messages now go out
-- after the admin's reply. Empty when Telegram wasn't chosen. Safe to run more than once.

alter table public.course_registration_requests add column if not exists telegram_status text;
alter table public.course_registration_requests add column if not exists telegram_error text;
alter table public.course_registration_requests add column if not exists telegram_sent_at timestamptz;

alter table public.course_registration_requests drop constraint if exists course_registration_requests_telegram_status_check;
alter table public.course_registration_requests add constraint course_registration_requests_telegram_status_check
    check (telegram_status in ('queued', 'sent', 'failed', 'skipped'));

comment on column public.course_registration_requests.telegram_status is 'queued until the background send finishes, then sent, failed or skipped; null when Telegram was not chosen.';
comment on column public.course_registration_requests.telegram_error is 'Why the Telegram message failed or was skipped, e.g. telegram_chat_not_linked or telegram_http_403.';

notify pgrst, 'reload schema';
