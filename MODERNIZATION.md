# BrighterWorks — Modernisation Review

**Purpose.** Compare BrighterWorks with the platforms it will be judged against internationally, name the concrete gaps, and sequence the work so each release is useful on its own.

**Method.** Read the current codebase (routers, ORM, dashboards, tests), the IEEE report, and the design handoff. Benchmarked against public product documentation and current practice for:

| Reference | Why it is relevant |
|---|---|
| **Handshake** | The closest analogue: university career services, employer approval, events, outcomes reporting. |
| **Symplicity / 12twenty / GradLeaders** | Career-services management: internships for credit, approvals, surveys, cohort reporting. |
| **Greenhouse / Lever / Workable** | Modern applicant tracking: pipelines, scorecards, scheduling, sequences, talent pools. |
| **LinkedIn** | Profile import, skill badges, alerts, recruiter search, "open to work", easy apply. |
| **Wellfound** | Transparent compensation, one-click apply, founder/employer messaging. |
| **Upwork / Fiverr** | Identity verification, ratings, contracts, escrow, dispute handling. |
| **Workday / SuccessFactors** | Competency frameworks, learning, compliance, enterprise analytics. |

---

## 1. Where BrighterWorks stands today

**Real strengths** (unusually strong for a university project):

- Two portals (internships + jobs) on shared identity, organisations, billing, and chat.
- Server-side entitlement and invoice pricing; signed, idempotent webhooks.
- Explainable skills matching with matched/missing skills and fit flags.
- AI profile enrichment and skill intake on Groq, with an honest keyword fallback.
- Document upload with verification states, application packs, admin queue, audit log, CSV exports.
- 247 automated tests and a fast report path.

**The honest gaps** — the product is a strong *records system* but not yet a *marketplace* or an *ATS*:

- No notification layer at all (no email, SMS, push, or in-app centre). FR-21 is still "Could".
- Applications are lists, not pipelines; no stages, scorecards, scheduling, or offers.
- Matching is a transparent linear score; the semantic/advanced engine exists but is not wired into the live `/match` route.
- No employer branding pages, talent pools, saved searches, or alerts.
- No events, career fairs, appointments, mentorship, or alumni network.
- No SSO or SIS integration, which is the first question every university asks.
- No internship-for-credit workflow (learning agreement, timesheets, supervisor evaluation).
- No mobile app/PWA, no localisation, no formal accessibility audit.
- No public API, webhooks, or embeddable widget for partners.
- Analytics are operational counts, not outcomes (placement rate, time-to-hire, salary).

---

## 2. Gap matrix

Scoring: **Impact** on international competitiveness (1–5), **Effort** in engineering weeks for this codebase (S ≤ 1, M ≈ 2–3, L ≈ 4–6, XL > 6).

### A. Student and graduate experience

| Gap | Best-in-class reference | Impact | Effort | Notes for this codebase |
|---|---|---|---|---|
| Profile import from LinkedIn/PDF; resume parsing | LinkedIn, Handshake | 5 | M | Add parser endpoint; pre-fill `StudentProfileORM`; keep manual edit. |
| Verified skill badges / assessments | LinkedIn, Upwork | 5 | M | Short quizzes per taxonomy skill; store result on profile; show on match card. |
| Saved searches + alerts (email/push) | LinkedIn, Indeed | 5 | S | Needs notification layer first. |
| Application tracker with transparent stages | Greenhouse, LinkedIn | 5 | M | Reuse `ApplicationORM.status`; expose timeline events. |
| AI career copilot: CV, cover letter, interview prep | LinkedIn, Teal, Handshake | 5 | M | Extend existing Groq service; prompt library + guardrails + cost cap. |
| Salary and outcome insights | Handshake, Wellfound | 4 | M | Aggregate from placements/applications; show ranges only with n ≥ threshold. |
| Events, career fairs, employer sessions | Handshake | 4 | M | New `EventORM` + RSVP; calendar export. |
| Advisor appointments booking | Handshake, Symplicity | 4 | M | Slot model + calendar sync; links to existing advisor module. |
| Learning paths tied to missing skills | Workday, LinkedIn Learning | 4 | S | `LearningResourceORM` already exists; map skill → resource. |
| Mentorship / alumni network | LinkedIn, Handshake | 3 | L | Opt-in directory, request/accept, moderation. |
| Portfolio / project showcase | Wellfound, GitHub | 3 | M | Profile sections + file/link attachments. |

### B. Employer experience

| Gap | Reference | Impact | Effort | Notes |
|---|---|---|---|---|
| Kanban pipeline with configurable stages | Greenhouse, Lever | 5 | M | Add `ApplicationStageORM` + transition API; keep status for compatibility. |
| Structured scorecards and notes | Greenhouse, Lever | 5 | M | Per-interviewer rubric; aggregate; audit trail. |
| Interview scheduling + calendar sync | Greenhouse, Lever | 5 | M | Google/Outlook OAuth; ICS fallback. |
| Email templates and sequences | Lever, Workable | 5 | M | Template table + send via provider; log on application. |
| Talent pools / CRM and boolean search | LinkedIn Recruiter, Lever | 4 | L | Saved candidate segments; search index. |
| Branded employer pages | LinkedIn, Wellfound | 4 | M | Public org profile, media, open roles, reviews. |
| Offer management and e-signature | Workday, Greenhouse | 4 | L | PDF generation + signature provider. |
| Referrals | LinkedIn, Greenhouse | 3 | M | Referral links, attribution, reward tracking. |
| Bulk actions and CSV import/export | All | 4 | S | Extends existing export routes. |
| AI job-description writer and candidate summaries | LinkedIn, Workable | 4 | S | Reuse Groq; bias checks on generated text. |

### C. University / placement office

| Gap | Reference | Impact | Effort | Notes |
|---|---|---|---|---|
| SSO (SAML/OIDC) with university IdP | Handshake, Symplicity | 5 | M | Entra/Google/Shibboleth; map to `UserORM`. |
| SIS / student registry sync | Symplicity, 12twenty | 5 | L | CSV first, then Ellucian Banner/PeopleSoft adapters. |
| Internship-for-credit workflow | Symplicity, Handshake | 5 | L | Learning agreement, timesheets, supervisor evaluation, credit approval. |
| Graduate outcomes / First Destination Survey | Handshake | 5 | M | Survey model + cohort report. |
| Employer accreditation and MoUs | Handshake | 4 | M | Verification documents, expiry, review notes. |
| Cohort matching and bulk placement | Symplicity | 4 | M | Rank students per opportunity; office-side. |
| Accreditation and compliance reporting | 12twenty | 4 | M | Saved report definitions + scheduled export. |
| Site visits and risk/safeguarding checks | Symplicity | 3 | M | Visit log, checklist, attachments. |
| Apprenticeship / work-based learning variants | Handshake | 3 | M | Opportunity type extension. |

### D. Matching and AI

| Gap | Impact | Effort | Notes |
|---|---|---|---|
| Wire semantic matching into live `/match` | 5 | M | `app/ai/advanced_matching.py` already exists; add feature flag + explanation. |
| Learning-to-rank from application/hire outcomes | 4 | L | Needs event data; start logging signals now. |
| Embedding store and backfill | 4 | M | pgvector; batch jobs. |
| AI guardrails, evaluation set, cost limits | 4 | S | Prompt versioning, red-team tests, per-user quotas. |
| Bias monitoring on ranking and JD generation | 4 | M | Slice metrics by gender/region/institution. |
| RAG assistant over policies and placement rules | 3 | M | Ground answers with citations. |

### E. Trust, safety, and compliance

| Gap | Impact | Effort | Notes |
|---|---|---|---|
| Student identity verification (institutional email/ID) | 5 | M | Domain allow-list + document check. |
| Employer verification (registration, domain, references) | 5 | M | Verification states + evidence upload. |
| Scam and duplicate-posting detection | 5 | M | Rules + embeddings + manual review queue. |
| Ratings and reviews with moderation | 4 | L | Two-sided, verified-participation only. |
| GDPR/DPPA consent, export, deletion | 5 | M | Consent records, data-subject endpoints. |
| Audit trail for every privileged action | 4 | S | Extend `AdminActionLogORM`. |
| Security headers, secrets, dependency scanning | 4 | S | CI checks. |

### F. Integrations and platform

| Gap | Impact | Effort | Notes |
|---|---|---|---|
| Email provider (transactional + digests) | 5 | S | Resend/SES; templates; bounce handling. |
| Push (web push/FCM) and SMS/WhatsApp | 5 | M | Start with web push; SMS for deadlines. |
| Public REST API + signed webhooks | 5 | M | Versioned `/api/v1`, API keys, retries. |
| Embeddable jobs widget / white-label | 4 | L | Script embed + theme tokens. |
| Calendar, video, Slack/Teams | 4 | M | OAuth apps; ICS fallback first. |
| Multi-currency and mobile money | 5 | M | Flutterwave already present; add MTN/Airtel. |
| Tax/VAT and dunning | 4 | M | Invoice line items, reminders, grace periods. |

### G. Experience, access, and reach

| Gap | Impact | Effort | Notes |
|---|---|---|---|
| Notification centre + preferences | 5 | S | Unblocks alerts, stages, billing. |
| PWA with offline catalogue | 4 | M | Next.js PWA; cache public listings. |
| WCAG 2.2 AA audit and fixes | 5 | M | Keyboard, focus, contrast, screen reader, reduced motion. |
| Localisation (EN, LG, SW, FR) | 4 | M | `next-intl`; externalise strings. |
| Low-bandwidth mode | 4 | S | Responsive images, skeleton states, payload budgets. |
| Native mobile apps | 3 | XL | PWA first; native only with demand. |

### H. Analytics and operations

| Gap | Impact | Effort | Notes |
|---|---|---|---|
| Event tracking and funnel analytics | 5 | M | One event schema; warehouse-ready. |
| Outcome metrics (placement rate, time-to-hire, salary) | 5 | M | Definitions doc + dashboards. |
| Scheduled reports and benchmarking | 4 | M | Report definitions + email delivery. |
| Observability (Sentry, OpenTelemetry, uptime) | 4 | S | Errors, traces, alerting. |
| Background jobs and caching (Redis/Arq) | 4 | M | Emails, embeddings, reports, digests. |
| CI/CD, staging, feature flags, backups | 4 | M | Already partly present in compose files. |

---

## 3. What actually wins the international market

The features above are not equal. For a platform entering from Uganda, four things decide whether a university or employer takes it seriously:

1. **It must plug into their systems.** SSO and SIS/CSV import come before any AI feature. Without them, the office re-types data and will not adopt.
2. **It must run the whole cycle, not just the posting.** Pipeline stages, scheduling, offers, and internship-for-credit turn a listings board into infrastructure.
3. **It must reach people where they are.** Email digests, web push, SMS/WhatsApp, and a fast low-bandwidth PWA. A dashboard nobody is notified about is a graveyard.
4. **It must be trustworthy.** Verified students, verified employers, moderated reviews, and a visible audit trail. International partners will ask about data protection before they ask about matching.

AI is a differentiator, but only after those four. The existing Groq work is an advantage; it should be sharpened, not expanded blindly.

---

## 4. Recommended roadmap

Each phase is shippable, testable, and does not require the next phase.

### Phase 1 — Make it a real marketplace (6–8 weeks)

| Item | Why now | Effort |
|---|---|---|
| Notification centre + email provider + preferences | Unblocks every other feature; fixes FR-21 | S |
| Saved searches and alerts | Retention; table stakes | S |
| Application pipeline stages + timeline | Converts lists into an ATS | M |
| Interview scheduling with ICS, then Google/Outlook | Removes the biggest employer friction | M |
| Email templates and bulk actions | Employer efficiency | M |
| Profile import (LinkedIn/PDF) + resume parsing | Faster onboarding | M |
| Skill assessments and verified badges | Trust + differentiation | M |
| Public API keys + signed webhooks (v1) | Partner and integration story | M |
| PWA + WCAG 2.2 AA fixes | Reach and procurement requirements | M |

**Exit test:** an employer can move a candidate from applied → shortlisted → interview → offer without leaving the product, and every change emails the candidate.

### Phase 2 — Make it a university system (6–8 weeks)

| Item | Why now | Effort |
|---|---|---|
| SSO (SAML/OIDC) | Procurement blocker | M |
| SIS/registry import (CSV, then Banner/PeopleSoft) | Removes double entry | L |
| Internship-for-credit workflow | The reason placement offices exist | L |
| Graduate outcomes survey + cohort reports | Accreditation and rankings | M |
| Employer accreditation / MoU tracking | Risk control | M |
| Events and career fairs with RSVP | Handshake parity | M |
| Cohort matching and bulk placement | Office productivity | M |
| Scheduled compliance reports | Retention at the institution | M |

**Exit test:** a placement office can onboard a cohort, run a fair, place students for credit, and export an accreditation report without spreadsheets.

### Phase 3 — Make it intelligent and trusted (6–10 weeks)

| Item | Why now | Effort |
|---|---|---|
| Semantic matching live behind a flag | Uses the engine already written | M |
| Outcome-based re-ranking + event logging | Compounding advantage | L |
| AI copilot for CV, cover letter, interview prep | Visible student value | M |
| AI job-description writer + candidate summaries | Employer value | S |
| Identity/employer verification + scam detection | Trust at scale | M |
| Ratings and reviews with moderation | Marketplace liquidity | L |
| Analytics: funnel, placement rate, time-to-hire, salary | Proves impact | M |
| Observability, background jobs, caching | Reliability | M |

**Exit test:** matching explains itself, outcomes improve measurably, and a bad actor is caught before a student is harmed.

### Phase 4 — Scale and extend (ongoing)

Multi-currency/mobile money everywhere · tax and dunning · white-label and embeddable widget · talent pools/CRM · referrals · mentorship/alumni · offer e-signature · data warehouse and benchmarking · native apps only if PWA demand justifies it.

---

## 5. Concrete first moves in this repository

Small, high-leverage changes that fit the current architecture:

1. **Notification layer** — new `NotificationORM` + `notifications` router; emit on application stage change, document verification, invoice paid, deadline; email via one provider adapter; in-app bell in `DashboardShell`. Add to `AdminActionLogORM` pattern for auditability.
2. **Pipeline** — extend `ApplicationORM` with `stage` and a `ApplicationEventORM` timeline; add `/applications/{id}/transition` with allowed-transition rules; render as columns in `EmployerApplicants.tsx`.
3. **Scheduling** — `InterviewORM` already exists; add slot proposal, ICS generation, and a calendar OAuth adapter behind an interface.
4. **Saved searches** — reuse `SavedORM`/`SavedJobORM`; add `SavedSearchORM` with filter JSON and a digest job.
5. **Semantic match** — call `AdvancedMatchingEngine` from `MatchingService` behind `settings.semantic_matching`; keep the linear explanation as the fallback and show the reason.
6. **Events** — `EventORM` + RSVP; public page and dashboard card; ICS export.
7. **Verification** — states on `OrganisationORM` and student profile; evidence upload; admin review queue beside the existing document queue.
8. **Analytics events** — a single `track()` helper writing `AnalyticsEventORM`; define the ten events that matter (view, save, apply, stage change, interview, offer, hire, verify, pay, search).

---

## 6. What not to do yet

- **Do not build a native mobile app.** Ship the PWA and measure. Native is an XL cost with no unique capability here.
- **Do not replace the transparent matcher with a black box.** Add semantics, keep the explanation, and only re-rank once outcome data exists.
- **Do not add a social feed.** BrighterWorks is a placement system; a feed adds moderation cost without helping placement.
- **Do not chase enterprise HR features** (payroll, benefits, performance reviews). Integrate with Workday/SAP, do not become them.
- **Do not expand AI surface area before guardrails, quotas, and an evaluation set exist.**

---

## 7. Measures of success

| Area | Baseline | 12-month target |
|---|---|---|
| Time to shortlist | manual | < 48 hours |
| Application completion | unknown | track and raise 20% |
| Notification delivery | none | 99% within 5 minutes |
| Placement rate reporting | ad hoc | automated per cohort |
| Accessibility | partial | WCAG 2.2 AA |
| p95 catalogue latency | ~1.4 s report path; measure catalogue | < 500 ms |
| Employer repeat use | unknown | 60% post first hire |
| Verified employers | manual | 100% of active postings |

---

*This document is a recommendation, not a commitment. Each phase should be confirmed against a real pilot user before build.*
