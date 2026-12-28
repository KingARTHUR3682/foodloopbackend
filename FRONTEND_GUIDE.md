# FoodLoop — Frontend integration guide

## Integration model

Django MVT: views supply template context; forms submit to named Django URLs; session authentication and CSRF middleware remain enabled. Existing HTML is a functional baseline, not the final visual design. Use `{% url 'namespace:name' ... %}` rather than hardcoded paths, `{% load static %}` and `{% static '...' %}` for assets. Preserve `{% block title %}`, `{% block content %}`, messages and authentication checks in `templates/base.html`.

## Role navigation

| Role value | Primary navigation |
|---|---|
| STUDENT_STAFF | Dashboard, Profile, Browse Food, My Reservations, Notifications |
| PROVIDER | Dashboard, Profile, My Food Listings, Publish Food, Food Reservations, Verify Collection, Leaderboard, Notifications |
| ADMIN | Dashboard, Profile, Manage Users, Account Directory, Reports, Notifications |
| COORDINATOR | Dashboard, Profile, Reports, Notifications |

All authenticated roles can log out via POST. Navigation visibility is not authorization; the backend enforces access separately.

## URL contract

Routes below reflect the implemented design discussed during development. `ID` is an integer model primary key. GET/POST means display form / submit form; GET alone is read-only. For original M1 parameter details, check the actual `accounts/urls.py` and existing templates before changing them.

| Named URL | Path | Method / role |
|---|---|---|
| accounts:register | /accounts/register/ | GET/POST public |
| accounts:login | /accounts/login/ | GET/POST public |
| accounts:logout | /accounts/logout/ | POST authenticated |
| accounts:dashboard | /accounts/dashboard/ | GET role redirect |
| accounts:student_dashboard | /accounts/student/ | GET student/staff |
| accounts:provider_dashboard | /accounts/provider/ | GET provider |
| accounts:coordinator_dashboard | /accounts/coordinator/ | GET coordinator |
| accounts:admin_dashboard | /accounts/administrator/ | GET admin |
| accounts:profile | /accounts/profile/ | GET/POST authenticated |
| accounts:manage_users | /accounts/manage-users/ | GET admin |
| accounts:review_provider | /accounts/providers/ID/review/ | POST admin |
| accounts:change_status | /accounts/users/ID/status/ | POST admin |
| accounts:account_directory | /accounts/directory/ | GET admin |
| accounts:create_coordinator | /accounts/coordinators/create/ | GET/POST admin |
| listings:catalog | /listings/ | GET student/staff |
| listings:provider_listings | /listings/provider/ | GET provider |
| listings:create | /listings/create/ | GET/POST provider |
| listings:detail | /listings/ID/ | GET student/staff or owning provider |
| listings:edit | /listings/ID/edit/ | GET/POST owning provider |
| listings:close | /listings/ID/close/ | POST owning provider |
| reservations:my_reservations | /reservations/ | GET student/staff |
| reservations:reserve | /reservations/reserve/ID/ | POST student/staff; ID is listing |
| reservations:detail | /reservations/ID/ | GET reservation owner |
| reservations:qr | /reservations/ID/qr/ | GET reservation owner; PNG |
| reservations:cancel | /reservations/ID/cancel/ | POST reservation owner |
| reservations:provider_reservations | /reservations/provider/ | GET provider |
| reservations:verify | /reservations/verify/ | GET/POST provider |
| analytics:feedback | /analytics/feedback/ID/ | GET/POST collected reservation owner |
| analytics:notifications | /analytics/notifications/ | GET authenticated |
| analytics:mark_read | /analytics/notifications/ID/read/ | POST notification owner |
| analytics:mark_all_read | /analytics/notifications/read-all/ | POST authenticated |
| analytics:leaderboard | /analytics/leaderboard/ | GET provider |
| analytics:reports | /analytics/reports/ | GET preview / POST save; admin/coordinator |
| analytics:report_snapshot | /analytics/reports/ID/ | GET report creator (admin/coordinator) |

## Form fields and template context

Use the existing Django forms (`{{ form.as_p }}` or render individual bound fields with their errors). Every state-changing form needs `method="post"`, a correct action and `{% csrf_token %}`. Keep validation errors, success/error messages and empty states visible.

| Template / area | Context to preserve | Input names / behavior |
|---|---|---|
| accounts/register.html | form | full_name, email, role, password, confirm_password; provider: organization_name, provider_type, campus_location |
| accounts/login.html | form | email, password |
| accounts/profile.html | existing profile forms | preserve actual form names and prefixes; no role editing |
| accounts/dashboard.html | current user and existing view context | use request.user; retain role-specific links |
| accounts/manage_users.html | existing application/user lists | preserve original review and status forms, including exact action values |
| accounts/create_coordinator.html | form | full_name, email, password, confirm_password |
| accounts/account_directory.html | page_obj, keyword, selected_role, selected_status, roles, statuses | GET q, role, status, page; preserve filters on pagination |
| listings/catalog.html | form, listings | GET q, dietary_category, location, remaining_time (minutes: 30/60/120/1440 or blank) |
| listings/provider_listings.html | listings | close via POST only |
| listings/listing_form.html | form, page_title, listing (edit) | title, description, dietary_category, pickup_location, total_portions, collection_deadline |
| listings/listing_detail.html | listing, reservation_form (on validation failure) | POST quantity, integer >= 1; display errors including HTTP 409 |
| reservations/my_reservations.html | reservations | history and detail links |
| reservations/reservation_detail.html | reservation, can_collect | QR image and backup code only when valid; POST cancel; feedback link only after collection |
| reservations/provider_reservations.html | reservations | display own listing reservations; no QR secrets |
| reservations/verify.html | form | POST code (UUID or manual backup code) |
| analytics/feedback_form.html | form, reservation | rating 1–5, comment optional |
| analytics/notifications.html | notifications (page), unread_notification_count | POST mark read / mark all read; GET page |
| analytics/leaderboard.html | leaderboard, provider, own_rank | each row: rank, provider, points |
| analytics/reports.html | form, waste_report, forecast, saved_reports, snapshot (optional) | period_start, period_end (ISO dates); GET preview, POST snapshot |
| base.html | request.user, messages, unread_notification_count | POST logout; role navigation |

## State-dependent UI

- Listing: AVAILABLE, SOLD_OUT, EXPIRED, CLOSED. Only available, positive-stock, future-deadline listings appear in the student catalog. Do not rely on a stale displayed stock count: the server rechecks it.
- Reservation: RESERVED, COLLECTED, CANCELLED, EXPIRED. Display QR and cancel only when `can_collect` is true. A collected reservation displays its feedback or the rating link. Keep both nested template `endif` tags.
- Account: PENDING, ACTIVE, REJECTED, SUSPENDED. Provider approval is mandatory; show clear status messages.
- HTTP 403: forbidden; 409: reservation conflict / invalid QR state; 400: invalid input on applicable endpoints. Do not turn errors into apparent successes.

## QR scanner contract

The verification page uses html5-qrcode (currently CDN version 2.3.8) and a normal POST form. Preserve `id_code` (input), reader container, start/stop controls and scanner status or update the JS references consistently. Successful scan fills the code; provider explicitly confirms collection. Manual code works without a camera. Camera access requires browser permission, an available camera, and localhost or HTTPS. Discord or other apps can occupy the camera. Do not expose QR tokens in provider lists or logs; treat them as private collection credentials.

## Analytics chart contract

`forecast.labels` contains seven weekday names; `forecast.datasets` contains category labels and arrays of seven numbers or nulls. Keep null values as missing data, not zero. Use `{{ forecast|json_script:"forecast-data" }}` to serialize safely and parse with JS. Chart.js currently uses a CDN (4.4.9); retain the HTML data table if it fails. Show sparse data warnings and distinguish the historical period from the forecast period. `waste_report` includes period_start, period_end, listing_count, total_portions, saved_portions, expired_portions, saved_percentage. Snapshot views show stored data; do not recompute them in the browser.

## Change boundaries

Safe: HTML structure, CSS, typography, icons, responsive navigation, accessible labels, empty states, asset placement. Coordinate before changing: URL names, model fields, form field names, status enums, service functions, permissions, CSRF, QR workflow, analytics formulas. Do not add `|safe` to user-provided content. Never put secrets into JavaScript.

## Integration acceptance checklist

- All four roles can navigate their permitted pages on desktop and mobile; unauthorized URLs remain blocked.
- Registration, approval, listing creation/edit/close, reservation/cancel, QR and manual collection, feedback, notifications, reports and snapshots work end to end.
- Error and empty states are usable, including 409 stock conflict, camera unavailable and insufficient history.
- Forms preserve CSRF; valid submissions work and invalid submissions leave state unchanged.
- Run the full Django regression suite after merging; then measure browser usability, response time and concurrent load in the integrated environment.
