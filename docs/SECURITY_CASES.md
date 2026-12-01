# Security Incident Case Management

Security cases are restricted to authenticated Super Administrators. The case API is available under `/api/v1/security-cases/`.

## Workflow

1. Create a case with a title, summary, severity, priority and optional linked security-alert IDs.
2. Assign the case to an active staff account using `POST /api/v1/security-cases/{id}/assign/` with `user_id` and a mandatory `note`.
3. Record triage, investigation and containment activity through `POST /api/v1/security-cases/{id}/add_update/`.
4. Advance status through `POST /api/v1/security-cases/{id}/update_status/` with a permitted status and mandatory explanatory note.
5. Record containment, root-cause and resolution material as typed timeline updates.

## Status lifecycle

- `OPEN` → `TRIAGE`, `INVESTIGATING` or `CLOSED`
- `TRIAGE` → `INVESTIGATING`, `CONTAINED` or `CLOSED`
- `INVESTIGATING` → `CONTAINED`, `RESOLVED` or `CLOSED`
- `CONTAINED` → `INVESTIGATING`, `RESOLVED` or `CLOSED`
- `RESOLVED` → `CLOSED` or back to `INVESTIGATING` if further work is required
- `CLOSED` is terminal

Every status transition requires a note. Each timeline entry is append-only through the Django model and queryset APIs. Case actions are recorded using the existing tamper-evident audit writer.

## API examples

Create:

```http
POST /api/v1/security-cases/
Content-Type: application/json

{
  "title": "Investigate repeated authentication failures",
  "summary": "Review affected accounts and preserve relevant access records.",
  "severity": "CRITICAL",
  "priority": 1,
  "alerts": ["<security-alert-uuid>"]
}
```

Record a status transition:

```http
POST /api/v1/security-cases/<case-uuid>/update_status/
Content-Type: application/json

{
  "status": "TRIAGE",
  "note": "Initial triage commenced; source events are being reviewed."
}
```

## Operational cautions

- A case assignment is an accountability record; it does not grant the assignee access to this Super Administrator-only API.
- SLA due time is recorded for tracking but this phase does not implement automated SLA escalation or external notifications.
- Evidence should be referenced through approved secure document storage. Do not paste passwords, access tokens, recovery codes or unnecessary personal data into case notes.
- Database administrators can bypass application-level protections; retain independent backups and access controls.
