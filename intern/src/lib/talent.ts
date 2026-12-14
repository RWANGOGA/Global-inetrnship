// Talent suite client: resume parsing, skill assessments, offers, and the
// employer hiring tools (scorecards, talent pools, referrals, branding).
//
// Kept beside api.ts rather than inside it (that file is already ~3,000 lines).
// Same conventions: the backend's snake_case DTOs are returned as-is and the
// typed ApiError carries the server's message so screens can show it verbatim.
import { API_BASE, ApiError, getToken } from "./api";

function headers(json = true): Record<string, string> {
  const token = getToken();
  return {
    Accept: "application/json",
    ...(json ? { "Content-Type": "application/json" } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: headers(!isForm && body !== undefined),
    body: body === undefined ? undefined : isForm ? (body as FormData) : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail: any = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data && data.detail !== undefined) {
        detail = Array.isArray(data.detail)
          ? data.detail.map((d: any) => String(d.msg || "").replace(/^Value error, /, "")).join(" ")
          : data.detail;
      }
    } catch {
      /* keep the status-derived message */
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** Human message for any thrown value (string details and {message} objects). */
export function errorText(error: unknown, fallback = "Something went wrong. Please try again."): string {
  if (error instanceof ApiError) {
    const d: any = error.detail;
    if (typeof d === "string" && d) return d;
    if (d && typeof d === "object" && d.message) return d.message;
  }
  return error instanceof Error && error.message ? error.message : fallback;
}

// ---- Resume parsing ---------------------------------------------------------

export type Confidence = "high" | "medium" | "low";

export interface ParsedSkill {
  name: string;
  category: string;
  level: number;
  confidence: Confidence;
  sections: string[];
  evidence: string;
  selected: boolean;
  owned: boolean;
}

export interface ParsedExperience {
  title: string;
  organisation: string;
  period: string;
  months: number;
  current: boolean;
  highlights: string[];
}

export interface ParsedEducation {
  institution: string;
  qualification: string;
  course: string;
  period: string;
  grade: string;
}

export interface ResumeParseResult {
  contact: {
    name: string;
    email: string;
    phone: string;
    location: string;
    links: { linkedin: string; github: string; portfolio: string; other: string[] };
  };
  summary: string;
  education: ParsedEducation[];
  experience: ParsedExperience[];
  projects: { name: string; description: string; skills: string[] }[];
  certifications: string[];
  languages: string[];
  skills: ParsedSkill[];
  other_skills: string[];
  profile_suggestion: {
    course: string;
    university: string;
    year: string;
    cgpa: number | null;
    cgpa_scale: number | null;
  };
  total_experience_months: number;
  sections_found: string[];
  quality: { score: number; passed: string[]; tips: string[] };
}

export interface ProfileSnapshot {
  user_id: string;
  course: string;
  year: string;
  cgpa: number;
  university: string;
  skills: string[];
  talent_search_opt_in: boolean;
  skills_confidence: Record<string, number>;
  skills_source: Record<string, string>;
}

export interface ResumeParse {
  filename: string;
  kind: "pdf" | "docx" | "txt";
  page_count: number;
  char_count: number;
  parsed_at: string;
  applied_at: string | null;
  applied: { skills?: string[]; fields?: string[] };
  result: ResumeParseResult;
  profile: ProfileSnapshot;
}

export type ProfileField = "course" | "university" | "year" | "cgpa";

export interface ApplyResumeResult {
  profile: ProfileSnapshot;
  added_skills: string[];
  updated_fields: ProfileField[];
  skipped_fields: ProfileField[];
}

export async function fetchResumeParse(): Promise<ResumeParse | null> {
  try {
    return await request<ResumeParse>("GET", "/resume/parse");
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

export function parseResume(file?: File): Promise<ResumeParse> {
  const body = new FormData();
  if (file) body.append("file", file);
  return request<ResumeParse>("POST", "/resume/parse", body);
}

export function applyResume(selection: { skills?: string[] | null; fields?: ProfileField[] | null }): Promise<ApplyResumeResult> {
  return request<ApplyResumeResult>("POST", "/resume/parse/apply", {
    skills: selection.skills ?? null,
    fields: selection.fields ?? null,
  });
}

// ---- Assessments -------------------------------------------------------------

export interface VerifiedSkill {
  skill: string;
  score: number;
  level: string;
  verified_at: string;
  expires_at?: string;
}

export type AssessmentStatus = "not_started" | "in_progress" | "passed" | "failed" | "cooldown";

export interface AssessmentItem {
  skill: string;
  category: string;
  about: string;
  questions: number;
  time_limit_seconds: number;
  pass_mark: number;
  status: AssessmentStatus;
  best_score: number | null;
  attempts: number;
  badge: VerifiedSkill | null;
  retry_at: string | null;
  attempt_id: string | null;
  on_profile: boolean;
}

export interface AssessmentCatalogue {
  pass_mark: number;
  questions_per_attempt: number;
  time_limit_seconds: number;
  retry_cooldown_hours: number;
  items: AssessmentItem[];
}

export interface AssessmentAttempt {
  id: string;
  skill: string;
  status: string;
  started_at: string;
  expires_at: string;
  time_limit_seconds: number;
  questions: { id: string; prompt: string; code: string; options: string[] }[];
  answers: Record<string, number>;
}

export interface AssessmentResult {
  id: string;
  skill: string;
  status: "passed" | "failed" | "expired";
  score: number;
  correct: number;
  total: number;
  pass_mark: number;
  passed: boolean;
  submitted_at: string | null;
  retry_at: string | null;
  badge: VerifiedSkill | null;
  review: {
    id: string;
    prompt: string;
    code: string;
    options: string[];
    chosen: number | null;
    correct_option: number;
    is_correct: boolean;
    explanation: string;
  }[];
}

export const fetchAssessments = () => request<AssessmentCatalogue>("GET", "/assessments");
export const startAssessment = (skill: string) => request<AssessmentAttempt>("POST", "/assessments/start", { skill });
export const submitAssessment = (attemptId: string, answers: Record<string, number>) =>
  request<AssessmentResult>("POST", `/assessments/attempts/${attemptId}/submit`, { answers });
export const fetchMyBadges = () => request<{ candidate_id: string; items: VerifiedSkill[] }>("GET", "/assessments/badges/me");

// ---- Offers ----------------------------------------------------------------------

export type OfferStatus = "sent" | "accepted" | "declined" | "withdrawn" | "expired";

export interface Offer {
  id: string;
  org_id: string;
  org_name: string;
  application_id: string;
  application_type: "internship" | "job";
  candidate_id: string;
  candidate_name: string;
  candidate_email: string;
  posting_title: string;
  role_title: string;
  compensation: string;
  start_date: string;
  expires_at: string;
  location: string;
  message: string;
  terms: string[];
  status: OfferStatus;
  response_note: string;
  created_at: string;
  responded_at: string | null;
  accent_color: string;
  logo_url: string;
}

export interface OfferDraft {
  application_id: string;
  role_title: string;
  compensation: string;
  start_date: string;
  expires_at: string;
  location: string;
  message: string;
  terms: string[];
}

export const fetchMyOffers = () => request<{ total: number; items: Offer[] }>("GET", "/offers/me");
export const respondToOffer = (id: string, decision: "accept" | "decline", note = "") =>
  request<Offer>("POST", `/offers/${id}/respond`, { decision, note });
export const fetchOrgOffers = () => request<{ total: number; items: Offer[] }>("GET", "/employer/offers");
export const createOffer = (draft: OfferDraft) => request<Offer>("POST", "/employer/offers", draft);
export const withdrawOffer = (id: string, note = "") => request<Offer>("POST", `/employer/offers/${id}/withdraw`, { note });

// ---- Scorecards ----------------------------------------------------------------------

export type Recommendation = "strong_yes" | "yes" | "no" | "strong_no";

export interface ScorecardRating {
  criterion: string;
  rating: number;
  note: string;
}

export interface Scorecard {
  id: string;
  application_id: string;
  reviewer_id: string;
  reviewer_name: string;
  stage: string;
  ratings: ScorecardRating[];
  overall: number;
  recommendation: Recommendation;
  summary: string;
  created_at: string;
  updated_at: string;
  is_mine: boolean;
}

export interface ScorecardList {
  application_id: string;
  template: string[];
  items: Scorecard[];
  summary: {
    count: number;
    average: number | null;
    recommendations: Record<Recommendation, number>;
    criteria: Record<string, number>;
    verdict: string;
  };
}

export const fetchScorecards = (applicationId: string) =>
  request<ScorecardList>("GET", `/employer/applications/${applicationId}/scorecards`);
export const saveMyScorecard = (
  applicationId: string,
  body: { stage: string; ratings: ScorecardRating[]; recommendation: Recommendation; summary: string }
) => request<Scorecard>("PUT", `/employer/applications/${applicationId}/scorecards/me`, body);
export const deleteScorecard = (id: string) => request<void>("DELETE", `/employer/scorecards/${id}`);

// ---- Talent pools ------------------------------------------------------------------------

export interface TalentPool {
  id: string;
  name: string;
  description: string;
  member_count: number;
  created_at: string;
  updated_at: string;
}

export interface PoolMember {
  candidate_id: string;
  name: string;
  email: string;
  course: string;
  university: string;
  year: string;
  skills: string[];
  verified_skills: VerifiedSkill[];
  note: string;
  source: string;
  added_at: string;
}

export const fetchPools = () => request<{ total: number; items: TalentPool[] }>("GET", "/employer/talent-pools");
export const createPool = (name: string, description: string) =>
  request<TalentPool>("POST", "/employer/talent-pools", { name, description });
export const updatePool = (id: string, name: string, description: string) =>
  request<TalentPool>("PATCH", `/employer/talent-pools/${id}`, { name, description });
export const deletePool = (id: string) => request<void>("DELETE", `/employer/talent-pools/${id}`);
export const fetchPoolMembers = (id: string) =>
  request<{ pool: TalentPool; items: PoolMember[] }>("GET", `/employer/talent-pools/${id}/members`);
export const addPoolMember = (poolId: string, candidateId: string, source: string, note = "") =>
  request<TalentPool>("POST", `/employer/talent-pools/${poolId}/members`, { candidate_id: candidateId, source, note });
export const removePoolMember = (poolId: string, candidateId: string) =>
  request<void>("DELETE", `/employer/talent-pools/${poolId}/members/${candidateId}`);
export const fetchCandidatePools = (candidateId: string) =>
  request<{ candidate_id: string; pool_ids: string[] }>("GET", `/employer/candidates/${candidateId}/pools`);

// ---- Referrals ------------------------------------------------------------------------------

export type ReferralStatus = "submitted" | "reviewing" | "interviewing" | "hired" | "declined";

export interface Referral {
  id: string;
  referrer_id: string;
  referrer_name: string;
  candidate_name: string;
  candidate_email: string;
  candidate_id: string | null;
  candidate_on_platform: boolean;
  posting_type: string;
  posting_id: string;
  posting_title: string;
  relationship: string;
  note: string;
  status: ReferralStatus;
  created_at: string;
  updated_at: string;
}

export interface ReferralDraft {
  candidate_name: string;
  candidate_email: string;
  posting_type: "internship" | "job" | "";
  posting_id: string;
  relationship: string;
  note: string;
}

export const fetchReferrals = () =>
  request<{ total: number; counts: Record<ReferralStatus, number>; items: Referral[] }>("GET", "/employer/referrals");
export const createReferral = (draft: ReferralDraft) => request<Referral>("POST", "/employer/referrals", draft);
export const updateReferral = (id: string, status: ReferralStatus) =>
  request<Referral>("PATCH", `/employer/referrals/${id}`, { status });

// ---- Branding ---------------------------------------------------------------------------------

export interface Branding {
  org_id: string;
  org_name: string;
  sector: string;
  loc: string;
  about: string;
  tagline: string;
  accent_color: string;
  logo_url: string;
  cover_url: string;
  website: string;
  headcount: string;
  founded: string;
  mission: string;
  values: string[];
  perks: string[];
  social: Record<string, string>;
  hiring_process: string[];
  updated_at: string;
  completeness: number;
}

export type BrandingDraft = Omit<Branding, "org_id" | "org_name" | "sector" | "loc" | "about" | "updated_at" | "completeness">;

export const fetchMyBranding = () => request<Branding>("GET", "/employer/branding");
export const saveMyBranding = (draft: BrandingDraft) => request<Branding>("PUT", "/employer/branding", draft);
export const fetchPublicBranding = (orgId: string) => request<Branding>("GET", `/organizations/${orgId}/branding`);

// ---- Formatting helpers shared by the views ---------------------------------------------------

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function daysUntil(iso: string): number {
  const end = new Date(`${iso}T23:59:59`).getTime();
  return Math.ceil((end - Date.now()) / 86_400_000);
}

export const LEVEL_LABEL: Record<number, string> = { 1: "Beginner", 2: "Intermediate", 3: "Advanced" };

// ---- Organisation membership (employees and invited staff) ----------------------------------

export interface Invitation {
  id: string;
  org_id: string;
  org_name: string;
  role: string;
  invited_at: string;
  invited_by_name: string;
}

export const fetchMyInvitations = () => request<Invitation[]>("GET", "/organization/invitations/me");
export const fetchMyMembership = () => request<Invitation | null>("GET", "/organization/membership/me");
export const answerInvitation = (id: string, decision: "accept" | "decline") =>
  request<{ status: string; org_id?: string; org_name?: string }>("POST", `/organization/invitations/${id}/${decision}`);

export interface OwnDocument {
  id: string;
  document_type: string;
  filename: string;
  status: string;
  rejection_reason: string;
  uploaded_at: string;
  is_public: boolean;
}
export const fetchMyDocuments = () => request<{ items: OwnDocument[] }>("GET", "/documents");

// ---- Admin monitoring --------------------------------------------------------------------

export type ActivityCategory =
  | "account" | "application" | "pipeline" | "posting" | "document" | "interview"
  | "offer" | "evaluation" | "referral" | "talent" | "assessment" | "resume"
  | "team" | "brand" | "billing" | "admin";

export interface ActivityItem {
  id: string;
  at: string;
  category: ActivityCategory;
  action: string;
  actor_id: string;
  actor_name: string;
  actor_role: string;
  org_id: string;
  org_name: string;
  subject: string;
  tone: string;
}

export interface ActivityFeed {
  generated_at: string;
  total: number;
  counts: Record<ActivityCategory, number>;
  roles: Record<string, number>;
  items: ActivityItem[];
}

export interface MonitorOverview {
  generated_at: string;
  users: Record<string, number>;
  accounts: Record<string, number>;
  organisations: Record<string, number>;
  postings: Record<string, number>;
  applications: Record<string, number>;
  offers: Record<string, number>;
  referrals: Record<string, number>;
  assessments: Record<string, number>;
  documents: Record<string, number>;
  interviews: Record<string, number>;
  team: Record<string, number>;
  activity: Record<string, number>;
  attention: { key: string; label: string; view: string; tone: string }[];
}

export function fetchActivityFeed(filters: {
  category?: string;
  role?: string;
  org_id?: string;
  q?: string;
  since?: string;
  until?: string;
  limit?: number;
}): Promise<ActivityFeed> {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([k, v]) => {
    if (v !== undefined && v !== "" && v !== null) params.append(k, String(v));
  });
  return request<ActivityFeed>("GET", `/admin/monitor/activity?${params.toString()}`);
}

export const fetchMonitorOverview = () => request<MonitorOverview>("GET", "/admin/monitor/overview");

export function submitTestimonialText(text: string) {
  const body = new FormData();
  body.append("testimonial_text", text);
  return request<OwnDocument>("PUT", "/documents/testimonial", body);
}

// ---- Document review queue (admin) -----------------------------------------
// Automatic checks are advice for the placement office: they read the file,
// compare it with the owner's profile and flag anything suspicious. The admin
// always makes the final decision.

export type DocRecommendation = "likely_valid" | "needs_review" | "likely_invalid";
export type CheckStatus = "pass" | "warn" | "fail" | "info";

export interface DocQueueItem {
  id: string;
  user_id: string;
  owner_name: string;
  owner_email: string;
  owner_role: string;
  university: string;
  document_type: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  status: "pending" | "verified" | "rejected" | string;
  rejection_reason: string;
  uploaded_at: string;
  is_public: boolean;
  recommendation: DocRecommendation | null;
  score: number | null;
  summary: string;
  issues: string[];
}

export interface DocQueue {
  items: DocQueueItem[];
  status_counts: Record<"pending" | "verified" | "rejected", number>;
  recommendation_counts: Record<DocRecommendation, number>;
  unchecked: number;
}

export interface DocCheck {
  key: string;
  label: string;
  status: CheckStatus;
  detail: string;
  critical: boolean;
  source: string;
}

export interface DocReport {
  document_id: string;
  recommendation: DocRecommendation;
  score: number;
  summary: string;
  checks: DocCheck[];
  extracted: {
    identifiers?: Record<string, string[]>;
    dates?: Record<string, string>;
    metadata?: Record<string, string | number | boolean>;
    text_excerpt?: string;
    cgpa_in_document?: number;
    [key: string]: unknown;
  };
  providers: string[];
  run_at: string;
  expected: { name: string; email: string; university: string; course: string; cgpa: number | null };
}

export function fetchDocumentQueue(filters: { status?: string; recommendation?: string; q?: string }) {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([k, v]) => v && params.set(k, v));
  return request<DocQueue>("GET", `/admin/documents/queue?${params.toString()}`);
}
export const fetchDocumentReport = (id: string) => request<DocReport>("GET", `/admin/documents/${encodeURIComponent(id)}/report`);
export const rerunDocumentReport = (id: string) => request<DocReport>("POST", `/admin/documents/${encodeURIComponent(id)}/report`);
export const checkPendingDocuments = (limit = 200) =>
  request<{ checked: number; remaining: number }>("POST", "/admin/documents/check-pending", { limit });
export const bulkDocumentDecision = (document_ids: string[], decision: "verified" | "rejected", reason = "") =>
  request<{ updated: string[]; skipped: { id: string; reason: string }[] }>("POST", "/admin/documents/bulk-decision", {
    document_ids,
    decision,
    reason,
  });

// ---- Partners (public strip + admin management) ---------------------------

export interface Partner {
  id: string;
  name: string;
  kind: "university" | "organization";
  website?: string | null;
  logo_url?: string | null;
  sort_order: number;
  is_active: boolean;
}

export type PartnerInput = {
  name?: string;
  kind?: Partner["kind"];
  website?: string | null;
  logo_url?: string | null;
  is_active?: boolean;
};

export const fetchPublicPartners = () => request<Partner[]>("GET", "/partners");
export const fetchAdminPartners = () => request<Partner[]>("GET", "/admin/partners");
export const createPartner = (input: PartnerInput) => request<Partner>("POST", "/admin/partners", input);
export const updatePartner = (id: string, input: PartnerInput) =>
  request<Partner>("PATCH", `/admin/partners/${encodeURIComponent(id)}`, input);
export const reorderPartners = (ids: string[]) => request<Partner[]>("POST", "/admin/partners/reorder", { ids });
export const removePartner = (id: string) => request<void>("DELETE", `/admin/partners/${encodeURIComponent(id)}`);

// ---- Account security --------------------------------------------------------

export const forgotPassword = (email: string) =>
  request<{ email_enabled: boolean; message: string }>("POST", "/auth/forgot-password", { email });
export const checkResetLink = (token: string) =>
  request<{ email: string; expires_at: number }>("GET", `/auth/reset-password/${encodeURIComponent(token)}`);
export const resetPassword = (token: string, new_password: string) =>
  request<void>("POST", "/auth/reset-password", { token, new_password });
export const createResetLink = (userId: string) =>
  request<{ link: string; expires_in_hours: number; email: string; name: string }>(
    "POST",
    `/admin/users/${encodeURIComponent(userId)}/reset-link`
  );

/** Same rules as the server, for instant feedback while typing. */
export function passwordProblem(password: string, email = ""): string | null {
  if (password.length < 8) return "Use at least 8 characters.";
  if (password.length > 128) return "Use at most 128 characters.";
  if (/^\d+$/.test(password)) return "Don't use only numbers.";
  const local = email.split("@")[0]?.toLowerCase() || "";
  if (local.length >= 4 && password.toLowerCase().includes(local)) return "Don't include your email name in the password.";
  return null;
}

// ---- Graduate tracer studies ---------------------------------------------

export type TracerStatus = "draft" | "open" | "closed";

export interface TracerStudy {
  id: string;
  title: string;
  description: string;
  graduation_years: string[];
  courses: string[];
  status: TracerStatus;
  closes_at: string | null;
  created_at: string;
  opened_at: string | null;
  invited: number;
  responded: number;
  response_rate: number;
}

export interface TracerMeta {
  employment: Record<string, string>;
  sectors: string[];
  salary_bands: string[];
  related: Record<string, string>;
  years?: string[];
  courses?: string[];
  graduates?: number;
}

export interface TracerCount {
  key: string;
  label: string;
  count: number;
  percent: number;
}

export interface TracerResults {
  study: TracerStudy;
  responses: number;
  working_percent: number;
  related_percent: number;
  median_months_to_job: number | null;
  average_internship_rating: number | null;
  employment: TracerCount[];
  sectors: TracerCount[];
  salary: TracerCount[];
  related: TracerCount[];
  internship_rating: TracerCount[];
  by_course: { course: string; responses: number; working_percent: number; related_percent: number }[];
  hidden_small_groups: number;
  min_group: number;
  skills_gaps: { text: string; count: number }[];
  not_responded: { user_id: string; name: string; email: string; course: string; graduation_year: string }[];
}

export interface TracerAnswer {
  employment_status: string;
  employer_name: string;
  sector: string;
  job_title: string;
  salary_band: string;
  months_to_first_job: number | null;
  related_to_course: string;
  internship_rating: number | null;
  skills_gaps: string;
  comments: string;
  submitted_at?: string;
  updated_at?: string;
}

export interface MyTracerStudy {
  id: string;
  title: string;
  description: string;
  status: TracerStatus;
  closes_at: string | null;
  response: TracerAnswer | null;
}

export interface TracerStudyInput {
  title: string;
  description: string;
  graduation_years: string[];
  courses: string[];
  closes_at: string | null;
  open_now: boolean;
}

export const fetchTracerMeta = () => request<TracerMeta>("GET", "/tracer-studies/meta");
export const fetchTracerStudies = () => request<TracerStudy[]>("GET", "/tracer-studies");
export const createTracerStudy = (input: TracerStudyInput) => request<TracerStudy>("POST", "/tracer-studies", input);
export const updateTracerStudy = (id: string, patch: Partial<Pick<TracerStudy, "title" | "description" | "closes_at">> & { status?: "open" | "closed" }) =>
  request<TracerStudy>("PATCH", `/tracer-studies/${id}`, patch);
export const remindTracerStudy = (id: string) => request<{ sent: number }>("POST", `/tracer-studies/${id}/remind`);
export const fetchTracerResults = (id: string) => request<TracerResults>("GET", `/tracer-studies/${id}/results`);
export const fetchMyTracerStudies = () => request<MyTracerStudy[]>("GET", "/tracer-studies/mine");
export const answerTracerStudy = (id: string, answer: TracerAnswer) =>
  request<TracerAnswer>("PUT", `/tracer-studies/${id}/response`, answer);

export async function downloadTracerCsv(id: string): Promise<Blob> {
  const token = getToken();
  const res = await fetch(`${API_BASE}/tracer-studies/${id}/export`, {
    headers: { Accept: "text/csv", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
  });
  if (!res.ok) throw new ApiError(res.status, "Could not export the answers");
  return res.blob();
}

// ---- Private notes ---------------------------------------------------------

export type NoteSubject = "user" | "application" | "job_application";

export interface Note {
  id: string;
  subject_type: NoteSubject;
  subject_id: string;
  author_name: string;
  mine: boolean;
  body: string;
  pinned: boolean;
  created_at: string;
  updated_at: string;
  edited: boolean;
}

export const fetchNotes = (type: NoteSubject, id: string) =>
  request<Note[]>("GET", `/notes?subject_type=${type}&subject_id=${encodeURIComponent(id)}`);
export const addNote = (type: NoteSubject, id: string, body: string) =>
  request<Note>("POST", "/notes", { subject_type: type, subject_id: id, body });
export const editNote = (noteId: string, patch: { body?: string; pinned?: boolean }) =>
  request<Note>("PATCH", `/notes/${noteId}`, patch);
export const deleteNote = (noteId: string) => request<void>("DELETE", `/notes/${noteId}`);

// ---- Polls -----------------------------------------------------------------

export type PollAudience = "student" | "jobseeker" | "employer";

export interface PollOption {
  id: string;
  text: string;
}

export interface PollResult extends PollOption {
  votes: number;
  percent: number;
}

export interface AdminPoll {
  id: string;
  question: string;
  options: PollOption[];
  audience_roles: PollAudience[];
  audience_label: string;
  courses: string[];
  status: "open" | "closed";
  closes_at: string | null;
  results_to_voters: boolean;
  created_at: string;
  total_votes: number;
  audience_size: number;
  turnout: number;
  results: PollResult[];
  by_role: { role: string; votes: number; results: { id: string; votes: number }[] }[];
}

export interface MyPoll {
  id: string;
  question: string;
  options: PollOption[];
  status: "open" | "closed";
  closes_at: string | null;
  my_vote: string | null;
  results: PollResult[] | null;
  total_votes: number | null;
}

export interface PollInput {
  question: string;
  options: string[];
  audience_roles: PollAudience[];
  courses: string[];
  closes_at: string | null;
  results_to_voters: boolean;
  notify: boolean;
}

export const fetchPollMeta = () => request<{ audiences: Record<PollAudience, string>; courses: string[] }>("GET", "/polls/meta");
export const fetchAdminPolls = () => request<AdminPoll[]>("GET", "/polls");
export const createPoll = (input: PollInput) => request<AdminPoll>("POST", "/polls", input);
export const updatePoll = (id: string, patch: { status?: "open" | "closed"; closes_at?: string | null }) =>
  request<AdminPoll>("PATCH", `/polls/${id}`, patch);
export const deletePoll = (id: string) => request<void>("DELETE", `/polls/${id}`);
export const fetchMyPolls = () => request<MyPoll[]>("GET", "/polls/mine");
export const votePoll = (id: string, optionId: string) => request<MyPoll>("POST", `/polls/${id}/vote`, { option_id: optionId });

// ---- Run analytics -----------------------------------------------------------

export interface InsightMeasure {
  key: string;
  label: string;
  description: string;
  unit: "count" | "percent" | "days";
  groups: { key: string; label: string }[];
  filters: string[];
  note: string;
}

export interface InsightMeta {
  measures: InsightMeasure[];
  filter_labels: Record<string, string>;
  courses: string[];
  org_types: string[];
  polls: { id: string; label: string }[];
  studies: { id: string; label: string }[];
}

export interface InsightQuery {
  measure: string;
  group_by: string;
  date_from?: string | null;
  date_to?: string | null;
  course?: string | null;
  org_type?: string | null;
  application_type?: string | null;
  poll_id?: string | null;
  study_id?: string | null;
}

export interface InsightResult {
  measure: string;
  label: string;
  unit: "count" | "percent" | "days";
  group_by: string;
  group_label: string;
  rows: { group: string; value: number | null; n: number }[];
  total: { value: number | null; n: number };
  records: number;
  notes: string[];
}

export const fetchInsightMeta = () => request<InsightMeta>("GET", "/insights/meta");
export const runInsight = (q: InsightQuery) => request<InsightResult>("POST", "/insights/run", q);

// ---- Career guidance -----------------------------------------------------------

export interface CareerPath {
  id: string;
  title: string;
  summary: string;
  courses: string[];
  skills: string[];
  roles: string[];
  sectors: string[];
  steps: string[];
  published: boolean;
  for_you: boolean;
}

export interface CareerPathDetail extends CareerPath {
  my_course: string;
  skills_have: string[];
  skills_missing: string[];
  placements: { id: string; title: string; organisation: string; closes_at: string }[];
  jobs: { id: string; title: string; organisation: string; closes_at: string }[];
  learning: { id: string; title: string; url: string; provider: string; skill: string; duration: string }[];
  graduate_insight: { responses: number; working_percent: number; top_sectors: string[] } | null;
}

export type CareerPathInput = Omit<CareerPath, "id" | "for_you">;

export const fetchCareerPaths = () => request<CareerPath[]>("GET", "/career-paths");
export const fetchCareerPath = (id: string) => request<CareerPathDetail>("GET", `/career-paths/${id}`);
export const fetchAdminCareerPaths = () => request<CareerPath[]>("GET", "/career-paths/admin");
export const createCareerPath = (input: CareerPathInput) => request<CareerPath>("POST", "/career-paths", input);
export const updateCareerPath = (id: string, patch: Partial<CareerPathInput>) => request<CareerPath>("PATCH", `/career-paths/${id}`, patch);
export const deleteCareerPath = (id: string) => request<void>("DELETE", `/career-paths/${id}`);

// ---- AI interviews -----------------------------------------------------------

export type CriterionWeight = "must" | "important" | "nice";
export interface InterviewCriterion {
  name: string;
  weight: CriterionWeight;
  description: string;
  weight_label?: string;
}

export interface AiReportCriterion {
  name: string;
  weight: CriterionWeight;
  score: number;
  evidence: string;
  comment: string;
}

export interface AiReport {
  status?: "ready" | "pending";
  reason?: string;
  overall?: number;
  criteria?: AiReportCriterion[];
  strengths?: string[];
  gaps?: string[];
  summary?: string;
  recommendation?: "advance" | "maybe" | "not_now";
  scored_at?: string;
}

export interface AiInterviewAnswer {
  id: string;
  q_index: number;
  is_follow_up: boolean;
  question: string;
  answer: string;
  mode: "voice" | "typed";
  seconds: number;
  has_audio: boolean;
  signals: Record<string, number>;
  /** What the interviewer said back after this answer. */
  reaction?: string;
  created_at: string;
}

export type InterviewDecision = "advance" | "hold" | "reject";

export interface AiInterview {
  id: string;
  application_id: string;
  title: string;
  status: "invited" | "in_progress" | "completed" | "cancelled" | "expired";
  deadline: string | null;
  questions: string[];
  criteria: InterviewCriterion[];
  answer_seconds: number;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  answered: number;
  report: AiReport;
  signals: { tab_hidden: number; window_blur: number; pasted: number };
  answers?: AiInterviewAnswer[];
  decision: InterviewDecision | "";
  decision_label: string;
  decision_note: string;
  decided_at: string | null;
  moved_to?: string;
}

export interface AiInterviewDraft {
  questions: string[];
  criteria: InterviewCriterion[];
  source: "ai" | "template";
}

export interface CurrentPrompt {
  q_index: number;
  is_follow_up: boolean;
  text: string;
}

export interface InterviewSession {
  id: string;
  kind?: "ai";
  title: string;
  organisation: string;
  status: AiInterview["status"];
  deadline: string | null;
  message: string;
  answer_seconds: number;
  total_questions: number;
  answered: number;
  current: CurrentPrompt | null;
  /** What the interviewer says before the current question (a reaction, or a clarification). */
  lead_in?: string;
  clarifying?: boolean;
  history?: { question: string; answer: string; reaction: string; is_follow_up: boolean; mode: string }[];
}

export interface PersonInterview {
  id: string;
  kind: "human";
  title: string;
  organisation: string;
  status: string;
  scheduled_at: string;
  duration_minutes: number;
  mode: string;
  location: string;
  message: string;
}

export type MyInterview = (InterviewSession & { kind: "ai" }) | PersonInterview;

export const draftAiInterview = (applicationId: string) =>
  request<AiInterviewDraft>("POST", "/ai-interviews/draft", { application_id: applicationId });
export const sendAiInterview = (input: {
  application_id: string;
  questions: string[];
  criteria: { name: string; weight: CriterionWeight; description: string }[];
  deadline: string;
  answer_seconds: number;
  message: string;
}) => request<AiInterview>("POST", "/ai-interviews", input);
export const fetchAiInterviews = (applicationId: string) =>
  request<AiInterview[]>("GET", `/ai-interviews?application_id=${encodeURIComponent(applicationId)}`);
export const fetchAiInterviewReport = (id: string) => request<AiInterview>("GET", `/ai-interviews/${id}/report`);
export const rescoreAiInterview = (id: string) => request<AiInterview>("POST", `/ai-interviews/${id}/rescore`);
export const cancelAiInterview = (id: string) => request<AiInterview>("POST", `/ai-interviews/${id}/cancel`);

export const clarifyInterviewQuestion = (id: string) => request<InterviewSession>("POST", `/ai-interviews/${id}/clarify`);
export const decideAiInterview = (id: string, input: { decision: InterviewDecision; note: string; update_stage: boolean }) =>
  request<AiInterview>("POST", `/ai-interviews/${id}/decision`, input);
export const fetchMyInterviews = () => request<MyInterview[]>("GET", "/my-interviews");
export const fetchInterviewSession = (id: string) => request<InterviewSession>("GET", `/ai-interviews/${id}/session`);
export const startAiInterview = (id: string) => request<InterviewSession>("POST", `/ai-interviews/${id}/start`);

export function submitInterviewAnswer(
  id: string,
  prompt: CurrentPrompt,
  answer: { text?: string; audio?: Blob; seconds: number; signals: Record<string, number> }
): Promise<InterviewSession> {
  const form = new FormData();
  form.append("q_index", String(prompt.q_index));
  form.append("is_follow_up", prompt.is_follow_up ? "true" : "false");
  form.append("seconds", String(Math.round(answer.seconds)));
  form.append("signals", JSON.stringify(answer.signals));
  if (answer.text) form.append("text", answer.text);
  if (answer.audio) form.append("audio", answer.audio, `answer.${answer.audio.type.includes("ogg") ? "ogg" : answer.audio.type.includes("mp4") ? "m4a" : "webm"}`);
  return request<InterviewSession>("POST", `/ai-interviews/${id}/answer`, form);
}

export function micCheck(audio: Blob): Promise<{ text: string }> {
  const form = new FormData();
  form.append("audio", audio, "check.webm");
  return request<{ text: string }>("POST", "/ai-interviews/mic-check", form);
}

/** Fetch protected audio (question voice or a recorded answer) as an object URL. */
export async function fetchAudioUrl(path: string): Promise<string> {
  const token = getToken();
  const res = await fetch(`${API_BASE}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new ApiError(res.status, "Audio is not available");
  return URL.createObjectURL(await res.blob());
}

/** Calendar file for an interview (needs the sign-in token, so not a plain link). */
export async function downloadInterviewIcs(interviewId: string): Promise<void> {
  const token = getToken();
  const res = await fetch(`${API_BASE}/interviews/${interviewId}/ics`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new ApiError(res.status, "Could not download the calendar file");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = "interview.ics";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
