# FoodLoop — Backend handover

**Status:** development baseline, 28 December 2026. Django MVT application for campus surplus food redistribution. The backend regression log records 140 passing tests (21.955 s); production deployment and integrated performance testing remain outstanding.

## 1. Local setup (Windows / PowerShell)

Obtain the project source from the team through its private repository or approved handover archive. Open its root (the directory containing `manage.py`). Use Python 3.13 and MySQL 8.0, matching the development environment. Do not copy another developer's virtual environment or real `.env` file.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

If activation is blocked, use `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal only. If `requirements.txt` is missing, ask the backend owner for the actual dependency manifest rather than guessing versions.

Create a local MySQL database and dedicated user through the MySQL client as a database administrator (replace the placeholder password with a strong local password):

```sql
CREATE DATABASE foodloop CHARACTER SET utf8mb4;
CREATE USER 'foodloop_user'@'localhost' IDENTIFIED BY 'REPLACE_WITH_LOCAL_PASSWORD';
GRANT ALL PRIVILEGES ON foodloop.* TO 'foodloop_user'@'localhost';
GRANT ALL PRIVILEGES ON test_foodloop.* TO 'foodloop_user'@'localhost';
```

If the database or account already exists, reuse the local setup rather than recreating it. The second grant is for development tests only. Confirm that `.env` matches the **actual** variable names in `.env.example` and `config/settings.py`: database name, user, password, host (typically 127.0.0.1), port (3306), secret key, allowed hosts, debug flag, and institutional email domains. Generate a unique secret with:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Never commit the generated secret or real database password. The domain allowlist is `student.mmu.edu.my,mmu.edu.my` by default. Local time zone is Asia/Kuala_Lumpur.

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py check
python manage.py runserver
```

Open http://127.0.0.1:8000/. Use the prompts to create the initial administrator; do not share its password. Student/staff and provider accounts are registered through the application; providers require administrator approval. Administrators create coordinator accounts using Account Directory.

## 2. Background scheduler

Open a second terminal in the project root, activate the same virtual environment and run:

```powershell
python manage.py expire_listings --watch
```

This processes overdue listings/reservations and sends deadline reminders approximately every minute. Stop with Ctrl+C. For a single cycle: `python manage.py expire_listings`. The web server alone does not run the scheduler.

## 3. Optional historical demonstration data

On a dedicated development/demo database only, with DEBUG enabled:

```powershell
python manage.py seed_demo_data --admin-email "YOUR_ADMIN_EMAIL" --confirm-demo
```

Replace the placeholder with an existing active administrator's email. The command creates synthetic records covering four complete historical weeks (140 listings and 280 reservations on a fresh five-category dataset). Demo accounts cannot log in using passwords. Running again in the same historical window skips existing demo listings. Demo records affect reports and leaderboards; never seed production or present synthetic totals as real impact. No database dump is required for handover.

## 4. Tests and evidence

```powershell
python manage.py test --verbosity 2
python manage.py test reservations.tests.ReservationConcurrencyTests --verbosity 2
python manage.py test accounts.test_security --verbosity 2
python manage.py check --deploy
```

Tests use a separate `test_foodloop` database. Do not point test settings at a shared or production database. Use MySQL for concurrency tests. See TESTING_STATUS.md and the supplied regression log in `testing_evidence/`.

## 5. Integration responsibilities

- Frontend: replace the temporary HTML presentation, add responsive CSS and assets, preserve Django template contracts, form fields and CSRF protection. See FRONTEND_GUIDE.md.
- Backend: maintain service logic, database migrations, authentication, ownership and transaction semantics. See BACKEND_ARCHITECTURE.md.
- Team: agree on changes affecting both layers, run regression tests after merges, then perform integrated browser tests, load testing and deployment hardening.

The project uses Django server-rendered templates, not a separate REST API or React application. The existing URLs and views are the integration interface.

## 6. Sharing safely

Share source, migrations, dependency manifest, `.env.example` and these docs. Exclude `.env`, `.venv`, credentials, personal records, database dumps and local caches. Inspect staged changes before pushing. Keep existing team README content if it contains additional setup instructions; merge this guide where necessary.
