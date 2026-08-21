# Architecture

Why the system is shaped the way it is, and where the seams are.

---

## The shape of the problem

A clinic sends the same short form to the same people, over and over, and needs to know who
has replied. That is a scheduling problem, a data-capture problem and a record-keeping
problem — not three products. So this is one system with clear internal boundaries: a
**modular monolith**.

Concretely: one Django project, one Next.js app, twelve Django apps with their own models
and service layers. There are no microservices, because there is no problem here that a
network hop between two of these modules would solve.

---

## Module boundaries

| Module | Owns | Depends on |
| --- | --- | --- |
| `common` | Base models, tenancy, permissions, errors, logging, pagination | — |
| `accounts` | User, authentication, password reset | `common` |
| `organizations` | Organization, Membership, capability matrix | `accounts` |
| `patients` | Patient, access grants, OTP, portal API | `organizations`, `notifications` |
| `forms` | Field registry, schema, conditions, versioning | `organizations` |
| `assignments` | Assignment state machine, overdue/reminder sweeps | `forms`, `patients` |
| `submissions` | Drafts, submit, review, reopen | `assignments`, `forms` |
| `schedules` | Recurrence, idempotent generation | `assignments` |
| `notifications` | Providers, templates, delivery | `organizations` |
| `documents` | Private storage metadata, signed URLs | `organizations` |
| `audit` | Append-only trail | `organizations` |
| `reports` | Aggregates | everything (read-only) |

Dependencies point one way. Modules call each other through **service functions**, never
through another module's views or serializers. When `submissions` needs to know whether an
assignment can accept a submission, it asks the assignment; it does not reimplement the
rule.

---

## Layers

```
HTTP  ──► View          authentication, permissions, tenant scope, status codes
          Serializer    wire format, field-level validation
          Service       business rules, transactions, audit, notifications
          Model         shape, constraints, indexes, invariants
                        └──► PostgreSQL
```

The important rule: **a business rule lives in exactly one place.** Duplicate assignment
protection is in `assignments/services.py` and in a database index — not in a view. Form
immutability is in `FormVersion.save()` and in the service — not in a serializer. Tenant
scoping is in `OrganizationScopedMixin` — not repeated in each queryset.

Views are thin on purpose. If a view is doing something interesting, that something belongs
in a service.

---

## Decisions worth explaining

### Why UUID primary keys

Ids appear in URLs the patient's browser sees. Sequential integers would leak how many
patients a clinic has and make neighbouring records guessable. UUIDs cost a little index
size and buy non-enumerable ids.

### Why the form schema is JSON, not tables

A `Field` table with a `FieldType` table and a `FieldOption` table would need a join per
question and a migration per new field type. Storing a validated JSON document means the
whole form is one read, snapshotting a version is a `deepcopy`, and adding a field type is
a registry entry.

The trade-off is that the database cannot validate the schema — so the application does,
on every save, and the validator is heavily tested.

### Why published versions are immutable

If a clinic edits "Weekly Health Check" in June, every March submission must still render
as the patient saw it in March. Anything else is a clinical record that quietly changed.

So a submission points at a `FormVersion`, and a published `FormVersion` cannot be modified
— refused by `save()`, by the service layer, and by the Django admin. Editing means creating
a new version.

### Why the same renderer draws the preview and the real form

A separate preview implementation is a second thing to keep correct, and it will drift.
`FormRenderer` takes a schema and answers; the preview passes throwaway state and the portal
passes real state. What staff approve is what patients get.

### Why conditions may only look backwards

A condition referencing a later question could form a cycle. Rather than detect cycles, the
schema validator forbids the shape that creates them. The rule is easy to explain in the
builder ("add a question before this one to make it conditional") and impossible to violate.

### Why the scheduler uses a deterministic period key

Beat can fire twice. Two workers can pick up the same schedule. Retries happen. Rather than
locking, each occurrence gets a `period_key` (its date) and the database holds a unique
index on `(schedule, patient, period_key)`. A duplicate is an `IntegrityError`, caught and
counted as "skipped". The scheduler is idempotent because the database makes it so.

### Why notifications are written in the transaction but sent after commit

If `notify()` sent inline, a patient's submit would wait on SMTP. If it queued the *row
creation* too, a rolled-back submit could still email the clinic. So the row is written
inside the caller's transaction — it rolls back with everything else — and only the delivery
attempt is deferred to `transaction.on_commit`.

### Why patients get a link plus a code, not a password

A password is one more thing for a patient to lose, reset and reuse. A link alone is a
bearer token that survives being forwarded. Link plus a code sent to the contact details the
clinic already holds is stronger than either, and it is a flow patients already recognise
from banking.

### Why tokens are stored hashed

If the token were stored in plaintext, a database dump would be a set of working patient
logins. Hashing means the raw token exists exactly once — in the message that was sent —
and the price is that we cannot re-send an old link. That is what the signed *resume
reference* is for.

### Why TanStack Query rather than a global store

Almost all state here is server state: it belongs to the backend, it goes stale, it needs
refetching and invalidating. A Redux store would be a hand-written cache with none of that.
Genuine UI state (which dialog is open, which section of a form) stays in local React state
where it belongs.

---

## Request lifecycle

```
1. RequestIDMiddleware        assigns or adopts X-Request-ID
2. SecurityMiddleware         HSTS, redirects
3. CorsMiddleware             origin check
4. CsrfViewMiddleware         token check for unsafe methods
5. AuthenticationMiddleware   Django's session user (admin only)
6. DRF authentication         CookieJWT (staff) or PatientSession (portal)
7. DRF permissions            resolve_membership → request.organization
8. View + OrganizationScoped  queryset filtered by organization
9. Service                    transaction, business rule, audit, notify
10. Serializer                response shape
11. AccessLogMiddleware       one structured line with duration
```

Steps 6–8 are where multi-tenancy actually happens. Everything downstream can assume the
queryset is already scoped.

---

## Frontend structure

```
app/          routing only — a page wires hooks to components
components/   ui/ (Radix primitives), common/ (states, headers, filters)
features/     one folder per domain: hooks.ts + components
lib/          api client, endpoints, query keys, formatting
types/        the API contract, shared by everything
```

A page's job is to compose. Data fetching lives in `features/*/hooks.ts`, so a page never
builds a URL or a query key. The form engine lives in `features/forms/engine/` and is used
by both the portal and the builder preview.

`lib/api/endpoints.ts` is the only file that knows API paths. Changing a route touches one
file.

---

## Performance

- Server-side pagination everywhere; no list endpoint can return an unbounded set
- `select_related` / `prefetch_related` on every list view; the form template serializer
  reads a prefetched list rather than issuing a query per row
- Aggregate counts computed in the database (`Count`, `Max`, `Min` with filters), never by
  loading rows and counting in Python
- Debounced search (350ms) and debounced autosave (~800ms)
- Composite indexes matching the real query patterns: `(organization, status)`,
  `(organization, due_at)`, `(patient, -submitted_at)`
- `placeholderData` keeps the previous page visible while the next one loads

---

## Where to extend

| To add | Touch |
| --- | --- |
| A field type | `forms/fields.py` registry + `field-controls.tsx` |
| A condition operator | `forms/conditions.py` + its TypeScript mirror |
| A notification channel | A `NotificationProvider` subclass + registry entry |
| A recurrence rule | `schedules/recurrence.py` |
| A report | A view in `reports/` + a tab |
| Form scoring | A service reading `submission.answers` against the version schema |
| An external integration | Service functions are the seam — nothing calls views |

The one thing to avoid: putting a business rule in a view or a React component. It will be
duplicated within a month, and then the two copies will disagree.
