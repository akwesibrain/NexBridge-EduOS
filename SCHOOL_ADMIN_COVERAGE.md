# School Admin coverage (21 December 2026)

The existing EduOS Python/SQLite sample workspace was extended independently from the visible iBAS navigation and settings. All pages use the existing NexBridge-branded shared sidebar and shell. No iBAS data, authentication credentials, support contacts or backend code were transferred.

## Settings (12 panels)
- Profile, Password, School Info, Subscription
- Academic Term, Fee Reminders, Report Card, Receipt Design
- Security (2FA), Portal Access, Phone app, Help & support

Receipt Design includes sample original/duplicate preview and saved design preferences, watermark, colors, heading, sections and footer. Preview is illustrative, not an issued receipt. Real PDF/receipt snapshotting, custom logo storage, subscription billing, identity/password/2FA, push notifications, role policy enforcement and scheduled reminder sending need backend integration.

## School administration
Existing dashboard, students, admissions, CSV import, promotion, staff directory/permissions/audit, teachers, sign-in records, parents, classes, subjects, timetable, grading, attendance, fees, receipts, reconciliation, messaging, events and audit log preserved.

New local screens: Student Logins, Pickup & Drop-off, School Bus, Alumni, Secretaries, Finance Admins, Accounts, Books, Stock & Items, Canteen, Payroll, Payroll Summary, Petty Cash, Leaves, Notice Board, Staff Alerts and SMS. Demo ledgers and test transactions never transfer real money or send messages. Account access requests are drafts. Pickup is a simulation requiring manual guardian confirmation; real parent authorization, code expiry/attempt limits and notifications must be integrated before real-world use. Alumni sample records do not yet change active enrollment. Payroll stores manually reviewed values and does not calculate PAYE/SSNIT or run transfers.

## Reference limits
iBAS displayed SCHOOL_DEACTIVATED or loading failures for some pages, including Subscription, Report Card and Portal Access. Books and a few other detailed forms did not load reliably. Consequently the visible navigation and screens were reproduced, but full feature or exact visual parity is not asserted for unavailable areas. No production deployment was performed.

## Verification
Run `python -B -m unittest -v test_school_workflows` in an isolated demo copy. Tests cover all module GET routes, all settings tabs and local write workflows, including rejected overspending, duplicate payroll records and invalid handover/boarding sequences.
