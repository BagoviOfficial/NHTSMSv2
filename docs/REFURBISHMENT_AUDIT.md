# NHT-SMS v2 — Refurbishment Audit

**Repository:** `BagoviOfficial/NHTSMSv2`  
**Review date:** 1 December 2026  
**Review type:** Repository-level static review  
**Status:** Initial hardening changes prepared; application runtime verification remains outstanding.

## Scope

This review inspected the repository metadata, project README, Docker Compose configuration, Dockerfile, environment templates, Django base/production/testing settings, CI workflow, dependency manifests, container entrypoint and Nginx configuration.

This is not a penetration test, a complete source-code audit, or proof of production readiness. No application containers, database migrations, or automated tests were executed as part of this review.

## Changes in this refurbishment

1. **Removed the built-in PostgreSQL password fallback.** Docker Compose now requires an explicit `POSTGRES_PASSWORD` value and fails early if it is absent. This prevents a deployment from silently starting with the repository's former sample password.
2. **Corrected the documented repository clone URL and directory.** The README now points to this repository rather than the older NHT-SMS repository.
3. **Corrected the production Compose invocation.** The deployment instructions now use `docker compose --env-file .env.production ...`. Compose does not automatically load a file named `.env.production` for variable interpolation.
4. **Made the development database example portable.** The sample database URL no longer contains a machine-specific Termux username or an unauthenticated local connection.
5. **Clarified the documentation inventory wording.** The README no longer describes the guides as a fixed count.

## Findings requiring follow-up

| Priority | Area | Observation | Required verification or remediation |
|---|---|---|---|
| Critical | Production secrets | Base Django settings contain development fallback values. Production settings include startup validation, but deployment safety depends on the production settings module being used consistently. | Verify every production process uses the production settings module and add negative startup tests for missing, short, placeholder and reused keys. |
| High | Container deployment | Compose starts the web service and workers from a shared image; the entrypoint applies migrations when the command is Gunicorn or runserver. | Verify migration execution is single-writer under concurrent restarts and workers do not start against an incompatible schema. |
| High | CI coverage | The CI workflow runs pytest, while the testing settings configure in-memory SQLite despite a PostgreSQL service being provisioned. | Add a dedicated PostgreSQL integration job and run migration consistency checks against the supported PostgreSQL version. |
| High | Private documents | Nginx has a deny/internal rule for the private media path, while public media is served directly. | Trace every document download route and confirm authenticated object-level authorisation, non-guessable references and no alternate static path expose private files. |
| High | Payments | The project describes Daraja callback authentication, idempotency and accounting settlement protections. | Exercise duplicate, delayed, malformed and out-of-order callbacks against a real PostgreSQL test database; verify one payment produces one receipt and one balanced journal. |
| Medium | Browser security | The Nginx Content Security Policy includes inline script/style allowances to support the current SPA. | Inventory actual frontend dependencies and progressively remove unsafe inline allowances using nonces or hashes where feasible. |
| Medium | Operations | Backup scripts and recovery guides are present in the repository. | Perform a clean-environment restore drill and verify database, private media, encryption-key custody and recovery objectives together. |
| Medium | Dependency lifecycle | Dependency manifests use a mix of exact pins and lower bounds. | Introduce a reproducible lock/constraints strategy, dependency vulnerability scanning and a scheduled update process. |

## Recommended implementation sequence

1. **Verification foundation:** run the existing CI workflow, inspect failures, check migration drift and add PostgreSQL-backed integration coverage.
2. **Deployment safety:** validate environment loading, health checks, migration concurrency, container shutdown behaviour and backup/restore procedures.
3. **Security controls:** test authentication, RBAC, object-level access, private document delivery, MFA, session invalidation and audit-log integrity.
4. **Financial correctness:** test M-Pesa callback idempotency, payment-to-invoice allocation, reconciliation and double-entry ledger invariants.
5. **Frontend and accessibility:** review all role-based navigation and workflows, responsive layouts, loading/error states, accessibility and CSP compatibility.
6. **Release engineering:** add dependency scanning, secret scanning, build provenance, release notes and a documented rollback procedure.

## Verification record

- [x] Repository and default branch identified.
- [x] Targeted configuration and documentation files inspected.
- [x] Changes isolated on `refurbishment/production-hardening`.
- [ ] GitHub Actions CI completed successfully for this branch.
- [ ] PostgreSQL integration tests completed.
- [ ] Production deployment smoke test completed.
- [ ] Security and recovery verification completed.

Do not interpret feature descriptions or historical project status claims as independently verified evidence. Mark a control as verified only after its current implementation and test evidence have been inspected.


## Phase I and additional security review update — 1 December 2026

The following remediation work has since been committed on the refurbishment branch:

- CI can use PostgreSQL through `TEST_DATABASE_URL`; local runs retain the in-memory SQLite option.
- CI now runs Django system checks and migration-drift detection before pytest.
- The public readiness endpoint returns a generic database-unavailable state and logs diagnostic exceptions server-side rather than returning raw exception text.
- Regression tests cover liveness/readiness responses and Daraja callback authentication/correlation.
- Daraja callback authentication no longer accepts a built-in sample secret. Secret comparison uses a constant-time comparison and supplied token values are not written to logs.
- Callback correlation now requires the exact Daraja `CheckoutRequestID`; the previous invoice-number fallback could associate a callback with the wrong pending payment.
- Manual payment voucher review now obtains a row-level lock before checking and changing voucher state, preventing simultaneous checkers from both approving the same pending record.

**Verification remains pending:** the GitHub Actions integration has not returned a visible workflow run or commit status for the latest branch head. These changes must not be considered tested or production-approved until CI, PostgreSQL integration tests and a deployment smoke test complete successfully.
