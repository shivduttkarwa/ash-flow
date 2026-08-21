# API reference

Base URL: `/api/v1/`. Interactive documentation is generated from the code and served at
`/api/docs/` (Swagger UI) and `/api/redoc/`; the raw schema is at `/api/schema/`.

---

## Conventions

### Authentication

| Audience | Mechanism |
| --- | --- |
| Staff | `ashflow_access` HttpOnly cookie (JWT). `Authorization: Bearer <token>` also accepted. |
| Patients | `ashflow_patient` HttpOnly cookie (signed session, bound to an access grant) |

Unsafe methods sent with cookies must include Django's CSRF token in `X-CSRFToken`. Fetch
one from `GET /api/v1/auth/csrf/`, which also sets the `csrftoken` cookie.

### Choosing an organization

Staff who belong to more than one organization send `X-Organization: <uuid>`. The header can
only *select between* organizations the caller already belongs to; naming any other returns
`403`.

### Pagination

Every list endpoint is paginated. `?page=2&page_size=50` (max 100).

```json
{
  "results": [ … ],
  "pagination": {
    "count": 137, "page": 2, "page_size": 50,
    "total_pages": 3, "has_next": true, "has_previous": true
  }
}
```

### Errors

One envelope for every failure:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Please correct the highlighted fields.",
    "fields": { "weight": ["Must be 300 or less."] },
    "request_id": "6f1c2b8a…"
  }
}
```

| Code | Status | Meaning |
| --- | --- | --- |
| `VALIDATION_ERROR` | 400 | Field-level problems in `fields` |
| `FORM_VALIDATION_ERROR` | 400 | Answers or schema rejected |
| `NOT_AUTHENTICATED` | 401 | No or expired session |
| `PATIENT_ACCESS_INVALID` | 401 | Link, code or portal session not valid |
| `PERMISSION_DENIED` | 403 | Role or tenant does not allow it |
| `NOT_FOUND` | 404 | Not present *for this caller* |
| `CONFLICT` | 409 | Conflicts with current state |
| `DUPLICATE_ASSIGNMENT` | 409 | Patient already has this form open |
| `INVALID_STATE_TRANSITION` | 409 | Not a legal status change |
| `RATE_LIMITED` | 429 | Throttled; retry later |
| `INTERNAL_ERROR` | 500 | Quote `request_id` when reporting |

---

## Authentication

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/auth/csrf/` | Issues the CSRF cookie |
| `POST` | `/auth/login/` | `{email, password}` → session; sets cookies. 10/min |
| `POST` | `/auth/logout/` | Clears cookies |
| `POST` | `/auth/refresh/` | Rotates the access cookie from the refresh cookie |
| `GET` | `/auth/session/` | Current user, memberships, role, capabilities |
| `PATCH` | `/auth/profile/` | `{first_name, last_name, phone}` |
| `POST` | `/auth/password/change/` | `{current_password, new_password}` |
| `POST` | `/auth/password/reset/` | Always 200, never reveals whether an account exists. 5/min |
| `POST` | `/auth/password/reset/confirm/` | `{token, new_password}`; single use |

`GET /auth/session/` returns the capability map the UI uses to hide controls:

```json
{
  "user": { "id": "…", "email": "owner@example.com", "full_name": "Olivia Barnes" },
  "memberships": [ { "id": "…", "role": "OWNER", "organization": { … } } ],
  "active_organization_id": "…",
  "role": "OWNER",
  "capabilities": { "manage_members": true, "publish_forms": true, "view_audit_log": true }
}
```

---

## Organization and members

| Method | Path | Roles |
| --- | --- | --- |
| `GET` | `/organization/` | Any member |
| `PATCH` | `/organization/` | Owner, Admin |
| `GET` | `/members/` | Any member (read-only for Staff and Reviewer) |
| `POST` | `/members/` | Owner, Admin — creates the account and emails a setup link |
| `PATCH` | `/members/{id}/` | Owner, Admin — role, title, status |
| `DELETE` | `/members/{id}/` | Owner, Admin |
| `GET` | `/members/roles/` | Role list with each role's capabilities |

Nobody may grant a role above their own, change their own role, or remove the last owner.

---

## Patients

| Method | Path | Roles |
| --- | --- | --- |
| `GET` | `/patients/` | All. `?search=&status=&ordering=&page=&include_archived=` |
| `POST` | `/patients/` | Owner, Admin, Staff |
| `GET` | `/patients/{id}/` | All (records an audit entry) |
| `PATCH` | `/patients/{id}/` | Owner, Admin, Staff |
| `POST` | `/patients/{id}/archive/` | Owner, Admin, Staff |
| `POST` | `/patients/{id}/restore/` | Owner, Admin, Staff |
| `GET` | `/patients/{id}/timeline/` | Assignments and submissions, newest first |
| `GET` | `/patients/{id}/access/` | Access grants (never the tokens) |
| `POST` | `/patients/{id}/access/create/` | Returns `access_url` **once** |
| `POST` | `/patients/{id}/access/{access_id}/revoke/` | Ends sessions immediately |
| `GET`/`POST` | `/patients/{id}/notes/` | Clinical notes |

`search` matches name, patient number, phone and email. The list also returns
`open_assignment_count`, `next_due_at`, `last_submission_at` and `has_portal_access`.

---

## Forms

| Method | Path | Roles |
| --- | --- | --- |
| `GET` | `/form-field-types/` | Public — the field registry the builder renders |
| `GET` | `/forms/` | All (read-only for Reviewer) |
| `POST` | `/forms/` | Owner, Admin, Staff — creates the template and draft v1 |
| `GET`/`PATCH` | `/forms/{id}/` | Name, description, category |
| `GET` | `/forms/{id}/versions/` | Version history |
| `POST` | `/forms/{id}/versions/` | Opens a draft, seeded from the latest published |
| `POST` | `/forms/{id}/publish/` | Owner, Admin — freezes the open draft |
| `POST` | `/forms/{id}/duplicate/` | Copies into a new draft template |
| `POST` | `/forms/{id}/archive/` | Owner, Admin — refuses while assignments are open |
| `GET` | `/form-versions/{id}/` | One version, including its schema |
| `PUT` | `/form-versions/{id}/schema/` | Draft only; validates the whole schema |
| `POST` | `/form-versions/{id}/publish/` | Owner, Admin |
| `GET` | `/assignable-forms/` | Latest published version per form |

Schema errors come back keyed by path, so the builder can point at the exact question:

```json
{
  "error": {
    "code": "FORM_VALIDATION_ERROR",
    "message": "Please correct the form definition.",
    "fields": {
      "sections[0].fields[2].options": ["Add at least one option."],
      "sections[1].fields[0].visibility.conditions[0].field":
        ["Conditions may only reference a question that appears earlier in the form."]
    }
  }
}
```

---

## Assignments

| Method | Path | Roles |
| --- | --- | --- |
| `GET` | `/assignments/` | All (read-only for Reviewer) |
| `POST` | `/assignments/` | Owner, Admin, Staff — assigns to many patients at once |
| `GET` | `/assignments/{id}/` | Includes the schema and draft state |
| `PATCH` | `/assignments/{id}/` | Due date, expiry, priority, instructions |
| `POST` | `/assignments/{id}/cancel/` | `{reason}` |
| `POST` | `/assignments/{id}/remind/` | Sends a reminder now |

Filters: `status` (repeatable), `patient`, `form`, `schedule`, `priority`, `overdue=true`,
`open_only=true`, `due_after`, `due_before`, `assigned_after`, `assigned_before`, `search`.

`POST /assignments/` reports per-patient outcomes rather than failing as a batch:

```json
{
  "created": [ … ],
  "created_count": 4,
  "skipped": [ { "patient_id": "…", "patient_name": "John Doe",
                 "reason": "John Doe already has an open 'Weekly Health Check'." } ],
  "skipped_count": 1
}
```

`201` when anything was created, `207` when nothing was.

### States

```
PENDING ──► IN_PROGRESS ──► SUBMITTED ──► UNDER_REVIEW ──► REVIEWED
   │             │              │              │              │
   │             │              └──────────────┴──────────────┴──► REOPENED
   ├──► OVERDUE ─┤                                                    │
   ├──► EXPIRED  │                                                    │
   └──► CANCELLED└────────────────────────────────────────────────────┘
```

Anything not on that diagram returns `INVALID_STATE_TRANSITION`.

---

## Submissions

| Method | Path | Roles |
| --- | --- | --- |
| `GET` | `/submissions/` | All |
| `GET` | `/submissions/{id}/` | Answers plus the schema they were captured against |
| `POST` | `/submissions/{id}/review/` | `{notes}` |
| `POST` | `/submissions/{id}/reopen/` | `{reason}`; pre-fills a draft for the patient |
| `GET` | `/submissions/compare/?ids=a,b,c` | Up to 5, same patient only |

Filters: `status` (repeatable), `patient`, `form`, `reviewer`, `awaiting_review=true`,
`current_only=true`, `submitted_after`, `submitted_before`, `search`.

Resubmitting after a reopen creates revision N+1; the earlier revision becomes
`SUPERSEDED` and is never modified.

---

## Schedules

| Method | Path | Roles |
| --- | --- | --- |
| `GET`/`POST` | `/schedules/` | Owner, Admin, Staff |
| `GET`/`PATCH`/`DELETE` | `/schedules/{id}/` | Owner, Admin, Staff |
| `POST` | `/schedules/{id}/run-now/` | Materialises due occurrences; idempotent |
| `GET` | `/schedules/form-options/` | Published forms and their versions |

Frequencies: `WEEKLY` and `BIWEEKLY` (need `weekday`, 0 = Monday), `MONTHLY` (needs
`day_of_month`, clamped to the month's length), `CUSTOM` (needs `interval_days`).

`run-now` returns what it did — running it twice creates nothing new:

```json
{ "created": 3, "skipped": 0, "occurrences": 1, "schedule": { … } }
```

---

## Reports, notifications, audit, documents

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/reports/dashboard/?days=30` | Headline counts, trend series, per-form completion |
| `GET` | `/reports/activity/?format=csv` | Per-patient activity; CSV supported |
| `GET` | `/reports/submissions/?days=30&format=csv` | By form, with review turnaround |
| `GET` | `/notifications/` | In-app feed for the signed-in user |
| `GET` | `/notifications/unread-count/` | Badge count |
| `POST` | `/notifications/{id}/read/`, `/notifications/read-all/` | |
| `GET` | `/audit-logs/` | Owner, Admin. Filter by action, actor, resource, date |
| `POST` | `/documents/` | Request a signed upload |
| `POST` | `/documents/{id}/confirm/` | Confirm the object landed |
| `GET` | `/documents/{id}/download/` | Short-lived signed URL |
| `DELETE` | `/documents/{id}/` | Refused once the form is submitted |

---

## Patient portal

Separate authentication; a staff session can never reach these, and a portal session can
never reach anything above.

| Method | Path | Notes |
| --- | --- | --- |
| `POST` | `/patient/access/verify/` | `{token}` from an invitation link → sends a code |
| `POST` | `/patient/access/resume/` | `{reference}` from a reminder link → sends a code |
| `POST` | `/patient/access/confirm/` | `{challenge_id, code}` → sets the session cookie |
| `POST` | `/patient/logout/` | |
| `GET` | `/patient/session/` | |
| `GET` | `/patient/dashboard/` | Greeting, counts, pending forms, recent submissions |
| `GET` | `/patient/assignments/?state=open` | `open`, `completed` or `all` |
| `GET` | `/patient/assignments/{id}/` | Schema, saved draft, whether it can be submitted |
| `PUT` | `/patient/assignments/{id}/draft/` | Autosave: `{answers, current_section}` |
| `POST` | `/patient/assignments/{id}/submit/` | `{answers}` |
| `GET` | `/patient/submissions/`, `/patient/submissions/{id}/` | Own history only |
| `GET`/`PATCH` | `/patient/profile/` | Contact details only |
| `GET` | `/patient/notifications/` | |
| `POST` | `/patient/uploads/`, `/patient/uploads/{id}/confirm/` | Own open assignment only |
| `GET` | `/patient/documents/{id}/download/` | Own documents only |

### Sign-in sequence

```
POST /patient/access/verify/  {token}
  → 200 { id, channel: "EMAIL", destination_hint: "jo***@example.com", expires_at }

POST /patient/access/confirm/ {challenge_id, code}
  → 200 { patient: { … } }  + Set-Cookie: ashflow_patient=…; HttpOnly
```

Rate limits: 5 code requests/min per IP+token, 10 verifications/min, at most 3 codes per
grant per minute and 5 attempts per code.

### Submit

The server validates against the exact stored schema. Hidden-branch answers are dropped
rather than saved:

```json
POST /patient/assignments/{id}/submit/
{ "answers": { "weight": 82.4, "blood_pressure": "128/82",
               "feeling": "good", "taking_medication": false,
               "medication_name": "ignored — the branch is hidden" } }
```

Failures name the fields:

```json
{ "error": { "code": "FORM_VALIDATION_ERROR",
             "message": "Please correct the highlighted fields.",
             "fields": { "feeling": ["This field is required."] } } }
```

---

## Operations

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| `GET` | `/health/` | None | Liveness; touches no dependency |
| `GET` | `/ready/` | None | Readiness; checks database and cache. `503` when degraded |

Every response carries `X-Request-ID`, echoing an inbound one if supplied. The same id
appears in the logs and in error bodies.
