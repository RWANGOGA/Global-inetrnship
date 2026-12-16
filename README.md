# BrighterWorks Platform

A dual-portal career platform (Internships + Jobs) built with Next.js/React frontend and FastAPI backend.

## System Overview

BrighterWorks is a career platform with **two distinct opportunity portals** sharing authentication, organizations, profiles, notifications, and platform infrastructure.

| Portal | Users | Core Features |
|--------|-------|---------------|
| **Internship Portal** | Students, Universities, NGOs, Government, Companies, Platform Admins | Internship search, applications, document verification, matching, career advisor |
| **Jobs Portal** | Job Seekers, Employers, Companies, Platform Admins | Job search, applications, CV/cover letters, interviews, shortlisting |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                            BRIGHTERWORKS PLATFORM                            │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────────┐      ┌──────────────────┐      ┌──────────────────┐  │
│  │   FRONTEND       │      │    BACKEND       │      │    DATABASE      │  │
│  │   (Next.js/React)│◄────►│    (FastAPI)     │◄────►│   (Neon/Postgres)│  │
│  │                  │      │                  │      │                  │  │
│  │  ┌────────────┐  │      │  ┌────────────┐  │      │  ┌────────────┐  │  │
│  │  │  Pages     │  │      │  │  Routers   │  │      │  │  Tables    │  │  │
│  │  │  - Home    │  │      │  │  - auth    │  │      │  │  - users   │  │  │
│  │  │  - SignIn  │  │      │  │  - placements│  │      │  │  - orgs    │  │  │
│  │  │  - Plans   │  │      │  │  - jobs    │  │      │  │  - places  │  │  │
│  │  │  - About   │  │      │  │  - org     │  │      │  │  - jobs    │  │  │
│  │  └────────────┘  │      │  │  - admin   │  │      │  │  - apps    │  │  │
│  │                  │      │  │  - billing │  │      │  │  - docs    │  │  │
│  │  ┌────────────┐  │      │  │  - advisor │  │      │  │  - subs    │  │  │
│  │  │ Components │  │      │  └────────────┘  │      │  │  - invoices│  │  │
│  │  │  - public  │  │      │                  │      │  │  - trans   │  │  │
│  │  │  - dashboard│  │      │  ┌────────────┐  │      │  │  - usage   │  │  │
│  │  └────────────┘  │      │  │  Services  │  │      │  └────────────┘  │  │
│  │                  │      │  │  - Auth    │  │      │                  │  │
│  │  ┌────────────┐  │      │  │  - Placement│  │      │  ┌────────────┐  │  │
│  │  │ Context    │  │      │  │  - Matching│  │      │  │  Migrations│  │  │
│  │  │  - session │  │      │  │  - Billing │  │      │  │  - schema  │  │  │
│  │  │  - portal  │  │      │  │  - Advisor │  │      │  └────────────┘  │  │
│  │  │  - state   │  │      │  └────────────┘  │      │                  │  │
│  │  └────────────┘  │      │                  │      │  ┌────────────┐  │  │
│  │                  │      │  ┌────────────┐  │      │  │  Seed Data │  │  │
│  │  ┌────────────┐  │      │  │  Repos     │  │      │  │  - dev     │  │  │
│  │  │ API Layer  │  │      │  │  - User    │  │      │  │  - test    │  │  │
│  │  │  - fetch   │  │      │  │  - Placement│  │      │  └────────────┘  │  │
│  │  │  - post    │  │      │  │  - Billing │  │      │                  │  │
│  │  │  - types   │  │      │  └────────────┘  │      │                  │  │
│  │  └────────────┘  │      │                  │      │                  │  │
│  └──────────────────┘      └──────────────────┘      └──────────────────┘  │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Frontend Architecture (Next.js 14 + React 18 + TypeScript)

```
intern/
├── src/
│   ├── app/                    # App Router entry point
│   │   ├── layout.tsx         # Root layout, providers, metadata
│   │   ├── page.tsx           # Home page
│   │   └── globals.css        # Design tokens (source of truth)
│   │
│   ├── components/
│   │   ├── public/            # Public-facing views
│   │   │   ├── HomeView.tsx
│   │   │   ├── AboutView.tsx
│   │   │   ├── EmployersView.tsx
│   │   │   ├── UniversitiesView.tsx
│   │   │   ├── PortalView.tsx
│   │   │   ├── SignInView.tsx
│   │   │   ├── PlansView.tsx
│   │   │   └── LegalView.tsx
│   │   │
│   │   ├── dashboard/         # Role-based dashboards
│   │   │   ├── DashboardShell.tsx
│   │   │   ├── student/       # incl. ResumeImport
│   │   │   ├── employer/      # incl. ApplicantEvaluation, EmployerOffers,
│   │   │   │                  #      EmployerTalentPools, EmployerReferrals, EmployerBranding
│   │   │   ├── common/        # incl. AssessmentsView, OffersView (student + job seeker)
│   │   │   ├── admin/         # AdminDashboard
│   │   │   └── jobseeker/     # JobSeekerDashboard
│   │   │
│   │   ├── common/            # Shared components
│   │   │   ├── ChatDrawer.tsx
│   │   │   └── ...
│   │   │
│   │   └── icons/             # Icon system
│   │
│   ├── context/
│   │   └── AppContext.tsx     # Central state: routing, session, portal, catalog, dashboards
│   │
│   ├── lib/
│   │   ├── api.ts             # Typed browser↔backend boundary (snake_case ↔ camelCase)
│   │   ├── talent.ts          # Resume parsing, assessments, offers, scorecards, pools, referrals, branding
│   │   └── skills.ts          # Client-side matching (mirrors backend)
│   │
│   ├── types/
│   │   └── index.ts           # Frontend domain types
│   │
│   └── data/
│       └── index.ts           # Presentation defaults & legacy demo data
│
└── public/
    └── img/                   # Static imagery
```

### Backend Architecture (FastAPI + SQLAlchemy + Neon/PostgreSQL)

```
backend/
├── app/
│   ├── presentation/
│   │   ├── main.py            # Composition root, CORS, health, mounts /api
│   │   ├── sub.py             # Registers feature routers
│   │   ├── deps.py            # Dependency injection (ports → adapters)
│   │   └── routers/
│   │       ├── auth.py        # register, login, me
│   │       ├── placements.py  # Public internship catalogue
│   │       ├── jobs.py        # Public jobs catalogue
│   │       ├── organization.py# Employer posting
│   │       ├── admin.py       # Admin review, metrics, queue, activity, docs
│   │       ├── user_state.py  # Student profile, resume, docs, applications
│   │       ├── matching.py    # POST /match
│   │       ├── advisor.py     # Career advisor
│   │       ├── billing.py     # Subscription, invoices, payments
│   │       ├── webhooks.py    # Payment gateway callbacks
│   │       ├── resume_parsing.py  # Parse resume, review, apply to profile
│   │       ├── assessments.py     # Skill assessments + verified badges
│   │       └── employer_suite.py  # Scorecards, offers, pools, referrals, branding
│   │
│   ├── application/
│   │   ├── services.py        # Use-case services (Billing, Placement, Matching, etc.)
│   │   ├── auth.py            # Auth use cases
│   │   ├── advisor.py         # Career advisor prompt composition
│   │   ├── pipeline.py        # Application stages, transitions, timeline
│   │   ├── talent_access.py   # Employer → candidate visibility rule
│   │   └── ports.py           # Repository & external service interfaces
│   │
│   ├── domain/
│   │   ├── entities.py        # Persistence-independent entities
│   │   ├── matching.py        # Pure matching logic + the skill taxonomy
│   │   ├── resume_text.py     # Dependency-free PDF/DOCX/TXT text extraction
│   │   ├── resume_parser.py   # Sections, experience, education, skills with evidence
│   │   └── assessments.py     # Curated question bank, draw, grade
│   │
│   ├── infrastructure/
│   │   ├── orm.py             # SQLAlchemy models
│   │   ├── repositories.py    # ORM → domain mapping, repository implementations
│   │   ├── db.py              # Engine, session, ensure_schema (additive migrations)
│   │   ├── seed.py            # Development/test seed data
│   │   └── payment_gateways/
│   │       ├── mock_gateway.py    # 6 mock implementations
│   │       └── factory.py         # Gateway factory
│   │
│   ├── core/
│   │   ├── errors.py          # Domain exceptions
│   │   └── security.py        # JWT, password hashing
│   │
│   └── tests/
│       ├── unit/              # Service & matching tests
│       └── integration/       # HTTP tests (isolated SQLite)
│
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

---

## Diagrams

All diagrams are [Mermaid](https://mermaid.js.org/) and render directly on GitHub.

1. [System context](#1-system-context)
2. [Backend layers](#2-backend-layers)
3. [Role → dashboard map](#3-role--dashboard-map)
4. [Talent suite components](#4-talent-suite-components)
5. [Resume parsing sequence](#5-resume-parsing-sequence)
6. [Skill assessment attempt states](#6-skill-assessment-attempt-states)
7. [Application pipeline stages](#7-application-pipeline-stages)
8. [Offer lifecycle](#8-offer-lifecycle)
9. [End-to-end hiring flow](#9-end-to-end-hiring-flow)
10. [Candidate visibility rule](#10-candidate-visibility-rule)
11. [Data model (ER)](#11-data-model-er)

### 1. System context

```mermaid
flowchart LR
    subgraph Users
        S["Student"]
        J["Job seeker"]
        E["Employer"]
        A["Placement office / Admin"]
    end
    subgraph Frontend["Next.js frontend (intern/)"]
        UI["Public site + role dashboards"]
        CTX["AppContext<br/>session · routing · state"]
        LIB["lib/api.ts · lib/talent.ts"]
    end
    subgraph Backend["FastAPI (backend/)"]
        GW["Gateway app<br/>/health · CORS · /api, /api/v1"]
        SUB["Feature sub-app<br/>routers"]
    end
    DB[("PostgreSQL (Neon)<br/>SQLite in tests")]
    LLM["Groq LLM<br/>advisor, skill intake"]
    PAY["Payment gateways<br/>Stripe · PayPal · Flutterwave · M-Pesa"]
    MAIL["Email sender"]

    S & J & E & A --> UI
    UI --> CTX --> LIB
    LIB -- "HTTPS + Bearer JWT" --> GW --> SUB
    SUB --> DB
    SUB -. optional .-> LLM
    SUB --> PAY
    PAY -- webhooks --> SUB
    SUB --> MAIL
```

### 2. Backend layers

```mermaid
flowchart TB
    P["presentation/<br/>routers · schemas · deps (DI)"]
    AP["application/<br/>use-case services · pipeline · notifications · talent_access · ports"]
    D["domain/<br/>entities · matching · resume_text · resume_parser · assessments"]
    I["infrastructure/<br/>orm · repositories · db · seed · gateways · groq · email"]

    P --> AP --> D
    AP --> I
    I -. implements ports .-> AP
    P -. reads ORM for thin endpoints .-> I
```

The domain layer is pure Python with no framework imports, which is why resume
parsing, grading and matching are unit-tested without a database.

### 3. Role → dashboard map

```mermaid
flowchart LR
    ST["Student"] --> ST1["Overview · Placements · Applications"]
    ST --> ST2["Offers · Skills profile · Resume import · Skill assessments"]
    ST --> ST3["Learning · Documents · Verification · Pack · Billing"]
    JS["Job seeker"] --> JS1["Overview · Graduate roles · Applications"]
    JS --> JS2["Offers · Skill assessments"]
    EM["Employer"] --> EM1["Placements · Jobs · Applicants<br/>(Evaluation & offer tab)"]
    EM --> EM2["Offers · Talent search · Talent pools · Referrals"]
    EM --> EM3["Team · Analytics · Profile · Employer brand · Billing"]
    AD["Admin"] --> AD1["Review queue · Students · Documents · Reports · Analytics"]
```

### 4. Talent suite components

```mermaid
flowchart TB
    subgraph FE["Frontend views"]
        RI["student/ResumeImport"]
        AV["common/AssessmentsView"]
        OV["common/OffersView"]
        AE["employer/ApplicantEvaluation"]
        EO["employer/EmployerOffers"]
        TP["employer/EmployerTalentPools"]
        RF["employer/EmployerReferrals"]
        EB["employer/EmployerBranding"]
    end
    subgraph RT["Routers"]
        R1["resume_parsing.py"]
        R2["assessments.py"]
        R3["employer_suite.py"]
    end
    subgraph DM["Domain"]
        D1["resume_text<br/>PDF · DOCX · TXT → text"]
        D2["resume_parser<br/>text → sections, skills, evidence"]
        D3["assessments<br/>question bank · draw · grade"]
        D4["matching.SKILLS<br/>single skill taxonomy"]
    end
    subgraph APP["Application"]
        A1["pipeline<br/>stage transitions + timeline"]
        A2["talent_access<br/>who may see whom"]
        A3["notifications"]
    end

    RI --> R1 --> D1 --> D2 --> D4
    AV --> R2 --> D3 --> D4
    OV & AE & EO & TP & RF & EB --> R3
    R3 --> A1 & A2 & A3
    R2 --> A2
```

### 5. Resume parsing sequence

```mermaid
sequenceDiagram
    actor St as Student
    participant UI as ResumeImport
    participant API as /resume/parse
    participant TX as resume_text
    participant PR as resume_parser
    participant DB as Database

    St->>UI: Drop PDF / DOCX / TXT
    UI->>API: POST multipart file
    API->>TX: extract_text(bytes)
    alt scanned, encrypted or .doc
        TX-->>API: UnsupportedDocument
        API-->>UI: 422 with how-to-fix message
    else readable
        TX-->>API: plain text
        API->>PR: parse_resume(text, owned skills)
        PR-->>API: contact, education, experience, skills + evidence, quality
        API->>DB: save resume of record + resume_parses row
        API-->>UI: parse + current profile
    end
    St->>UI: Review, tick skills and fields
    UI->>API: POST /resume/parse/apply
    API->>DB: add skills (source=resume), fill chosen fields
    API-->>UI: updated profile
    UI->>UI: applyServerProfile() — context in sync
```

### 6. Skill assessment attempt states

```mermaid
stateDiagram-v2
    [*] --> in_progress: POST /assessments/start<br/>5 questions drawn, options shuffled
    in_progress --> in_progress: start again = resume same draw
    in_progress --> passed: submit, score ≥ 70%
    in_progress --> failed: submit, score < 70%
    in_progress --> expired: deadline + 30s grace
    passed --> [*]: VerifiedSkill badge<br/>(Advanced at 100%, valid 2 years)
    failed --> cooldown: 24h
    expired --> cooldown: 24h
    cooldown --> in_progress: retake
```

### 7. Application pipeline stages

```mermaid
stateDiagram-v2
    [*] --> applied
    applied --> screening
    applied --> shortlist
    screening --> shortlist
    shortlist --> interview
    shortlist --> offer
    interview --> offer
    offer --> hired
    applied --> rejected
    screening --> rejected
    shortlist --> rejected
    interview --> rejected
    offer --> rejected
    applied --> withdrawn
    screening --> withdrawn
    shortlist --> withdrawn
    interview --> withdrawn
    offer --> withdrawn
    hired --> [*]
    rejected --> [*]
    withdrawn --> [*]
```

Every move appends an `application_events` row, so each application has a full timeline.

### 8. Offer lifecycle

```mermaid
stateDiagram-v2
    [*] --> sent: employer sends<br/>application → offer
    sent --> accepted: candidate accepts<br/>application → hired
    sent --> declined: candidate declines<br/>application → withdrawn
    sent --> withdrawn: employer withdraws
    sent --> expired: reply-by date passes
    accepted --> [*]
    declined --> [*]
    withdrawn --> [*]
    expired --> [*]
```

Only one open (`sent`) offer may exist per application; both parties are notified on every change.

### 9. End-to-end hiring flow

```mermaid
sequenceDiagram
    actor C as Candidate
    actor R as Employer reviewer
    participant BW as BrighterWorks API

    C->>BW: Import resume → skills profile
    C->>BW: Pass assessments → verified badges
    C->>BW: Apply to placement / job
    R->>BW: Open applicant → Evaluation & offer
    BW-->>R: Profile, match score, verified badges
    R->>BW: PUT scorecard (ratings + recommendation)
    BW-->>R: Team summary & verdict
    R->>BW: Add to talent pool (optional)
    R->>BW: POST offer
    BW-->>C: Notification: offer received
    C->>BW: Accept or decline
    BW-->>R: Notification: answer + note
    BW->>BW: Pipeline → hired / withdrawn, timeline event
```

### 10. Candidate visibility rule

```mermaid
flowchart TD
    Q{"Employer asks for candidate X<br/>(badges, pool, summary)"}
    Q --> A{"X applied to one of<br/>the org's postings?"}
    A -- yes --> OK["Visible"]
    A -- no --> B{"X opted into<br/>talent search?"}
    B -- yes --> OK
    B -- no --> C{"X is in one of<br/>the org's pools?"}
    C -- yes --> OK
    C -- no --> D{"X was referred<br/>to the org?"}
    D -- yes --> OK
    D -- no --> NO["404 Candidate not found"]
```

Implemented once in `app/application/talent_access.py` and reused by every employer tool.

### 11. Data model (ER)

```mermaid
erDiagram
    USERS ||--o| STUDENT_PROFILES : has
    USERS ||--o| RESUMES : uploads
    USERS ||--o| RESUME_PARSES : "parsed into"
    USERS ||--o{ ASSESSMENT_ATTEMPTS : sits
    USERS ||--o{ VERIFIED_SKILLS : earns
    ORGANISATIONS ||--o{ PLACEMENTS : posts
    ORGANISATIONS ||--o{ JOBS : posts
    ORGANISATIONS ||--o| ORG_BRANDING : "presents as"
    ORGANISATIONS ||--o{ TALENT_POOLS : keeps
    ORGANISATIONS ||--o{ REFERRALS : receives
    ORGANISATIONS ||--o{ OFFERS : sends
    PLACEMENTS ||--o{ APPLICATIONS : receives
    JOBS ||--o{ JOB_APPLICATIONS : receives
    USERS ||--o{ APPLICATIONS : submits
    USERS ||--o{ JOB_APPLICATIONS : submits
    APPLICATIONS ||--o{ SCORECARDS : "evaluated by"
    APPLICATIONS ||--o{ OFFERS : "may get"
    APPLICATIONS ||--o{ APPLICATION_EVENTS : timeline
    TALENT_POOLS ||--o{ TALENT_POOL_MEMBERS : contains
    USERS ||--o{ TALENT_POOL_MEMBERS : "saved as"

    USERS {
        string id PK
        string email
        string role "student|jobseeker|employer|admin"
        string org_id
    }
    STUDENT_PROFILES {
        string user_id PK
        string course
        float cgpa
        json skills
        json skills_confidence
        json skills_source "manual|resume|assessment"
    }
    RESUME_PARSES {
        string user_id PK
        string kind "pdf|docx|txt"
        json result
        string applied_at
    }
    ASSESSMENT_ATTEMPTS {
        string id PK
        string user_id FK
        string skill
        json question_ids
        json option_order
        string status
        int score
    }
    VERIFIED_SKILLS {
        string id PK
        string user_id FK
        string skill
        int score
        string level "Verified|Advanced"
        string expires_at
    }
    SCORECARDS {
        string id PK
        string application_id
        string reviewer_id
        json ratings
        float overall
        string recommendation
    }
    OFFERS {
        string id PK
        string application_id
        string candidate_id
        string compensation
        string expires_at
        string status
    }
    TALENT_POOLS {
        string id PK
        string org_id FK
        string name
    }
    TALENT_POOL_MEMBERS {
        string id PK
        string pool_id FK
        string candidate_id
        string source
    }
    REFERRALS {
        string id PK
        string org_id
        string candidate_email
        string candidate_id
        string status
    }
    ORG_BRANDING {
        string org_id PK
        string tagline
        string accent_color
        json values
        json perks
        json hiring_process
    }
```

---

## Data Flow

### Authentication Flow

```
┌─────────┐     POST /api/auth/login      ┌─────────┐     Bearer Token      ┌─────────┐
│ Browser │ ─────────────────────────────► │ Backend │ ───────────────────► │ Browser │
│         │ ◄──────────────────────────── │         │ ◄─────────────────── │         │
└─────────┘     {access_token, user}      └─────────┘                      └─────────┘
     │                                                                      │
     │                              GET /api/auth/me                        │
     │ ──────────────────────────────────────────────────────────────────► │
     │ ◄────────────────────────────────────────────────────────────────── │
     │        {id, email, name, role, org_id}                              │
     ▼                                                                      ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              AppContext                                         │
│  - session: User | null                                                        │
│  - role: "student" | "jobseeker" | "employer" | "admin"                       │
│  - portal: "internships" | "jobs"                                              │
│  - dashboard view routing based on role                                        │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### Internship Matching Flow

```
┌─────────┐     POST /api/match      ┌─────────┐     RankedPlacement[]     ┌─────────┐
│ Browser │ ────────────────────────► │ Backend │ ───────────────────────► │ Browser │
│         │ {skills, course, cgpa}    │         │ {placement, match}       │         │
└─────────┘                           └─────────┘                          └─────────┘
                                               │
                                               ▼
                                    ┌─────────────────────────┐
                                    │ MatchingService         │
                                    │ - 60% skill coverage    │
                                    │ - 25% course fit        │
                                    │ - 15% CGPA fit          │
                                    └─────────────────────────┘
```

### Billing Flow (Company Subscription)

```
┌─────────┐     POST /api/billing/subscriptions     ┌─────────┐
│ Browser │ ──────────────────────────────────────► │ Backend │
│         │ {plan, billing_cycle, payment_gateway}  │         │
└─────────┘                                         └────┬────┘
                                                         │
                    ┌───────────────────────────────────┘
                    ▼
           ┌─────────────────────────────────────┐
           │ BillingService (ACID)               │
           │ 1. Lock organisation row            │
           │ 2. Validate plan + gateway          │
           │ 3. Create gateway customer          │
           │ 4. Create gateway subscription      │
           │ 5. Persist local Subscription       │
           │ 6. Create first Invoice             │
           │ 7. Create pending Transaction       │
           │ 8. Attempt payment (if method)      │
           └─────────────────────────────────────┘
                    │
                    ▼
           ┌─────────────────────────────────────┐
           │ Webhook: payment_intent.succeeded   │
           │ - Update Invoice → "paid"           │
           │ - Update Transaction → "succeeded"  │
           │ - Extend Subscription period        │
           └─────────────────────────────────────┘
```

---

## API Reference

### Authentication
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/register` | Create account |
| POST | `/api/auth/login` | Login (uses `username` field) |
| GET | `/api/auth/me` | Current user |
| POST | `/api/auth/change-password` | Change own password (signs out other devices) |
| POST | `/api/auth/forgot-password` | Email a reset link (tells the user to contact the office while email is off) |
| GET | `/api/auth/reset-password/{token}` | Check a reset link |
| POST | `/api/auth/reset-password` | Set a new password with a one-time link |
| POST | `/api/admin/users/{id}/reset-link` | Admin: create a one-time reset link for a user |
| GET/POST | `/api/tracer-studies` | Admin: list / create tracer studies |
| PATCH | `/api/tracer-studies/{id}` | Admin: edit, open (notifies graduates) or close |
| GET | `/api/tracer-studies/{id}/results` | Admin: aggregated results and who has not answered |
| GET | `/api/tracer-studies/{id}/export` | Admin: anonymous CSV |
| POST | `/api/tracer-studies/{id}/remind` | Admin: remind graduates who have not answered |
| GET | `/api/tracer-studies/mine` | Graduate: surveys for me and my answers |
| PUT | `/api/tracer-studies/{id}/response` | Graduate: submit or update answers |

### Public Internships
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/placements` | List with filters |
| GET | `/api/placements/{id}` | Detail |
| GET | `/api/placements/meta` | Filter options |

### Authenticated Student
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET/POST | `/api/saved` | Saved internships |
| POST | `/api/saved/toggle` | Toggle save |
| GET/POST | `/api/applications` | Applications |
| POST | `/api/applications/{id}/withdraw` | Withdraw |
| GET/PUT | `/api/profile` | Profile |
| GET/PUT | `/api/resume` | Resume |
| GET | `/api/documents` | Documents |
| PUT | `/api/documents/{type}` | Upload document |

### Organization (Employer)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/organization/internships` | My internships |
| POST | `/api/organization/internships` | Create internship |

### Admin
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/admin/metrics` | Dashboard KPIs |
| GET | `/api/admin/queue` | Review queue |
| GET | `/api/admin/activity` | Activity feed |
| GET | `/api/admin/documents` | Document verification |
| PATCH | `/api/admin/documents/{id}/verify` | Verify/reject |
| PATCH | `/api/admin/internships/{id}/review` | Approve/reject |

### Billing
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/billing/subscriptions/current` | Current plan |
| POST | `/api/billing/subscriptions` | Create/upgrade |
| PATCH | `/api/billing/subscriptions/current` | Upgrade/downgrade |
| POST | `/api/billing/subscriptions/current/cancel` | Cancel |
| GET | `/api/billing/invoices` | List invoices |
| POST | `/api/billing/invoices/{id}/pay` | Pay invoice |
| GET | `/api/billing/gateways` | Available gateways |

### Webhooks
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/webhooks/stripe` | Stripe events |
| POST | `/api/webhooks/paypal` | PayPal events |
| POST | `/api/webhooks/flutterwave` | Flutterwave events |
| POST | `/api/webhooks/mpesa` | M-Pesa events |
| POST | `/api/webhooks/bank_transfer` | Bank transfer |
| POST | `/api/webhooks/crypto` | Crypto payments |

### Talent suite

**Resume parsing** (students) — text is extracted on our server with the
standard library only (PDF incl. compressed object streams and ToUnicode CMaps,
DOCX, TXT). Skills resolve to the matcher's taxonomy with evidence and
confidence; skills outside the taxonomy are listed but never applied. Applying
only adds, and by default only fills empty profile fields.

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/resume/parse` | Parse an uploaded file (multipart `file`) or the resume on file |
| GET | `/api/resume/parse` | Last persisted parse |
| POST | `/api/resume/parse/apply` | Apply skills/fields (`null` = recommended defaults) |

**Skill assessments** (students, job seekers) — 12 taxonomy skills, 5 questions
drawn per attempt, options shuffled server-side, 10-minute limit, 70% to pass,
24h retake cooldown. A pass creates a verified badge (valid 2 years) shown on
applicant detail and talent search.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/assessments` | Catalogue with the caller's status per skill |
| POST | `/api/assessments/start` | Start or resume an attempt (`{skill}`) |
| POST | `/api/assessments/attempts/{id}/submit` | Grade and return the reviewed result |
| GET | `/api/assessments/badges/me` | Own badges |
| GET | `/api/assessments/badges/{candidate_id}` | Badges for a candidate the employer may see |

**Employer suite** — all scoped to the caller's organisation. Employers only see
candidates who applied, opted into talent search, are in one of their pools, or
were referred to them (`app/application/talent_access.py`).

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET/PUT | `/api/employer/applications/{id}/scorecards[/me]` | Team scorecards + summary / upsert own |
| GET/POST | `/api/employer/offers` | List / send an offer (moves the application to Offer) |
| POST | `/api/employer/offers/{id}/withdraw` | Withdraw an open offer |
| GET | `/api/offers/me` | Candidate's offers |
| POST | `/api/offers/{id}/respond` | Accept (→ Hired) or decline (→ Withdrawn) |
| GET/POST/PATCH/DELETE | `/api/employer/talent-pools[/{id}]` | Manage pools |
| GET/POST/DELETE | `/api/employer/talent-pools/{id}/members[/{candidate_id}]` | Pool members |
| GET/POST/PATCH | `/api/employer/referrals[/{id}]` | Referrals and their status |
| GET/PUT | `/api/employer/branding` | Edit employer brand |
| GET | `/api/organizations/{org_id}/branding` | Public brand (company page, offers) |

**Admin monitoring** — one feed of everything happening on the platform
(sign-ups, applications, pipeline moves, postings, documents, interviews,
offers, scorecards, referrals, talent pools, assessments, resume imports, team
changes, branding, billing and admin actions), assembled from the tables those
features already write, plus a live overview with items needing attention.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/admin/monitor/activity` | Feed; filters `category`, `role`, `org_id`, `q`, `since`, `until`, `limit` |
| GET | `/api/admin/monitor/overview` | Counts by role, stage, offer/referral status, verification, and attention items |

**Organisation membership** — employers invite staff (Employee or Employer
accounts) from Team; the invited person accepts on their dashboard.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/organization/invitations/me` | Pending invitations for the caller |
| POST | `/api/organization/invitations/{id}/accept` · `/decline` | Answer an invitation |
| GET | `/api/organization/membership/me` | The caller's organisation |

New dashboard views: admin **System activity**; employee **Overview** (invitations,
organisation, testimonial status); student **Resume import**, **Skill assessments**, **Offers**;
job seeker **Skill assessments**, **Offers**; employer **Offers**, **Talent pools**,
**Referrals**, **Employer brand**, and an **Evaluation & offer** tab on every
applicant.

---

## Document verification (automatic checks + admin decision)

Every document a student or job seeker uploads is checked automatically the moment it
arrives. The placement office reads the findings next to the file and makes the final
decision — the checks never verify or reject anything on their own.

**Why previews used to say "This page has been blocked by Chrome":** PDFs were shown in a
sandboxed `<iframe>`, and Chrome will not run its PDF viewer inside a sandbox. The review
screen now draws PDF pages itself with PDF.js (`intern/src/components/dashboard/admin/PdfViewer.tsx`),
with scripts and eval disabled, so it works in every browser. The worker file is copied
into `public/` by `npm run pdf-worker`, which runs automatically before `dev` and `build`.

### What is checked

| Check | Flags |
|---|---|
| File integrity | Content is not really the type it claims (renamed file) — critical |
| Readable text | Scanned images / unreadable files go to a human |
| Document type | A certificate uploaded as a national ID, etc. — critical for transcripts and IDs |
| Account holder's name | Owner's name missing from the document |
| University | Profile university not mentioned |
| CGPA | Transcript CGPA differs from the profile — critical |
| Identifiers | NIN, student number, registration number extracted |
| Expiry | Expired IDs — critical |
| PDF metadata | Made/edited with Photoshop, Canva, online PDF editors; modified after creation; several saved revisions; future dates; encryption |
| Duplicates | The same file on another account — critical for the later copy, a warning for the original |
| External registries | NIRA (national IDs) and university records — run when configured |

Result: **Likely valid**, **Needs review** or **Likely invalid**, a 0–100 score and a one-line
summary. The queue lists the riskiest documents first. Clean documents can be verified in
bulk; bulk verification refuses anything marked *likely invalid*. Every decision is written
to the admin action log and shows up in *System activity*.

```mermaid
flowchart LR
    U["Student uploads<br/>PUT /documents/{type}"] --> A["Automatic checks<br/>document_checks.py"]
    A --> P{"Registry provider<br/>configured?"}
    P -- yes --> R["NIRA / university API"] --> S
    P -- no --> S["Report saved<br/>document_checks table"]
    S --> Q["Admin review queue<br/>riskiest first"]
    Q --> V["File (PDF.js) + report<br/>side by side"]
    V --> D{"Admin decides"}
    D -- verify --> OK["Verified · owner notified · logged"]
    D -- reject + reason --> NO["Rejected · owner notified · logged"]
```

### Endpoints (admin only)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/admin/documents/queue?status=&recommendation=&q=` | Queue with owner, verdict, score, summary and counts |
| GET | `/api/admin/documents/{id}/report` | Latest report (runs it if missing or stale) |
| POST | `/api/admin/documents/{id}/report` | Re-run the checks |
| POST | `/api/admin/documents/check-pending` | Check every pending document that has no current report |
| POST | `/api/admin/documents/bulk-decision` | `{document_ids, decision, reason}` — verify or reject many |

### Connecting external verification APIs later

Providers live in `backend/app/application/document_verification.py`. Until configured they
show *"Not connected yet"* in each report. To connect one, set its environment variables:

| Provider | Applies to | Variables |
|---|---|---|
| NIRA national registry | `national_id` | `VERIFY_NIRA_URL`, `VERIFY_NIRA_KEY` |
| University records | `transcript`, `student_id` | `VERIFY_UNIVERSITY_URL`, `VERIFY_UNIVERSITY_KEY` |

The platform POSTs JSON (`Authorization: Bearer <key>`):

```json
{ "document_type": "national_id", "full_name": "Amina Nakato",
  "university": "Makerere University", "identifiers": { "nin": ["CF03012345678A"] } }
```

and expects `{"status": "match" | "mismatch" | "not_found", "detail": "..."}`. A mismatch is a
critical failure; timeouts and errors never block a decision. Any other body (an OCR service
for photographed IDs, a certificate issuer) can be added as another `RegistryProvider`.

---

## Billing safeguards

Rules the billing code enforces (regression tests in `backend/tests/integration/test_billing_loopholes.py`):

| Rule | Why |
|---|---|
| Payments settle locally **only** in the sandbox (`ENVIRONMENT` development/test and Flutterwave not in live mode) | The student "pay invoice" shortcut used the always-succeeding simulator in production, so Student Plus and overage invoices could be paid for free |
| Live invoices are paid on Flutterwave's hosted page and settled only by the signed webhook | Amount **and** currency must match the invoice; Flutterwave callbacks without an amount are refused |
| Paid access ends when the paid period ends (`expired`) | One payment used to keep Pro forever, and "cancel at period end" never took effect |
| Resume never re-activates an unpaid (`past_due`) or ended plan | Cancel → resume turned an unpaid plan into an active one |
| Buying the plan you already have is refused; renewal opens in the last 7 days and continues from the current end date | Avoids double charges and lost paid days |
| Choosing Free while a paid period runs cancels at period end | The paid remainder used to be thrown away |
| Free plan: 3 internships **and** 3 jobs, open or awaiting review | Pending postings were not counted and jobs had no limit |
| Candidates (students, job seekers, alumni): one monthly allowance across internships **and** jobs; Plus plan is *Student Plus* for students and *Career Plus* for job seekers | Job applications skipped the allowance; a paid overage invoice no longer blocks applying |
| Only the organisation's owner or admins can subscribe, pay, cancel or change payment methods; employees see their organisation's plan read-only (Billing page) | Any recruiter or member could |
| Admins can cancel (void) only unpaid invoices, with a reason that is logged and sent to the payer | Money paid against a cancelled invoice is recorded as *Refund due*, and grants nothing |

Live checkout round trip: before redirecting to Flutterwave the app remembers the invoice; back on the
billing page it asks the server (`GET /api/billing/payments/status`) whether the payment landed.

---

## Partners (managed from the admin dashboard)

The partner strip on the home page is data, not code. Admins open **Dashboard → Partners** to add
universities and organisations (name, type, optional https website), edit them, change their order,
hide them temporarily or remove them. Changes appear on the home page immediately and are written to
the admin action log. A new database starts with Makerere University.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/partners?kind=` | Active partners for the public site |
| GET/POST | `/api/admin/partners` | List / add (admin) |
| PATCH/DELETE | `/api/admin/partners/{id}` | Edit, show/hide / remove (admin) |
| POST | `/api/admin/partners/reorder` | Set display order |

---

## Sessions and sign-out

| Behaviour | How |
|---|---|
| Closing the tab or browser signs you out | A normal sign-in is kept in `sessionStorage`; other open tabs of the site receive it over a `BroadcastChannel` |
| "Keep me signed in on this device" (off by default) | Kept in `localStorage` for up to 7 days; never for admins (12-hour cap) |
| Sessions expire | 8 hours, renewed every 20 minutes only while the person is active (`POST /api/auth/refresh`, old token revoked) |
| Inactivity sign-out | 30 minutes without activity in any tab (warning one minute before); not for "keep me signed in" |
| Sign-out is enforced by the server | `POST /api/auth/logout` revokes the token (`revoked_tokens`); a copied token stops working |
| Sign out on all devices | `POST /api/auth/logout-all` refuses every token issued before now (`session_cutoffs`) |
| Sign out in one tab | Every open tab of that browser signs out |

Settings: `ACCESS_TOKEN_TTL_MINUTES` (480), `REMEMBER_TOKEN_TTL_MINUTES` (10080), `ADMIN_MAX_TTL_MINUTES` (720).

---

## AI interviews

Employers interview applicants with AI inside BrighterWorks; the candidate takes the interview in their own dashboard. Groq does the work: it drafts questions, reads them aloud, turns spoken answers into text (Whisper), asks follow-ups and scores the answers.

| Step | What happens |
|---|---|
| Set up (Employer → Applicants → View → **Interview**) | Groq drafts questions and weighted criteria (Must have / Important / Good to have) from the listing and the applicant; the employer edits them and sets the answer-by date and time per answer (1–5 min) |
| Invite | The candidate is notified; the application moves to Screening (or Interview if already shortlisted) |
| Take it (Candidate → **Interviews**) | Microphone check, then each question is read aloud and shown; the candidate answers by speaking or typing. One AI follow-up may be asked when an answer is thin. Each answer is saved straight away, so they can continue later before the deadline |
| Signals | Leaving the tab, window losing focus and pasting are counted and shown to the employer — never used to reject automatically |
| Report (Applicant → **Interviews** → View report) | Overall score (weighted), each criterion scored 1–10 with a quote as evidence, strengths, gaps, summary, recommendation, the full transcript and replayable recordings. "AI suggests — you decide" |
| Without Groq | Questions are drafted from the listing, follow-ups use a simple rule, answers must be typed, and scoring waits until **Score now** works |

The **Interviews** page also lists interviews with a person (date, mode, place, **Add to calendar**). Interviews are in English.

Settings: `GROQ_API_KEY`, `GROQ_MODEL` (questions/scoring), `GROQ_STT_MODEL` (default `whisper-large-v3-turbo`), `GROQ_TTS_MODEL` (default `canopylabs/orpheus-v1-english`), `GROQ_TTS_VOICE` (default `hannah`). If Groq's voice isn't available, the browser's own voice reads the questions.

Tables: new columns on `interviews`, plus `interview_answers` and `speech_cache` (SQL in `backend/sql/2026-12-14_ai_interviews.sql`).

## Career guidance

Students and graduates open **Career guidance**: career paths for their course first, then the rest. Each guide shows:

- the skills the path needs, which ones they already have, and how much is covered
- typical first jobs, sectors, and step-by-step advice from first year to after graduating
- open placements (and, for graduates, jobs) that use those skills or accept those courses
- learning resources for the skills they are missing
- from tracer studies, when at least 3 graduates of those courses answered: % working and the main sectors

The placement office edits guides under **Admin → Career guides** (add, edit, hide, delete; lists are one item per line). Ten starter guides are added once when the table is empty. Table: `career_paths` (SQL in `backend/sql/2026-12-14_career_paths.sql`).

## Run analytics

**Admin → Run analytics**: pick a measure, how to break it down and filters (dates, course, organisation type, internship/job, tracer study, poll), run it, and download the table as CSV.

| Measure | Definition | Break down by |
|---|---|---|
| Applications | Number of internship and job applications | status, month, course, organisation, organisation type, internship/job, year of study |
| Acceptance rate | Accepted ÷ (accepted + rejected) | course, organisation, organisation type, internship/job, month, year |
| Placement rate | % of students with at least one accepted internship | course, year, month joined |
| Time to placement | Median days from first application to an accepted one | course, year |
| Listings | Internships and gigs posted | organisation type, organisation, status, month, kind, course |
| Fill rate | Accepted applicants ÷ places offered | organisation type, organisation, kind, course |
| Graduate employment | % of tracer-study respondents working or self-employed (groups under 3 hidden) | course, graduation year, study |
| Poll results | Votes per answer of one poll | answer, group, course |

Definitions live in `backend/app/presentation/routers/insights.py`; no extra tables.

## Polls

The placement office asks one quick question (2–6 answers) from **Admin → Polls**.

- **Audience**: students, graduates and job seekers, employers — any mix — optionally only some courses (for students and graduates)
- **Voting**: the poll appears at the top of each person's dashboard overview (and as a notification if chosen); one vote each, final
- **Results**: live bars, votes per group and turnout for the office; voters see results after voting unless the office hides them
- **Closing**: close or reopen any time, or set a closing date; a poll can be deleted only before anyone votes

Tables: `polls`, `poll_votes` (SQL in `backend/sql/2026-12-14_polls.sql`).

## Approving new posts

New placements and jobs are **not visible** to students or job seekers until the placement office approves them.

- **Admin → Placements → Waiting for approval** lists every new placement *and* job with its details, and **Approve** / **Reject** (a reason is required and shown to the employer). The "posting(s) waiting for review" alert on System activity opens this page.
- The employer gets a notification either way, and every decision is in Action Logs.
- The employer's overview shows posts **live** and **waiting for approval** separately; My placements and My jobs label each post Live / Waiting for approval / Not approved (with the reason).

## Notes

Private, dated notes on a person or an application — e.g. "called 12 Dec, now at MTN, will reply to the survey".

| Where | Who writes / reads |
|---|---|
| Admin → Users → a person | Placement office |
| Admin → Applications → View | Placement office |
| Admin → Tracer studies → results → Not answered yet → Notes | Placement office |
| Employer → Applicants → View | That organisation (only on people who applied to them) |

The person a note is about never sees it. Office notes and employer notes are kept apart. Only the author can edit a note; anyone in the same group can pin it, and the author or an admin can delete it. Table: `notes` (SQL in `backend/sql/2026-12-14_notes.sql`).

## Tracer studies

The placement office surveys graduates on where they are now (**Tracer studies** in the admin dashboard; graduates answer under **Graduate survey**).

| Step | What happens |
|---|---|
| Create | Title, message, optional closing date, graduation years and courses (none ticked = all). Save as a draft or open straight away |
| Open | Every graduate in that group (accounts converted on graduation, or alumni) gets a notification |
| Answer | Current situation, job title, employer, sector, monthly pay band, whether the job relates to the course, months to first job, how much the internship helped (1–5), skills they wish they had learned. Editable until the study closes |
| Results | Response rate, % working, % in jobs related to their course, median months to first job, bars per answer, a table by course, grouped skill gaps |
| Follow-up | List of graduates who have not answered and a **Remind** button (notifies only them, once a day) |
| Export | CSV of answers without names, emails or employer names |

Privacy: answers are never shown next to a name, and course groups with fewer than 3 answers are hidden from the breakdown.

Tables: `tracer_studies`, `tracer_responses` (created automatically on start; `backend/sql/2026-12-14_tracer_studies.sql` creates them by hand).

## Placement requirements

Set by the employer when posting, and by the placement office on **Requirements** (approved listings and those still in review). One set of rules in `app/domain/requirements.py` is used by the forms, the apply check, matching and the startup clean-up.

| Rule | How it is enforced |
|---|---|
| Minimum grade | Chosen from a fixed list (First Class 4.4, CGPA 3.6+, CGPA 3.4+, Second Class Upper 3.3, CGPA 3.0+, Second Class Lower 2.7, CGPA 2.5+). Anything else is refused (422). Checked against the student's CGPA on apply |
| Required documents | Chosen from the upload types: Transcript, Student ID, National ID, Recommendation letter, Portfolio, Testimonial, CV, Writing sample (aliases like "resume" are accepted). A rejected upload does not count |
| Testimonial required | Needs a testimonial upload that is not rejected |
| Eligible courses | Matched ignoring capitals, punctuation, "&" and a degree prefix ("BSc. Design" = "Design"). None ticked = every course |
| Limits | 20 courses (80 characters each), 20 written requirements (200 characters each) |
| Employer edits an approved listing | It goes back to **in review** and leaves the public list until approved again |
| Audit | Every change is in **Action Logs** (`placement_requirements_updated`) with before/after values |
| Applicants after a change | Open applications are re-checked. Anyone who no longer qualifies is flagged on the employer's applicant page and notified; nobody is rejected automatically. The flag clears when they qualify again |
| What students see | The placement page says "You qualify" only when the server would accept the application: same course, grade and document checks, with a list of what is missing and a link to Documents. Their application shows a warning if the requirements changed, which clears once they fix it |
| Older data | On start-up, stored grades and documents are converted to the standard values once and logged as `requirements_cleanup` |

## Account security

| Behaviour | How |
|---|---|
| Sign-in lockout | 5 wrong passwords for one email within 15 minutes locks that email for 15 minutes, doubling on each repeat (max 2 hours). Unknown emails are limited the same way, so the message never reveals whether an account exists |
| Per-address limit | 30 failed sign-ins from one IP in 15 minutes blocks that IP for the same period (`429` with `Retry-After`) |
| Change password | Dashboard sidebar → **Change password**. Needs the current password; the browser stays signed in, every other device is signed out |
| Password rules | At least 8 characters, not only numbers, not a common password, not containing the email name |
| Forgotten password (no email service) | "Forgot password?" on the sign-in page tells the person to contact the placement office. The admin opens the user → **Password reset link**, and sends the link by WhatsApp, SMS or in person |
| Reset links | One use, 24 hours, only the SHA-256 hash is stored; a new link cancels older ones; using it lifts any lockout and signs out every device. Not available for admin accounts. Each link is written to the action log |
| Email later | When `SMTP_*` settings are filled in, "Forgot password?" emails the link automatically instead |
| Closed listings | Internships and jobs past their closing date disappear from public and student lists (no closing date = always open) |

Every pull request to `main`/`develop` runs the backend tests and the frontend type-check and build (`.github/workflows/ci.yml`). To block merging on failure, turn on branch protection for `main` and require the **CI** checks.

---

## Deployment

### Backend (Render/Railway/Fly.io)

```bash
cd backend
cp .env.example .env
# Set: DATABASE_URL=postgresql://..., SECRET_KEY=long-random-string
docker build -t brighterworks-api .
docker run --env-file .env -p 8000:8000 brighterworks-api
```

### Frontend (GitHub Pages)

```bash
cd intern
# Set NEXT_PUBLIC_API_BASE_URL in .env.local or CI secrets
npm run build
npm run export  # outputs to /out for GitHub Pages
```

### Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `DATABASE_URL` | Yes | Neon/PostgreSQL connection string |
| `CHAT_STORAGE_BUCKET` | For chat files | S3-compatible bucket for encrypted chat attachments (e.g. Cloudflare R2). Without it files go to a local folder and are lost on redeploys |
| `CHAT_STORAGE_ENDPOINT` | With a bucket | e.g. `https://<account>.r2.cloudflarestorage.com` (leave empty for AWS S3) |
| `CHAT_STORAGE_ACCESS_KEY` / `CHAT_STORAGE_SECRET_KEY` | With a bucket | Bucket API token |
| `CHAT_FILES_KEY` | Optional | 32-byte base64 key that wraps every file's key; defaults to one derived from `SECRET_KEY` |
| `SECRET_KEY` | Yes | JWT signing key (32+ chars) |
| `NEXT_PUBLIC_API_BASE_URL` | Frontend | Backend URL (e.g. `https://api.example.com/api`) |
| `ENVIRONMENT` | **Yes in production** | `production` / `test` / `development`. Must be `production` on the live server: in `development`/`test` payments settle locally against simulated gateways (sandbox). |
| `VERIFY_NIRA_URL` / `VERIFY_NIRA_KEY` | Optional | National ID registry for automatic document checks |
| `VERIFY_UNIVERSITY_URL` / `VERIFY_UNIVERSITY_KEY` | Optional | University records API for transcripts and student IDs |

### Current Deployed URLs
- **Backend**: `https://global-inetrnship.onrender.com`
- **Frontend**: GitHub Pages (configured to use backend above)

---

## Payment Gateways (Mock Implementations)

| Gateway | ID | Currencies | Region |
|---------|-----|------------|--------|
| Stripe | `stripe` | USD, EUR, GBP, UGX, KES | Global |
| PayPal | `paypal` | USD, EUR, GBP | Global |
| Flutterwave | `flutterwave` | USD, UGX, KES, NGN, GHS, ZAR | Africa |
| M-Pesa | `mpesa` | KES, USD | Kenya |
| Bank Transfer | `bank_transfer` | USD, UGX, EUR, KES | Global |
| Crypto | `crypto` | USDC, USDT, USD | Global |

All gateways implement the `PaymentGateway` port with mock implementations for development.

---

## Testing

```bash
# Backend tests
cd backend
python -m pytest tests/ -v

# Frontend type check
cd intern
npm run build
```

### Test Coverage
- **Backend**: 395 tests passing (unit + integration), incl. `test_posting_review.py`, `test_ai_interviews.py`, `test_career_paths.py`, `test_insights.py`, `test_polls.py`, `test_notes.py`, `test_tracer_studies.py`, `test_requirements_rules.py`, `test_account_security.py`, `test_sessions_api.py`, `test_partners_api.py`, `test_candidate_billing.py`, `test_jobseeker_apply.py`, `test_billing_loopholes.py`, `test_document_checks.py`, `test_document_review_api.py`, `test_resume_extraction.py`, `test_talent_suite_api.py`, `test_security_hardening_api.py` and `test_oversight_api.py`
- **Frontend**: TypeScript compilation + production build

---

## Security

- **Authentication**: JWT Bearer tokens, 24h expiry
- **Passwords**: bcrypt hashing (never logged or exposed)
- **Authorization**: Role-based + organization-scoped
- **CORS**: Restricted to frontend origin in production
- **Secrets**: Never committed, loaded from `.env`
- **Database**: Neon/PostgreSQL with connection pooling
- **Suspension**: a suspended account cannot log in, and tokens it already holds stop working immediately (403)
- **Admin guard rails**: admins cannot suspend, delete or demote themselves, or remove the last active admin
- **Organisation scope**: billing endpoints act only on the caller's own organisation (admins excepted)
- **Uploads**: file content must match its declared type (PDF/DOCX/DOC/JPG/PNG signatures); filenames are sanitised
- **Exports**: CSV cells that start with `= + - @` are neutralised against spreadsheet formula injection
- **Applying**: only candidate accounts apply; never to your own organisation, unapproved or closed postings
- **Suspended organisations**: cannot post, send offers, refer, brand or build pools
- **Pipeline integrity**: eligibility needs a course and CGPA; re-applying after withdrawal is re-checked and billed; hiring cannot exceed placement slots; closing an application withdraws its open offer

---

## License

Proprietary - BrighterWorks Platform

---

## Project Structure Summary

```
BrighterWorks/
├── IMPLEMENTATION.md        # Detailed implementation plan & progress
├── README.md                # This file
├── backend/                 # FastAPI application
│   ├── app/
│   ├── tests/
│   ├── Dockerfile
│   ├── docker-compose.yml
│   └── requirements.txt
└── intern/                  # Next.js 14 + React 18 frontend
    ├── src/
    │   ├── app/
    │   ├── components/
    │   ├── context/
    │   ├── lib/
    │   ├── types/
    │   └── data/
    ├── public/
    ├── package.json
    └── next.config.js
```