# TaleemOS — System Architecture

## 1. Shape of the system

A **modular monolith**: one FastAPI process serving 314 endpoints across 31 feature modules, one PostgreSQL 16 database carrying all tenants' data with row-level security as the isolation boundary, one React single-page application, and one background worker process draining a transactional outbox.

There is no message broker, no cache, no object store, no separate services. For a pilot-stage product serving schools in Pakistan this is a sound choice — fewer moving parts, one transaction boundary, one thing to back up.

### Layer map

| Layer | Technology | Where |
|---|---|---|
| Client | React 19, TypeScript 5.7, Vite 6, Tailwind CSS 4, TanStack Query 5 | `apps/web` |
| API | FastAPI 0.168, Pydantic 2.14 | `apps/api/app` |
| Data access | SQLAlchemy 2.1 async, psycopg 3.3 | `apps/api/app/core/db.py` |
| Database | PostgreSQL 16.16 with forced RLS | Docker Compose |
| Migrations | Alembic 1.x, 48 revisions | `apps/api/alembic` |
| Background | Custom asyncio outbox worker | `apps/api/app/workers` |
| Files | Local filesystem, quarantine→approved | `apps/api/storage` |

## 2. Overall system architecture

```mermaid
graph TB
    subgraph Browser
        SPA["React SPA<br/>30 pages, hand-rolled router"]
        IDB[("IndexedDB<br/>offline attendance queue")]
        SW["Service Worker<br/>static assets only"]
        SPA --> IDB
        SPA -.-> SW
    end

    subgraph Dev["Vite dev server :5173"]
        PROXY["/api proxy to 127.0.0.1:8000"]
    end

    subgraph API["FastAPI :8000"]
        CORR["RequestCorrelationMiddleware<br/>x-request-id"]
        CORS["CORSMiddleware<br/>allowlist + credentials"]
        AUTHZ["Dependency chain:<br/>require_verified_session to<br/>get_tenant_db to require_permission"]
        MODS["31 feature modules<br/>314 endpoints"]
        CORR --> CORS --> AUTHZ --> MODS
    end

    subgraph PG["PostgreSQL 16"]
        RLS["122 of 133 tables<br/>FORCE ROW LEVEL SECURITY"]
        OUTBOX[("outbox_events")]
        RCPT[("command_receipts")]
        AUDIT[("audit_events")]
    end

    WORKER["Outbox worker<br/>app.workers.runner"]
    FAKE["FakeDeliveryAdapter<br/>NO real provider"]
    FS[("storage/approved per school")]

    SPA -->|"fetch, credentials include,<br/>X-CSRF-Token"| PROXY
    PROXY --> CORR
    MODS -->|"SET LOCAL ROLE taleemos_runtime,<br/>set_config app.current_school_id"| RLS
    MODS --> OUTBOX
    MODS --> RCPT
    MODS --> AUDIT
    MODS --> FS
    WORKER -->|"claim unscoped,<br/>deliver school-scoped"| OUTBOX
    WORKER --> FAKE

    style FAKE fill:#ffe0e0,stroke:#c00
    style RLS fill:#e0ffe0,stroke:#0a0
```

The red box is the honest centre of the integration story: **nothing leaves the system.**

## 3. Authentication and authorization flow

Four gates, all server-side. The frontend has no route guards at all — every page renders regardless of login state and simply shows API errors. That is a UX problem, not a security one.

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as FastAPI
    participant D as PostgreSQL

    U->>A: POST /api/v1/sessions {identifier, password}
    A->>A: check_login_throttle (in-process, 5 per 300s)
    A->>D: SELECT user WHERE email/phone, account_state='active'
    A->>A: PBKDF2-HMAC-SHA256 verify, 120k iterations
    alt bad credentials
        A-->>U: 401 + record_failed_login
    end
    A->>D: is_user_privileged? (platform operator OR owner/principal grant)
    A->>D: INSERT sessions (sha256 token, csrf_token, active_school_id)
    A-->>U: Set-Cookie taleemos_session (HttpOnly) + taleemos_csrf (readable)

    opt privileged account
        U->>A: POST /api/v1/sessions/mfa {code}
        Note over A: NO THROTTLE HERE (HIGH-01)<br/>"123456" accepted when APP_ENV != production (HIGH-02)
        A->>D: UPDATE sessions: rotate token, set mfa_verified_at
        A-->>U: Set-Cookie (new token)
    end

    U->>A: GET /api/v1/schools/{school_id}/students
    Note over A: Gate 1 — require_verified_session<br/>session valid, not revoked, not expired,<br/>CSRF on unsafe methods, MFA if privileged
    A->>D: Gate 2 — School active?
    A->>D: SET LOCAL ROLE taleemos_runtime<br/>set_config('app.current_school_id', school_id, true)
    A->>D: Gate 3 — active Membership for (user, school)?
    A->>D: Gate 4 — require_permission: role_grants ⋈ role_permissions
    A->>D: SELECT ... (RLS now filters every row)
    A-->>U: 200 / 403 / 404
```

Gate 2 runs *before* the role switch, because the application must be able to see the `schools` table, which has no RLS.

**Key weakness, visible in the diagram:** gate 4 resolves permissions but discards the grant's `campus_id`/`section_id`/`subject_id` at 167 of 175 call sites.

## 4. Multi-tenant data isolation

```mermaid
graph TB
    subgraph REQ["One HTTP request"]
        P["school_id from URL path<br/>(untrusted)"]
        V["resolve_school_membership<br/>validates against memberships"]
        SET["SET LOCAL ROLE taleemos_runtime<br/>SET app.current_school_id"]
        P --> V --> SET
    end

    subgraph DB["PostgreSQL"]
        POL["Policy on every school-owned table:<br/>USING school_id = current setting<br/>WITH CHECK same<br/>cmd = ALL"]
        T122["122 tables: FORCED RLS yes"]
        GLOB["Global by design, no RLS:<br/>users, schools, sessions,<br/>contact_verifications, plans"]
        LEAK["school_id but NO RLS:<br/>subscriptions, platform_invoices,<br/>usage_metrics, feature_requests,<br/>feature_request_votes"]
        POL --> T122
    end

    SET --> POL
    SET -.->|"no policy to apply"| GLOB
    SET -.->|"no policy to apply"| LEAK

    subgraph FK["Second, independent barrier"]
        CFK["UNIQUE school_id,id on every table<br/>plus composite FKs referencing<br/>students school_id,id"]
    end

    T122 --> CFK

    style T122 fill:#e0ffe0,stroke:#0a0
    style LEAK fill:#ffe0e0,stroke:#c00
    style CFK fill:#e0f0ff,stroke:#06c
```

Two independent barriers. RLS filters rows at query time; the composite-key pattern makes a cross-tenant *reference* impossible even if RLS were misconfigured. Because `SET LOCAL` is used, a pooled connection never retains tenant state past commit or rollback — verified: with no context or an empty context, every query returns zero rows.

`ENFORCE_RUNTIME_ROLE=false` disables the role switch entirely and, because the login role is a superuser with `BYPASSRLS`, that single flag turns off all 122 policies.

## 5. School onboarding flow

```mermaid
sequenceDiagram
    participant PO as Platform Operator
    participant SO as School Owner
    participant ST as New Teacher
    participant A as API

    PO->>A: POST /api/v1/platform/schools
    Note over A: creates School, MAIN Campus,<br/>5 system roles with default permissions,<br/>owner User + Membership + owner RoleGrant,<br/>Subscription (+ first invoice if active)
    A-->>PO: 201 school summary
    PO->>A: PATCH /platform/subscriptions/{id} (plan, status, invoice)

    SO->>A: POST /sessions then /sessions/mfa
    SO->>A: GET /schools/{id}/setup/state
    A-->>SO: 7 steps + resume_step
    SO->>A: POST setup/campuses → years → terms → classes → sections → subjects
    SO->>A: PUT setup/calendars, settings/{key}

    rect rgb(255,224,224)
        SO--xA: Create a login for a teacher?
        Note over SO,A: NO ENDPOINT EXISTS.<br/>POST /schools/{id}/memberships -> 405 Method Not Allowed.<br/>Users are created in only 3 places:<br/>platform school owner, roster-import guardian,<br/>guardian invitation redemption.
        ST--xA: cannot sign in — account cannot be created
    end

    SO->>A: POST /schools/{id}/staff  (needs an existing membership_id)
    SO->>A: PUT /schools/{id}/memberships/{mid}/grants
    Note over SO: Works only for people who already<br/>have a membership — in practice, seeded users
```

This is the architecture's most consequential structural gap. The onboarding chain is: *school → owner → (missing link) → staff membership → staff profile → role grant*. The missing link breaks everything downstream.

## 6. Frontend ↔ backend communication

```mermaid
graph LR
    subgraph FE["apps/web/src"]
        PAGE["Page component"]
        RQ["TanStack Query<br/>retry: false<br/>refetchOnWindowFocus: false"]
        AR["apiRequest() in features/auth/api.ts<br/>credentials: include<br/>X-CSRF-Token from cookie<br/>throws ApiHttpError"]
        GEN["generated/schema.ts<br/>351 types — USED"]
        GENC["generated/client.ts<br/>314 functions — ONLY 1 import"]
        PAGE --> RQ --> AR
        PAGE -.types.-> GEN
    end

    subgraph CONTRACT["Contract pipeline"]
        OAPI["apps/api/openapi.json<br/>258 paths / 314 ops"]
        EXP["scripts/export_openapi.py --check"]
        GC["scripts/generate-client.mjs --check"]
        OAPI --> GC --> GEN
        OAPI --> GC --> GENC
    end

    AR -->|"/api/v1/* via Vite proxy"| BE["FastAPI"]
    BE --> EXP --> OAPI

    style GENC fill:#fff0e0,stroke:#e80
```

The contract pipeline is real and both drift checks pass in CI. But the **generated client is essentially dead code** — only `features/health/api.ts` imports it, because the generator emits functions without request-body or path parameters (`redeemGuardianInvitation(baseUrl)` takes no payload). Every other feature hand-writes its calls against `apiRequest`, importing only the generated *types*. So the pipeline guards type drift, not call-site correctness.

Routing is hand-rolled: a 27-arm `normalizeRoute()` over `window.history.pushState`, with **any unknown path falling through to the Health page** rather than a 404. The navigation bar is server-driven — `GET /schools/{id}/context` returns `menu_items` filtered by the caller's real permissions — which is good design, though three buttons (Health, Sign In, Platform) are hardcoded for everyone, including parents.

## 7. Background worker processing

```mermaid
sequenceDiagram
    participant R as Request handler
    participant DB as PostgreSQL
    participant W as Worker
    participant AD as FakeDeliveryAdapter

    R->>DB: BEGIN
    R->>DB: domain write + enqueue_outbox_event(...)
    R->>DB: COMMIT
    Note over R,DB: Transactional outbox — the event<br/>cannot exist without the business change

    loop every 5s
        W->>DB: reconcile_stale_claims()<br/>UNSCOPED, FOR UPDATE SKIP LOCKED
        Note over W,DB: processing + claimed_at < cutoff<br/>→ pending (backoff) or dead_letter
        W->>DB: claim_due_outbox_events()<br/>UNSCOPED, SKIP LOCKED, batch 10
        loop each claimed event
            W->>DB: BEGIN; SET LOCAL ROLE taleemos_runtime;<br/>set_config(app.current_school_id, event.school_id)
            W->>AD: deliver(event)
            alt accepted
                AD-->>W: provider_ref
                W->>DB: status=delivered
            else permanent OR attempts >= max
                W->>DB: status=dead_letter, last_error
            else transient
                W->>DB: status=pending,<br/>next_attempt_at = now + min(300, 5*2^(n-1))
            end
            W->>DB: COMMIT
        end
    end
```

Tenant isolation **is** preserved: each delivery runs in its own school-scoped RLS transaction. Claiming and stale-claim recovery necessarily run unscoped, under the privileged login role.

Operational properties that are genuinely right: exponential backoff capped at 300s, crash recovery via stale-claim reclamation keyed on `WORKER_STALE_CLAIM_SECONDS`, a dead-letter queue with an operator requeue endpoint, and `SKIP LOCKED` so multiple workers can run safely.

What is missing: the adapter. `FakeDeliveryAdapter` returns `fake-{event_id}` and nothing is transmitted. Your `notification_deliveries` table is empty; `outbox_events` shows 4 rows, all `delivered` — delivered to nowhere.

## 8. Database relationships (core entities)

```mermaid
erDiagram
    SCHOOLS ||--o{ CAMPUSES : has
    SCHOOLS ||--o{ MEMBERSHIPS : scopes
    SCHOOLS ||--o{ ROLES : defines
    SCHOOLS ||--o{ SCHOOL_YEARS : runs
    SCHOOLS ||--|| SUBSCRIPTIONS : billed_by
    USERS ||--o{ MEMBERSHIPS : "staff or guardian"
    USERS ||--o{ SESSIONS : holds
    MEMBERSHIPS ||--o{ ROLE_GRANTS : receives
    MEMBERSHIPS ||--o| STAFF_PROFILES : "staff only"
    MEMBERSHIPS ||--o| GUARDIANS : "guardian only"
    ROLES ||--o{ ROLE_PERMISSIONS : grants
    ROLES ||--o{ ROLE_GRANTS : "assigned via"
    CAMPUSES ||--o{ SECTIONS : contains
    CLASS_LEVELS ||--o{ SECTIONS : groups
    SCHOOL_YEARS ||--o{ TERMS : divided_into
    STUDENTS ||--o{ ENROLMENTS : enrolled_via
    SECTIONS ||--o{ ENROLMENTS : holds
    STUDENTS ||--o{ STUDENT_GUARDIAN_LINKS : linked
    GUARDIANS ||--o{ STUDENT_GUARDIAN_LINKS : linked
    SECTIONS ||--o{ ATTENDANCE_REGISTERS : "per date+slot"
    ATTENDANCE_REGISTERS ||--o{ ATTENDANCE_MARKS : contains
    ATTENDANCE_REGISTERS ||--o{ ATTENDANCE_REVISIONS : corrected_by
    ENROLMENTS ||--o{ ATTENDANCE_MARKS : marked
    ENROLMENTS ||--o{ FEE_INVOICES : billed
    FEE_INVOICES ||--o{ FEE_INVOICE_LINES : "line items"
    FEE_PAYMENTS ||--o{ FEE_ALLOCATIONS : allocates
    FEE_INVOICE_LINES ||--o{ FEE_ALLOCATIONS : settled_by
    EXAM_SESSIONS ||--o{ EXAM_ASSESSMENTS : schedules
    EXAM_ASSESSMENTS ||--o{ SCORE_ENTRIES : scored
    EXAM_SESSIONS ||--o{ RESULT_SNAPSHOTS : "approved results"
    STAFF_PROFILES ||--o{ TEACHING_ASSIGNMENTS : teaches
    STAFF_PROFILES ||--o{ SALARY_STRUCTURES : paid_by
    PAYROLL_RUNS ||--o{ PAYSLIPS : produces
    SCHOOLS ||--o{ AUDIT_EVENTS : records
    SCHOOLS ||--o{ OUTBOX_EVENTS : queues
    SCHOOLS ||--o{ COMMAND_RECEIPTS : deduplicates
```

Every table in this diagram except `users`, `schools`, `sessions` and `subscriptions` carries `school_id` with a forced RLS policy. Relationships are enforced with composite `(school_id, id)` foreign keys throughout.

## 9. How offline attendance actually works

The most architecturally interesting part of the system, and genuinely well built.

```mermaid
sequenceDiagram
    participant T as Teacher's browser
    participant I as IndexedDB
    participant A as API
    participant D as PostgreSQL

    Note over T,I: While online
    T->>A: GET /schools/{s}/sections/{sec}/registers/{date}
    A-->>T: roster + roster_version + version + late_cutoff
    T->>I: saveMinimumRoster (24h TTL, minimal PII,<br/>key = school:user:section:date:slot)

    Note over T: Network lost
    T->>I: enqueueAttendanceCommand<br/>{clientCommandId, expectedVersion, marks[]}

    Note over T: Network returns
    T->>A: POST /registers/submit<br/>Idempotency-Key: clientCommandId
    A->>D: pg_advisory_xact_lock(hashtext(school:actor:op:key))
    A->>D: SELECT command_receipts for this key
    alt receipt exists, same request hash
        A-->>T: replay stored response (no double write)
    else receipt exists, different hash
        A-->>T: 409 "Idempotency-Key reused with altered request payload"
    else new
        A->>D: compare expected_version with register version
        alt version mismatch
            A-->>T: 409 + current_version
            T->>I: mark command status = "conflict"
        else
            A->>D: UPSERT register + marks, bump version, audit, enqueue outbox
            A->>D: INSERT command_receipt
            A-->>T: 200
            T->>I: removeQueuedCommand
        end
    end
```

Three independent correctness mechanisms: a client command ID for idempotency, a PostgreSQL advisory lock to serialise concurrent submissions of the same key, and optimistic concurrency on the register version. Plus `uq_attendance_registers_slot` and `uq_attendance_marks_register_enrolment` as the final database-level guarantee against duplicates.

The service worker deliberately **never** caches `/api/` responses or cross-origin requests — only static assets. That is the right call: stale pupil data cached in a service worker would be a privacy problem.

## 10. Deployment architecture

```mermaid
graph TB
    subgraph CURRENT["What exists today — local development only"]
        DC["docker-compose.yml<br/>ONE service: postgres:16-alpine<br/>named volume postgres_data"]
        UV["uvicorn, run by hand<br/>--reload REQUIRED on Windows"]
        VITE["vite dev server :5173<br/>proxies /api to :8000"]
        WK["python -m app.workers.runner<br/>run by hand"]
        LFS["./storage on local disk"]
    end

    subgraph CI[".github/workflows/ci.yml"]
        J1["api: compileall, openapi --check, pytest"]
        J2["web: client:check, vitest, tsc -b && vite build"]
        NOTE["NO postgres service<br/>NO linter<br/>NO migration test<br/>NO integration test"]
    end

    subgraph MISSING["Not present anywhere in the repository"]
        M1["API Dockerfile"]
        M2["Web Dockerfile / static hosting config"]
        M3["Reverse proxy, TLS, HSTS"]
        M4["Worker process manager / systemd / supervisor"]
        M5["Automated backup job (runbook is manual)"]
        M6["Staging or production compose / k8s manifests"]
        M7["Secret management beyond a .env file"]
        M8["Log aggregation, metrics, alerting"]
    end

    style MISSING fill:#ffe0e0,stroke:#c00
    style NOTE fill:#fff0e0,stroke:#e80
```

There is no deployment architecture yet — only a development one. `infra/` contains a single file, `backup-restore-runbook.md`, describing a manual `pg_dump`/`pg_restore` procedure with a companion verification script that compares row counts for **10 of 132 tables**.

## 11. Cross-cutting concerns, and where each is enforced

| Concern | Mechanism | File | Coverage |
|---|---|---|---|
| Tenant isolation | Forced RLS + `SET LOCAL ROLE` + composite FKs | `core/tenancy.py`, migration 0002 | 122/133 tables |
| Authentication | Server session cookie, SHA-256 token digest | `modules/auth/service.py` | All non-public endpoints |
| CSRF | Double-submit cookie, `compare_digest` | `modules/auth/service.py:119` | All unsafe methods |
| Authorization | `role_grants ⋈ role_permissions` | `core/policy.py` | 175 endpoints; **scope ignored on 167** |
| Module entitlement | `require_module()` | `core/entitlements.py:92` | **4 of 314 endpoints** |
| Subscription read-only | `writable()` | `core/policy.py:191` | **8 of 175 write endpoints** |
| Idempotency | Advisory lock + request hash + receipt | `core/idempotency.py` | Endpoints taking `Idempotency-Key` |
| Audit | `record_audit_event` with key redaction | `core/audit.py` | All mutating endpoints; **not append-only** |
| Request correlation | `x-request-id` header | `core/correlation.py` | All responses |
| Outbox | Same-transaction enqueue | `core/outbox.py` | All notification triggers |
| Optimistic concurrency | `expected_version` + 409 with `current_version` | attendance, website, results | Where versioning exists |
| File safety | Magic-byte sniff, quarantine→approve | `modules/files/scanner.py` | All uploads |

The pattern is clear and worth stating plainly: **the cross-cutting mechanisms are all well designed, and three of them are wired into only a handful of endpoints.** Fixing coverage of `require_module`, `writable` and permission scoping is cheap relative to their value, because the machinery already exists.
