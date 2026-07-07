# Architecture

## Folder structure

```
jobassistant/
├── config/                # settings, urls, celery app + beat schedule, wsgi
├── apps/
│   ├── accounts/          # custom User, roles, JWT auth views, audit middleware
│   ├── jobs/               # core domain models, matching engine, email tasks, dashboards
│   ├── connectors/         # BaseJobConnector + registry + services/ (one file per source)
│   ├── scheduler/          # SchedulerLog model (health/audit trail for periodic tasks)
│   └── api/                # DRF serializers/views/urls tying it all together
├── templates/
│   ├── dashboard/          # Bootstrap-free custom UI (login, dashboard, search, kanban, etc.)
│   └── emails/             # HTML email templates
├── tests/                  # pytest suite (auth, matching, connectors, tasks)
├── docs/                   # this file, + Docker/deployment notes
├── nginx/                  # reverse proxy config
├── docker-compose.yml, Dockerfile
└── .github/workflows/ci.yml
```

## Entity-relationship diagram

```mermaid
erDiagram
    USER ||--o| USER_PREFERENCE : has
    USER ||--o{ SAVED_JOB : bookmarks
    USER ||--o{ APPLIED_JOB : tracks
    USER ||--o{ MATCHED_JOB : receives
    USER ||--o{ EMAIL_LOG : receives
    USER ||--o{ SEARCH_HISTORY : generates
    USER ||--o{ AUDIT_LOG : generates
    USER }o--o{ ROLE : assigned

    JOB_SOURCE ||--o{ JOB : provides
    COMPANY ||--o{ JOB : posts
    LOCATION ||--o{ JOB : located_at
    JOB }o--o{ SKILL : requires

    JOB ||--o{ SAVED_JOB : bookmarked_as
    JOB ||--o{ APPLIED_JOB : applied_as
    JOB ||--o{ MATCHED_JOB : scored_as

    USER_PREFERENCE }o--o{ SKILL : wants
    USER_PREFERENCE }o--o{ LOCATION : prefers

    USER {
        bigint id PK
        string email UK
        string full_name
        bool is_verified
        bool is_staff
    }
    JOB {
        bigint id PK
        string title
        string job_hash UK
        string source_url
        string status
        datetime posted_at
    }
    JOB_SOURCE {
        bigint id PK
        string slug UK
        string source_type
        string health_status
        bool is_enabled
    }
    MATCHED_JOB {
        bigint id PK
        float score
        json score_breakdown
        bool notified
    }
    APPLIED_JOB {
        bigint id PK
        string status
        date applied_date
    }
    USER_PREFERENCE {
        bigint id PK
        json job_titles
        string email_frequency
        int max_jobs_per_email
        bool is_subscribed
    }
```

## Job collection → matching → email sequence

```mermaid
sequenceDiagram
    participant Beat as Celery Beat
    participant Sweep as run_all_connectors
    participant Conn as Connector (e.g. Remotive)
    participant DB as MySQL
    participant Match as refresh_job_matches
    participant Mail as send_daily/weekly/instant

    Beat->>Sweep: hourly tick
    loop for each enabled connector
        Sweep->>Conn: check_availability()
        alt unavailable
            Conn-->>Sweep: ConnectorAvailabilityError (logged, skipped)
        else available
            Conn->>Conn: fetch_jobs() → normalize() → validate()
            Conn->>DB: save() [upsert by job_hash]
        end
    end
    Sweep->>Match: trigger (if any jobs created/updated)
    Match->>DB: score every active job against every subscribed user's preference
    Match->>DB: upsert MatchedJob rows
    alt user.email_frequency == instant
        Match->>Mail: send_instant_match_email.delay(user_id, new_ids)
    end
    Beat->>Mail: daily/weekly tick
    Mail->>DB: find unnotified MatchedJob rows per user
    Mail->>Mail: render HTML digest, send via SMTP
    Mail->>DB: EmailLog + mark matches notified
```

## Request flow — job search from the browser

```mermaid
flowchart LR
    A[Dashboard search.html] -->|fetch with session cookie + CSRF| B[/api/v1/jobs/search/]
    B --> C{DjangoFilterBackend + SearchFilter}
    C --> D[(MySQL: jobs, companies, locations, skills)]
    D --> C
    C --> E[JobSerializer → paginated JSON]
    E --> A
    A -->|Save button| F[/api/v1/saved-jobs/ POST]
    F --> G[(SavedJob row created)]
```

## Adding a new connector (extensibility contract)

```mermaid
flowchart TD
    A[New source appears] --> B{Official free API or RSS feed available?}
    B -- Yes --> C[Subclass BaseJobConnector in services/]
    C --> D[Implement fetch_jobs + normalize]
    D --> E[Add to CONNECTOR_REGISTRY]
    E --> F[Done — scheduler, DB, matching, email all pick it up automatically]
    B -- No, ToS prohibits scraping --> G[Support via UserImportConnector: CSV/JSON/XML export]
```
