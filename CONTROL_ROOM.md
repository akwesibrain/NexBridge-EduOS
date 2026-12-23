# NexBridge EduOS Super Admin Control Center

The Control Room is a separate frontend demonstration at /control-room/. It is intentionally isolated from the existing School Administration portal and production services.

## Local demo
Open http://127.0.0.1:4173/control-room/ while running the existing serve.py server. Use the sample institutions only; never store real school, student, payment or staff records in this demo. The browser has a separate local storage key for the sample Control Room data.

## Included
- Overview with derived sample counts and operational attention queue.
- Institutions and onboarding: searchable fictional tenant directory, draft creation and status transitions with a reason.
- Subscriptions: local plan and billing status, renewal dates, CSV report. No payments.
- Support: sample ticket creation, resolution/reopen, filters.
- System health: explicit not-connected states, no fake uptime/telemetry.
- Audit: locally recorded demo changes and CSV export.
- Settings: local display preferences and a role design reference.

- Executive overview: eight derived metric shortcuts, actionable alerts, quick actions and recent audit activity.
- Search: local pages, sample institutions and support tickets via Ctrl+K; institution, plan, region, billing, ticket priority and audit filters. Filtered CSV exports are local only.

## Integration boundaries
No authenticated production super-admin access, tenant provisioning, actual school access changes, subscription charge, SMS/email delivery, or live provider status. Implement server-side authorization, tenant isolation and immutable audit records before production. School Administration code and data are unchanged.

Tests: node --test test_control_room.js
