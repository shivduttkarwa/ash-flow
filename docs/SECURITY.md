# Security

Everything in this system is patient information. The controls below are what stop one
clinic seeing another's data, one patient seeing another's, and a stolen link being enough
on its own.

---

## Threat model

| Threat | Control |
| --- | --- |
| Staff at clinic A read clinic B's patients | Tenant scoping derived from membership, enforced in every queryset |
| A patient guesses another patient's URL | Portal queries always filter by `patient=request.patient` |
| A forwarded portal link is used by someone else | Link alone is insufficient — a one-time code is always required |
| Database dump replayed to impersonate a patient | Only SHA-256 hashes of tokens and codes are stored |
| Session token stolen by injected script | Tokens live in HttpOnly cookies, unreadable from JavaScript |
| Cross-site request forgery | CSRF double-submit on every unsafe request, both session types |
| Credential stuffing | Rate limits per IP and per email, at the app and at Nginx |
| Account enumeration | Identical responses for unknown email and wrong password |
| Malicious file upload | Type and extension allow-list, size cap, private bucket, no execution |
| Patient files leaked | Bucket is private; access only via 5-minute signed URLs after authorisation |
| Quiet data tampering | Append-only audit log with actor, resource, IP and request id |
| Form history rewritten | Published versions are immutable; submissions bind to their version |

---

## Authentication

### Staff sessions

- Email plus password; passwords hashed with PBKDF2-SHA256 (Django default, 10-character
  minimum, similarity and common-password checks)
- JWT access token in an **HttpOnly, SameSite=Lax, Secure** cookie, 15-minute lifetime
- Refresh token in a separate HttpOnly cookie scoped to `path=/api/v1/auth/`, rotated on
  every use
- The token never appears in a response body, in `localStorage`, or in a URL
- Because cookies are automatic, unsafe methods require Django's CSRF token in
  `X-CSRFToken`. `Authorization: Bearer` is also accepted for non-browser clients, where
  CSRF does not apply.

### Patient sessions

Patients have no password, because a password is one more thing to lose. Instead:

1. **A secure access grant.** 256 bits from `secrets.token_urlsafe`. Only
   `sha256(token)` is stored. The raw value is shown once, at creation.
2. **A one-time code.** Six digits, only `sha256(code)` stored, valid for five minutes,
   capped at five attempts, at most three codes per grant per minute.
3. **A signed session cookie**, HttpOnly, bound to that grant, valid for one hour.

Every portal request re-reads the grant, so revoking access or archiving the patient ends
active sessions immediately rather than at the next expiry.

### Why reminder links are safe

Assignment and reminder emails link to `/portal/resume/<reference>`. The reference is a
*signed pointer* to an access grant — deliberately not a credential. Following it sends a
fresh one-time code; possession of the URL proves nothing on its own.

This is what lets reminders link straight into the portal without the alternative, which
would be storing raw access tokens so they could be re-sent. That trade-off is not worth
making, so we did not make it.

---

## Authorisation

Two independent layers, and the browser is neither of them:

1. **Tenant scoping.** `resolve_membership()` derives the organization from the signed-in
   user's memberships. A client may send `X-Organization` to *choose between* organizations
   it already belongs to; naming one it does not belong to is a 403. `OrganizationScopedMixin`
   then filters every queryset, so a foreign id returns 404 rather than 403 — it does not
   exist as far as that caller is concerned.

2. **Role capabilities.** A single matrix in `apps/organizations/services.py`, enforced by
   DRF permission classes. The same dictionary is sent to the browser purely so the UI can
   hide controls; it is never what decides.

Role changes cannot escalate: nobody grants a role above their own, nobody changes their own
role, and the last owner cannot be demoted or removed.

---

## Input validation

Everything is validated twice — in the browser for feedback, on the server for real.

- **Form schemas** are validated on every draft save: key format, uniqueness, known field
  types, options for choice types, validation keys appropriate to the type, and conditions
  that reference only earlier questions (which makes cycles impossible).
- **Answers** are validated against the exact stored schema. Unknown keys are rejected.
  Hidden-branch answers are dropped, so a client cannot smuggle a value into a branch the
  patient never saw.
- **Uploads** are checked before any signed URL is issued: MIME allow-list, extension
  matching that MIME, executable extensions blocked outright, and a size cap.
- SQL injection is prevented by the ORM; no raw SQL is built from user input. XSS is
  prevented by React's escaping — the app renders no user-supplied HTML anywhere.

---

## Rate limiting

| Endpoint | Limit | Keyed on |
| --- | --- | --- |
| Login | 10/min | IP + email |
| Password reset request | 5/min | IP + email |
| OTP request | 5/min | IP + token |
| OTP verification | 10/min | IP + challenge |
| Portal access | 20/min | IP |
| Uploads | 60/min | User or IP |

Plus per-grant caps that do not depend on the cache: three codes per minute, five attempts
per code. Nginx adds a second layer at the edge (10 req/min on auth paths).

---

## Audit trail

`AuditLog` is append-only — no update or delete path exists in the application, and the
Django admin refuses both. Each row records actor (user, patient or system), organization,
action, resource type and id, IP, user agent, request id and timestamp.

**Metadata deliberately never contains form answers.** `scrub()` also strips anything keyed
`password`, `token`, `code`, `otp`, `secret` or `answers` before writing. The audit log
records *that* a submission was viewed, never *what it said*.

Recorded actions include: sign in and failed sign in, patient created/updated/archived and
**record viewed**, form created/published/version created, assignment created/cancelled/
expired, submission created/viewed/reviewed/reopened, access created/revoked/used, OTP
requested/failed, document requested/uploaded/downloaded/deleted, and member changes.

---

## Logging

Structured JSON, one object per line, with a request id that also travels back in the
`X-Request-ID` header — so a user-reported problem maps to an exact request.

Logged: timestamp, level, logger, message, request id, user id, organization id, method,
path, status code, duration.

**Never logged:** passwords, OTP codes, access tokens, session tokens, form answers, AWS
credentials. Failed sign-ins record only the email *domain*, never the address.

---

## File handling

```
1. Browser asks the backend for permission to upload
2. Backend authorises (right org, right patient, assignment still open),
   validates type/extension/size, writes PENDING metadata, returns a signed PUT
3. Browser PUTs the bytes straight to S3
4. Browser confirms; backend HEADs the object, records the true size, marks AVAILABLE
```

Bytes never pass through Django. Keys are namespaced `organizations/{org}/patients/{patient}/`
so a mis-scoped read is obvious in the bucket. Downloads require authorisation and produce a
five-minute signed GET. Files attached to a submitted form cannot be deleted. Uploads never
confirmed are pruned after 24 hours.

---

## Transport and headers

Production sets `SECURE_SSL_REDIRECT`, HSTS (one year, subdomains, preload),
`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`,
and `Cross-Origin-Opener-Policy: same-origin`. All cookies are Secure and SameSite=Lax.
CORS allows only the configured frontend origins, with credentials.

---

## What the tests hold in place

`apps/common/tests/test_security.py` — 49 tests that must never regress:

- Staff at clinic A cannot list, read, update, archive or assign clinic B's patients
- Staff at clinic A cannot read or review clinic B's submissions, or edit its form drafts
- An `X-Organization` header naming another tenant is rejected, not honoured
- Dashboard figures do not leak across tenants
- A patient cannot open, draft on, submit, or read another patient's assignment or submission
- A patient session cannot reach any staff endpoint
- Revoking or expiring a grant ends the session on the very next request
- Wrong codes never create a session; attempts are capped
- A patient cannot change their own name or patient number
- Staff cannot manage members; admins cannot create owners; nobody changes their own role;
  the last owner cannot be demoted
- Executable uploads, mismatched extensions and oversized files are refused
- Unpublished form versions cannot be assigned

---

## Reporting a vulnerability

Email the address in your organization's security policy with steps to reproduce, and
please do not open a public issue. Include the `request_id` from the response if you have
one — it maps straight to the server-side logs.
