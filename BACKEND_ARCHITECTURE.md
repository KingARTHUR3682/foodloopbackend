# FoodLoop — Backend architecture

## Scope and structure

Development baseline: 28 December 2026. Django 5.2 / Python 3.13 / MySQL 8.0 (InnoDB); server-rendered Django MVT, session authentication, CSRF middleware, timezone-aware timestamps, Malaysia local display. The source repository is authoritative; this document describes the implementation developed during the project conversation, not an independent source-code audit.

| Module | Responsibilities |
|---|---|
| config | settings, root routing, database and environment configuration |
| accounts | custom email user model, authentication, approval, RBAC, profiles, coordinator provisioning and account directory |
| listings | CRUD with soft close, catalog filtering, stock validation, automatic expiry |
| reservations | atomic booking and cancellation, QR/backup code generation and verification, ownership checks |
| analytics | feedback, notifications, reminders, points, leaderboard, waste report, forecast, snapshots, demo data |
| templates / static | presentation and browser-side interactions |

## Data model

| Model | Key relationships and purpose |
|---|---|
| User | email unique; role and account_status; full_name; active state synchronized with account status |
| FoodProviderProfile | one-to-one User; organization, provider type, campus location, approval metadata and total_points |
| FoodListing | provider FK; title, description, dietary category, pickup location, total/remaining portions, deadline, status |
| Reservation | listing and user FKs; portions_reserved, unique UUID qr_token and unique short_code; reservation status and lifecycle timestamps |
| Feedback | one-to-one Reservation; user FK; rating 1–5 and optional comment |
| ProviderPointLog | one-to-one Reservation; provider FK; points_awarded and awarded_at |
| Notification | user FK; optional listing and reservation FKs; notification type, message, read state and timestamp |
| WasteForecastReport | generated_by User FK; report type, date range, saved/expired portions, JSON forecast payload and generated_at |

Database constraints enforce positive quantities, remaining stock within total, valid ratings and report date order. Historical relationships use protective foreign keys; close/suspend rather than delete. Inspect migrations for exact field types and indexes.

## Business rules

**Accounts:** public registration allows STUDENT_STAFF or PROVIDER, with configured institutional domains. Providers start PENDING, require approval, then become ACTIVE; rejected and suspended users cannot authenticate. Admin provisions coordinators; coordinators are not Django staff/superusers. Admin suspension/reactivation does not arbitrarily convert roles. Email domain validation does not verify actual mailbox ownership; no OTP is implemented.

**Listings:** active approved provider creates and edits own listings. Positive total and future deadline required. Remaining stock on edit equals new total minus RESERVED and COLLECTED portions. Reject reductions below committed portions. AVAILABLE -> SOLD_OUT when stock reaches zero; restock or eligible cancellation can reopen SOLD_OUT. CLOSED and EXPIRED cannot be edited. Closed listings remain closed; existing reservations can collect before deadline. Student catalog filters by keyword, dietary category, pickup location and remaining time, sorted by nearest deadline.

**Reservations:** reserve only available, unexpired stock from an active approved provider. Atomic transaction and row locking serialize competing bookings. Deduct stock at reservation time, not collection. Before deadline, owner may cancel a RESERVED record, restoring stock; CLOSED listing remains CLOSED. QR token and manual backup code identify the same reservation. Only the owning approved provider can redeem a valid RESERVED record before deadline. COLLECTED/CANCELLED/EXPIRED are terminal states. Duplicate collection is rejected; QR PNG is generated on demand and owner-restricted.

**Points and feedback:** successful collection awards 10 points per portion (configurable) in the same transaction. One-to-one point log and F-expression update prevent duplicate awards and lost increments in tested scenarios. Owner may submit one feedback after collection, rating 1–5. Provider receives a feedback notification. Leaderboard includes active approved providers; ties use competition ranking (1, 2, 2, 4).

**Notifications and scheduler:** in-app notifications, newest first, owner-only read updates. `expire_listings --watch` runs expiry and reminders approximately every 60 seconds; also supports single execution. Deadline checks in services reject overdue bookings and collection even before scheduler runs. Overdue AVAILABLE/SOLD_OUT listings become EXPIRED; overdue RESERVED records expire, including those belonging to CLOSED listings. Closed listings retain CLOSED status. Reminders are sent once per reservation during the configured 30-minute window, including valid reservations on closed listings. Extending the deadline does not reset reminder eligibility.

## Transactions and concurrency

`listings/services.py` and `reservations/services.py` contain mutation logic. Use `transaction.atomic()` and `select_for_update()` on the listing first, then the reservation where applicable. Do not implement stock changes directly in views or templates. `analytics/points.py` awards points within the collection transaction. Feedback and reminders also use locking to prevent duplicates in normal service operation. The admin inspection interfaces are read-only; application-specific actions go through services.

| Tested concurrent scenario | Verified result |
|---|---|
| Two requests of 7 portions against 10 | one succeeds, one rejected, 3 left, one reservation |
| Two verification requests for one 3-portion reservation | one succeeds, one rejected, 30 total points, one point log |

These are two-thread database tests, not proof for every possible interleaving or a 50-user load benchmark. Preserve lock ordering when extending the system.

## Analytics definitions

Waste report uses listings whose collection deadline has passed and falls within the selected inclusive local date range. Saved portions = collected portions on those listings; uncollected portions = total listed minus collected. Saving rate = saved / total * 100 (zero if total is zero). Uncollected portions are a proxy for potential waste, not verified disposal; still-open listings are excluded.

Demand forecast uses four complete historical calendar weeks by default, grouped by collection deadline weekday and dietary category. Sum portions of RESERVED, COLLECTED and EXPIRED reservations, excluding cancellations; divide each category/weekday total by the number of historical weeks. No historical listing for a cell yields null, partial coverage produces a warning. The target is the next complete week; this estimates recorded booking demand, not unmet demand. Report filters affect waste range, not forecast history. Snapshots save calculated waste and forecast JSON at save time; creator-only access. Preview and save may differ if database changes between requests.

## Security and operational boundaries

Backend RBAC and ownership enforcement are independent of navigation. CSRF-protected POST for mutations, server-side validation, template escaping and restricted QR responses are implemented. Known limitations: no verified email ownership or dedicated rate limiting in the supplied implementation; QR credentials are bearer secrets; CDN dependencies for camera scanner and chart; scheduler requires a running process; no production load or uptime validation yet. Avoid exposing personal data in demos, logs or commits. Deployment requires HTTPS, secure cookies, DEBUG=False, protected secrets, appropriate hosts, production WSGI/ASGI hosting, static collection, database backups and supervised scheduler. Enable HSTS only after HTTPS is confirmed. Review actual deployment settings and run `check --deploy` again.
