# NHT-SMS v2 — Refurbishment Audit

**Repository:** `BagoviOfficial/NHTSMSv2`  
**Review date:** 1 December 2026  
**Review type:** Repository-level static review  
**Status:** Hardening changes are being delivered incrementally; runtime verification remains outstanding.

## Scope

This review inspects selected deployment, Django configuration, payment, account, audit and private-document code. It is not a penetration test, a complete source-code audit, or proof of production readiness. No production deployment or live payment operation is performed as part of this review.

## Completed refurbishment work

1. **Deployment configuration:** removed the built-in PostgreSQL password fallback from Docker Compose and corrected the production environment-file instructions.
2. **Repository documentation:** corrected the repository clone URL and made the development database example portable.
3. **Backend integrity:** CI can select PostgreSQL through `TEST_DATABASE_URL`; Django system checks and migration-drift checks run before pytest.
4. **Readiness information disclosure:** public readiness responses no longer return raw database exception details; diagnostics remain server-side.
5. **Daraja callback hardening:** removed built-in callback-token acceptance, use constant-time token comparison, avoid logging callback tokens, and require exact checkout-request correlation.
6. **Manual voucher concurrency:** voucher review obtains a row-level lock before checking and changing the persisted record.
7. **Private document access:** unauthorised document requests are audited and return the same not-found result as an unknown identifier, reducing document-existence disclosure. Download responses are marked private/no-store and set `X-Content-Type-Options: nosniff`.
8. **Regression coverage:** added focused tests for readiness handling, payment callback security and private-document access denial.
9. **RBAC regression coverage:** added tests for anonymous denial, administrator elevation, role boundaries, auditor read-only access, role-factory behaviour and member queryset scoping.
10. **TOTP session enforcement:** confirmed-device accounts are required to complete a session-bound challenge before protected application routes and APIs are available. The SPA now presents a dedicated authenticator challenge, and successful enrolment verification is bound to the current session.
11. **Invoice/ledger atomicity:** invoice issuance now fails closed if its double-entry journal cannot be posted. The API returns a generic service-unavailable error while logging diagnostic detail server-side; the enclosing transaction is allowed to roll back instead of silently committing an invoice without its ledger entry.

## Findings requiring follow-up

| Priority | Area | Observation | Required verification or remediation |
|---|---|---|---|
| Critical | Production secrets | Base settings contain development defaults; production settings include startup validation. | Confirm every production process uses the production settings module and add negative startup tests for missing, weak, placeholder and reused keys. |
| High | MFA enforcement | Confirmed TOTP devices now trigger a session-bound challenge before protected routes; users without an enrolled device are not forced into MFA. | Validate login, refresh, API denial, enrolment, logout and recovery flows end-to-end. Define an organisation-wide enrolment and account-recovery policy before making MFA mandatory for every account. |
| High | Container deployment | Web and worker services share an image; migration execution must be coordinated during restarts. | Verify migration execution is single-writer and workers do not start against an incompatible schema. |
| High | CI and database | PostgreSQL-backed CI is configured, but a green workflow run has not yet been evidenced here. | Confirm PostgreSQL integration tests and migration checks pass on the merged commit. |
| High | Private documents | Download access is role- and ownership-checked. | Add end-to-end tests for owner access, staff-role boundaries, driver ownership, missing files and storage isolation. |
| High | Payments | Callback correlation and voucher locking have been hardened. | Exercise duplicate, delayed, malformed and out-of-order callbacks against PostgreSQL; verify one payment produces one receipt and one balanced journal. |
| High | Invoice accounting | Invoice creation previously swallowed every ledger-posting exception and could return success without a corresponding journal. | Verify transaction rollback under PostgreSQL when account configuration, period creation or journal posting fails. |
| High | General ledger | Posted journal and line changes were not consistently blocked by model save paths; the posted flag also defaulted true before lines were created. | Exercise draft-to-post lifecycle, immutability, bulk-update bypasses and concurrent posting under PostgreSQL. |
| High | Financial periods | Period overlap and close-versus-post races were not comprehensively guarded. | Verify overlapping-period rejection and concurrent close/post behaviour under PostgreSQL. |
| Medium | Audit trail | Audit entries reject ordinary model updates and deletes. | Review database-level access, admin actions, retention and backup controls; application-level immutability alone is not tamper-proof against database administrators. |
| Medium | Browser security | Current CSP allowances support inline scripts/styles. | Inventory frontend dependencies and progressively remove unsafe inline allowances using nonces or hashes where feasible. |
| Medium | Operations | Backup and recovery guidance exists. | Perform a clean-environment restore drill including database, private media and encryption-key custody. |
| Medium | Dependencies | Dependency manifests use mixed pinning strategies. | Introduce reproducible constraints/lock files, dependency scanning and scheduled updates. |

## Verification record

- [x] Repository and default branch identified.
- [x] Targeted configuration and application files inspected.
- [x] Deployment/documentation and backend-hardening changes prepared in separate pull requests.
- [x] Private-document access denial regression tests added.
- [x] RBAC and member-queryset scope regression tests added.
- [ ] GitHub Actions CI completed successfully for the current changes.
- [ ] Ledger immutability and period-control regression tests passed against PostgreSQL.
- [ ] PostgreSQL integration tests completed.
- [ ] Production deployment smoke test completed.
- [ ] Security and recovery verification completed.

Do not interpret feature descriptions or historical project status claims as independently verified evidence. Mark a control as verified only after its current implementation and test evidence have been inspected.


## Phase VII — Payment-to-ledger reconciliation hardening

- Reconciliation now checks that each successful payment has a matching journal, exactly one journal, a posted journal, balanced debit/credit totals, and totals equal to the payment amount.
- Added structured exception types for duplicate, unposted, unbalanced and amount-mismatched journals.
- Invoice-level paid-total checks now use the same selected payment date window as the reconciliation run rather than scanning unrelated invoices and periods.
- Reconciliation remains read-only. A provider status-query response alone is not treated as settlement proof and does not mutate payment, invoice, receipt or ledger records; authenticated settlement must use the central settlement workflow.
- Added focused unit tests for missing, duplicate, unposted, unbalanced, amount-mismatched and valid journal cases.
- Verification still required: execute payment/accounting suites and migration checks against PostgreSQL; verify callback retries and concurrent settlement; inspect any legacy duplicate or inconsistent records before enabling automated remediation.

## Phase VIII — Settlement idempotency and callback replay protection

- Daraja callback processing now runs inside a database transaction and obtains a row-level lock on the payment selected by the exact checkout request ID before making state-transition decisions.
- A delayed failure callback cannot downgrade a payment already in a terminal state.
- A repeat success callback is acknowledged as idempotent only when its provider receipt reference matches the reference already stored for that settled payment.
- A different provider receipt reference for an already-settled payment is rejected and audited; a provider reference already assigned to another payment is also rejected and audited.
- Settlement service rechecks the requested amount against the original payment amount and checks provider-reference consistency on repeat settlement calls. It no longer overwrites the original payment amount with callback data.
- Added regression tests for identical callback replay, conflicting receipt references, duplicate provider references, delayed failure callbacks and amount mismatch.
- Verification still required: run the payment/accounting suites and migration checks against PostgreSQL; execute concurrent duplicate-callback tests against PostgreSQL to demonstrate row-lock behaviour; verify transaction rollback when receipt, ledger or audit creation fails. No CI success or runtime test result is claimed by this static change review.

## Phase IX — Credit-note and invoice allocation integrity

- Invoice balances now distinguish cash payments from credit notes through a dedicated `credited_amount` field; the invoice API exposes this separately, member statements include credit-note credits, and reconciliation compares payments plus credits against invoice totals.
- A data migration separates historical credit-note totals from the legacy `amount_paid` value, preserving the recorded cash-payment component and recalculating invoice status.
- Credit-note issuance now locks the invoice, validates a finite positive amount against the remaining balance, creates the credit note and posts a balancing journal in one transaction.
- Credit-note journals debit SACCO revenue and statutory payable in proportion to the invoice composition, then credit accounts receivable. Missing account configuration or posting failure rolls the transaction back.
- Payment allocation now locks the invoice and rejects amounts that exceed the outstanding balance after both payments and credits, preventing concurrent over-allocation.
- Added regression tests for credit-note journal composition, over-credit rejection, non-finite values and payment allocation against the locked balance.
- Verification still required: run billing/accounting migrations and tests against PostgreSQL; inspect historical invoices with credit notes before/after the data migration; verify rollback when account configuration or journal posting fails. No runtime or CI success is claimed.

## Phase X — TOTP attempt throttling

- TOTP sign-in challenges and authenticator enrolment verification now enforce a five-attempt limit per account and purpose within a five-minute window.
- Attempt counters use Django's cache; production settings use the shared Redis cache so separate web workers enforce the same account-level limit.
- Successful verification clears the corresponding counter. Throttled requests receive HTTP 429 and a Retry-After header; failed challenge events are audited without recording submitted codes.
- Added focused tests for the configured threshold, cross-session account-level counting, purpose separation and successful counter reset.
- Operational requirement: production Redis must be reachable by every web worker. The cache is intentionally not a substitute for account recovery; recovery codes, recovery identity checks and mandatory MFA enrolment remain separate policy work.
- Verification status: static implementation review only; the Django test suite, Redis integration and production behaviour have not been executed here.

## Phase XI — One-time MFA recovery credentials

- Added a dedicated recovery-code model that stores only Django password hashes; plaintext recovery codes are returned once at issuance and are not persisted.
- Users must re-enter their current password to issue or replace a recovery set. If TOTP is enabled, the current session must already have completed the authenticator challenge.
- Each issuance creates ten high-entropy codes and revokes all previously unused codes. Responses are marked private/no-store.
- A recovery code can complete only an active pending MFA challenge for an account with a confirmed TOTP device. Redemption is rate-limited using the Phase X account-level cache counter and the selected code is marked consumed inside a database transaction.
- Failed and successful recovery attempts, and recovery-set replacement, generate security audit events without recording the submitted or issued codes.
- Added a migration and API regression tests for password reauthentication, one-time redemption, code count, hashing and cache headers.
- Operational guidance: users must store recovery codes in a secure password manager or other approved secure location. Support staff must never ask users to disclose a recovery code. A lost authenticator and lost recovery set still require a separately verified administrative identity-recovery procedure.
- Verification status: static review only; migrations, tests, PostgreSQL concurrent redemption and full browser sign-in flow have not been executed here.


## Phase XII — Audit trail integrity and tamper detection

- Audit events now carry a SHA-256 event hash and the predecessor hash. A singleton chain-head row is locked during each write so concurrent PostgreSQL writers extend one ordered chain rather than creating competing predecessors.
- Existing audit rows are backfilled in timestamp/UUID order during migration. The chain-head record is initialised before backfill, and database constraints reject malformed hash lengths/formats.
- The audit writer is the only supported application creation path. Model updates/deletes and queryset bulk mutation paths are rejected; PostgreSQL additionally installs a row-level trigger that rejects UPDATE and DELETE against `audit_log`.
- Actor references now use PROTECT so deleting a user cannot rewrite historical audit rows through the former SET_NULL relationship. Deactivate accounts rather than deleting identities referenced by audit history.
- Added `python manage.py verify_audit_chain` to recompute every event hash, validate predecessor links and compare the result with the stored chain head. Added regression tests for chain linking, head tracking and application-level mutation rejection.
- Security boundary: this is tamper-evident and append-only for ordinary application/database roles, not cryptographically immutable against a database owner or infrastructure administrator who can disable triggers, rewrite rows and recompute the chain. Production should use a restricted application DB role, separate DB administration credentials, immutable/off-site backups and periodic externally anchored audit-chain checkpoints.
- Verification status: static implementation review only. Run migrations, the audit test suite and the verification command against PostgreSQL before deployment; test that the runtime database role cannot alter triggers or truncate the audit table. No passing CI or runtime result is claimed.


## Phase XIII — Privileged administrative activity monitoring

- Added request middleware that records metadata for authenticated staff write operations across the application and staff access to sensitive identity, MFA, configuration, audit and Django administration routes.
- Denied requests (HTTP 401/403) to sensitive administrative routes are recorded as security events, including unauthenticated attempts. Failed HTTP responses are distinguished from successful operations.
- Each monitored request receives a server-generated `X-Request-ID`; the audit event records that identifier, HTTP method, path, status, actor role, source address, user-agent and elapsed time.
- Request bodies, query strings, passwords, MFA codes, API tokens and response bodies are deliberately excluded. The middleware records activity metadata, not a full forensic copy of the request.
- Role assignment audit events now record the target account, previous role, new role and whether the change represents an elevation into a designated privileged role. Account activation/deactivation events record before-and-after state.
- Audit persistence failures are reported to application logging and do not replace a completed business response with an unrelated HTTP 500. This preserves service availability but means audit-pipeline health must be monitored operationally.
- Added middleware regression tests for privileged writes, sensitive reads, denied access, public-read exclusion and audit-store failure handling.
- Verification status: static review only. Run the audit and API test suites, validate middleware ordering under the deployed settings, and confirm logs are retained/alerted on. No passing CI or production runtime result is claimed.


## Phase XIV — automated security alerting and response workflow

**Implementation status: proposed in PR #15; runtime verification pending.**

- Added a deduplicated `SecurityAlert` record with severity, category, source audit-event references, occurrence count, first/last-seen timestamps and OPEN / ACKNOWLEDGED / RESOLVED lifecycle.
- Added a ten-minute rolling evaluator for repeated denied/failed audit outcomes (five-event threshold) and immediate critical alerts for audit events explicitly marked as privilege elevation.
- Added a Celery task scheduled once per minute and a manual `manage.py evaluate_security_alerts` command.
- Acknowledgement and resolution transitions create new chained audit events; source audit records remain immutable.
- Alert summaries deliberately avoid request bodies, credentials, MFA codes and raw query strings. Reviewers can follow source event IDs into the audit log for authorised investigation.
- External SMS, WhatsApp and email delivery is not enabled by this phase. Alerts are persisted internally first; delivery requires an explicit operational policy, recipient model and tested provider configuration.
- This phase does not yet provide a dedicated alert dashboard/API, automatic containment, or a verified audit-chain failure monitor. It must not be described as a complete SIEM or real-time incident response platform.
- Verification is static only until CI executes the migration and tests against PostgreSQL and the shared Redis/Celery deployment.


## Phase XV — security alert administration console

**Implementation status: proposed in PR #16; runtime verification pending.**

- Added a Super Administrator-only, read-only alert API with explicit acknowledgement and resolution actions.
- Alert listing supports status, severity and category filtering, plus search over alert metadata.
- Resolution requires a non-empty operator note; acknowledgement and resolution are recorded as new immutable audit events.
- Added a Material UI Security Alert Centre to the SPA, including severity/status indicators, source audit-event identifiers and response controls.
- Added API regression tests for role denial, Super Administrator access, required resolution notes and audit-event creation.
- The UI does not expose request bodies, authentication tokens or full raw audit payloads.
- The alert API is restricted to the Super Administrator role. Existing audit-log permissions remain separate.
- Static verification only until CI runs the API tests and full Django suite. No browser integration, PostgreSQL locking or production deployment has been verified.


## Phase XVI — scheduled audit-chain integrity monitoring

- Extracted the audit-chain verification algorithm into a reusable, read-only service shared by the management command and the scheduled monitor.
- Added a Celery task that verifies every event hash, predecessor link and persisted chain head; the task is scheduled every five minutes.
- Integrity mismatches produce a CRITICAL operational log signal. Unexpected verifier/runtime failures produce a separate failure signal. The task does not append to the audit chain or create a database alert when chain integrity is in doubt.
- Added regression tests for successful verification, a mismatched chain head, explicit integrity failures and unexpected verifier failures.
- Added operational guidance for external log collection, alerting, evidence preservation and response. External log retention and alert delivery remain deployment responsibilities.
- Verification status: implementation submitted for CI; no test execution, Celery Beat runtime, external log delivery or PostgreSQL deployment behaviour is claimed as verified.


## Phase XVII — security incident case management

- Added dedicated security incident cases linked to one or more source `SecurityAlert` records.
- Each case records a unique reference, severity, priority, owner, SLA due time, containment notes, root-cause analysis and resolution summary.
- Added an append-only response timeline. Timeline entries cannot be updated or deleted through the model API.
- Added Super Administrator-only API endpoints to create, list, inspect, assign, update response notes and advance case status.
- Case status transitions are explicitly constrained; each status change and timeline update is recorded through the existing chained audit writer.
- Added API and model regression coverage for role restrictions, alert linkage, valid/invalid transitions and timeline immutability.
- Verification status: source and migration committed to the feature branch; Django tests, migration execution, PostgreSQL locking and frontend integration remain unverified pending CI/deployment validation.


## Phase XVIII — security incident SLA escalation

- Added a scheduled five-minute SLA evaluator for OPEN, TRIAGE, INVESTIGATING and CONTAINED cases with an elapsed SLA due time.
- Added priority-specific escalation thresholds with three levels per priority and a unique (case, level) database constraint to prevent duplicate events across repeated or concurrent task execution.
- Escalation events are recorded and chained through the existing audit writer. The event remains durable if in-app notification queuing fails.
- Active Super Administrators and the assigned active staff member receive in-app notification records. Failed notification queuing is recorded and retried by later scheduled evaluations.
- Thresholds and the enable/disable switch are deployment-configurable. External SMS, WhatsApp and email delivery remain disabled pending an approved recipient policy and provider verification.
- Verification status: regression tests added; Django tests, migration execution, PostgreSQL concurrency, Celery Beat runtime and notification UI delivery remain unverified until CI/deployment checks run.


## Phase XIX — incident escalation scheduler activation and settings correction

- Corrected the Phase XVIII settings declaration to use valid Python comments; the prior merged revision used invalid comment syntax in the base settings module.
- Registered the Phase XVIII incident SLA evaluator in `CELERY_BEAT_SCHEDULE` at five-minute intervals. The task implementation existed, but the schedule entry was absent, so Beat would not invoke it automatically.
- Added a regression test asserting that the task is registered with the intended five-minute cadence.
- Verification status: corrective source and test changes are committed for review; syntax/import checks, Django tests, migration checks and live Celery Beat operation remain unverified until CI/deployment validation.


## Phase XX — escalation notification recipient retry safety

- Notification queue completion is no longer recorded when no active Super Administrator or assigned active user can receive the in-app notice.
- The escalation remains eligible for retry on the next scheduled evaluation; a later successful queue clears the recorded queue error.
- Added regression coverage for recipient unavailability followed by recipient reactivation.
- Verification status: source changes and regression tests are committed; test execution, PostgreSQL behaviour and live Celery Beat retry remain unverified.

## Phase XXI — auditable escalation notification outcomes

- Successful in-app notification queueing now emits a chained system audit event containing the case reference, escalation level, channel and recipient count.
- The first transition to a no-eligible-recipient state is also audited. Repeated evaluations of the unchanged condition do not generate duplicate audit events.
- Audit records deliberately exclude recipient names, contact details and notification message bodies.
- Queue audit evidence confirms application queueing only; it does not establish that a recipient viewed or acknowledged a notice.
- Verification status: regression assertions and operational documentation added; Django tests, PostgreSQL transactions and deployed notification behaviour remain unverified.


## Phase XXII — settings syntax guard and scheduler configuration integrity

- Corrected the incident-escalation policy comments in the shared base settings module to valid Python syntax. The default-branch copy inspected after Phase XXI still contained JavaScript-style `//` comments, which would prevent Python from importing the settings module.
- Added a repository-wide `compileall` step for the Django source tree to CI so syntax errors are caught before Django checks and pytest run.
- Retained the existing five-minute Celery Beat schedule; this phase does not alter escalation thresholds or notification policy.
- Verification status: source and CI guard changes are prepared for review. The workflow has not been executed here; CI, Django checks, migration checks and tests remain pending.


## Phase XXIII — bounded notification retry failure handling

- Failed notification retries now consume an attempt when adapter construction or invocation raises an exception, preventing repeated scheduled retries from bypassing the configured three-attempt ceiling.
- Missing channel adapters are recorded as bounded failures instead of being silently skipped forever.
- Exception text and provider response payloads are excluded from the exception-failure log path to reduce the risk of retaining recipient data or credentials in diagnostics.
- Provider outcome persistence and its attempt log are grouped in a database transaction; persistence failure is logged without fabricating a new adapter failure or downgrading a potentially accepted provider outcome.
- Added regression tests for raised adapter exceptions, the retry ceiling, missing adapters and successful retry outcomes.
- Verification status: code and regression tests prepared for review; no Django test execution, PostgreSQL concurrency test or live provider delivery is claimed.


## Phase XXIV — Initial notification dispatch failure durability

- Initial dispatch now treats adapter lookup, construction and invocation as one guarded operation.
- Missing adapters, raised exceptions and malformed adapter results transition the already-created notification to `FAILED`, retain a generic safe error, and create an attempt log with no provider payload.
- Initial failures therefore become eligible for the existing bounded retry worker rather than remaining indefinitely `QUEUED`.
- Provider outcomes and their attempt log are persisted together in a database transaction.
- Logs identify the notification and channel only; exception text and recipient details are not copied into failure logs.
- Verification boundary: this change has not yet been exercised by the repository test suite or live provider integrations. The retry worker still needs a separate concurrency-safe claim/lease design; this phase does not provide exactly-once delivery.


## Phase XXV — concurrency-safe notification retry claiming

- Retry workers now claim a bounded batch inside a short database transaction using row-level locks with `skip_locked=True`; concurrent PostgreSQL workers therefore select disjoint eligible notification rows.
- Claims carry a UUID token and timestamp. A 15-minute lease permits recovery of abandoned claims after a worker crash.
- Claim fields are cleared when an attempt outcome is persisted, including bounded adapter failures. Before dispatch and again before writing an outcome, the worker verifies it still owns the claim; stale workers cannot overwrite a claim reclaimed by another worker.
- Added indexed nullable claim fields and a migration to support efficient eligibility checks.
- Delivery remains at-least-once, not exactly-once: if a provider accepts a message and the worker crashes before persisting the outcome, an expired lease can lead to another send. Provider-side idempotency keys and timeout/lease coordination remain necessary to reduce that risk.
- Verification status: implementation and migration prepared for review; PostgreSQL concurrent-worker tests, migration execution, test suite and live provider behaviour have not been run here.
