# TaleemOS — External Integrations Analysis

**Audit date:** 2026-12-25
**Verdict in one line:** **TaleemOS makes no outbound network calls to any external service. Every external integration is either absent or simulated.**

This is the most clear-cut finding in the entire audit, and it was easy to establish because the evidence is absolute rather than a matter of judgement.

---

## 1. How I established this

You asked me to classify each integration honestly rather than accept any previous report. The decisive test is not whether a feature exists in the UI or the database — it is whether the process ever opens a socket to a third party.

### Test 1 — outbound network imports

Searched every `.py` file in `apps/api/app/` and `apps/api/scripts/` for an import of any library capable of making an outbound request:

```bash
grep -rnE "^(import|from) (requests|httpx|aiohttp|urllib|socket|smtplib|boto3|openai|anthropic)" app/ scripts/
```

**Exactly one result:**

```
app/workers/runner.py:6:import socket
```

And that one is not a network call. The worker uses `socket.gethostname()` to label which worker instance claimed an outbox event, so stale claims can be reclaimed. No connection is opened.

**There is no HTTP client in the application code at all.** `httpx` 0.29.0 is installed in the virtual environment, but only because `starlette.testclient` depends on it for the test suite — no application module imports it. (The test run surfaces `StarletteDeprecationWarning: Using 'httpx' with 'starlette.testclient' is deprecated`, which confirms it is reached only through the test client.)

### Test 2 — provider SDKs

Searched both the code and the installed packages for every vendor SDK a product like this would need:

| Library | In code | Installed |
|---|---|---|
| `twilio` | 0 | no |
| `sendgrid` | 0 | no |
| `smtplib` | 0 | n/a (stdlib, unused) |
| `boto3` / `minio` / `azure` | 0 | no |
| `openai` / `anthropic` | 0 | no |
| `pytesseract` / `tesseract` | 0 | no |
| `firebase` | 0 | no |
| `Pillow` (image handling) | 0 | **no** |

### Test 3 — the two Pakistani payment providers

`jazzcash` and `easypaisa` appear 7 times each. Every single occurrence is a string literal:

```python
# apps/api/app/modules/finance/models.py:382
"provider_code IN ('jazzcash', 'easypaisa', 'bank_sandbox')"

# apps/api/app/modules/finance/schemas.py:259 and :276
provider_code: Literal["jazzcash", "easypaisa", "bank_sandbox"]
```

One database CHECK constraint and two Pydantic type annotations. **There is no JazzCash client, no Easypaisa client, no signing code for either provider's real protocol, no API key handling, and no endpoint URL.**

### Test 4 — configuration

`.env` contains `EXTERNAL_DELIVERY_ENABLED=false`. There is no API key, token, sender ID, merchant ID or endpoint URL for any external service in `.env` or `.env.example` — not even a placeholder for one.

---

## 2. Classification table

Using exactly the six categories you specified.

| Integration | Classification | Evidence |
|---|---|---|
| **WhatsApp** | **Not implemented** | Appears only as the string `'whatsapp'` in four CHECK constraints (`notifications/models.py:31, 35, 72, 115, 159`) and as a `consent_whatsapp` boolean column. No client, no transport. |
| **SMS** | **Not implemented** | Same — `'sms'` in the same enums. No gateway, no sender. |
| **Email** | **Not implemented** | Same — `'email'` in the same enums. No SMTP, no API client. |
| **JazzCash** | **Not implemented** | One CHECK constraint and two type literals. No client. |
| **Easypaisa** | **Not implemented** | Identical to JazzCash. |
| **Payment webhook receiver** | **Sandbox integration, with a critical flaw** | Endpoint exists and processes events, but the signature scheme is forgeable. See section 4. |
| **OCR** | **Mock / fake adapter** | No engine, no image processing, no imaging library installed. The client posts the "recognised" text. See section 5. |
| **AI services** | **Mock / fake adapter** | An f-string with a label prefix. See section 6. |
| **File storage** | **Partially implemented** | Real, working local filesystem storage with genuine content scanning. No object store, no CDN, no off-host durability. |
| **Notification delivery** | **Mock / fake adapter** | `FakeDeliveryAdapter` is the only adapter. See section 3. |
| **Backup automation** | **Partially implemented** | A written manual runbook plus a verification script covering 10 of 132 tables. No automation. See section 7. |

**Nothing in this product is "fully integrated and verified". Nothing is even "integrated but not verified".**

---

## 3. Notification delivery — a correct pipeline ending in a fake

This is worth describing carefully, because the quality of the work around the gap matters for planning.

### What is genuinely built

The transactional outbox pattern, implemented properly:

1. A domain write enqueues an `outbox_event` **in the same transaction** as the business change, so a message can never be queued for a change that rolled back.
2. `apps/api/app/workers/runner.py` claims due events with `FOR UPDATE SKIP LOCKED`, so multiple workers can run without double-sending.
3. `process_single_event` (`runner.py:66-110`) opens a **per-event transaction** and calls `set_transaction_school_context(session, school_id, use_runtime_role=enforce_runtime_role)` — so the worker honours tenant isolation exactly as the API does. This is easy to get wrong and was got right.
4. Failures retry with exponential backoff: `compute_backoff_seconds = min(300, 5 * 2**(attempts-1))`, then dead-letter.
5. `reconcile_stale_claims` reclaims events whose worker died.
6. `uq_notification_deliveries_logical` prevents the same logical message being delivered twice.

I ran the worker live:

```bash
cd apps/api && .venv/Scripts/python.exe -m app.workers.runner --once
# {'reclaimed': 0, 'claimed': 0, 'delivered': 0, 'retried': 0, 'dead_letter': 0}
# exit 0
```

### What is fake

`apps/api/app/workers/delivery.py` contains exactly one adapter:

```python
class FakeDeliveryAdapter:
    ...
    return f"fake-{event_key}"
```

It returns a fabricated provider id and honours `simulate_permanent_error` and `simulate_transient_error` flags that a payload can set — useful for exercising the retry and dead-letter paths, which is clearly what it was built for.

### What the database shows

| Table | Rows |
|---|---|
| `outbox_events` | **4**, all status `delivered` |
| `notification_deliveries` | **0** |

So four events were "delivered" by the fake adapter and **not one notification delivery record has ever been created**. No message has ever left the machine.

### Honest assessment

The hard part — ordering, idempotency, retry, tenant isolation, dead-lettering — is done and done well. The remaining work is writing adapters against a real provider and handling their specific failure modes and callbacks. That is real work, but it is bounded, and it sits behind a clean interface.

**However:** no requirement that depends on a parent actually receiving a message can be called verified. A circular that a parent never receives is not a working circular.

---

## 4. The payment webhook — Critical vulnerability

Classification: **sandbox integration**, and the sandbox is not safe.

### The flaw

`apps/api/app/modules/finance/service.py:1098-1102`:

```python
def verify_sandbox_hmac(account_ref, provider_event_id, intent_ref, amount_paisa, signature_hex) -> bool:
    """Verify deterministic HMAC-SHA256 signature for sandbox webhook callbacks."""
    msg = f"{account_ref}:{provider_event_id}:{intent_ref}:{amount_paisa}".encode("utf-8")
    expected = hmac.new(account_ref.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_hex)
```

**The HMAC key is `account_ref` — a value the caller supplies in the same request.** An HMAC is only meaningful when the key is a secret shared between two parties. Here the "secret" travels with the message. Anyone who knows an `account_ref` can compute a valid signature for any amount they like.

Making it worse:

- `GET /api/v1/schools/{id}/finance/providers` returns `account_ref` in **plaintext** to any user holding `fees.collect`.
- `POST /api/v1/hooks/payments/{provider_code}` is **unauthenticated**.
- It runs on an **unscoped** database session (`_get_webhook_db`) because a webhook arrives without a tenant context.
- There is **no rate limit** on it.

### Runtime proof, obtained without writing data

I sent a forged request with an attacker-chosen `account_ref` and a signature computed with that same value as the key:

| Request | Response |
|---|---|
| Forged signature, attacker-chosen `account_ref` | `403 "Unknown or disabled provider account binding"` |
| Control: identical request with `signature_hex: "deadbeef"` | `403 "Invalid provider webhook signature"` |

The two errors are different, and that difference is the proof. The forged request **passed the signature check** and failed one step later, at the binding lookup. The control request failed *at* the signature check. Had a matching `payment_provider_bindings` row existed, the forged request would have been accepted and a payment recorded.

No data was written, because the binding did not exist. I did not create one.

### Recommended fix

Store a per-binding secret that is never returned by any read endpoint, key the HMAC with that, sign the raw request body rather than a reconstructed string, add a timestamp with a replay window, and rate-limit the endpoint. Until then, treat `POST /hooks/payments/{provider_code}` as untrusted input that can mint payment records.

Tracked as **CRIT-01** in `SECURITY_AUDIT.md`.

---

## 5. OCR — there is no OCR

Classification: **mock / fake adapter**.

### What the code actually does

`stage_ocr_register_batch` (`apps/api/app/modules/imports/router.py:425-566`) accepts a request body containing `body.rows`, where **each row carries client-supplied `raw_text`, `parsed_json` and `confidence_score`**.

The only thing validated about the "scanned document" is the **file extension of `source_filename`** against `ALLOWED_OCR_EXTENSIONS`. No file is uploaded. No image is read. No imaging library is installed — not even Pillow. `needs_review` is computed as `r.confidence_score < 0.85`, from a confidence score the client invented.

So the feature is a structured data-entry form with OCR-shaped field names. A user types what the paper register says, assigns their own confidence, and the system records it as recognised text.

### What is genuinely good about it

`commit_ocr_batch` refuses to create anything unless every row is `human_verified`:

```
409 "Unverified OCR output cannot create a pupil or fee entry"
```

That human-review gate is real, correctly placed, and exactly the right control for OCR output — paper registers from Pakistani schools would produce plenty of errors even with a real engine. The gate is the hard design decision and it was made correctly.

### What this means for the requirement

The pipeline, the review workflow, the batch model and the safety gate are all in place. What is missing is the engine: image upload, storage, a Tesseract or cloud-vision call, and a real confidence score derived from the recognition rather than supplied by the caller.

Do not report this as "OCR working". Report it as "the OCR review workflow is working; recognition is not implemented".

---

## 6. AI — a template, not a model

Classification: **mock / fake adapter**.

`draft_weekly_summary` (`apps/api/app/modules/planning/service.py:168-262`) computes genuinely useful metrics from attendance, homework completion and score entries, and then:

```python
base_draft = (f"Week {body.week_start.isoformat()}: Present {present_count} day(s), ...")
if body.use_ai_assist:
    base_draft = f"[AI-Assisted Draft — Requires Teacher Review] {base_draft}"
```

**No model is called.** The `use_ai_assist` flag changes nothing except prepending a label that says the output is AI-assisted — which it is not. The only honest reading is that the label is misleading in its current form.

A deterministic template with a teacher-review gate is a perfectly reasonable product decision; it is cheap, predictable, and cannot hallucinate a child's attendance. The problem is only the naming.

**Also a real defect, found while reading this function:** `att_rows` is correctly filtered by `register_date` between `week_start` and `week_end`, but `hw_rows` (`HomeworkCompletion`) and `score_rows` (`ScoreEntry`) carry **no date filter at all**. A "weekly" summary therefore reports one week of attendance alongside all-time homework and score counts. A parent reading it would get wrong numbers. Tracked separately in `BUGS_AND_MISSING_FEATURES.md`.

### Requirements TS-098, TS-099, TS-100

These three AI requirements (personalised learning, teacher assistant, parent assistant) are **release F** and correctly marked as intentionally deferred in `requirements.json` — they carry `"ticket": null`. They are excluded from completion scoring rather than counted as failures. That is the right treatment and matches your instruction.

### Timetable generation — the one feature not to mislabel

`generate_schedule_draft` (`apps/api/app/modules/timetable/service.py:202-331`) is sometimes grouped with "AI features". It should not be. It is a **real greedy constraint solver** with `busy_staff`, `busy_room` and `busy_section` sets keyed `(day, period_id, entity_id)`, which preserves `is_manual_override` slots and honestly reports what it could not place in `infeasible_slots_json`.

It is a heuristic, not a model, and the requirement asks for automated scheduling rather than AI scheduling. **This one is genuinely implemented** and should be counted as such. It simply has no UI (see `FRONTEND_UI_ANALYSIS.md`).

---

## 7. File storage

Classification: **partially implemented** — real, working, local only.

### What is genuinely strong

`apps/api/app/modules/files/scanner.py` is the best security code in the repository:

- Blocks `.exe .dll .bat .cmd .sh .ps1 .js .mjs .html .htm .svg`
- Allows only `application/pdf`, `image/png`, `image/jpeg`, `text/csv`, `text/plain`
- **Verifies magic bytes rather than the declared Content-Type**: `%PDF-`, the PNG signature, `\xff\xd8\xff`; rejects `MZ`, `\x7fELF`, `#!`
- Rejects NUL bytes and `<script` / `<html` inside text files
- Validates UTF-8
- Quarantine-then-approve: nothing is downloadable until approved
- Filename reduced to `Path(filename).name[:255]`; storage key is `f"{school_id}/{object_uuid}.bin"`, so the original name never touches the filesystem path
- Download requires `files.read` or `setup.manage`, is school-scoped, refuses non-approved files, writes an audit event, and sets `X-Content-Type-Options: nosniff`

Someone who understood file-upload attacks wrote this.

### What is missing

- Storage is the **local filesystem** only. No S3, no MinIO, no Azure Blob — none is installed or referenced.
- No virus scanning beyond the signature checks (no ClamAV, no cloud scanning service).
- No CDN, no signed URLs, no off-host durability. If the machine's disk is lost, every uploaded document is lost.
- **No UI whatsoever.** Grep confirms zero frontend calls to `/files`. A school cannot upload or download a document through the product.

One minor issue: `files/router.py` interpolates the raw filename into the `Content-Disposition` header without escaping (LOW-03 in `SECURITY_AUDIT.md`).

---

## 8. Backup and restore

Classification: **partially implemented** — a documented manual procedure, no automation, inadequate verification.

### What exists

- `infra/backup-restore-runbook.md` — two sections: "Backup Procedure (PostgreSQL + Private Storage)" and "Isolated Restoration Rehearsal (External Delivery Disabled)". The rehearsal section correctly insists that external delivery stay disabled during a restore test, which is exactly the right instinct — a restored database with live notification credentials would re-send historical messages.
- `apps/api/scripts/verify_restore_counts.py` — compares row counts between source and restored databases and checks that approved files exist on disk.

### The problem with the verification script

`TABLES_TO_VERIFY` lists exactly **10 tables**:

```python
"schools", "campuses", "roles", "memberships", "school_years",
"sections", "school_settings", "stored_files", "audit_events", "export_jobs"
```

Out of **132 domain tables**. Every one of the ten is a configuration table. **Not one holds the school's actual work** — no `students`, no `enrolments`, no `attendance_marks`, no `fee_invoices`, no `fee_payments`, no `score_entries`, no `result_snapshots`.

A restore could lose every student record, every attendance mark and every rupee of payment history, and this script would report success.

### What else is missing

- No scheduled backup. No cron entry, no systemd timer, no container, nothing in CI.
- No monitoring or alerting on backup failure.
- No evidence anywhere in the repository that a restore has ever been rehearsed against real data.
- No documented recovery time or recovery point objective.

The script uses the synchronous `create_engine`, so it is unaffected by the Windows event-loop problem described in `TEST_EXECUTION_REPORT.md`.

---

## 9. What this means for the product

### For requirements scoring

Every requirement whose acceptance depends on an external effect — a message received, a payment settled, a document recognised — cannot be scored higher than **Partially Implemented**, no matter how complete the surrounding code is. That is a significant part of why the weighted requirements score lands at 72.9% rather than higher: the plumbing is built, the taps are not connected.

### For a school pilot

Three things would have to change before a real school could pilot this:

1. **At least one real notification channel.** A school management system where no parent is ever notified of anything is not usable as a school management system. SMS or WhatsApp is the minimum for Pakistan.
2. **The webhook signature must be fixed** (CRIT-01) before any payment integration goes near production, sandbox or not.
3. **Backup verification must cover the tables that matter.** Ten configuration tables is not a backup strategy for children's academic records.

### What the team deserves credit for

The integration *boundaries* are well drawn. The outbox pattern, the per-event tenant scoping in the worker, the retry and dead-letter machinery, the human-verification gate on OCR, and the file scanner are all real engineering that a provider adapter can be dropped into. This is a much better position than a codebase with real integrations wired directly into request handlers.

The problem is not the architecture. It is that the last mile has not been built, and some of the naming — "AI-assisted", "OCR" — currently implies that it has.

---

## 10. Summary

| # | Finding | Severity |
|---|---|---|
| EI-01 | Payment webhook HMAC is keyed with caller-supplied `account_ref`; forgeable by anyone. Runtime-proven. | **Critical** |
| EI-02 | No notification channel exists. `notification_deliveries` is empty. No message has ever been sent. | **High** |
| EI-03 | No payment provider client exists. JazzCash and Easypaisa are string literals in a CHECK constraint. | **High** |
| EI-04 | "OCR" performs no recognition; the client supplies `raw_text` and `confidence_score`. | **High** (mislabelling) |
| EI-05 | "AI-assisted" summaries call no model; the flag only prepends a label. | **Medium** (mislabelling) |
| EI-06 | Restore verification covers 10 of 132 tables, none of them holding school work. | **Medium** |
| EI-07 | No backup automation, monitoring or rehearsal evidence. | **Medium** |
| EI-08 | File storage is local-disk only, with no off-host durability and no UI. | **Medium** |
| EI-09 | Hard runtime dependency on `fonts.googleapis.com`, with no Urdu-capable font loaded. | **Low** |

**Fully integrated and verified: 0. Integrated but not verified: 0. Sandbox: 1 (and it is broken). Mock or fake: 3. Partially implemented: 2. Not implemented: 5.**
