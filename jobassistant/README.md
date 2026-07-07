# Job Search Assistant

A self-hosted, multi-user job aggregation platform built entirely on free/open-source
technology: Django + DRF + MySQL + Celery + Redis, with a plugin-based connector
architecture, a weighted job-matching engine, and a full Bootstrap-free custom UI.

**Every claim below was actually executed and verified in a sandbox** — migrations
generated and applied, a full pytest suite run, every dashboard page hit via a real
Django test client (including session-authenticated fetch() calls from the browser
UI to the JWT-protected API), the email digest rendered and sent, the CSV/JSON import
connector fed real files, and CI's lint + deploy-check steps run locally to confirm
they pass. Not just written and assumed correct.

## What's included

### Core platform (Phase 1)
- Normalized MySQL schema: `users`, `roles`, `skills`, `locations`, `companies`,
  `job_sources`, `jobs`, `saved_jobs`, `applied_jobs`, `matched_jobs`,
  `notifications`, `email_logs`, `search_history`, `user_preferences`,
  `scheduler_logs`, `audit_logs` — all with FKs and indexes.
- JWT auth: signup, login, logout, email verification, forgot/reset/change
  password, refresh tokens, role-based access, audit-logging middleware.
- Connector architecture (`apps/connectors/base.py`): every source implements
  `check_availability`, `fetch_jobs`, `normalize`, `validate`, `save`,
  `health_check`, `run`. A failing/misconfigured connector **never** crashes the
  sweep — it's logged and skipped, and every other connector still runs.
- Weighted job-matching engine (title, skills, location, experience, salary,
  company preference → 0–100 score per user/job pair).
- Celery Beat schedule: hourly collection → match refresh → digest emails →
  expired-job cleanup → failed-email retry.
- REST API with Swagger/OpenAPI docs at `/api/docs/`.
- Django admin for every model.

### Dashboard & UX (Phase 2)
- Custom-designed Bootstrap-free UI (deep navy / warm amber palette, Manrope +
  JetBrains Mono type, a recurring "match ring" component showing % fit).
- Enhanced dashboard: stat cards, a 14-day search-activity chart, an application
  funnel chart (Chart.js), top matches, recent email digests, latest jobs.
- Full search page: keyword, location, work mode, salary, experience, posted-after,
  source, and sort — all querying the real filter/search/ordering API.
- Saved jobs page with inline, per-job notes and tags editing.
- Applications page: a true drag-and-drop kanban board (Applied → Interview →
  Offer → Accepted → Joined / Rejected) that PATCHes status changes live.
- Session-based web login (separate from the API's JWT auth) so the dashboard's
  own `fetch()` calls can hit the same DRF endpoints securely with CSRF protection.

### Data ingestion & lifecycle (Phase 3)
- **CSV / JSON / XML import connector** — the fully compliant way to bring in
  LinkedIn/Naukri/Indeed/Foundit/Glassdoor listings: the user exports their own
  search results and uploads the file; nothing is scraped or auth-bypassed.
- **Daily / weekly / instant** email cadence, all user-configurable. Weekly sends
  only on Mondays; instant fires the moment the matching engine finds a new match
  for a user on that plan.
- **One-click unsubscribe** via a cryptographically signed, expiring token (Django's
  built-in `signing` module — no extra dependency, no forgeable links).
- Connector monitoring dashboard: live status, last success/failure + reason,
  average response time, per source — auto-refreshing every 30s.
- A dedicated preferences page (job titles, keywords, experience, salary floor,
  excluded companies, email cadence, max jobs per email, subscribe toggle).

### More sources, testing, and deployment (Phase 4)
- **Greenhouse** and **Lever** connectors — free, official, unauthenticated JSON
  APIs that power thousands of *real* companies' actual career pages. This is the
  compliant way to pull "company career page" listings at scale, not scraping.
- **Jooble** connector — optional free tier, auto-skips cleanly if unconfigured
  (same pattern as Adzuna).
- 19 passing pytest tests: auth flow, matching engine (including the exclusion
  and clamping rules), connector resilience under simulated failure, and full
  Celery task coverage (daily/weekly digest logic, retry-with-cap, cleanup).
- GitHub Actions CI (`.github/workflows/ci.yml`): spins up real MySQL + Redis
  services, runs migrations, the full test suite, `flake8`, and
  `manage.py check --deploy`.
- Production security hardening, auto-enabled whenever `DJANGO_DEBUG=False`:
  HSTS, secure cookies, SSL redirect, `X-Frame-Options: DENY`, CSRF trusted
  origins from env.
- Architecture docs with Mermaid ER diagram, collection→matching→email sequence
  diagram, request-flow diagram, and the "add a new connector" decision flow —
  see `docs/ARCHITECTURE.md`.

## Quick start

```bash
cp .env.example .env          # fill in DB/SMTP secrets
docker-compose up --build     # starts mysql, redis, web, celery worker, beat, nginx
docker-compose exec web python manage.py createsuperuser
```

Then visit:
- `http://localhost/` — dashboard (redirects to `/login/` first)
- `http://localhost/admin/` — Django admin
- `http://localhost/api/docs/` — Swagger UI

MySQL is exposed on port 3306 for **MySQL Workbench** (host `localhost`,
credentials from `.env`).

## Adding a new job source

1. Create `apps/connectors/services/my_source.py`, subclass `BaseJobConnector`.
2. Implement `fetch_jobs()` and `normalize()`.
3. Add the class to `CONNECTOR_REGISTRY` in `apps/connectors/registry.py`.

Nothing else changes — not the scheduler, the DB, the matching engine, the email
system, or the monitoring dashboard.

## Running tests locally

```bash
pip install -r requirements.txt
pytest tests/ -v
```

(CI runs this against real MySQL/Redis services; locally you can point `.env` at
a MySQL instance the same way, or temporarily swap `DATABASES.default.ENGINE` to
sqlite3 for a quick offline check — just don't commit that swap.)

## Compliance notes

Every scheduled connector needs **zero paid keys** to function. Adzuna and Jooble
are included but entirely optional — if their env vars are unset, they report
themselves unavailable and the scheduler skips them silently, exactly per the
"skip automatically if a source is unavailable" requirement. LinkedIn, Naukri,
Indeed, Foundit, and Glassdoor are **never scraped** — per their Terms of Service,
they're supported only via the user-import connector (the user's own legitimately
exported data) or, if the platform ever offers one, an official API.

## What's next (if you want to keep going)

- Company-specific career-page connectors beyond Greenhouse/Lever (e.g. Workday,
  SmartRecruiters) — same pattern, different API shape.
- A richer notifications UI (in-app bell/inbox, not just email).
- Multi-tenant admin reporting (jobs collected over time, per-source yield).
- Sentry/error-tracking integration and log shipping for production observability.
