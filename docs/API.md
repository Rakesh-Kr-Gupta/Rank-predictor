# API reference

- **Base URL:** `https://<your-domain>/api/v1`.
- **Machine-readable spec:** [`openapi.json`](openapi.json) (OpenAPI 3.1, 215 operations).
- **Interactive docs:** served at `/api/v1/docs` when `ENVIRONMENT` is not `production`.
- **Regenerating the spec:**

  ```bash
  cd backend && python -c "import json; from app.main import app; json.dump(app.openapi(), open('../docs/openapi.json','w'), indent=1)"
  ```

## Conventions

| Topic | Rule |
|---|---|
| Format | JSON in and out (`Content-Type: application/json`); uploads use `multipart/form-data` |
| Auth | `Authorization: Bearer <access_token>`. Access tokens are JWT (HS256), valid 15 min. Refresh tokens are opaque, rotate on every use, are stored hashed, and reuse of an old one revokes the whole session family |
| Pagination | `?page=1&page_size=20` (max 100) → `{"items": [...], "total": n, "page": 1, "page_size": 20}` |
| Sorting / filters | `?sort=field` or `?sort=-field`; filters are plain query params documented per endpoint |
| Money | Integer **paise** (`*_paise`); fees from official sources in rupees (`*_inr` / `tuition_per_year`) |
| Dates | ISO 8601 UTC (`2026-07-01T10:00:00Z`) |
| Request ID | Send `X-Request-ID` or one is generated; echoed in the response header and in every error body |
| Rate limits | Per user (or per client IP when anonymous). Exceeding returns `429` with a `Retry-After` header. Defaults: auth 10/min, rank/eligibility 30/min, AI 20/min, everything else 120/min (configurable) |
| Idempotency | `POST /me/checkout` accepts `idempotency_key`; Razorpay webhooks are de-duplicated by event id |
| Data provenance | Every admission record carries `source_document_id` (→ official document URL, publisher, fetched date, checksum), `verification_status`, `verified_by_id`, `verified_at`, `import_job_id` and `version`. Only `publish_status=published` + `verification_status=verified` rows are returned by public/student endpoints |

### Errors

Every error uses the same envelope:

```json
{"error": {"code": "not_found", "message": "College not found.", "details": null, "request_id": "9f1c2a7b0e4d5a61"}}
```

| HTTP | `code` examples | Meaning |
|---|---|---|
| 400 | `bad_request`, `otp_invalid`, `weak_password`, `coupon_expired`, `unsafe_file` | Invalid input that passed schema validation |
| 401 | `unauthorized`, `token_expired`, `token_revoked`, `invalid_credentials`, `refresh_reuse` | Sign in / refresh needed |
| 402 | `plan_limit` | Feature or quota needs a higher plan; `details` explains the limit |
| 403 | `forbidden`, `consent_required` | Signed in but lacking a permission, consent or scope |
| 404 | `not_found` | |
| 409 | `conflict`, `email_taken`, `slot_taken`, `version_conflict` | Duplicate / state conflict |
| 422 | `validation_error` | Schema validation; `details` lists fields |
| 423 | `account_locked` | Too many failed logins |
| 429 | `rate_limited` | Slow down |
| 503 | `service_unavailable`, `payments_not_configured` | An optional integration (payments, AI, SMS…) isn't configured; message says which |

## Typical flows

### Sign up and sign in

```http
POST /auth/register   {"full_name":"…","email":"…","password":"…","role":"student","accept_terms":true,"accept_privacy":true}
POST /auth/login      {"identifier":"email-or-mobile","password":"…"}
→ {"access_token":"…","refresh_token":"…","user":{…}}           # or {"mfa_required":true,"mfa_token":"…"}
POST /auth/mfa/verify {"mfa_token":"…","code":"123456"}
POST /auth/otp/send   {"identifier":"+9198…","purpose":"login"}   → OTP via SMS/email (needs a configured provider)
POST /auth/otp/login  {"identifier":"…","code":"…"}
POST /auth/refresh    {"refresh_token":"…"}                        → new pair (old one is now invalid)
```

### Rank, then analysis

```http
POST /public/rank/predict        {"marks": 600, "exam_code": "NEET_UG", "expected_candidates": 2300000}
→ {"status": "ok", "range_low", "range_high", "point_estimate", "confidence", "years_used", "per_year", "percentile_range",
   "explanation", "assumptions", "limitations", "data_availability", "model": {version, dataset_version, evaluation},
   "is_official": false, "disclaimer"}
  # status = "insufficient_data" when no verified data covers the score (nothing published, or the score lies outside
  # the observed range: the engine never extrapolates). Then there are no rank numbers, only the explanation.

POST /public/eligibility/analyse {"rank": 9000, "category_code": "GEN", "domicile_state": "MH"}
→ {"options": [{college, route (authority/quota/category), classification, closing_ranks_by_year, sources}], "truncated": …, "disclaimer"}
```

Signed-in users with the right plan get the full option list and the per-college evidence, via `POST /me/analysis`.

### Payments (Razorpay)

1. `POST /me/checkout/quote` returns the price, coupon discount and GST breakdown without creating anything.
2. `POST /me/checkout {plan_code | booking_id, coupon_code?, use_credits?, state_code, gstin?, idempotency_key}` creates the order and the Razorpay order. It returns what Razorpay Checkout needs: key id, gateway order id and amount.
3. The client opens Razorpay Checkout. On success, it posts the `razorpay_order_id`, `razorpay_payment_id` and `razorpay_signature` to `POST /me/checkout/confirm`. The signature is verified server-side (HMAC-SHA256).
4. Razorpay calls `POST /webhooks/razorpay`. The `X-Razorpay-Signature` header is verified against `RAZORPAY_WEBHOOK_SECRET`, and events are de-duplicated by id. This is the source of truth if the client never returns.
5. The invoice (GST: CGST+SGST within the company's state, IGST otherwise) is issued exactly once. View or print it via `GET /me/invoices/{id}`, which returns printable HTML.

### Admin generic resources

About 50 resources share one REST shape:

- `GET /admin/r` lists the resources the caller may see, with their field schema.
- `GET|POST /admin/r/{name}`
- `GET|PATCH|DELETE /admin/r/{name}/{id}`
- `/history` shows the version log; `/restore` undoes a soft delete; `/export` returns CSV.

Every call is permission-checked: `read_perm`, `write_perm`, plus `publish_perm`/`verify_perm` for admission data. Every write is audited.

Imports run under `/admin/imports/*`: upload → preview mapping → validate → commit (background job) → publish → rollback.

## All operations

### System (3)

| Method | Path | Summary |
|---|---|---|
| GET | `/health` | Health |
| GET | `/ready` | Ready |
| GET | `/metrics` | Metrics |

### Authentication (17)

| Method | Path | Summary |
|---|---|---|
| POST | `/auth/register` | Register |
| POST | `/auth/login` | Login |
| POST | `/auth/mfa/verify` | Mfa Verify |
| POST | `/auth/otp/send` | Otp Send |
| POST | `/auth/otp/login` | Otp Login |
| POST | `/auth/verify-contact` | Verify Contact |
| POST | `/auth/refresh` | Refresh |
| POST | `/auth/logout` | Logout |
| POST | `/auth/password/reset` | Reset |
| GET | `/auth/me` | Me |
| POST | `/auth/password/change` | Change Password |
| GET | `/auth/sessions` | Sessions |
| DELETE | `/auth/sessions/{sid}` | Revoke Session |
| POST | `/auth/sessions/revoke-all` | Revoke All |
| POST | `/auth/mfa/setup` | Mfa Setup |
| POST | `/auth/mfa/enable` | Mfa Enable |
| POST | `/auth/mfa/disable` | Mfa Disable |

### Public (no login; some responses richer when signed in) (25)

| Method | Path | Summary |
|---|---|---|
| GET | `/public/config` | Config |
| GET | `/public/reference` | Reference |
| GET | `/public/colleges` | Colleges |
| GET | `/public/colleges/{slug}` | College Detail |
| GET | `/public/colleges/{slug}/cutoffs` | College Cutoffs |
| GET | `/public/states/{slug}` | State Page |
| GET | `/public/cutoffs` | Cutoff Explorer |
| GET | `/public/seat-matrix` | Seat Matrix |
| GET | `/public/seat-matrix/diff` | Seat Matrix Diff |
| POST | `/public/rank/predict` | Predict Rank |
| GET | `/public/rank/model` | Rank Model |
| POST | `/public/eligibility/analyse` | Quick Analyse |
| GET | `/public/compare` | Compare |
| GET | `/public/blog` | Blog |
| GET | `/public/blog/{slug}` | Blog Post |
| GET | `/public/faqs` | Faqs |
| GET | `/public/plans` | Plans |
| POST | `/public/contact` | Contact |
| GET | `/public/mentors` | Mentors |
| GET | `/public/mentors/{mentor_id}` | Mentor Detail |
| GET | `/public/calendar` | Calendar |
| GET | `/public/data-status` | Data Status |
| GET | `/public/sitemap` | Sitemap Data |
| GET | `/public/redirect` | Resolve Redirect |
| POST | `/public/track` | Track |

### Student (signed-in user) (80)

| Method | Path | Summary |
|---|---|---|
| GET | `/me/profile` | Get Profile |
| PUT | `/me/profile` | Update Profile |
| GET | `/me/dashboard` | Dashboard |
| GET | `/me/saved-colleges` | Saved Colleges |
| POST | `/me/saved-colleges` | Save College |
| DELETE | `/me/saved-colleges/{college_id}` | Unsave |
| GET | `/me/rank-predictions` | My Predictions |
| POST | `/me/analysis` | My Analysis |
| POST | `/me/analysis/simulate` | Simulate |
| GET | `/me/choice-lists` | Choice Lists |
| POST | `/me/choice-lists` | Create Choice List |
| GET | `/me/choice-lists/{lid}` | Get Choice List |
| DELETE | `/me/choice-lists/{lid}` | Delete Choice List |
| POST | `/me/choice-lists/{lid}/generate` | Generate |
| PUT | `/me/choice-lists/{lid}/items` | Set Items |
| POST | `/me/choice-lists/{lid}/validate` | Validate Choice List |
| POST | `/me/choice-lists/{lid}/confirm` | Confirm |
| POST | `/me/choice-lists/{lid}/duplicate` | Duplicate |
| GET | `/me/choice-lists/{lid}/export` | Export Choice List |
| GET | `/me/counselling` | Cases |
| POST | `/me/counselling` | Create Case |
| PATCH | `/me/counselling/{cid}` | Update Case |
| DELETE | `/me/counselling/{cid}` | Delete Case |
| GET | `/me/documents` | List Documents |
| POST | `/me/documents` | Upload Document |
| GET | `/me/documents/{did}` | Get Document |
| PATCH | `/me/documents/{did}` | Update Document |
| DELETE | `/me/documents/{did}` | Delete Document |
| GET | `/me/documents/{did}/file` | Download Document |
| GET | `/me/ai/conversations` | Conversations |
| GET | `/me/ai/conversations/{cid}` | Conversation |
| DELETE | `/me/ai/conversations/{cid}` | Delete Conversation |
| POST | `/me/ai/ask` | Ask |
| POST | `/me/ai/messages/{mid}/feedback` | Feedback |
| GET | `/me/ai/memory` | Memory |
| PUT | `/me/ai/memory/{key}` | Edit Memory |
| DELETE | `/me/ai/memory/{key}` | Delete Memory |
| GET | `/me/notifications` | Notifications |
| POST | `/me/notifications/read` | Mark Read |
| GET | `/me/notification-preferences` | Get Prefs |
| PUT | `/me/notification-preferences` | Set Prefs |
| POST | `/me/devices` | Register Device |
| GET | `/me/tasks` | Tasks |
| POST | `/me/tasks` | Add Task |
| PATCH | `/me/tasks/{tid}` | Update Task |
| GET | `/me/bookings` | My Bookings |
| POST | `/me/bookings` | Book |
| POST | `/me/bookings/{bid}/cancel` | Cancel Booking |
| POST | `/me/bookings/{bid}/rate` | Rate Booking |
| POST | `/me/checkout/quote` | Checkout Quote |
| POST | `/me/checkout` | Checkout |
| POST | `/me/checkout/confirm` | Checkout Confirm |
| GET | `/me/orders` | Orders |
| GET | `/me/invoices` | Invoices |
| GET | `/me/invoices/{iid}` | Invoice Html |
| GET | `/me/subscriptions` | Subscriptions |
| POST | `/me/subscriptions/{sid}/cancel` | Cancel Sub |
| POST | `/me/orders/{public_id}/refund-request` | Refund Request |
| GET | `/me/refunds` | My Refunds |
| GET | `/me/referrals` | Referrals |
| GET | `/me/tickets` | Tickets |
| POST | `/me/tickets` | New Ticket |
| GET | `/me/tickets/{tid}` | Ticket |
| POST | `/me/tickets/{tid}/messages` | Reply Ticket |
| GET | `/me/guardians` | Guardians |
| POST | `/me/guardians/{gid}/decision` | Guardian Decision |
| GET | `/me/privacy` | Privacy |
| POST | `/me/privacy/consents` | Set Consent |
| POST | `/me/privacy/requests` | Data Request |
| GET | `/me/privacy/requests/{rid}/download` | Download Export |
| GET | `/me/prep/tests` | Prep Tests |
| POST | `/me/prep/tests/{tid}/start` | Start Test |
| POST | `/me/prep/attempts/{aid}/submit` | Submit Test |
| GET | `/me/prep/performance` | Performance |
| GET | `/me/prep/practice` | Practice |
| GET | `/me/prep/plan` | Study Plan |
| POST | `/me/prep/plan` | Add Plan Item |
| POST | `/me/prep/plan/auto` | Auto Plan |
| PATCH | `/me/prep/plan/{pid}` | Update Plan Item |
| DELETE | `/me/prep/plan/{pid}` | Delete Plan Item |

### Parent portal (3)

| Method | Path | Summary |
|---|---|---|
| POST | `/parent/links` | Request Link |
| GET | `/parent/students` | My Students |
| GET | `/parent/students/{sid}` | Student Overview |

### Mentor portal (12)

| Method | Path | Summary |
|---|---|---|
| GET | `/mentor/profile` | Mentor Profile |
| PUT | `/mentor/profile` | Save Mentor Profile |
| GET | `/mentor/slots` | My Slots |
| POST | `/mentor/slots` | Add Slots |
| DELETE | `/mentor/slots/{sid}` | Delete Slot |
| GET | `/mentor/bookings` | Mentor Bookings |
| PATCH | `/mentor/bookings/{bid}` | Update Booking |
| GET | `/mentor/students` | Mentor Students |
| GET | `/mentor/students/{sid}` | Mentor Student |
| GET | `/mentor/students/{sid}/documents/{did}/file` | Mentor Doc File |
| POST | `/mentor/students/{sid}/recommendations` | Mentor Recommend |
| GET | `/mentor/earnings` | Earnings |

### Counsellor portal (5)

| Method | Path | Summary |
|---|---|---|
| GET | `/counsellor/cases` | My Cases |
| GET | `/counsellor/cases/{cid}` | Case Detail |
| PATCH | `/counsellor/cases/{cid}` | Counsellor Update Case |
| POST | `/counsellor/choice-lists/{lid}/review` | Review Choice List |
| POST | `/counsellor/students/{sid}/recommendations` | Counsellor Recommend |

### Review queues (document / content reviewers) (4)

| Method | Path | Summary |
|---|---|---|
| GET | `/review/documents` | Review Queue |
| GET | `/review/documents/{did}` | Review Doc |
| GET | `/review/documents/{did}/file` | Review Doc File |
| POST | `/review/documents/{did}/decision` | Review Decision |

### Admin (permission-checked per resource) (65)

| Method | Path | Summary |
|---|---|---|
| GET | `/admin/r` | List Resources |
| GET | `/admin/r/{name}` | List Rows |
| POST | `/admin/r/{name}` | Create Row |
| GET | `/admin/r/{name}/export` | Export Rows |
| GET | `/admin/r/{name}/{pk}` | Get Row |
| PATCH | `/admin/r/{name}/{pk}` | Update Row |
| DELETE | `/admin/r/{name}/{pk}` | Delete Row |
| GET | `/admin/r/{name}/{pk}/history` | Row History |
| POST | `/admin/r/{name}/{pk}/restore` | Restore Row |
| POST | `/admin/r/{name}/{pk}/status` | Change Status |
| POST | `/admin/r/{name}/bulk` | Bulk Action |
| GET | `/admin/dashboard` | Dashboard |
| GET | `/admin/reports/revenue` | Revenue |
| GET | `/admin/reports/data-completeness` | Completeness |
| GET | `/admin/reports/ai-quality` | Ai Quality |
| GET | `/admin/reports/gst` | Gst Report |
| GET | `/admin/imports/datasets` | Datasets |
| GET | `/admin/imports/templates/{dataset}` | Template |
| POST | `/admin/imports` | Upload Import |
| GET | `/admin/imports/{jid}` | Import Detail |
| POST | `/admin/imports/{jid}/validate` | Validate Import |
| POST | `/admin/imports/{jid}/run` | Run Import |
| POST | `/admin/imports/{jid}/rollback` | Rollback Import |
| GET | `/admin/imports/{jid}/errors.csv` | Import Errors |
| POST | `/admin/data/rank-model/train` | Train Model |
| POST | `/admin/sources/{sid}/check` | Check Source Now |
| POST | `/admin/sources/archive` | Archive Url |
| POST | `/admin/sources/upload` | Upload Source Document |
| GET | `/admin/sources/documents/{did}/file` | Source File |
| POST | `/admin/knowledge/index/{did}` | Index Doc |
| POST | `/admin/knowledge/chunks/{cid}/approve` | Approve Chunk |
| GET | `/admin/knowledge/search` | Knowledge Search |
| GET | `/admin/ai/providers` | Providers |
| POST | `/admin/ai/providers` | Add Provider |
| PATCH | `/admin/ai/providers/{pid}` | Edit Provider |
| DELETE | `/admin/ai/providers/{pid}` | Delete Provider |
| POST | `/admin/ai/providers/{pid}/test` | Test Provider |
| POST | `/admin/ai/eval/run` | Run Eval |
| GET | `/admin/users` | Users |
| POST | `/admin/users` | Create User |
| GET | `/admin/users/{uid}` | User Detail |
| PATCH | `/admin/users/{uid}` | Update User |
| POST | `/admin/users/{uid}/revoke-sessions` | Revoke User Sessions |
| GET | `/admin/roles` | Roles |
| POST | `/admin/roles` | Create Role |
| PATCH | `/admin/roles/{key}` | Update Role |
| DELETE | `/admin/roles/{key}` | Delete Role |
| POST | `/admin/assignments/mentor` | Assign Mentor |
| POST | `/admin/assignments/counsellor` | Assign Counsellor |
| POST | `/admin/mentors/{uid}/verify` | Verify Mentor |
| POST | `/admin/refunds/{rid}/approve` | Approve Refund |
| POST | `/admin/refunds/{rid}/reject` | Reject Refund |
| POST | `/admin/orders/{oid}/manual-payment` | Manual Payment |
| POST | `/admin/orders/manual` | Create Manual Order |
| POST | `/admin/payouts/generate` | Generate Payouts |
| POST | `/admin/payouts/{pid}/mark-paid` | Mark Payout Paid |
| POST | `/admin/referrals/{rid}/decision` | Referral Decision |
| GET | `/admin/tickets/{tid}` | Admin Ticket |
| POST | `/admin/tickets/{tid}/reply` | Admin Reply |
| POST | `/admin/data-requests/{rid}/process` | Process Data Request |
| POST | `/admin/notifications/broadcast` | Broadcast |
| POST | `/admin/jobs/{jid}/retry` | Retry Job |
| POST | `/admin/jobs/enqueue` | Enqueue Job |
| GET | `/admin/system/health` | System Health |
| POST | `/admin/integrations/{key}/test` | Test Integration |

### Webhooks (1)

| Method | Path | Summary |
|---|---|---|
| POST | `/webhooks/razorpay` | Razorpay Webhook |