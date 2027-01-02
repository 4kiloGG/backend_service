# Operations

How to run, release and look after the Gibi Gubae backend.

## Environments

| | Local | Dev | Live |
| --- | --- | --- | --- |
| API | `http://127.0.0.1:8000` | `backend-service-dev.onrender.com` | `backend-service-0duc.onrender.com` |
| Code | Your branch | Believed to deploy from `dev-main` | `main` |
| Database | Supabase on your computer | Hosted Supabase | Hosted Supabase |
| Used by | You | Trying changes | The app and the scheduled jobs |

On 2 January 2027 the dev server answered 500 on every request that reads the database, while `/health` worked. Someone with Render access needs to compare its Supabase settings and migrations with the live ones.

Develop and test locally. Don't use the live database for trying things out.

## Settings

Set these in `.env` locally and under Environment in Render. They are defined in `core/config.py`.

| Setting | Needed | What it is |
| --- | --- | --- |
| `SUPABASE_URL` | Always | The Supabase project's address |
| `SUPABASE_KEY` | Always | The anon key, used to sign people in |
| `SUPABASE_SERVICE_ROLE_KEY` | Always | Full database access. **Secret**: only ever on the server |
| `ENV` | Live | `production` on the live server. Turns on the strict checks and hides `/metrics` |
| `ATTENDANCE_QR_SECRET` | Live | Signs attendance QR codes. The server won't start in production without it |
| `APP_LATEST_VERSION`, `APP_DOWNLOAD_URL` | Optional | The newest shared APK, like `1.1.0`, and the `https://` link to its Telegram post. Older apps then show an update notice. Change both after sharing a new APK |
| `CRON_SECRET` | Live | Lets GitHub Actions run the scheduled jobs. Must equal the repository secret |
| `SENDER_EMAIL`, `SENDER_PASSWORD` | For email | The mailbox notifications are sent from |
| `SMTP_SERVER`, `SMTP_PORT`, `SMTP_USE_SSL`, `SMTP_TIMEOUT` | Optional | Default to Gmail on port 587. For port 465 set `SMTP_USE_SSL=true` |
| `APP_BASE_URL` | Optional | Base address for links in notifications |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `TELEGRAM_WEBHOOK_SECRET` | For Telegram | The bot. See [Telegram](#telegram-bot) |
| `MEDIA_BUCKET`, `PROFILE_BUCKET` | Optional | Storage bucket names |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `REDIS_URL`, `UPSTASH_*` | Leave empty live | Setting a broker sends large notifications to a worker. Without a running worker they would never be sent |
| `AUTO_APPROVE_REGISTRATIONS` | Never live | `true` makes new accounts active at once, for local testing |
| `ENABLE_AUTHZ` | Leave it out | `false` switches off every role check. Never use it on a server |

Generate a secret with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

## Supabase settings (hosted)

| Where | Setting |
| --- | --- |
| Authentication → URL Configuration | Site URL `https://backend-service-0duc.onrender.com/auth/confirm`, the page people see after confirming their email |
| Authentication → Emails → SMTP | Your own SMTP. Without it, Supabase emails only the project's own team, so students get no sign-up or reset emails ([guide](https://supabase.com/docs/guides/auth/auth-smtp)) |
| Authentication → Emails → Reset password | The content of `supabase/templates/recovery.html`. The default template sends only a link, which the app can't use |
| Authentication → Rate Limits | Raise the email limit if many students sign up or reset at the same time |

## Database migrations

Each change to the database is one file in `supabase/migrations/`, named `<14-digit time>_<name>.sql` and applied in name order.

**To write one**

1. Use a time later than the last file's.
2. Make it safe to run twice: `if not exists`, `create or replace`, drop then add for constraints. Be extra careful when it changes existing values.
3. Turn on row level security for every new table, and never grant a table to `anon` or `authenticated`: Supabase would serve it to anyone with the public key, past the API's rules. A new function needs `set search_path = public` and its `execute` right taken from `public, anon, authenticated`.
4. Check it: `npx supabase db reset`, then run your file a second time.
5. If a function changed, update `tests/fakes/db_functions.py` and add a test in `tests/local_stack/`.
6. **Production differs from a local database**: there `students.role` and `students.account_verified` are enums, here they are text. In SQL functions read them with `::text` and write them through a variable declared `students.role%type`. `tests/local_stack/check_enum_columns.sh` runs `change_account` on enum columns and rolls back.

**To apply them to the hosted database**, someone with access either runs `supabase db push` or pastes the new files into the SQL Editor, in name order. The pull request must say whether the migration goes before, after or together with the code.

`npx supabase db reset` deletes your local data. Never run it against a linked hosted project.

## Releasing

```mermaid
flowchart LR
  A[Branch] -->|pull request, CI passes| B[dev-main]
  B -->|release pull request, teammate approves| C[main]
  C --> D[Render deploys]
  D --> E[Check]
```

1. Open a pull request from `dev-main` into `main`. List the new migrations and settings in it.
2. Get a teammate's approval. `main` is protected and nobody goes around that.
3. Set new settings in Render **before** merging.
4. Merge, and apply the migrations at the moment the pull request says.
5. Check that `/health` answers, open one list that reads the database (`/announcements`), and look at the next run of "Scheduled Backend Jobs" in the Actions tab.
6. Release the app after the backend, because the app may need the new endpoints.

**To undo a release**, redeploy the previous version in Render. Migrations are not undone by that, so write them so the previous version still works, or say in the pull request that it won't.

Render runs `uvicorn main:app --host 0.0.0.0 --port $PORT` after `pip install -r requirements.txt`. The `Dockerfile` does the same.

## Scheduled jobs

They are GitHub Actions workflows ([what they do](architecture.md#scheduled-jobs)).

- They need the repository secret `CRON_SECRET`. The repository variable `BACKEND_URL` can point them at another server.
- Run one by hand in the Actions tab, with **Run workflow**.
- GitHub stops scheduled workflows in a public repository after 60 days without activity. Turn them on again in the Actions tab.

## Telegram bot

1. Create the bot with @BotFather and set the three `TELEGRAM_*` settings in Render.
2. Run `scripts/set_telegram_webhook.py` once, with `BACKEND_URL` set to the live address.
3. Test it: in the app, open More → Settings → Profile and link Telegram.

## Accounts

### Test accounts

For people who try the app before students do. The script makes one admin, one course manager, one QR moderator and six students in two Batches, each with its own random password. It works through the live backend as an admin, so it needs no Supabase keys.

```bash
pip install httpx
python scripts/create_test_accounts.py --email team.mailbox@gmail.com
```

- It asks for the email and password of someone who is **already an admin**.
- Use a mailbox on Google that you can read; AAU student addresses are. The accounts are `team.mailbox+gg-student1@gmail.com` and so on, and all their email arrives in that one mailbox, so password reset can be tested.
- To make a real person the admin instead of a test account, add `--admin-email person@example.com --admin-name "First Last"`.
- Passwords are saved to `~/gibi-test-accounts.csv`, readable only by you. Send each tester their own line in a private message, never in the group.
- Run it again to add missing accounts and put roles back. It never changes a password; use "Forgot password" in the app for that.
- **The admin account is a real admin.** It can see and change every student's data. Give it only to someone you would trust with that.
- After testing, [disable the accounts](#change-a-role-or-disable-an-account). Until then they count in the figures and reports as people named "Test".
- For a local backend, add `--api http://localhost:8000`.

For local work, `scripts/seed_demo_users.py` makes four accounts with a fixed password. That password is public, so the script refuses any database that isn't on your computer.

### Approve an account

In the app, an admin opens Pending User Approvals. Check that the person is a real student first.

### Change a role or disable an account

In the app, an admin opens Admin Dashboard → Students, chooses the person, and changes the role or disables the account there. To find staff, filter the list by role. Each change is logged, and [some are refused](roles-and-permissions.md#changing-a-role-or-an-account).

Use the Supabase SQL Editor only for what the app can't do. These changes skip the log and can take up to 5 minutes to work.

```sql
-- make the first admin, after they sign up in the app
update public.students set role = 'admin', account_verified = 'active' where email = 'name.ugr-1234-16@aau.edu.et';

-- disable every test account
update public.students set account_verified = 'disabled' where email like 'team.mailbox+gg-%@gmail.com';

-- see who has a staff role
select email, role, account_verified from public.students where role <> 'student' order by role;
```

Look at the last list from time to time, and after anyone leaves the team.

## Who needs access to what

| Service | For |
| --- | --- |
| GitHub `4kiloGG` | Code, pull requests, scheduled jobs and their secret |
| Render | Settings, logs, deploys |
| Supabase | Database, sign-in settings, email templates |
| Expo `4kilogg` | Building the app, push credentials |
| The sender mailbox and the Telegram bot | Email and Telegram messages |

At least two people should have access to each. If a secret may have leaked, make a new one where it was issued, set it in Render, and redeploy. A service role key that was ever sent in a chat counts as leaked.

## When something is wrong

| You see | Likely cause | Do |
| --- | --- | --- |
| The server won't start: "ATTENDANCE_QR_SECRET must be set" | The setting is missing | Set it in Render |
| 500 on everything that reads the database, `/health` fine | Wrong Supabase settings, or missing migrations | Read the Render log for that `request_id`; compare settings and migrations |
| Everyone gets `account_not_active` | Accounts are still `pending` | Approve them in the app |
| Students get no sign-up or reset emails | SMTP isn't set in Supabase, or the limit is reached | Check SMTP and Rate Limits |
| Reset emails contain a link and no code | The default template is in use | Paste `supabase/templates/recovery.html` |
| Check-in answers `no_course_week` or `week_not_published` | This meeting's week isn't published | A course manager publishes it, and the student scans again |
| Scheduled job fails with 401 or 503 | `CRON_SECRET` differs or is missing | Set the same value in Render and GitHub |
| No reminders or automatic completion | Scheduled workflows were switched off | Turn them on in the Actions tab |
| No push on phones | Firebase isn't set up in Expo | See the app's release guide |
| No Telegram messages | The bot isn't set, or the student hasn't linked it | Check the settings and the webhook |
| The first request is slow | The free Render service was asleep | `keepalive.yml` should prevent it |
