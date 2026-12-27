# TaleemOS — Security Audit

**Scope:** authorized local development environment only (`127.0.0.1`, Docker container `taleemos-postgres`).
**Date:** 25 December 2026.
**Constraints honoured:** no existing records modified, no security control disabled, no external service contacted, no secret value reproduced in this report.

All findings below marked *runtime-verified* were proven by execution. Findings marked *code-verified* were established by reading source and are not speculative, but were not executed.

---

## Severity summary

| Severity | Count | IDs |
|---|---:|---|
| Critical | 1 | CRIT-01 |
| High | 5 | HIGH-01 … HIGH-05 |
| Medium | 8 | MED-01 … MED-08 |
| Low | 6 | LOW-01 … LOW-06 |

---

## What is genuinely strong

Before the findings, the parts that hold up under scrutiny — these should not be regressed while fixing the rest.

### Row-level security (runtime-verified)

`apps/api/alembic/versions/20261224_0002_tenant_rls_and_runtime_role.py` creates `taleemos_runtime` with `NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT`, and every school-owned table gets `ENABLE` **and** `FORCE ROW LEVEL SECURITY` with a policy covering `ALL` commands and carrying both `USING` and `WITH CHECK`.

Live state of your database:

```
rls_enabled | rls_forced | total_tables
        122 |        122 |          133
```

All 122 policies are `cmd = ALL` with a non-null `with_check`. Two expression variants are in use, both fail-closed (`NULLIF(current_setting(...), '')::uuid` yields NULL, and `school_id = NULL` is never true).

Tests executed against the live database, each inside a transaction that was rolled back:

| Test | Result |
|---|---|
| Scoped to School A, count students by school | 1 school visible, 4 rows — correct |
| Scoped to School A, `SELECT ... WHERE school_id = <School B>` | **0 rows** |
| No `app.current_school_id` set at all | **0 rows** (fails closed) |
| `app.current_school_id` set to empty string | **0 rows** (fails closed) |
| Scoped to A, `UPDATE students ... WHERE school_id = <B>` | **`UPDATE 0`** |
| Scoped to A, `INSERT INTO students (school_id = <B>, ...)` | **`ERROR: new row violates row-level security policy`** |
| As `taleemos_runtime`, `DROP TABLE students` | **`ERROR: must be owner of table`** |
| As `taleemos_runtime`, `ALTER TABLE students DISABLE ROW LEVEL SECURITY` | **`ERROR: must be owner of table`** |

At the API layer, as `owner.a@example.test` (owner of School A, MFA completed):

| Request | Result |
|---|---|
| `GET /api/v1/schools/<A>/students` | 200, own pupils |
| `GET /api/v1/schools/<B>/students` | **403 "Active school membership required"** |
| `GET /api/v1/schools/<B>/subscription` | **403** |
| `GET /api/v1/schools/<B>/audit-events` | **403** |
| `GET /api/v1/platform/schools` | **403 "Platform operator access required"** |

**Conclusion: cross-school access to pupil, staff, academic and financial records is correctly prevented.** The isolation claim holds for the data that matters most.

### Composite foreign keys

The schema consistently uses `UNIQUE (school_id, id)` plus composite foreign keys such as
`FOREIGN KEY (school_id, student_id) REFERENCES students (school_id, id)`.
This makes it structurally impossible for a row in one school to reference a row in another — a stronger guarantee than RLS alone, because it survives even a context mistake.

### Other verified strengths

- **Password hashing**: PBKDF2-HMAC-SHA256, 120,000 iterations, 16-byte per-password salt, `hmac.compare_digest` verification (`auth/adapter.py:30-49`). The file's own docstring honestly states production should move to Argon2id.
- **Session handling**: 32-byte `secrets.token_urlsafe` tokens, stored only as SHA-256 digests, `HttpOnly` + `SameSite=Lax`, server-side revocation, and **token rotation after MFA** (`auth/service.py:194-209`) — correct defence against session fixation.
- **CSRF**: double-submit with the header compared against the session's stored token via `compare_digest`; safe methods exempted (`auth/service.py:119-127`).
- **CORS** (runtime-verified): a preflight from `https://evil.example` received **no** `access-control-allow-origin` and a `400`; `http://localhost:5173` was allowed.
- **File uploads**: see `FRONTEND_UI_ANALYSIS.md` and below — magic-byte validation with a quarantine→approve pipeline.
- **Audit redaction**: `core/audit.py` recursively redacts 12 sensitive key names before anything is written.
- **Idempotency**: `pg_advisory_xact_lock` plus a request-body hash, with 409 on key reuse with an altered payload (`core/idempotency.py`).
- **Worker tenant isolation**: `workers/runner.py:process_single_event` opens a *separate* school-scoped RLS transaction per event. Tenant isolation is preserved in background processing.

---

## CRITICAL

### CRIT-01 — Payment webhook signature is forgeable by any unauthenticated caller

**File:** `apps/api/app/modules/finance/service.py:1098-1102`
**Endpoint:** `POST /api/v1/hooks/payments/{provider_code}` — no authentication, no session, no rate limit.

```python
def verify_sandbox_hmac(account_ref, provider_event_id, intent_ref, amount_paisa, signature_hex) -> bool:
    msg = f"{account_ref}:{provider_event_id}:{intent_ref}:{amount_paisa}".encode("utf-8")
    expected = hmac.new(account_ref.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_hex)
```

The HMAC **key is `account_ref`** — a value supplied by the caller in the request body. Anyone who can reach the endpoint can compute a valid signature for any amount.

**Runtime-verified, no data written.** I posted a forged signature computed with an `account_ref` of my choosing:

```
POST /api/v1/hooks/payments/jazzcash   (forged signature)
  -> 403 {"detail":"Unknown or disabled provider account binding"}

POST /api/v1/hooks/payments/jazzcash   (signature "deadbeef")
  -> 403 {"detail":"Invalid provider webhook signature"}
```

The forged request **passed the signature check** and failed only at the later binding lookup. The control proves the check is active and that my forgery defeated it.

**Remaining barrier:** knowing a real `account_ref`. That is a merchant/bank account reference, not a secret — and `GET /api/v1/schools/{id}/finance/providers` returns it in plaintext to any staff member holding `fees.collect`.

**Impact:** an attacker who learns or guesses a school's `account_ref` can mark arbitrary fee invoices as paid for arbitrary amounts, corrupting the school's finances and its reconciliation. `uq_ppe_unique_event` prevents replaying the *same* event ID, but not creating new ones.

**Fix:** add a `signing_secret` column to `payment_provider_bindings`, generate it server-side, never return it through the API, and key the HMAC with it. Include a timestamp in the signed message and reject stale signatures. Add rate limiting to the hook. When integrating real JazzCash/Easypaisa, replace this entirely with each provider's documented verification scheme.

**Priority: fix before any further payment work.**

---

## HIGH

### HIGH-01 — No brute-force protection on MFA verification

**File:** `apps/api/app/modules/auth/router.py:158-202`

`check_login_throttle` is called in `create_session` but **not** in `verify_session_mfa`. 

**Runtime-verified:**
```
mfa attempt 1..8 with wrong codes -> 401, 401, 401, 401, 401, 401, 401, 401
```
No lockout, no 429, no delay. Compare with the password endpoint, which correctly returned 429 from attempt 6.

With a 6-digit code space and no limit, MFA is exhaustible. Combined with HIGH-02 the practical code space is 1.

**Fix:** apply the throttle keyed on session or user ID, add a per-session attempt counter with session revocation after N failures, and audit each failure.

### HIGH-02 — Hardcoded MFA bypass active whenever `APP_ENV != "production"`

**Files:** `apps/api/app/modules/auth/adapter.py:25,51-61`; `auth/service.py:31-34`

```python
TEST_FALLBACK_MFA_CODE = "123456"
...
if self._allow_test_mfa_fallback and hmac.compare_digest(cleaned, self.TEST_FALLBACK_MFA_CODE):
    return True
```
enabled by `allow_test_mfa_fallback = settings.app_env.strip().lower() != "production"`.

**Runtime-verified:** `POST /sessions/mfa {"code":"123456"}` as `owner.a@example.test` returned `mfa_verified: true`, and `/me` then succeeded.

Any deployment where `APP_ENV` is anything other than the exact string `"production"` — `staging`, `prod`, `Production`, unset-and-defaulted-to `development` — accepts `123456` as a valid second factor for **every privileged account**. Your `.env` currently has `APP_ENV=development`.

**Fix:** invert the default. Require an explicit, separate opt-in flag (e.g. `ALLOW_TEST_MFA=true`) and refuse to start if it is set while `APP_ENV` is not `development`.

### HIGH-03 — MFA is a static stored secret, not a second factor

**File:** `apps/api/app/modules/auth/adapter.py:51-61`

`verify_mfa_code` compares the submitted code directly against `users.mfa_secret` in plaintext. There is no TOTP time-step, no counter, no WebAuthn. A stolen database yields working second factors permanently, and the "code" never changes.

Secondary effect: all six seeded users have `mfa_secret = NULL`. In a real production deployment (where the `123456` fallback is off), **every owner and principal would be permanently locked out**, because `require_verified_session` demands `mfa_verified_at` for privileged accounts and no code could ever satisfy `verify_mfa_code(None, ...)`.

**Fix:** implement TOTP (RFC 6238) with a provisioning flow, or delegate to an identity provider — as `adapter.py`'s own docstring already instructs.

### HIGH-04 — Self-enabled MFA can be skipped entirely

**File:** `apps/api/app/modules/auth/router.py:128-141`, `71-93`

`create_session` sets `mfa_required = privileged or user.mfa_enabled`, but when no `mfa_code` is supplied it still issues a session with `mfa_verified = False`. `require_verified_session` then enforces MFA **only when `is_user_privileged(...)` is true** — which checks `is_platform_operator` or an `owner`/`principal` role grant, and ignores `user.mfa_enabled`.

Therefore a teacher, receptionist, accountant or parent who turns MFA on gets a fully usable session **without ever completing the second factor**. The setting is cosmetic for them.

**Fix:** in `require_verified_session`, require `mfa_verified_at` when `privileged or user.mfa_enabled`.

### HIGH-05 — Campus, section and subject scoping is not enforced on 167 of 175 permission checks

**File:** `apps/api/app/core/policy.py:110-121`, `160-174`

`role_grants` carries `campus_id`, `section_id` and `subject_id`, and the schema supports proper scoping. But the dependency used almost everywhere, `require_permission(action)`, calls `has_permission` with `campus_id=None, require_school_wide=False`, which lands in this branch:

```python
else:
    # Any active staff grant qualifies for general non-campus-specific check
    allowed.add(perm_key)
```

A grant scoped to one campus is therefore treated as school-wide.

Measured across the codebase:
- `require_permission(...)` — **167 call sites**
- `require_school_permission(...)` — **8 call sites** (the only one that checks `active_school_id`, demands school-wide grants, and enforces read-only on suspended schools)
- `campus_id=` passed to a permission check — **3 places, all in `attendance/router.py:90-92`**

**Impact:** at a multi-campus school, a teacher or clerk granted rights on Campus A can act on Campus B's records through any of those 167 endpoints. This directly contradicts TS-077 ("Record permissions") and the `policy.py` docstring, which claims "A grant on Campus A never expands access on Campus B or school-wide."

I could not demonstrate this at runtime because your seeded schools each have only one campus. The code path is unambiguous.

**Fix:** make scope mandatory. Change `require_permission` to resolve the target record's campus/section/subject and pass it, or introduce `require_scoped_permission` and migrate the call sites, starting with finance, payroll, students and exams.

---

## MEDIUM

### MED-01 — Five school-scoped tables have no row-level security (runtime-verified)

`subscriptions`, `platform_invoices`, `usage_metrics`, `feature_requests`, `feature_request_votes` all carry `school_id` and are all `GRANT`ed to `taleemos_runtime`, but none has RLS.

Proven while scoped to School A:
```
 tbl                  | schools_visible
----------------------+----------------
 subscriptions        |  2     <-- leak
 usage_metrics        |  2     <-- leak
 platform_invoices    |  1
 students_RLS_control |  1     <-- correct
```

`feature_requests` is the clearest defect: migration `20261224_0043` grants privileges to the runtime role but — alone among all 48 migrations — **omits the RLS block entirely**. The table holds `visibility ('private'|'shared')` and `internal_notes`.

Application-level `WHERE school_id = ...` filters currently compensate, so no endpoint is known to leak today. The defence-in-depth guarantee that holds everywhere else does not hold here.

**Fix:** one migration adding `ENABLE`/`FORCE ROW LEVEL SECURITY` and the standard tenant policy to all five.

### MED-02 — No security response headers

Runtime-verified; a response carries only `date`, `server`, `content-length`, `content-type`, `x-request-id`, `vary`.

Absent: `Strict-Transport-Security`, `Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`. `app/main.py` adds only `RequestCorrelationMiddleware` and `CORSMiddleware`.

Note `apps/web/index.html` loads fonts from `fonts.googleapis.com`, so a CSP must account for that — or, better, self-host the fonts (also fixes offline rendering, which matters for Pakistani schools on poor connectivity).

### MED-03 — Login throttle is in-process memory

`auth/service.py:22-24` — `_FAILED_ATTEMPTS: dict[str, deque[float]]`. It resets on restart, is not shared across uvicorn workers or replicas, and is keyed on the identifier only, never the client IP. Five attempts per *account* means credential-stuffing across many accounts is unthrottled.

### MED-04 — Audit events are not append-only despite being documented as immutable

`core/audit.py:60` says "Append an immutable audit event", and the handoffs repeat the claim. Live privileges:

```
SELECT privilege_type FROM information_schema.role_table_grants
WHERE grantee='taleemos_runtime' AND table_name='audit_events';
-> INSERT, SELECT, UPDATE, DELETE
```

No trigger, no revoke, no append-only enforcement. A compromised application context can rewrite or erase the audit trail — exactly what TS-091 exists to prevent.

**Fix:** `REVOKE UPDATE, DELETE ON audit_events FROM taleemos_runtime`, and add a `BEFORE UPDATE OR DELETE` trigger that raises.

### MED-05 — The application connects to PostgreSQL as a superuser with `BYPASSRLS`

Live roles:
```
 taleemos         | Superuser, Create role, Create DB, Replication, Bypass RLS
 taleemos_runtime | No inheritance, Cannot login
```

`RUNTIME_DATABASE_URL` is **empty** in `.env`, so the sole safeguard is `SET LOCAL ROLE taleemos_runtime` issued per transaction. I verified that `RESET ROLE` returns to the superuser. That is expected SQL behaviour, but it means a single SQL-injection point, or any code path that forgets the `SET LOCAL ROLE`, bypasses all 122 policies.

Also: `ENFORCE_RUNTIME_ROLE=false` disables the whole mechanism via one environment variable, and `set_transaction_school_context(..., use_runtime_role=False)` is used deliberately in the platform router and outbox requeue paths.

**Fix:** create a genuine non-superuser login role for the application, point `RUNTIME_DATABASE_URL` at it, and run migrations under a separate owner account. Refuse to start when `APP_ENV=production` and `ENFORCE_RUNTIME_ROLE` is false.

### MED-06 — Suspended and unpaid schools remain writable

`policy.writable()` raises 403 for `suspended`/`cancelled` subscriptions, but it is reached from only four places: `require_school_permission` (8 endpoints), `admissions/service.py:28`, and two spots in `approvals/router.py`. The other **167 write endpoints never check it**.

Compounding this: **no code anywhere writes `School.status`.** I searched every assignment. The platform operator can change subscription status but cannot actually suspend or activate a school.

### MED-07 — Contact-verification code is returned in the API response

`auth/router.py:446`:
```python
dev_code = raw_code if settings.app_env.strip().lower() != "production" else None
```
Same brittle single-string guard as HIGH-02. In any non-`production` deployment the verification code is handed back over the API, defeating contact verification.

### MED-08 — No throttling on contact-verification confirmation

`POST /verifications/confirm` (`auth/router.py:460-496`) has no attempt limit against a 6-digit code with a 15-minute window. Impact is lower than HIGH-01 because the actor must already be authenticated as the account owner, and the target address comes from the user record — but the pattern should be fixed alongside HIGH-01.

---

## LOW

- **LOW-01 — Non-deterministic context when memberships are dual.** `tenancy.py:118-119` drops the `context_type` filter when the session's active school differs from the path school, and `resolve_school_membership` then calls `session.scalar(stmt)` with **no `ORDER BY`**. `uq_memberships_school_user_ctx` permits both a `staff` and a `guardian` membership for the same user in the same school — a teacher who is also a parent there. Which context is resolved is then arbitrary. Add an explicit ordering or require the context to match.
- **LOW-02 — Active school context is advisory.** Runtime-verified: `multi.staff@example.test`, whose active school was School A, successfully called `GET /schools/<B>/students` (200) without switching context. Not a leak — the user holds a teacher membership in B — but the school switcher carries no security meaning for the 167 `require_permission` endpoints.
- **LOW-03 — Unescaped filename in `Content-Disposition`.** `files/router.py` interpolates `record.original_filename` into a quoted header parameter. `Path(filename).name[:255]` strips separators but not quotes, so a crafted name can confuse header parsing. Starlette blocks newline injection. Use RFC 6266 `filename*=UTF-8''...` encoding.
- **LOW-04 — "Scan" is format validation, not malware scanning.** `files/scanner.py` is good at what it does (magic bytes, blocklist, allowlist, size, quarantine), but the naming implies antivirus. Nothing inspects content for malware.
- **LOW-05 — Platform operator can silently attach an existing user as a school owner.** `platform/router.py:187-196` reuses a `User` matched by email and ignores the submitted `owner_password` with no indication in the response.
- **LOW-06 — Unauthenticated public endpoints have no rate limiting.** `GET /public/{slug}`, `POST /public/{slug}/enquiries`, `POST /public/{slug}/applications` and the payment hook are all open with no limit, inviting enquiry spam and resource exhaustion.

---

## Answers to the specific isolation questions asked

| Question | Answer | Evidence |
|---|---|---|
| Can School A access School B's private records? | **No** for pupil, staff, academic and financial records. **Yes** for subscription/usage/feature-request metadata at the SQL layer. | Runtime-verified; MED-01 |
| Can School A modify School B's records? | **No** | `UPDATE 0`; `WITH CHECK` violation on insert |
| Can teachers access unauthorized classes? | **Partly.** Attendance correctly checks teaching assignments and campus. Other modules do not check campus/section scope at all. | HIGH-05; `attendance/router.py:_assert_section_access` |
| Can parents access unrelated students? | **No.** Every family endpoint requires `Guardian.user_id == tenant.user_id` plus a link that is `verified`, not revoked and not expired. | `guardians/router.py:_is_link_currently_active`, `list_family_children`, `get_family_child_detail` |
| Can staff reach unauthorized financial/payroll data? | **Blocked by permission, not by scope.** Runtime-verified: teacher → payroll 403, audit 403, roles 403, conduct 403. But a campus-scoped accountant reaches all campuses. | HIGH-05 |
| Can unauthorized users download protected documents? | **No.** Download requires `files.read` or `setup.manage`, is school-scoped under RLS, rejects non-approved files, and is audited. | `files/router.py:download_school_file` |
| Do API requests enforce authorization independently of the frontend? | **Yes.** The frontend has no route guards at all; every control is server-side. Verified by calling endpoints directly with `curl`. | All runtime tests above |
| Can school context be manipulated to bypass permissions? | **No.** `school_id` comes from the path but is validated against an active membership server-side before any data access. | `tenancy.get_tenant_db` |
| Is PostgreSQL RLS correctly enforced? | **Yes, on the 122 tables that have it.** Fail-closed on missing and empty context. | Runtime-verified |
| Can runtime database roles improperly bypass RLS? | **`taleemos_runtime` cannot.** The superuser login the app uses can, and `RESET ROLE` reaches it. | MED-05 |
| Do background workers preserve tenant isolation? | **Yes.** Each event is delivered in its own school-scoped RLS transaction. Claiming and stale-claim recovery necessarily run unscoped. | `workers/runner.py:66-110` |
| Do reports and exports preserve tenant isolation? | **Yes by construction** — every report query filters on `tenant.school_id` and runs under RLS. Not executed, because no export or report endpoint is reachable from the UI. | Code-verified |
