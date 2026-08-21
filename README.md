# Ash Flow — Patient Form & Monitoring Platform

Ash Flow replaces the clinic's paper round. Instead of staff carrying forms out to patients
and carrying them back, the clinic builds a form once, publishes a version of it, and sends
it to patients on a schedule. Patients complete it on their phone, staff see what has come
back, and every answer stays attached to the exact version of the form it was answered
against.

- **Backend** — Django 5.2 + Django REST Framework, PostgreSQL, Redis, Celery, Celery Beat
- **Frontend** — Next.js 15 (App Router) + TypeScript, Tailwind, Radix, TanStack Query
- **Storage** — S3-compatible private object storage (MinIO locally, S3 in production)
- **Tests** — 208 backend tests, 52 frontend tests, all passing

---

## Table of contents

1. [What it does](#what-it-does)
2. [Quick start with Docker](#quick-start-with-docker)
3. [Quick start without Docker](#quick-start-without-docker)
4. [Demo accounts](#demo-accounts)
5. [Repository layout](#repository-layout)
6. [Architecture](#architecture)
7. [Data model](#data-model)
8. [Authentication and permissions](#authentication-and-permissions)
9. [The form engine](#the-form-engine)
10. [Workflows](#workflows)
11. [Running the tests](#running-the-tests)
12. [API documentation](#api-documentation)
13. [Environment variables](#environment-variables)
14. [Production deployment](#production-deployment)
15. [Security notes](#security-notes)
16. [Known limitations](#known-limitations)

---

## What it does

| Problem with paper | How Ash Flow handles it |
| --- | --- |
| Forms get lost | Answers are stored in PostgreSQL the moment the patient submits |
| Hard to search | Server-side search across name, patient number, phone and email |
| Hard to compare visits | Side-by-side comparison of the same questions across submissions |
| Nobody knows who has replied | Assignment states, an overdue sweep and a submission inbox |
| Reminding patients is manual | Recurring schedules with automatic reminders and overdue notices |
| Changing a form loses history | Published form versions are immutable; submissions point at their version |
| No audit trail | Append-only audit log of every meaningful action |

---

## Quick start with Docker

One command brings up PostgreSQL, Redis, MinIO, the API, a Celery worker, Celery Beat and
the frontend:

```bash
cp .env.example .env          # then set SECRET_KEY to anything for local use
docker compose up --build
```

Seed the demo clinic once the stack is running:

```bash
docker compose exec backend python manage.py seed_demo_data
```

| Service | URL |
| --- | --- |
| Staff app | http://localhost:3000 |
| Patient portal | http://localhost:3000/portal |
| API | http://localhost:8000/api/v1/ |
| API docs (Swagger) | http://localhost:8000/api/docs/ |
| API docs (ReDoc) | http://localhost:8000/api/redoc/ |
| Django admin | http://localhost:8000/admin/ |
| MinIO console | http://localhost:9001 |

To read a patient's one-time code during development, set `EXPOSE_OTP_IN_RESPONSE=1` in
`.env` and restart the backend. The code is then returned by the OTP endpoint and shown in
the portal. **Never set this outside local development.**

---

## Quick start without Docker

You need Python 3.12+ (3.14 works), Node 20+, PostgreSQL 14+ and Redis.

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate                 # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp ../.env.example ../.env                # adjust DATABASE_URL and REDIS_URL

python manage.py migrate
python manage.py seed_demo_data           # development data only
python manage.py createsuperuser          # optional, for the Django admin
python manage.py runserver
```

In two more terminals:

```bash
cd backend && celery -A config worker --loglevel=info
cd backend && celery -A config beat  --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### No PostgreSQL to hand?

The test settings fall back to in-memory SQLite, so the whole suite runs with nothing
installed:

```bash
cd backend
DJANGO_SETTINGS_MODULE=config.settings.test python manage.py test
```

---

## Demo accounts

`seed_demo_data` creates **Demo Health Clinic** with the password `AshFlowDemo123!`:

| Email | Role | Can do |
| --- | --- | --- |
| `owner@example.com` | Owner | Everything, including transferring ownership |
| `admin@example.com` | Admin | Organization settings, members, publish forms |
| `staff@example.com` | Staff | Patients, forms, assignments, schedules, review |
| `doctor@example.com` | Reviewer | Read patients, review and reopen submissions |

It also creates five patients, three published forms (**Weekly Health Check** — including
the conditional medication question — **Medication Review** and **Patient Progress
Assessment**), assignments in every state, a reviewed submission history for comparison,
and a weekly Monday schedule. The command prints a secure portal link for each patient and
refuses to run when `DEBUG=False` unless you pass `--force`.

---

## Repository layout

```
ash-flow/
├── backend/
│   ├── config/                  Django project: settings/, urls, celery, wsgi, asgi
│   └── apps/
│       ├── common/              Base models, permissions, tenancy, errors, logging, seeds
│       ├── accounts/            Custom user, cookie JWT auth, password reset
│       ├── organizations/       Organization, Membership, capability matrix
│       ├── patients/            Patient records, secure access, OTP, portal API
│       ├── forms/               Field registry, schema validation, conditions, versioning
│       ├── assignments/         Assignment state machine, overdue and reminder sweeps
│       ├── submissions/         Draft autosave, transactional submit, review, reopen
│       ├── schedules/           Recurrence maths and idempotent generation
│       ├── notifications/       Provider abstraction, templates, Celery delivery
│       ├── documents/           Private S3 metadata, signed upload/download
│       ├── audit/               Append-only audit trail
│       └── reports/             Dashboard and reporting aggregates
├── frontend/
│   └── src/
│       ├── app/
│       │   ├── (auth)/          Login, forgot password, reset password
│       │   ├── (staff)/         Dashboard, patients, forms, assignments, submissions,
│       │   │                    schedules, reports, audit, settings
│       │   └── portal/          Patient portal (mobile-first)
│       ├── components/ui/       Radix-based primitives
│       ├── components/common/   Page header, states, filters, confirm dialog
│       ├── features/
│       │   ├── forms/engine/    The shared form renderer, conditions, validation
│       │   ├── forms/builder/   Palette, canvas, settings panel, schema actions
│       │   └── …                auth, patients, assignments, submissions, schedules,
│       │                        reports, portal
│       ├── lib/api/             Typed API client, endpoints, query keys
│       └── types/api.ts         The shared API contract
├── ops/nginx/                   Reverse proxy configuration
├── docs/                        Architecture, deployment, security
├── docker-compose.yml           Local development
└── docker-compose.prod.yml      Production topology
```

---

## Architecture

A **modular monolith**. One Django project, one Next.js app, clear domain boundaries
between apps. There are no microservices, because there is no problem here that
microservices would solve.

```
Browser ──► Nginx ──┬──► Next.js (staff app + patient portal)
                    └──► Gunicorn / Django REST Framework
                              │
                              ├── PostgreSQL   (system of record)
                              ├── Redis        (cache, throttles, Celery broker)
                              ├── Celery       (email, SMS, schedules, sweeps)
                              └── S3           (private patient documents)
```

Each Django app owns its models, its service layer and its API surface. Cross-app calls go
through service functions, never through another app's views. The rules that must always
hold — tenant scoping, form immutability, assignment transitions — live in the service
layer and in database constraints, so no endpoint can route around them.

### Layering

| Layer | Responsibility |
| --- | --- |
| Models | Shape, constraints, indexes, and invariants the database can enforce |
| Services | Business operations, transactions, audit and notification side effects |
| Serializers | Shape of the wire format, field-level validation |
| Views | Authentication, permissions, tenant scoping, HTTP concerns |

---

## Data model

```
Organization
├── Membership ─────────► User
├── Patient
│   ├── PatientAccess ──► AccessChallenge   (hashed token, hashed one-time code)
│   ├── PatientNote
│   ├── FormAssignment ─► Submission ──────► SubmissionDraft
│   └── Document
├── FormTemplate ───────► FormVersion (immutable once published)
├── FormSchedule
├── Notification
└── AuditLog
```

Notable choices:

- **UUID primary keys** everywhere, so ids in URLs are not enumerable.
- **`organization` on every tenant-owned table**, indexed, never nullable.
- **Partial unique index** on `(schedule, patient, period_key)` makes schedule generation
  idempotent — two workers racing cannot produce duplicate assignments.
- **Partial unique index** on `(assignment)` where `is_current` guarantees exactly one live
  submission per assignment while keeping every earlier revision.
- **One draft version per template**, enforced by a partial unique index.
- **Soft archive** for patients and forms; nothing clinical is hard-deleted.

---

## Authentication and permissions

### Staff

Email and password, exchanged for a **JWT in an HttpOnly cookie**. No token is ever readable
by JavaScript. Because cookies travel automatically, every unsafe request must also carry
Django's CSRF token in `X-CSRFToken`. Access tokens are short-lived (15 minutes by default)
and refreshed silently by the API client.

### Patients

Patients never get a password. Instead:

1. Staff issue a **secure access grant**. Only the SHA-256 hash of the token is stored, so a
   database dump cannot be replayed. The raw link is shown once and delivered to the
   patient.
2. Opening the link sends a **one-time code** to the email or phone the clinic already
   holds. Only the hash of the code is stored.
3. Entering the code exchanges it for a **signed, expiring portal session cookie** bound to
   that access grant.

Reminder emails link to `/portal/resume/<reference>`. That reference identifies which grant
to challenge — it is *not* a credential, and the patient still has to pass the one-time
code. This is what lets reminders link straight into the portal without ever storing or
re-sending a raw access token.

Revoking a grant, or archiving the patient, ends every session immediately: authentication
re-checks the grant on every request.

### Permission matrix

| Capability | Owner | Admin | Staff | Reviewer |
| --- | :---: | :---: | :---: | :---: |
| Organization settings | ✓ | ✓ | | |
| Manage members | ✓ | ✓ | | |
| View patients | ✓ | ✓ | ✓ | ✓ |
| Create / edit / archive patients | ✓ | ✓ | ✓ | |
| Build forms | ✓ | ✓ | ✓ | |
| Publish / archive forms | ✓ | ✓ | | |
| Create / cancel assignments | ✓ | ✓ | ✓ | |
| Manage schedules | ✓ | ✓ | ✓ | |
| Review / reopen submissions | ✓ | ✓ | ✓ | ✓ |
| Reports | ✓ | ✓ | ✓ | ✓ |
| Audit log | ✓ | ✓ | | |

The matrix lives in `apps/organizations/services.py` and is enforced by DRF permission
classes. The same dictionary is sent to the browser so the UI can hide controls the user
could not use — but the browser is never the thing that decides.

### Tenant isolation

`resolve_membership()` is the only place the active organization is determined, and it
derives it from the user's memberships. A client may send `X-Organization` to *choose
between* organizations it already belongs to; naming one it does not belong to is a 403,
not a switch. `OrganizationScopedMixin` then filters every queryset, so an id from another
clinic simply does not exist. Twenty tests in `apps/common/tests/test_security.py` hold this
in place.

---

## The form engine

### Field types

`text`, `textarea`, `number`, `decimal`, `date`, `time`, `datetime`, `email`, `phone`,
`yes_no`, `radio`, `checkbox`, `select`, `multiselect`, `file`, `rating`, `heading`,
`description`.

Each type is one `FieldSpec` entry in `apps/forms/fields.py`, describing its coercion,
allowed validation keys and usable condition operators. The schema validator, the answer
validator, the builder palette and the OpenAPI description all read from that registry, so
**adding a field type is one registry entry plus one React control** — no changes to the
engine.

### Schema shape

```jsonc
{
  "sections": [
    {
      "key": "wellbeing",
      "title": "How you have been feeling",
      "fields": [
        {
          "key": "taking_medication",
          "type": "yes_no",
          "label": "Are you taking any medication?",
          "required": true
        },
        {
          "key": "medication_name",
          "type": "text",
          "label": "Which medication?",
          "required": true,
          "validation": { "max_length": 200 },
          "visibility": {
            "match": "all",
            "conditions": [
              { "field": "taking_medication", "operator": "equals", "value": true }
            ]
          }
        }
      ]
    }
  ]
}
```

Conditions may only reference a question that appears **earlier** in the form, which makes
cycles impossible by construction.

### Validation happens twice

The browser runs the rules for immediate feedback (`features/forms/engine/validation.ts`).
The server runs them again for real (`apps/forms/validation.py`) and is the only authority.
Both implementations resolve visibility the same way, and both **drop answers for hidden
fields** — so a client cannot smuggle a value into a branch the patient never saw. There is
a test for exactly that, on both sides.

### Versioning

```
FormTemplate "Weekly Health Check"
├── FormVersion 1  PUBLISHED   ← submissions from March point here, forever
├── FormVersion 2  PUBLISHED   ← current; new assignments use this
└── FormVersion 3  DRAFT       ← being edited
```

Publishing freezes a version. `FormVersion.save()` refuses to change the schema, version
number, template or organization of a published row, and the Django admin refuses to open
one for editing. To change a form you create a new version; the old one keeps rendering
old submissions exactly as the patient saw them.

### Preview is the real thing

The builder's preview mounts the same `FormRenderer` component the patient portal uses,
against the same schema. There is no second preview implementation that could drift.

---

## Workflows

### Patient

```
secure link ─► one-time code ─► portal session
      │
      ▼
 dashboard ─► open form ─► answer ─► autosave (debounced ~800ms)
      │                                    │
      │  leave and come back ──────────────┘
      ▼
   submit ─► validated ─► stored ─► assignment SUBMITTED ─► staff notified
```

### Staff

```
create patient ─► build form ─► publish version ─► assign ─► issue secure access
                                                                │
   submission inbox ◄── patient submits ◄────────────────────────┘
        │
        ├─► review  ─► REVIEWED, patient told
        └─► reopen  ─► answers pre-filled, patient resubmits as revision N+1
```

### Scheduler

Celery Beat runs `schedules.materialise_due_schedules` every 10 minutes. For each active
schedule it computes the occurrences whose lead time has arrived, derives a deterministic
`period_key` (the occurrence date), and creates one assignment per eligible patient. The
unique index on `(schedule, patient, period_key)` means running it twice — or twice at once
— creates nothing new. There is a test for that too.

Other periodic tasks: reminders (every 15 min), the overdue sweep (every 15 min), expiry
(every 6 h), notification retries (every 30 min), OTP cleanup and abandoned-upload cleanup
(nightly).

### Notifications

`notify()` writes one row per channel **inside the caller's transaction**, then hands
delivery to Celery after commit. A patient's submit never waits on SMTP, and a rolled-back
submit leaves no notifications behind. Channels are `IN_APP`, `EMAIL` and `SMS`; adding
WhatsApp means one new `NotificationProvider` subclass and one registry entry.

### File uploads

```
browser ─► POST /documents/  ──► backend authorises, validates type/size,
                                  writes PENDING metadata, returns a signed PUT
browser ─► PUT (direct to S3)
browser ─► POST /documents/{id}/confirm/ ──► backend HEADs the object, marks AVAILABLE
```

Bytes never pass through Django. Downloads work the same way in reverse: authorise, then
issue a signed GET valid for five minutes. The bucket is private; nothing is ever public.

---

## Running the tests

```bash
# Backend — 208 tests, no services required (falls back to in-memory SQLite)
cd backend
DJANGO_SETTINGS_MODULE=config.settings.test python manage.py test

# Backend against PostgreSQL, as CI does
TEST_DATABASE_URL=postgres://ashflow:ashflow@localhost:5432/ashflow_test \
DJANGO_SETTINGS_MODULE=config.settings.test python manage.py test

# With coverage
coverage run manage.py test && coverage report

# Frontend — 52 tests
cd frontend
npm test

# Types and lint
cd backend  && ruff check . && black --check .
cd frontend && npm run typecheck && npm run lint
```

What is covered:

| Area | Examples |
| --- | --- |
| Models | Patient numbering, uniqueness per tenant, soft archive, token hashing |
| Form engine | Every field type, options, validation keys, condition operators, cycles |
| Answers | Required, bounds, patterns, choice sets, hidden-branch stripping |
| Versioning | Immutability via service *and* model, one draft, history preserved |
| Assignments | Duplicate protection, state machine, overdue and reminder sweeps |
| Submissions | Draft resume, transactional submit, review, reopen, revisions |
| Schedules | Weekly/biweekly/monthly/custom maths, month-end clamping, idempotency |
| Security | Cross-tenant reads and writes, cross-patient access, revoked and expired |
| | credentials, OTP attempt caps, role escalation, upload rejection |
| End to end | The complete 40-step story in `test_acceptance.py` |

---

## API documentation

OpenAPI 3 is generated from the code by drf-spectacular — 94 operations, no warnings.

```
GET    /api/v1/patients/                         POST   /api/v1/patients/
GET    /api/v1/patients/{id}/                    PATCH  /api/v1/patients/{id}/
POST   /api/v1/patients/{id}/archive/            POST   /api/v1/patients/{id}/access/create/
GET    /api/v1/patients/{id}/timeline/

GET    /api/v1/forms/                            POST   /api/v1/forms/
POST   /api/v1/forms/{id}/versions/              POST   /api/v1/forms/{id}/publish/
PUT    /api/v1/form-versions/{id}/schema/

GET    /api/v1/assignments/                      POST   /api/v1/assignments/
POST   /api/v1/assignments/{id}/cancel/          POST   /api/v1/assignments/{id}/remind/

GET    /api/v1/submissions/                      GET    /api/v1/submissions/{id}/
POST   /api/v1/submissions/{id}/review/          POST   /api/v1/submissions/{id}/reopen/
GET    /api/v1/submissions/compare/?ids=…

GET    /api/v1/patient/dashboard/                GET    /api/v1/patient/assignments/
PUT    /api/v1/patient/assignments/{id}/draft/   POST   /api/v1/patient/assignments/{id}/submit/
```

Every error uses one envelope:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Please correct the highlighted fields.",
    "fields": { "weight": ["Must be 300 or less."] },
    "request_id": "6f1c2b…"
  }
}
```

Stack traces never reach a client. The `request_id` also appears in the logs and in the
`X-Request-ID` response header, so a user-reported problem can be traced to the exact
request.

---

## Environment variables

See [`.env.example`](.env.example) for the annotated list. The ones that matter most:

| Variable | Notes |
| --- | --- |
| `SECRET_KEY` | Required in production; the process refuses to start without it |
| `DEBUG` | Must be `0` in production |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS` | All required in production |
| `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL` | Connection strings |
| `AWS_*` | Private document bucket; `AWS_S3_PUBLIC_ENDPOINT_URL` only for MinIO |
| `ACCESS_TOKEN_LIFETIME`, `PATIENT_SESSION_LIFETIME`, `OTP_TTL_SECONDS` | Session lifetimes |
| `EXPOSE_OTP_IN_RESPONSE` | **Local development only.** Forced off in production settings |
| `NEXT_PUBLIC_API_URL` | Baked into the client bundle at build time |

---

## Production deployment

Full runbook in [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). The short version:

```bash
cp .env.example .env    # fill in real secrets, DEBUG=0
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml exec backend python manage.py migrate --no-input
docker compose -f docker-compose.prod.yml exec backend python manage.py createsuperuser
```

```
Internet ─► CloudFront ─► ALB / Nginx ─┬─► Next.js  (3000)
                                       └─► Gunicorn (8000) ─┬─ RDS PostgreSQL
                                                            ├─ ElastiCache Redis
                                                            ├─ Celery worker + beat
                                                            └─ S3 (private)
```

Health checks: `GET /health/` (liveness, no dependencies touched) and `GET /ready/`
(readiness, verifies database and cache). Neither reveals anything about the system.

---

## Security notes

Details in [`docs/SECURITY.md`](docs/SECURITY.md).

- HttpOnly cookies for both staff and patient sessions; no token is readable by JavaScript
- CSRF double-submit on every unsafe request, for both session types
- Patient access tokens, OTP codes and password-reset tokens stored **hashed only**
- Rate limits on login, OTP request, OTP verification, portal access, password reset and
  uploads — at the application, and again at Nginx
- Identical responses for unknown email and wrong password; password reset never reveals
  whether an account exists
- Object-level authorisation on every document; private bucket, short-lived signed URLs
- Executable uploads and extension/MIME mismatches rejected before a URL is issued
- Append-only audit log that deliberately never stores form answers
- Structured JSON logs that never contain passwords, codes, tokens or clinical values
- HSTS, `X-Frame-Options: DENY`, `nosniff`, referrer policy, secure cookies in production

---

## Known limitations

These are deliberate boundaries, not oversights:

1. **No form scoring or calculated fields.** The field registry has the extension point;
   nothing computes derived values yet.
2. **SMS is provider-ready, not provider-connected.** `ConsoleSMSProvider` logs, a Twilio
   provider is included, and `SMS_PROVIDER` selects between them. No SMS account is wired
   up out of the box.
3. **One organization per sign-in session.** The data model, permissions and UI all support
   multiple memberships and switching between them; there is no cross-organization
   reporting.
4. **Reports export CSV only.** PDF and Excel would slot in beside the CSV writer.
5. **Search uses PostgreSQL.** Full-text ranking where available, `ILIKE` elsewhere. No
   Elasticsearch, because nothing here needs it yet.
6. **Patient groups are not implemented.** Schedules target either specific patients or all
   active patients.
7. **No end-to-end browser suite.** The full 40-step story is covered as an API-level
   acceptance test; Playwright would add browser coverage on top.
8. **Notification delivery is at-least-once.** Retries are capped and idempotent per row,
   but a duplicate email is possible if a worker dies mid-send.

### Extension points

| To add | Change |
| --- | --- |
| A field type | One `FieldSpec` in `apps/forms/fields.py` + one control in `field-controls.tsx` |
| A condition operator | One entry in `conditions.py` and its TypeScript mirror |
| A notification channel | One `NotificationProvider` subclass + registry entry |
| A recurrence rule | One branch in `schedules/recurrence.py` |
| A report | One view in `apps/reports/views.py` + one tab |
| An integration | Service-layer functions are the seam; nothing calls views directly |

---

## Command reference

```bash
# Install
pip install -r backend/requirements-dev.txt
npm --prefix frontend install

# Database
python backend/manage.py makemigrations
python backend/manage.py migrate
python backend/manage.py seed_demo_data

# Run
python backend/manage.py runserver
celery -A config worker --loglevel=info                        # from backend/
celery -A config beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler
npm --prefix frontend run dev

# Test
DJANGO_SETTINGS_MODULE=config.settings.test python backend/manage.py test
npm --prefix frontend test

# Build and start production
docker compose -f docker-compose.prod.yml up -d --build
python backend/manage.py collectstatic --no-input
gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 4
npm --prefix frontend run build && npm --prefix frontend start
```
