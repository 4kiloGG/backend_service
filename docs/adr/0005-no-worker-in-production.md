# GitHub Actions runs the scheduled jobs; production has no worker

Automatic completion of runs, event reminders, scheduled reports and yearly graduation need something that runs on a clock. Celery with a scheduler needs a second paid service and a hosted Redis. We let GitHub Actions call protected endpoints (`/internal/cron/*`) instead, and the API sends notifications itself when no Celery broker is set. The Celery code stays and is used by Docker Compose, so a worker can be added later by setting `CELERY_BROKER_URL`.

## Consequences

- Jobs can start some minutes late, because GitHub doesn't promise exact times. Event reminders therefore look for everything that is due, not for an exact minute.
- The same job can arrive twice. Each one claims its row in the database before acting.
- GitHub switches off scheduled workflows in a public repository after 60 days without activity, so check the Actions tab after a quiet period.
- `CRON_SECRET` must match in Render and in the repository's secrets.
