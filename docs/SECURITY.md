# Security and DPDP compliance

This document describes the controls that are implemented and tested in this codebase. Items marked **(operator)** must be done by whoever runs the service.

## Authentication and sessions

| Control | Implementation |
|---|---|
| Password storage | Argon2id (`argon2-cffi`). Constant-time dummy verification for unknown accounts (no user enumeration by timing) |
| Password policy | Minimum length (`PASSWORD_MIN_LENGTH`, default 10), mixed character classes, common-password blocklist |
| Brute force | Account lock for 15 min after 8 failed logins (HTTP 423). Per-IP/user rate limits in the API (Redis) plus nginx `limit_req` on `/api/v1/auth/` |
| OTP | 6 digits, stored only as HMAC. Expiry, resend cooldown and attempt limit. Never logged. Shown in the API response only when `ENVIRONMENT=development/test` **and** no SMS/email provider is configured |
| MFA | TOTP (RFC 6238) for any account. Secret encrypted at rest. Recommended mandatory for admins **(operator: enforce through policy)** |
| Access tokens | JWT HS256, 15 min, carrying a `tv` (token version) claim. Password change, logout-all, role change and erasure bump the version, which revokes every outstanding token at once |
| Refresh tokens | Random 256-bit value, stored only as SHA-256, rotated on every use. Reuse of a rotated token revokes the whole session family (theft detection) |
| Session management | Users can list and revoke their sessions (device, IP, last seen) |
| Mobile | Refresh token in Keychain / Android Keystore (`flutter_secure_storage`). Cleartext HTTP disabled in release builds |
| Web | Access token in memory only. Refresh token in `localStorage`, scoped to the site origin and protected by the strict CSP below |

## Authorisation

- **RBAC.** Roles live in the database with permission strings (e.g. `data:verify`, `finance:read`, `documents:review`). `super_admin` has `*`. Every admin endpoint declares the permission it needs, and the generic admin CRUD checks read, write, publish and verify permissions per resource.
- **Object-level checks:**
  - Students see only their own records.
  - Parents see a student's data only through an **accepted guardian link with explicit scopes** (e.g. `progress`, `documents`). The student can revoke the link at any time.
  - Mentors see only their assigned students. Counsellors see only their assigned cases.
- **Four-eyes on data.**
  - Imported admission data lands `unverified`/`draft`.
  - Publishing requires `data:publish` and a prior verification (`publish_after_verify`).
  - Imports cannot self-publish.
- **AI tools are permission-checked.** The AI mentor calls the same permission checks as the API. Tool output is wrapped as data, not instructions (prompt-injection guard), and the model can never read another user's data.

## Input, files and web

- **Validation.** Pydantic schemas with length and range limits on every endpoint. SQLAlchemy parameterised queries only: no raw SQL with user input. Admin sorting and filtering are whitelisted.
- **Uploads:**
  - Size limit (`MAX_UPLOAD_MB`).
  - Magic-byte type detection must match the extension.
  - PDFs with JavaScript, launch actions or embedded files are rejected.
  - Images are re-encoded to strip EXIF and GPS data.
  - Optional ClamAV scan.
  - SHA-256 de-duplication.
  - Files are stored under random keys outside the web root and served only through authorised endpoints.
  - OCR text is encrypted at rest.
  - **Documents are never auto-verified.** A human reviewer decides.
- **Rich text.** The custom Markdown renderer escapes HTML and allows only `http(s)` and relative links, so there is no `dangerouslySetInnerHTML` with user input.
- **Security headers** (nginx, every location):
  - Strict `Content-Security-Policy`: `default-src 'self'`; only Razorpay checkout allowed as a third-party script/frame; `frame-ancestors 'none'`.
  - `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`.
  - HSTS at the TLS edge **(operator)**.
  - The API adds the same headers to its own responses.
- **CORS.** Explicit origin allow-list (`CORS_ORIGINS`); no wildcard with credentials.
- **Open redirects.** Post-login `next=` accepts only same-site relative paths (rejects `//`, `\`, control characters).
- **Client IP.** `X-Forwarded-For` is honoured only from `TRUSTED_PROXIES`, so clients cannot spoof their IP to evade rate limits.
- **Internal endpoints.** `/api/v1/metrics` is reachable only from private networks. Interactive API docs are disabled in production.

## Payments

- **No card data** ever touches PraveshIQ servers. Razorpay Checkout collects payment details on Razorpay's PCI-DSS-compliant pages.
- **Checkout confirmation** is verified with HMAC-SHA256 (`order_id|payment_id`, key secret).
- **Webhooks:**
  - Verified with `X-Razorpay-Signature` against `RAZORPAY_WEBHOOK_SECRET` using a constant-time compare.
  - De-duplicated by event id; invalid signatures are recorded and rejected.
  - Amounts are cross-checked against the order before fulfilment.
- **Accounting integrity.**
  - Amounts are integer paise.
  - Invoices are numbered sequentially per financial year, under a lock.
  - Refunds issue credit notes; invoices are never edited.
- **Fraud.** Referral rewards are flagged for self-referral (same phone number) and for many sign-ups from one IP. Flagged rewards are held for manual approval; clean ones are approved automatically after the referee's first paid order.

## Secrets and data at rest

- **Secrets** come only from environment variables. `.env`, keystores, Firebase configs and signing keys are git-ignored.
  - `check-config` refuses default or weak `SECRET_KEY` and `DATA_ENCRYPTION_KEY` in production.
  - Integration API keys entered in the admin panel are encrypted (Fernet) and never returned by the API.
- **Field encryption** (Fernet, `DATA_ENCRYPTION_KEY`): MFA secrets, document OCR text, payout bank details and integration keys.
- **Database and backups:**
  - Use encrypted volumes or a managed database with encryption at rest **(operator)**.
  - Backups are AES-256 encrypted with SHA-256 checksums.
- **Logs.** JSON logs with request IDs. No passwords, OTPs, tokens, document contents or full card/bank data. Sentry is initialised with `send_default_pii=False`.

## Audit

- `audit_logs` records who did what, when and from which IP for:
  - all admin writes;
  - publish and verify actions;
  - role and permission changes;
  - refunds, payouts and data-request handling;
  - successful logins. Failed attempts are counted per account to drive the lockout.
- `record_versions` keeps before/after snapshots of admission data.
- `import_changes` enables rollback of an entire import batch.

## DPDP Act 2023 compliance

| DPDP requirement | How PraveshIQ meets it |
|---|---|
| Notice and consent (s.5–6) | Registration requires explicit, unticked consent to the terms and privacy notice (policy version recorded). Optional purposes (marketing, WhatsApp, AI memory, guardian sharing) are separate, granular consents with timestamp, IP and user agent |
| Withdrawal of consent (s.6(4)) | One-click withdrawal in Settings → Privacy. Withdrawing AI-memory consent deletes stored memories immediately (tested) |
| Purpose limitation and minimisation | Only data needed for admission guidance is collected. Documents are optional and used only for the checks the student requests |
| Right to access (s.11) | Settings → Privacy → "Download my data": a background job builds a JSON export of profile, consents, documents metadata, lists, AI conversations, orders and tickets |
| Correction and erasure (s.12) | Profile is editable. Erasure requests go to the DPO queue (Admin → DPDP requests). Erasure deletes documents (files too), profile, lists, AI history and memory, sessions, notifications, tickets, tasks, tests, study plans, guardian links and mentor assignments, and anonymises analytics and rank-prediction rows. Orders and tax invoices are retained as the tax law requires, linked to an anonymised account (tested) |
| Grievance redressal (s.13) | Support tickets plus a grievance contact on the privacy page. **(operator)** Publish the Grievance Officer / DPO name and contact |
| Children's data (s.9) | Students may be under 18. **Implemented:** parents link to a student through a request that the student must approve, with explicit, revocable scopes; no behavioural advertising or third-party ad pixels (analytics events are first-party only). **Not yet implemented (gap):** an age gate at sign-up and *verifiable* parental consent before processing a minor's data, as s.9 and the DPDP Rules require. Add this before launch: DOB at registration, then a guardian OTP or DigiLocker-based verification, blocking processing until it is done |
| Security safeguards (s.8(5)) | Everything above |
| Breach notification (s.8(6)) | **(operator)** Follow the incident plan below. Notify the Data Protection Board and affected users without delay |
| Retention (s.8(7)) | Finished jobs are purged after 30 days. Documents are kept until the student deletes them or the account is erased. **(operator)** Define and publish a retention period for inactive accounts, and run erasure for them (a scheduled job is not yet included) |
| Cross-border transfer (s.16) | Self-hosted Postgres and S3 can live in an Indian region. **(operator)** Note that the AI provider (Anthropic) and optional Sentry process data outside India; disclose this in the privacy notice. AI prompts contain only the minimum profile context needed and no document images |

> **Legal review required:** the bundled terms, privacy, refund and disclaimer pages are drafts. Have them reviewed by Indian counsel before launch.

## Data inventory

This is for app-store privacy forms.

| Data | Purpose | Shared with |
|---|---|---|
| Name, email, phone | Account, OTP, notifications | SMS/email/WhatsApp providers (delivery only) |
| Exam marks/rank, category, domicile, preferences | Admission guidance | AI provider (minimal context, when the AI mentor is used) |
| Uploaded documents | Document checks requested by the student | None (OCR runs locally) |
| Payment status, invoices | Billing, tax | Razorpay |
| Device/app diagnostics | Crash and error monitoring | Sentry (if enabled), without PII |

## Incident response (summary)

1. **Detect.** Alerts, Sentry, user reports.
2. **Contain.**
   - Revoke credentials and rotate secrets: `SECRET_KEY` rotation logs everyone out.
   - Block abusive IPs at nginx or the CDN.
3. **Assess.** Use the audit log and request IDs to scope affected users and data.
4. **Notify.** Inform the Data Protection Board and affected users as DPDP requires. Inform CERT-In within 6 hours for reportable incidents.
5. **Recover.** Restore from encrypted backups if needed.
6. **Post-mortem.** Record what happened and which controls to add.

## Verification

- **Static and dependency scans:**
  - `bandit`: 0 medium/high findings.
  - `pip-audit`: 0 known vulnerabilities.
  - `npm audit`: 0 vulnerabilities.
- **Security tests** in `backend/tests/test_auth_security.py` and others cover:
  - lockout, refresh-token reuse, token-version revocation, OTP limits;
  - RBAC denials, guardian scopes;
  - upload rejection (spoofed type, active PDF);
  - webhook signature failure, the XSS-safe renderer, open-redirect rejection;
  - forwarded-IP spoofing and DPDP erasure.
- **E2E** runs through nginx with the production CSP: 0 CSP violations.

See [TESTING_REPORT.md](TESTING_REPORT.md).
