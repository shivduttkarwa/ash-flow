# Deployment

Runbook for putting Ash Flow into production, and for keeping it there.

---

## 1. Target architecture

```
                    Internet
                       │
                 ┌─────▼─────┐
                 │ CloudFront│   static assets, TLS, WAF
                 └─────┬─────┘
                       │
              ┌────────▼────────┐
              │  ALB / Nginx    │   TLS termination, rate limiting
              └───┬─────────┬───┘
                  │         │
        ┌─────────▼──┐   ┌──▼──────────────┐
        │  Next.js   │   │ Gunicorn/Django │
        │  :3000     │   │ :8000           │
        └────────────┘   └──┬───────┬──────┘
                            │       │
        ┌───────────────────┘       └──────────────┐
        │                                          │
┌───────▼────────┐  ┌──────────────┐  ┌────────────▼─────┐
│ RDS PostgreSQL │  │  ElastiCache │  │  S3 (private)    │
│ Multi-AZ       │  │  Redis       │  │  versioned       │
└────────────────┘  └───────┬──────┘  └──────────────────┘
                            │
                 ┌──────────▼──────────┐
                 │ Celery worker + beat│
                 └─────────────────────┘
```

Run at least two Gunicorn instances and two Celery workers across availability zones.
**Run exactly one Celery Beat.** Two beats would fire the same schedule twice — the
`(schedule, patient, period_key)` unique index means that produces no duplicate
assignments, but it does waste work and can double-send notifications.

---

## 2. Before the first deploy

- [ ] `SECRET_KEY` generated from a CSPRNG (50+ characters) and stored in a secret manager
- [ ] `DEBUG=0`
- [ ] `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS` set to real hostnames
- [ ] `EXPOSE_OTP_IN_RESPONSE` unset (production settings force it off regardless)
- [ ] TLS certificate installed; `SECURE_SSL_REDIRECT=1`
- [ ] Database created, credentials scoped to that database only
- [ ] S3 bucket created, **public access blocked**, versioning on, CORS allowing only your
      frontend origin for `PUT` and `GET`
- [ ] SMTP credentials verified (send yourself a password reset)
- [ ] Automated backups enabled with a tested restore

### Required S3 bucket CORS

```json
[
  {
    "AllowedHeaders": ["Content-Type"],
    "AllowedMethods": ["PUT", "GET"],
    "AllowedOrigins": ["https://ashflow.example.com"],
    "ExposeHeaders": ["ETag"],
    "MaxAgeSeconds": 3000
  }
]
```

Browsers upload directly to S3 with a signed URL, so the bucket must accept the request —
but only from your origin, and only for those two methods.

---

## 3. Deploying

```bash
git pull
cp .env.example .env          # or inject variables from your secret manager

docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml run --rm backend python manage.py migrate --no-input
docker compose -f docker-compose.prod.yml up -d
```

`collectstatic` runs during the backend image build, so static files are already in the
image and served by WhiteNoise behind Nginx.

### First-run setup

```bash
docker compose -f docker-compose.prod.yml exec backend python manage.py createsuperuser
```

Then, in the Django admin, create the organization and its owner membership. After that,
everything is done through the app.

### Zero-downtime notes

Migrations run before the new containers start. Keep them backwards compatible with the
running version — add columns as nullable first, backfill, then tighten in a later release.
Never edit a migration that has been applied in production.

---

## 4. Health checks

| Endpoint | Meaning | Use for |
| --- | --- | --- |
| `GET /health/` | Process is alive. Touches nothing. | Liveness probe |
| `GET /ready/` | Database and cache are reachable. | Readiness probe, load balancer |

`/ready/` returns `503` when a dependency is down, so the load balancer stops sending it
traffic. Neither endpoint reveals versions, hostnames or configuration.

Suggested ALB settings: interval 30s, timeout 5s, healthy 2, unhealthy 3, path `/ready/`.

---

## 5. Scaling

| Symptom | First move |
| --- | --- |
| Slow API responses | More Gunicorn workers (`2 × cores + 1`), check for N+1 queries |
| Celery queue backing up | More workers; split notifications onto their own queue |
| Database CPU high | Read replica for reports; check indexes with `EXPLAIN ANALYZE` |
| Redis memory growing | Shorten cache TTLs; confirm throttle keys are expiring |
| Slow patient list | It is already server-paginated; check the search path is using indexes |

Gunicorn is configured with `--max-requests 1000 --max-requests-jitter 100` so workers
recycle and any slow leak is bounded.

---

## 6. Backups

### PostgreSQL

Automated snapshots (RDS: 30-day retention, point-in-time recovery on). Plus a nightly
logical dump for portability:

```bash
pg_dump --format=custom --no-owner --no-acl \
  --file="ashflow-$(date +%F).dump" "$DATABASE_URL"

aws s3 cp "ashflow-$(date +%F).dump" s3://ashflow-backups/postgres/ \
  --sse aws:kms --storage-class STANDARD_IA
```

### S3 documents

Enable **versioning** and a lifecycle rule (for example: transition to Glacier after 90
days, expire noncurrent versions after 365). Enable cross-region replication if your
retention policy requires it.

### Restore drill

**A backup you have never restored is not a backup.** Run this quarterly:

```bash
createdb ashflow_restore_test
pg_restore --no-owner --no-acl --dbname=ashflow_restore_test ashflow-2026-08-21.dump

DATABASE_URL=postgres://…/ashflow_restore_test python manage.py migrate --check
DATABASE_URL=postgres://…/ashflow_restore_test python manage.py shell -c "
from apps.submissions.models import Submission
from apps.patients.models import Patient
print('patients:', Patient.objects.count())
print('submissions:', Submission.objects.count())
"
```

Record the date, the dump used, how long it took and the row counts. Then drop the database.

### Retention

| Data | Retention | Why |
| --- | --- | --- |
| Database snapshots | 30 days PITR + 12 monthly | Operational recovery |
| Document versions | 365 days noncurrent | Recover an overwritten upload |
| Audit log | Indefinite | It is the compliance record |
| Access challenges | 2 days (purged nightly) | Spent one-time codes have no value |
| Pending uploads | 24 hours (purged nightly) | Abandoned browser uploads |

---

## 7. Monitoring

Logs are structured JSON, one object per line, with `request_id`, `user_id`,
`organization_id`, `path`, `status_code` and `duration_ms`. Ship them to CloudWatch, Loki
or your aggregator of choice.

Alert on:

| Alert | Threshold |
| --- | --- |
| 5xx rate | > 1% over 5 minutes |
| p95 latency | > 1s over 10 minutes |
| Celery queue depth | > 1000 for 10 minutes |
| Failed notifications | > 20 in an hour |
| `/ready/` failing | 2 consecutive checks |
| Database connections | > 80% of `max_connections` |
| Certificate expiry | < 21 days |

Useful queries once the logs are indexed:

```
# Slowest endpoints
duration_ms > 1000 | stats count() by path

# Errors for one user's report
request_id = "6f1c2b…"

# Failed sign-in attempts
action = "USER_LOGIN_FAILED" | stats count() by email_domain
```

---

## 8. Routine maintenance

| Task | Frequency |
| --- | --- |
| Review the audit log for unexpected access | Weekly |
| Check failed notifications | Weekly |
| Apply dependency security updates | Monthly |
| Restore drill | Quarterly |
| Review memberships and remove leavers | Quarterly |
| Rotate `SECRET_KEY` | Annually (invalidates all sessions) |
| Review S3 lifecycle and costs | Annually |

Rotating `SECRET_KEY` signs everyone out and invalidates outstanding password-reset links
and patient portal sessions. Existing *access grants* keep working, because those are
hashed rather than signed. Announce it before you do it.

---

## 9. Troubleshooting

**Patients say the link does not work.** Check the grant in the admin: expired, revoked, or
the patient archived. Issue a fresh one from the patient's Portal access tab.

**No emails.** Check `EMAIL_*` settings, then `Notification` rows with `status=FAILED` —
`last_error` says why. `notifications.retry_failed` re-queues them every 30 minutes.

**Schedules are not generating.** Confirm exactly one Celery Beat is running, that the
schedule is active and started, that the form has a published version, and that the lead
time window has arrived. `POST /api/v1/schedules/{id}/run-now/` forces a run and reports
what it created and skipped.

**CSRF failures after deploy.** `CSRF_TRUSTED_ORIGINS` must include the scheme
(`https://…`), and Nginx must pass `X-Forwarded-Proto`.

**Uploads fail in the browser.** Almost always bucket CORS. Confirm `PUT` is allowed from
your exact frontend origin.
