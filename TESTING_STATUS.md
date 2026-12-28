# FoodLoop — Testing status and release gates

**Evidence date:** 28 December 2026. Source: supplied `testing_evidence/backend_regression_tests.txt` and the developer's `python manage.py check --deploy` terminal output.

## Verified regression results

| Suite | Passed / discovered |
|---|---:|
| AccountTests | 17 / 17 |
| FoodListingTests | 24 / 24 |
| ReservationTests + ReservationConcurrencyTests | 40 / 40 |
| AnalyticsTests | 27 / 27 |
| AccountFinalisationTests | 10 / 10 |
| DemoDataTests | 5 / 5 |
| SecurityTests | 17 / 17 |
| **Total** | **140 / 140** |

Django reported `Ran 140 tests in 21.955s`, `OK`, and `System check identified no issues (0 silenced)`. No failures, errors or skips reported. The PowerShell NativeCommandError prefix in the saved log is associated with stderr redirection; the Django test summary is successful. Keep the original log unchanged. Two concurrent MySQL tests also passed in a separate run (2.087 s).

Covered cases include authentication and approval, stock constraints, cancellation, ownership, QR and manual verification, duplicate collection/points, concurrent booking, expiry, reminders, feedback, reports, forecast arithmetic, snapshot isolation, coordinator permissions, demo data idempotency, CSRF enforcement and listing title escaping. The initial M1 login test failed because it expected a final 200 response at an intermediate 302 dashboard redirect; after updating the test, the suite passed. This was a test expectation defect, not evidence of a broken login service.

Manual testing was reported during development, including registration, provider approval, booking and collection, camera scanning, duplicate verification, and analytics navigation. Preserve original screenshots separately where available. A camera initialization problem was resolved by releasing the webcam from Discord. This is a local resource conflict, not a confirmed backend defect. No independent browser replay or source-code audit was performed for this handover.

## Deployment check (development settings)

Five warnings recorded; none waived for production:

| Warning | Required production follow-up |
|---|---|
| security.W004 | Enable HSTS after HTTPS is reliably configured; start conservatively. |
| security.W008 | Enforce HTTPS at application or trusted reverse proxy. |
| security.W012 | Set SESSION_COOKIE_SECURE=True. |
| security.W016 | Set CSRF_COOKIE_SECURE=True. |
| security.W018 | Set DEBUG=False. |

Do not force HTTPS in a plain-HTTP local development setup merely to remove warnings. Review allowed hosts, trusted proxy configuration, secret management, database permissions and backups as well. Re-run checks using production settings.

## Remaining release gates (after frontend integration)

- [ ] Fresh installation using shared source, requirements and .env.example; verify migrations and scheduler.
- [ ] Full regression suite after merge; preserve exact command, commit identifier, date and actual results.
- [ ] Browser end-to-end testing for all roles and responsive layouts, including QR camera on HTTPS and manual fallback.
- [ ] Integrated security retesting: CSRF, session access, role boundaries, ownership, escaping, and abuse/rate-limiting review.
- [ ] Load test with 50 concurrent authenticated users in an isolated representative environment. Record workload mix, duration, hardware, database configuration, throughput, error rate, p50/p95/p99 and maximum response times. Compare against the SRS two-second target; document the exact acceptance interpretation with the team. Test booking conflicts separately from unexpected errors.
- [ ] Verify scheduler reliability and production uptime monitoring; do not claim 99% uptime from a local test.
- [ ] Configure production HTTPS, secure cookies, DEBUG=False, static assets, backups, supervised scheduler and monitoring. Re-run deployment checks.
- [ ] Ensure synthetic demo data is not in real production metrics. Demonstrate forecast using a dedicated demo database.
- [ ] Record team integration sign-off and final submission evidence.

The 140-test pass is a strong development baseline, not certification of complete security, performance, or production readiness. No coverage percentage was measured by the supplied log.
