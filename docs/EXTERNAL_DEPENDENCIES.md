# External services, credentials and paid dependencies

The platform runs without any of these. Each feature that needs one says so clearly to the user, and nothing is ever faked:

- A notification without a provider is recorded as `skipped`, with the reason.
- Payments without keys return `503 payments_not_configured`.
- The AI mentor without a key answers in **data-only mode**: it runs the same database tools without generating prose.

| # | Service | Needed for | Env vars | Cost / approval | Without it |
|---|---|---|---|---|---|
| 1 | **Razorpay** | Plan purchases, mentor bookings, refunds | `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | KYC'd business account. ~2% per transaction (domestic cards/UPI; check current pricing) | Checkout shows "payments not configured". Free features work. Admins can record offline payments manually |
| 2 | **Anthropic API (Claude)** | AI mentor answers, document explanations | `ANTHROPIC_API_KEY`, `AI_DEFAULT_MODEL`; more providers in Admin → AI management | Pay per token. Set daily quotas per plan in Admin → Plans & pricing | AI mentor runs in data-only mode (tool results without generated prose) |
| 2b | **Google Gemini API** (optional) | Same AI features as above, plus the public chat widget, state rule-book AI summaries and the student "AI note" on an analysis | `GEMINI_API_KEY`, `GEMINI_DEFAULT_MODEL`, or a "gemini" provider in Admin → AI management | Pay per token (Google AI Studio) | Chat widget and rule-book summaries answer from the database only (no generated prose) |
| 3 | **SMTP** (SES, Postmark, Zoho, …) | Email OTP, receipts, reminders | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Low cost. Configure SPF/DKIM/DMARC on your domain | Email notifications `skipped`. Email OTP unavailable in production |
| 4 | **SMS** — MSG91 or Twilio | Mobile OTP, deadline SMS | `SMS_PROVIDER`, `MSG91_AUTH_KEY`, `MSG91_OTP_TEMPLATE_ID` or `TWILIO_*` | **India: DLT registration** (entity + sender ID + templates) with a telecom operator is mandatory before any SMS is delivered. Per-SMS cost | Mobile OTP login unavailable. Password login still works |
| 5 | **WhatsApp Cloud API** (Meta) | Deadline reminders, receipts on WhatsApp | `WHATSAPP_PROVIDER`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | Meta Business verification. Template approval per message. Per-conversation pricing | WhatsApp channel `skipped`. Only users who opted in are ever messaged |
| 6 | **Firebase Cloud Messaging** | Mobile push notifications | `FCM_PROJECT_ID`, `FCM_SERVICE_ACCOUNT_JSON`; `google-services.json` / `GoogleService-Info.plist` in the app | Free | Push `skipped`. In-app notifications still work |
| 7 | **S3-compatible storage** (AWS S3, R2, Spaces, MinIO) | Documents, import files, invoices in production | `STORAGE_BACKEND=s3`, `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT_URL`, AWS credentials | Low cost | Local disk volume (fine for a single server; back it up) |
| 8 | **ClamAV** | Malware scan of uploads | `CLAMAV_HOST`, `CLAMAV_PORT` (compose profile `security`) | Free, self-hosted (~1 GB RAM) | Uploads still pass type/structure/active-content checks. The scan step shows "not configured" |
| 9 | **Tesseract OCR** | Reading text from documents | Installed in the API image (`tesseract-ocr`) | Free | Already included in the Docker image |
| 10 | **Sentry** | Error tracking | `SENTRY_DSN` | Free tier available | Errors only in logs |
| 11 | **Google Search Console** | SEO verification, sitemap submission | `VITE_GOOGLE_SITE_VERIFICATION` | Free | Site still indexable via `robots.txt` + `sitemap.xml` |
| 12 | **Domain + TLS** | HTTPS | Caddy/certbot or cloud LB | Domain ~₹1,000/yr. Let's Encrypt free | Required for production |
| 13 | **Apple Developer / Google Play** | Publishing the mobile apps | Signing keys, store accounts | Apple US$99/yr. Google US$25 once | APK can be side-loaded; no iOS distribution |
| 14 | **Official data portals** (NTA, MCC, NMC, state DMEs…) | Admission data | None (public documents) | Free. No official API exists. Data is imported from published documents, see [DATA_SOURCES.md](DATA_SOURCES.md) | Admission features show "no verified data yet" |

**Not used, and not claimed:**

- DigiLocker, the NTA or MCC results APIs, and payment methods other than Razorpay.
- DigiLocker requires partner approval from MeitY and would be a later integration for document verification.

## Where to configure

- Environment variables go in `.env` (see `.env.example`).
- After setting them, test each channel from **Admin → System & integrations → Send a test notification to yourself** (and the **Test** buttons next to Razorpay, SMTP and Anthropic), run a test payment in Razorpay **test mode**, and ask the AI mentor a question to confirm it no longer runs in data-only mode.
