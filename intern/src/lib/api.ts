// Thin browser client for the FastAPI backend.
//
// The static site is deployed to GitHub Pages where no backend runs, so the
// base URL is optional: when NEXT_PUBLIC_API_BASE_URL is unset the app keeps
// using the bundled seed. When it IS set (local dev against uvicorn, or once
// the API is hosted on Neon/Render), reads come from the database instead.
//
// The backend speaks snake_case; the UI types are camelCase. This module is the
// single translation boundary, so components never learn about either shape.
import {
  Job,
  Org,
  Placement,
  ApplicationDto,
  JobApplicationDto,
  CompanyProfile,
  AdminActionLogRead,
  LearningResource,
  NotificationDto,
  NotificationListDto,
  NotificationPreferencesDto,
  ApplicationTimelineDto,
  SavedSearchDto,
  SavedSearchListDto,
  SavedSearchMatchesDto,
} from "../types";

export type { LearningResource } from "../types";

export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "").replace(
  /\/+$/,
  ""
);

export const isApiEnabled = API_BASE.length > 0;

// ---- Session token store ---------------------------------------------------

// Where the session lives decides when it ends:
//  * Normal sign-in: sessionStorage. The browser forgets it when the tab (or
//    browser) closes. Other open tabs of the same site get it handed over
//    through a BroadcastChannel, so opening a link in a new tab still works.
//  * "Keep me signed in on this device": localStorage (opt-in, 7 days max).
// It used to always be localStorage, so closing the tab left the account
// signed in for a week.
const TOKEN_KEY = "intern:token";
const CHANNEL = "bw-auth";

type Msg = { type: "request" } | { type: "token"; token: string } | { type: "logout" };

function readStored(): { token: string | null; remember: boolean } {
  if (typeof window === "undefined") return { token: null, remember: false };
  try {
    const kept = window.localStorage.getItem(TOKEN_KEY);
    if (kept) return { token: kept, remember: true };
    return { token: window.sessionStorage.getItem(TOKEN_KEY), remember: false };
  } catch {
    return { token: null, remember: false };
  }
}

let { token: _token, remember: _remember } = readStored();
const _listeners = new Set<(token: string | null) => void>();
let _channel: BroadcastChannel | null = null;

function channel(): BroadcastChannel | null {
  if (_channel || typeof window === "undefined" || typeof BroadcastChannel === "undefined") return _channel;
  _channel = new BroadcastChannel(CHANNEL);
  _channel.onmessage = (event: MessageEvent<Msg>) => {
    const msg = event.data;
    if (msg?.type === "request" && _token && !_remember) {
      _channel?.postMessage({ type: "token", token: _token } satisfies Msg);
    } else if (msg?.type === "token" && !_token && msg.token) {
      _token = msg.token;
      try { window.sessionStorage.setItem(TOKEN_KEY, msg.token); } catch { /* ignore */ }
      _listeners.forEach((fn) => fn(_token));
    } else if (msg?.type === "logout" && _token) {
      // Signed out in another tab: sign out here too.
      clearStored();
      _token = null;
      _listeners.forEach((fn) => fn(null));
    }
  };
  return _channel;
}
if (typeof window !== "undefined") channel();

function clearStored() {
  try {
    window.localStorage.removeItem(TOKEN_KEY);
    window.sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    /* ignore */
  }
}

export function getToken(): string | null {
  return _token;
}

/** Whether this is a "keep me signed in" session. */
export function isRememberedSession(): boolean {
  return Boolean(_token) && _remember;
}

/** Called when another tab hands over or signs out the session. */
export function onTokenChange(fn: (token: string | null) => void): () => void {
  _listeners.add(fn);
  return () => {
    _listeners.delete(fn);
  };
}

/**
 * A new tab has no token of its own: ask the other open tabs for theirs.
 * Resolves with the token, or null when no tab answers (session over).
 */
export function requestSharedToken(timeoutMs = 400): Promise<string | null> {
  if (_token || !channel()) return Promise.resolve(_token);
  return new Promise((resolve) => {
    const done = (token: string | null) => {
      clearTimeout(timer);
      off();
      resolve(token);
    };
    const off = onTokenChange((token) => done(token));
    const timer = setTimeout(() => done(_token), timeoutMs);
    channel()?.postMessage({ type: "request" } satisfies Msg);
  });
}

export function setToken(token: string | null, remember?: boolean): void {
  const wasSignedIn = Boolean(_token);
  _token = token;
  if (remember !== undefined) _remember = remember;
  if (typeof window === "undefined") return;
  clearStored();
  try {
    if (token) (_remember ? window.localStorage : window.sessionStorage).setItem(TOKEN_KEY, token);
  } catch {
    /* private mode — the session lasts until reload */
  }
  if (!token) {
    _remember = false;
    if (wasSignedIn) channel()?.postMessage({ type: "logout" } satisfies Msg);
  }
}

function authHeader(): Record<string, string> {
  return _token ? { Authorization: `Bearer ${_token}` } : {};
}

// Typed error carrying the HTTP status so callers can branch (e.g. show the
// backend's "Incorrect email or password" on 401 instead of a generic failure).
export class ApiError extends Error {
  status: number;
  detail: string | ApiErrorDetail;
  constructor(status: number, detail: string | ApiErrorDetail) {
    // Structured details (limit errors etc.) carry a readable message or
    // reason; showing the raw JSON to users was a bug.
    super(
      typeof detail === "string"
        ? detail
        : String((detail as any)?.message || (detail as any)?.reason || `Request failed (${status})`)
    );
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

// ---- Backend DTO shapes (snake_case) ---------------------------------------

interface ApiOrg {
  id: string;
  name: string;
  type: string;
  sector: string;
  loc: string;
  seal: string;
  about: string;
}

interface ApiPlacement {
  id: string;
  title: string;
  org_id: string;
  courses: string[];
  grade: string;
  loc: string;
  mode: string;
  duration: string;
  stipend: string;
  deadline: string;
  slots: number;
  status: string;
  applicants: number;
  docs: string[];
  testimonial: boolean;
  about: string;
  duties: string[];
  review_status: string;
  published_at: string;
  closes_at: string;
  starts_at: string;
  requirements: string[];
  review_reason: string;
  org: ApiOrg | null;
  // Opportunity type: internship | gig | entry_level
  opportunity_type: string;
  // Gig-specific fields
  duration_hours: number | null;
  budget_range: string | null;
  milestones: string[] | null;
  remote_ok: boolean | null;
  // Entry-level specific fields
  salary_range: string | null;
  probation_period: string | null;
  training_included: boolean | null;
  career_path: string | null;
  // Skill requirements (for matching)
  skills_required: string[] | null;
}

interface ApiListResponse<T> {
  total: number;
  items: T[];
}

// ---- Mappers ---------------------------------------------------------------

function mapOrg(o: ApiOrg): Org {
  return {
    id: o.id,
    name: o.name,
    type: o.type,
    sector: o.sector,
    loc: o.loc,
    seal: o.seal,
    about: o.about,
  };
}

function mapPlacement(p: ApiPlacement): Placement {
  return {
    id: p.id,
    title: p.title,
    org: p.org ? mapOrg(p.org) : undefined,
    orgId: p.org_id,
    courses: p.courses,
    grade: p.grade,
    loc: p.loc,
    mode: p.mode,
    duration: p.duration,
    stipend: p.stipend,
    deadline: p.deadline,
    slots: p.slots,
    status: p.status,
    applicants: p.applicants,
    docs: p.docs,
    testimonial: p.testimonial,
    about: p.about,
    duties: p.duties,
    reviewStatus: p.review_status,
    publishedAt: p.published_at,
    closesAt: p.closes_at,
    startsAt: p.starts_at,
    requirements: p.requirements,
    reviewReason: p.review_reason,
    opportunityType: p.opportunity_type,
    durationHours: p.duration_hours,
    budgetRange: p.budget_range,
    milestones: p.milestones,
    remoteOk: p.remote_ok,
    salaryRange: p.salary_range,
    probationPeriod: p.probation_period,
    trainingIncluded: p.training_included,
    careerPath: p.career_path,
    skillsRequired: p.skills_required,
  };
}

// ---- Requests --------------------------------------------------------------

export interface ApiErrorDetail {
  error?: string;
  message?: string;
  current?: number;
  limit?: number;
  unpaid_invoice?: string;
  reason?: string;
  [key: string]: unknown;
}

export interface ApiFailure {
  message: string;
  code: string | null;
}

// The backend reports failures two ways: a plain `{ detail: "..." }`, or a
// structured `{ detail: { error, message, ... } }` for gates such as the
// student application quota. Collapse both into something a form can render,
// keeping the machine-readable code so callers can offer a next step.
export function describeApiError(
  error: unknown,
  fallback = "Something went wrong. Please try again."
): ApiFailure {
  if (error instanceof ApiError) {
    const detail = error.detail;
    if (typeof detail === "string" && detail) {
      return { message: detail, code: null };
    }
    if (detail && typeof detail === "object") {
      return {
        message: detail.message || detail.reason || error.message,
        code: detail.error || null,
      };
    }
  }
  return {
    message: error instanceof Error && error.message ? error.message : fallback,
    code: null,
  };
}

async function readError(res: Response, path: string): Promise<never> {
  // Prefer the backend's structured { detail } message; fall back to status.
  let detail: string | ApiErrorDetail = `API ${res.status} on ${path}`;
  try {
    const body = await res.json();
    if (body && typeof body.detail === "string") {
      detail = body.detail;
    } else if (body && body.detail && typeof body.detail === "object") {
      // Preserve structured error detail (e.g., limit errors with error codes)
      detail = body.detail as ApiErrorDetail;
    }
  } catch {
    /* non-JSON error body — keep the status-derived message */
  }
  throw new ApiError(res.status, detail);
}

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { Accept: "application/json", ...authHeader() },
  });
  if (!res.ok) await readError(res, path);
  return (await res.json()) as T;
}

async function getJsonOrNull<T>(path: string): Promise<T | null> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { Accept: "application/json", ...authHeader() },
  });
  if (res.status === 404) return null;
  if (!res.ok) await readError(res, path);
  return (await res.json()) as T;
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...authHeader(),
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) await readError(res, path);
  return (await res.json()) as T;
}

async function patchJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...authHeader(),
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) await readError(res, path);
  return (await res.json()) as T;
}

async function deleteJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "DELETE",
    headers: {
      Accept: "application/json",
      ...authHeader(),
    },
  });
  if (!res.ok) await readError(res, path);
  return (await res.json()) as T;
}

async function putJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...authHeader(),
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) await readError(res, path);
  return (await res.json()) as T;
}

export interface Catalog {
  placements: Placement[];
  orgs: Org[];
}

interface ApiJob {
  id: string;
  title: string;
  org_id: string;
  loc: string;
  mode: string;
  employment_type: string;
  salary: string;
  closes_at: string;
  summary: string;
  requirements: string[];
  status: string;
  review_status: string;
  published_at: string;
  review_reason: string;
  org: ApiOrg | null;
}

function mapJob(job: ApiJob): Job {
  return {
    id: job.id,
    title: job.title,
    orgId: job.org_id,
    orgName: job.org?.name || "Verified employer",
    loc: job.loc,
    mode: job.mode,
    employmentType: job.employment_type,
    salary: job.salary,
    closesAt: job.closes_at,
    summary: job.summary,
    requirements: job.requirements,
    status: job.status,
    reviewStatus: job.review_status,
    publishedAt: job.published_at,
    reviewReason: job.review_reason,
  };
}

export async function fetchJobs(): Promise<Job[]> {
  const data = await getJson<ApiListResponse<ApiJob>>("/jobs");
  return data.items.map(mapJob);
}

export async function fetchJobDetail(jobId: string): Promise<Job> {
  const data = await getJson<ApiJob>(`/jobs/${jobId}`);
  return mapJob(data);
}

export async function fetchOrganization(orgId: string): Promise<CompanyProfile> {
  return getJson<CompanyProfile>(`/organization/public/${orgId}`);
}

export interface JobPostingInput {
  title: string;
  loc: string;
  mode: string;
  employment_type: string;
  salary: string;
  closes_at: string;
  summary: string;
  requirements: string[];
}

export async function fetchJobReviewQueue(): Promise<Job[]> {
  const data = await getJson<ApiListResponse<ApiJob>>("/admin/jobs/review");
  return data.items.map(mapJob);
}

export async function reviewJob(jobId: string, decision: "approved" | "rejected", reason = ""): Promise<Job> {
  const data = await patchJson<ApiJob>(`/admin/jobs/${jobId}/review`, { decision, reason });
  return mapJob(data);
}

export async function fetchOrganizationJobs(): Promise<Job[]> {
  const data = await getJson<ApiListResponse<ApiJob>>("/organization/jobs");
  return data.items.map(mapJob);
}

export async function createOrganizationJob(input: JobPostingInput): Promise<Job> {
  const data = await postJson<ApiJob>("/organization/jobs", input);
  return mapJob(data);
}

// ---- Job Applications ------------------------------------------------------

export interface JobApplicationListResponse {
  total: number;
  items: JobApplicationDto[];
}

export interface JobApplicationInput {
  statement: string;
  cover_letter: string;
  cv_url: string;
  github_url: string;
  linkedin_url: string;
  portfolio_url: string;
  academic_papers: string[];
  reference_1_name: string;
  reference_1_email: string;
  reference_1_phone: string;
  reference_1_relationship: string;
  reference_2_name: string;
  reference_2_email: string;
  reference_2_phone: string;
  reference_2_relationship: string;
  document_ids: string[];
}

export async function applyToJob(
  jobId: string,
  input: JobApplicationInput
): Promise<JobApplicationDto> {
  return postJson<JobApplicationDto>(`/jobs/${jobId}/apply`, input);
}

export interface ApplicationInput {
  statement: string;
  cover_letter: string;
  cv_url: string;
  github_url: string;
  linkedin_url: string;
  portfolio_url: string;
  academic_papers: string[];
  reference_1_name: string;
  reference_1_email: string;
  reference_1_phone: string;
  reference_1_relationship: string;
  reference_2_name: string;
  reference_2_email: string;
  reference_2_phone: string;
  reference_2_relationship: string;
  document_ids: string[];
}

export async function applyToPlacement(
  placementId: string,
  input: ApplicationInput
): Promise<ApplicationDto> {
  return postJson<ApplicationDto>("/applications", {
    placement_id: placementId,
    ...input,
  });
}

export async function fetchMyJobApplications(): Promise<JobApplicationListResponse> {
  return getJson<JobApplicationListResponse>("/jobs/my/applications");
}

export async function fetchJobApplicants(jobId: string): Promise<JobApplicationListResponse> {
  return getJson<JobApplicationListResponse>(`/jobs/${jobId}/applicants`);
}

export async function updateJobApplicationStatus(
  applicationId: string,
  status: string
): Promise<JobApplicationDto> {
  return patchJson<JobApplicationDto>(`/jobs/applications/${applicationId}/status`, { status });
}

export async function withdrawJobApplication(applicationId: string): Promise<JobApplicationDto> {
  return postJson<JobApplicationDto>(`/jobs/applications/${applicationId}/withdraw`, {});
}

export async function toggleJobApplicationShortlist(applicationId: string): Promise<JobApplicationDto> {
  return patchJson<JobApplicationDto>(`/jobs/applications/${applicationId}/shortlist`, {});
}

// ---- Internship Application Shortlist ---------------------------------------

export async function toggleInternshipApplicationShortlist(applicationId: string): Promise<ApplicationDto> {
  return patchJson<ApplicationDto>(`/applications/${applicationId}/shortlist`, {});
}

// ---- Saved Jobs -----------------------------------------------------------

export async function fetchSavedJobs(): Promise<string[]> {
  return getJson<string[]>("/jobs/saved");
}

export async function checkSavedJob(jobId: string): Promise<boolean> {
  return getJson<boolean>(`/jobs/saved/${jobId}`);
}

export async function toggleSavedJob(jobId: string): Promise<boolean> {
  return postJson<boolean>(`/jobs/saved/${jobId}/toggle`, {});
}

// ---- CSV Exports -----------------------------------------------------------

export async function exportPlacementsCsv(): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/export/placements.csv`, {
    headers: { Accept: "text/csv", ...authHeader() },
  });
  if (!res.ok) throw new Error("Failed to export placements");
  return res.blob();
}

export async function exportJobsCsv(): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/export/jobs.csv`, {
    headers: { Accept: "text/csv", ...authHeader() },
  });
  if (!res.ok) throw new Error("Failed to export jobs");
  return res.blob();
}

export async function exportPlacementApplicantsCsv(placementId: string): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/export/placement/${placementId}/applicants.csv`, {
    headers: { Accept: "text/csv", ...authHeader() },
  });
  if (!res.ok) throw new Error("Failed to export placement applicants");
  return res.blob();
}

export async function exportJobApplicantsCsv(jobId: string): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/export/job/${jobId}/applicants.csv`, {
    headers: { Accept: "text/csv", ...authHeader() },
  });
  if (!res.ok) throw new Error("Failed to export job applicants");
  return res.blob();
}

// Employer exports
export async function exportOrgPlacementsCsv(): Promise<Blob> {
  const res = await fetch(`${API_BASE}/organization/export/placements.csv`, {
    headers: { Accept: "text/csv", ...authHeader() },
  });
  if (!res.ok) throw new Error("Failed to export placements");
  return res.blob();
}

export async function exportOrgJobsCsv(): Promise<Blob> {
  const res = await fetch(`${API_BASE}/organization/export/jobs.csv`, {
    headers: { Accept: "text/csv", ...authHeader() },
  });
  if (!res.ok) throw new Error("Failed to export jobs");
  return res.blob();
}

export async function exportOrgPlacementApplicantsCsv(placementId: string): Promise<Blob> {
  const res = await fetch(`${API_BASE}/organization/export/placement/${placementId}/applicants.csv`, {
    headers: { Accept: "text/csv", ...authHeader() },
  });
  if (!res.ok) throw new Error("Failed to export placement applicants");
  return res.blob();
}

export async function exportOrgJobApplicantsCsv(jobId: string): Promise<Blob> {
  const res = await fetch(`${API_BASE}/organization/export/job/${jobId}/applicants.csv`, {
    headers: { Accept: "text/csv", ...authHeader() },
  });
  if (!res.ok) throw new Error("Failed to export job applicants");
  return res.blob();
}

export interface InterviewDto {
  id: string;
  org_id: string;
  user_id: string;
  placement_id: string | null;
  job_id: string | null;
  scheduled_at: string;
  duration_minutes: number;
  mode: string;
  location: string;
  status: string;
  notes: string;
  created_at: string;
  application_id?: string | null;
  kind?: "human" | "ai";
  deadline?: string | null;
}

export async function fetchOrgInterviews(): Promise<InterviewDto[]> {
  return getJson<InterviewDto[]>("/interviews");
}

export async function createOrgInterview(input: {
  application_id: string;
  scheduled_at: string;
  duration_minutes?: number;
  mode?: string;
  location?: string;
  notes?: string;
}): Promise<InterviewDto> {
  return postJson<InterviewDto>("/interviews", input);
}

export async function updateOrgInterview(
  interviewId: string,
  patch: Partial<Pick<InterviewDto, "scheduled_at" | "duration_minutes" | "mode" | "location" | "status" | "notes">>
): Promise<InterviewDto> {
  return patchJson<InterviewDto>(`/interviews/${interviewId}`, patch);
}

export function interviewIcsUrl(interviewId: string): string {
  return `${API_BASE}/interviews/${interviewId}/ics`;
}

// Admin Applications
export interface AdminApplicationsParams {
  type?: "internship" | "job";
  status?: string;
  placement_id?: string;
  job_id?: string;
  search?: string;
  page?: number;
  page_size?: number;
}

export async function fetchAdminApplications(params?: AdminApplicationsParams): Promise<ApplicationsResponse> {
  const searchParams = new URLSearchParams();
  if (params?.type) searchParams.append("type", params.type);
  if (params?.status) searchParams.append("status", params.status);
  if (params?.placement_id) searchParams.append("placement_id", params.placement_id);
  if (params?.job_id) searchParams.append("job_id", params.job_id);
  if (params?.search) searchParams.append("search", params.search);
  if (params?.page) searchParams.append("page", String(params.page));
  if (params?.page_size) searchParams.append("page_size", String(params.page_size));
  const query = searchParams.toString() ? `?${searchParams.toString()}` : "";
  return getJson<ApplicationsResponse>(`/admin/applications${query}`);
}

export async function exportAdminApplicationsCsv(): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/export/applications.csv`, {
    headers: { Accept: "text/csv", ...authHeader() },
  });
  if (!res.ok) throw new Error("Failed to export applications");
  return res.blob();
}

export interface ApplicationsResponse {
  total: number;
  items: ApplicationDto[];
}

export type { AdminActionLogRead } from "../types";

// Admin Action Logs
export interface AdminActionLogsParams {
  admin_id?: string;
  target_user_id?: string;
  action?: string;
  start_date?: string;
  end_date?: string;
  page?: number;
  page_size?: number;
}

export interface AdminActionLogListResponse {
  total: number;
  items: AdminActionLogRead[];
}

export async function fetchAdminActionLogs(params?: AdminActionLogsParams): Promise<AdminActionLogListResponse> {
  const searchParams = new URLSearchParams();
  if (params?.admin_id) searchParams.append("admin_id", params.admin_id);
  if (params?.target_user_id) searchParams.append("target_user_id", params.target_user_id);
  if (params?.action) searchParams.append("action", params.action);
  if (params?.start_date) searchParams.append("start_date", params.start_date);
  if (params?.end_date) searchParams.append("end_date", params.end_date);
  if (params?.page) searchParams.append("page", String(params.page));
  if (params?.page_size) searchParams.append("page_size", String(params.page_size));
  const query = searchParams.toString() ? `?${searchParams.toString()}` : "";
  return getJson<AdminActionLogListResponse>(`/admin/action-logs${query}`);
}

export interface InternshipPostingInput {
  title: string;
  courses: string[];
  grade: string;
  loc: string;
  mode: string;
  duration: string;
  stipend: string;
  slots: number;
  about: string;
  duties: string[];
  requirements: string[];
  docs: string[];
  testimonial: boolean;
  published_at: string;
  closes_at: string;
  starts_at: string;
  // Opportunity type: internship | gig | entry_level
  opportunity_type: string;
  // Gig-specific fields
  duration_hours?: number | null;
  budget_range?: string | null;
  milestones?: string[] | null;
  remote_ok?: boolean | null;
  // Entry-level specific fields
  salary_range?: string | null;
  probation_period?: string | null;
  training_included?: boolean | null;
  career_path?: string | null;
  // Skill requirements (for matching)
  skills_required?: string[] | null;
}

export async function fetchOrganizationInternships(): Promise<Placement[]> {
  const data = await getJson<ApiListResponse<ApiPlacement>>(
    "/organization/internships"
  );
  return data.items.map(mapPlacement);
}

export async function createOrganizationInternship(
  input: InternshipPostingInput
): Promise<Placement> {
  const data = await postJson<ApiPlacement>("/organization/internships", input);
  return mapPlacement(data);
}

export async function fetchInternshipReviewQueue(): Promise<Placement[]> {
  const data = await getJson<ApiListResponse<ApiPlacement>>(
    "/admin/internships/review"
  );
  return data.items.map(mapPlacement);
}

export interface AdminPlacementListParams {
  reviewStatus?: string;
  status?: string;
  orgId?: string;
  search?: string;
  page?: number;
  pageSize?: number;
}

export interface PlacementListResponse {
  total: number;
  items: Placement[];
}

export async function fetchAdminPlacements(
  params?: AdminPlacementListParams
): Promise<PlacementListResponse> {
  const searchParams = new URLSearchParams();
  if (params?.reviewStatus) searchParams.append("review_status", params.reviewStatus);
  if (params?.status) searchParams.append("status", params.status);
  if (params?.orgId) searchParams.append("org_id", params.orgId);
  if (params?.search) searchParams.append("search", params.search);
  if (params?.page) searchParams.append("page", String(params.page));
  if (params?.pageSize) searchParams.append("page_size", String(params.pageSize));
  const query = searchParams.toString() ? `?${searchParams.toString()}` : "";
  const data = await getJson<ApiListResponse<ApiPlacement>>(`/admin/placements${query}`);
  return {
    total: data.total,
    items: data.items.map(mapPlacement),
  };
}

export async function reviewInternship(
  internshipId: string,
  decision: "approved" | "rejected",
  reason = ""
): Promise<Placement> {
  const data = await patchJson<ApiPlacement>(
    `/admin/internships/${internshipId}/review`,
    { decision, reason }
  );
  return mapPlacement(data);
}

export async function closePlacement(
  placementId: string
): Promise<Placement> {
  const data = await patchJson<ApiPlacement>(
    `/admin/placements/${placementId}/close`,
    {}
  );
  return mapPlacement(data);
}

export async function reopenPlacement(
  placementId: string
): Promise<Placement> {
  const data = await patchJson<ApiPlacement>(
    `/admin/placements/${placementId}/reopen`,
    {}
  );
  return mapPlacement(data);
}

export interface PlacementRequirementsInput {
  courses?: string[];
  grade?: string;
  docs?: string[];
  testimonial?: boolean;
  requirements?: string[];
}

export async function updatePlacementRequirementsApi(
  placementId: string,
  input: PlacementRequirementsInput
): Promise<Placement> {
  const data = await patchJson<ApiPlacement>(
    `/placements/${placementId}/requirements`,
    input
  );
  return mapPlacement(data);
}

// GET /placements -> placements plus the orgs referenced by them (deduped from
// the nested `org` the repository resolves, so we don't need a separate
// /organisations endpoint).
export async function fetchCatalog(opportunityType?: string): Promise<Catalog> {
  const params = new URLSearchParams();
  if (opportunityType) params.append("opportunity_type", opportunityType);
  const query = params.toString() ? `?${params.toString()}` : "";
  const data = await getJson<ApiListResponse<ApiPlacement>>(`/placements${query}`);
  const placements = data.items.map(mapPlacement);
  const byId = new Map<string, Org>();
  for (const p of data.items) {
    if (p.org && !byId.has(p.org.id)) byId.set(p.org.id, mapOrg(p.org));
  }
  return { placements, orgs: [...byId.values()] };
}

// ---- Catalogue metadata (the tables the frontend used to hardcode) --------

export interface CatalogSkill {
  name: string;
  category: string;
  keywords: string[];
}

export interface CatalogMeta {
  courses: string[];
  orgTypes: string[];
  locations: string[];
  gradeRules: Record<string, number>;
  docTypes: string[];
  requiredSkills: Record<string, string[]>;
  skills: CatalogSkill[];
}

// GET /placements/meta -> filter values derived from the live catalog, plus the
// grade thresholds, skill taxonomy and per-placement requirements owned by the
// backend matching domain.
export async function fetchCatalogMeta(): Promise<CatalogMeta> {
  const d = await getJson<{
    courses: string[];
    org_types: string[];
    locations: string[];
    grade_rules: Record<string, number>;
    document_types?: string[];
    required_skills: Record<string, string[]>;
    skills: CatalogSkill[];
  }>("/placements/meta");
  return {
    courses: d.courses,
    orgTypes: d.org_types,
    locations: d.locations,
    gradeRules: d.grade_rules,
    docTypes: d.document_types ?? [],
    requiredSkills: d.required_skills,
    skills: d.skills,
  };
}

// ---- Saved placements (bookmarks) -----------------------------------------

// GET /saved -> the ids the authenticated user has bookmarked. Identity is the
// Bearer token (authHeader), so no user_id is sent.
export async function fetchSaved(): Promise<string[]> {
  const data = await getJson<{ saved_ids: string[] }>("/saved");
  return data.saved_ids;
}

// POST /saved/toggle -> flips the bookmark and returns the new flag plus the
// full updated shortlist, so the client can reconcile without a second GET.
export async function toggleSavedApi(
  placementId: string
): Promise<{ saved: boolean; savedIds: string[] }> {
  const data = await postJson<{ saved: boolean; saved_ids: string[] }>(
    "/saved/toggle",
    { placement_id: placementId }
  );
  return { saved: data.saved, savedIds: data.saved_ids };
}

// ---- Applications ----------------------------------------------------------

export interface StudentProfileDto {
  user_id: string;
  course: string;
  year: string;
  cgpa: number;
  university: string;
  skills: string[];
  talent_search_opt_in?: boolean;
  skills_confidence: Record<string, number>;
  skills_source: Record<string, string>;
}

export interface ApplicationPackDto {
  user_id: string;
  statement: string;
  targets: string[];
}

export async function fetchApplicationPack(): Promise<ApplicationPackDto> {
  return getJson<ApplicationPackDto>("/application-pack");
}

export async function updateApplicationPack(
  pack: Omit<ApplicationPackDto, "user_id">
): Promise<ApplicationPackDto> {
  return fetch(`${API_BASE}/application-pack`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...authHeader(),
    },
    body: JSON.stringify(pack),
  }).then(async (res) => {
    if (!res.ok) await readError(res, "/application-pack");
    return (await res.json()) as ApplicationPackDto;
  });
}

export interface ResumeDto {
  filename: string;
  content_type: string;
  size_bytes: number;
  uploaded_at: string;
}

export async function fetchResume(): Promise<ResumeDto | null> {
  return getJsonOrNull<ResumeDto>("/resume");
}

export async function uploadResume(file: File): Promise<ResumeDto> {
  const body = new FormData();
  body.append("file", file);
  const res = await fetch(`${API_BASE}/resume`, {
    method: "PUT",
    headers: authHeader(),
    body,
  });
  if (!res.ok) await readError(res, "/resume");
  return (await res.json()) as ResumeDto;
}

export interface StudentDocumentDto {
  id: string;
  user_id: string;
  document_type: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  status: string;
  rejection_reason: string;
  uploaded_at: string;
  is_public: boolean;
}

export async function fetchStudentDocuments(): Promise<StudentDocumentDto[]> {
  const data = await getJson<{ items: StudentDocumentDto[] }>("/documents");
  return data.items;
}

export async function uploadStudentDocument(
  documentType: string,
  file: File
): Promise<StudentDocumentDto> {
  const body = new FormData();
  body.append("file", file);
  const res = await fetch(`${API_BASE}/documents/${documentType}`, {
    method: "PUT",
    headers: authHeader(),
    body,
  });
  if (!res.ok) await readError(res, `/documents/${documentType}`);
  return (await res.json()) as StudentDocumentDto;
}

export async function toggleDocumentPublic(
  documentId: string,
  isPublic: boolean
): Promise<StudentDocumentDto> {
  const res = await fetch(`${API_BASE}/admin/documents/${documentId}/public`, {
    method: "PATCH",
    headers: {
      ...authHeader(),
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ is_public: isPublic }),
  });
  if (!res.ok) await readError(res, `/admin/documents/${documentId}/public`);
  return (await res.json()) as StudentDocumentDto;
}

export async function fetchStudentProfile(): Promise<StudentProfileDto> {
  return getJson<StudentProfileDto>("/profile");
}

export async function updateStudentProfile(
  profile: Omit<StudentProfileDto, "user_id">
): Promise<StudentProfileDto> {
  return fetch(`${API_BASE}/profile`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...authHeader(),
    },
    body: JSON.stringify(profile),
  }).then(async (res) => {
    if (!res.ok) await readError(res, "/profile");
    return (await res.json()) as StudentProfileDto;
  });
}

export interface SkillSuggestionDto {
  name: string;
  category: string;
  demand: number;
  placement_ids: string[];
}

export interface SkillSuggestionListDto {
  total: number;
  items: SkillSuggestionDto[];
}

/** The course is what makes a suggestion relevant, so it has to travel: without
 * it the endpoint answers with an empty list and the panel looks permanently
 * solved. */
export async function fetchSkillSuggestions(
  course = ""
): Promise<SkillSuggestionListDto> {
  const query = course ? `?course=${encodeURIComponent(course)}` : "";
  return getJson<SkillSuggestionListDto>(`/skills/suggestions${query}`);
}

export interface SkillMatchItemDto {
  name: string;
  category: string;
  /** 0 when the matcher had no opinion, 1-3 mirror the profile's rating scale. */
  level: number;
  reason: string;
  owned: boolean;
}

export interface SkillMatchDto {
  total: number;
  items: SkillMatchItemDto[];
  /** "ai" or "keywords" — say which one answered rather than implying both did. */
  source: string;
  note: string;
}

/** Reads a free-text introduction and names the platform skills it evidences. */
export async function matchSkillsFromBio(
  text: string,
  skills: string[] = []
): Promise<SkillMatchDto> {
  return postJson<SkillMatchDto>("/skills/match", { text, skills });
}

export interface RankedPlacementDto {
  placement: ApiPlacement;
  match: {
    score: number;
    matched: string[];
    missing: string[];
    course_fit: boolean;
    grade_fit: boolean;
  };
}

export interface MatchDto {
  total: number;
  items: RankedPlacementDto[];
}

// POST /applications -> submit as the authenticated user (idempotent
// server-side: re-applying returns the existing record). Throws on 404 (unknown
// placement) or 409 (closed).
export async function applyApi(
  placementId: string,
  statement: string
): Promise<ApplicationDto> {
  return postJson<ApplicationDto>("/applications", {
    placement_id: placementId,
    statement,
  });
}

export async function fetchApplications(): Promise<ApplicationDto[]> {
  const data = await getJson<ApiListResponse<ApplicationDto>>("/applications");
  return data.items;
}

export async function withdrawApplicationApi(
  applicationId: string
): Promise<ApplicationDto> {
  return postJson<ApplicationDto>(
    `/applications/${applicationId}/withdraw`,
    {}
  );
}

export interface RankedPlacement {
  placement: Placement;
  match: {
    score: number;
    matched: string[];
    missing: string[];
    courseFit: boolean;
    gradeFit: boolean;
  };
}

export interface MatchResponse {
  total: number;
  items: RankedPlacement[];
}

export async function fetchRecommendedInternships(
  skills: string[],
  course: string,
  cgpa: number,
  limit = 6,
  opportunityType?: string,
  skillsConfidence: Record<string, number> = {}
): Promise<MatchResponse> {
  const data = await postJson<MatchDto>("/match", {
    skills,
    course,
    cgpa,
    limit,
    opportunity_type: opportunityType,
    skills_confidence: skillsConfidence,
  });
  return {
    total: data.total,
    items: data.items.map((item) => ({
      placement: mapPlacement(item.placement),
      match: {
        score: item.match.score,
        matched: item.match.matched,
        missing: item.match.missing,
        courseFit: item.match.course_fit,
        gradeFit: item.match.grade_fit,
      },
    })),
  };
}
  
  // ---- AI Enrichment --------------------------------------------------------

  export interface EnrichmentRequest {
    personal_statement: string;
    existing_skills: string[];
  }

  export interface SkillCompetencyDto {
    skill_id: string;
    canonical_name: string;
    aliases: string[];
    category: string;
    proficiency: number;
    confidence_score: number;
    evidence: string[];
    years_experience: number;
    learning_velocity: number;
  }

  export interface SoftSkillProfileDto {
    leadership: number;
    communication: number;
    teamwork: number;
    adaptability: number;
    problem_solving: number;
    initiative: number;
    organization: number;
    cultural_awareness: number;
  }

  export interface CareerTrajectoryDto {
    current_stage: string;
    target_roles: string[];
    career_aspirations: string[];
    domain_interests: string[];
    learning_goals: string[];
    work_preferences: string;
    values_signals: string[];
  }

  export interface CulturalValuesDto {
    autonomy_preference: number;
    mission_alignment: number;
    collaboration_style: string;
    risk_tolerance: number;
    learning_appetite: number;
    work_life_integration: number;
    feedback_receptivity: number;
    diversity_value: number;
  }

  export interface AdvancedStudentProfileDto {
    user_id: string;
    skills: SkillCompetencyDto[];
    career_trajectory: CareerTrajectoryDto;
    soft_skills: SoftSkillProfileDto;
    cultural_values: CulturalValuesDto;
    profile_embedding: number[];
    skills_embedding: number[];
    bio_embedding: number[];
    course: string;
    university: string;
    cgpa: number;
    graduation_year: number;
    location_preferences: string[];
    remote_ok: boolean;
    availability: string;
  }

  export interface EnrichmentResponse {
    profile: AdvancedStudentProfileDto;
    message: string;
  }

  export async function enrichProfile(
    personalStatement: string,
    existingSkills: string[] = []
  ): Promise<AdvancedStudentProfileDto> {
    const data = await postJson<EnrichmentResponse>("/enrich", {
      personal_statement: personalStatement,
      existing_skills: existingSkills,
    });
    return data.profile;
  }

  export async function checkEnrichmentStatus(): Promise<{ configured: boolean; model: string | null }> {
    return getJson<{ configured: boolean; model: string | null }>("/enrich/status");
  }

  // ---- Subscription (host-org placement-fee plan) ---------------------------

export interface SubscriptionDto {
  org_id: string;
  plan: string;
  billing_cycle: string;
  payment_gateway: string;
  seats: number;
  since: string;
  status: string;
  current_period_start: string | null;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
  is_premium: boolean;
}

// GET /billing/subscriptions/current -> the authenticated org's live plan (defaults to Free).
export async function fetchSubscription(): Promise<SubscriptionDto> {
  return getJson<SubscriptionDto>("/billing/subscriptions/current");
}

export async function createSubscriptionApi(
  plan: string,
  billing_cycle: "monthly" | "annual",
  payment_gateway: string,
  payment_method_id?: string,
  terms_accepted = false
): Promise<SubscriptionDto> {
  return postJson<SubscriptionDto>("/billing/subscriptions", {
    plan,
    billing_cycle,
    payment_gateway,
    payment_method_id,
    terms_accepted,
  });
}

export async function updateSubscriptionApi(
  plan?: string,
  billing_cycle?: "monthly" | "annual"
): Promise<SubscriptionDto> {
  return patchJson<SubscriptionDto>("/billing/subscriptions/current", {
    plan,
    billing_cycle,
  });
}

export async function cancelSubscriptionApi(): Promise<SubscriptionDto> {
  return postJson<SubscriptionDto>("/billing/subscriptions/current/cancel", {});
}

export async function resumeSubscriptionApi(): Promise<SubscriptionDto> {
  return postJson<SubscriptionDto>("/billing/subscriptions/current/resume", {});
}

// ---- Checkout (Amazon-style one-page flow) ----

export interface CheckoutPreviewRequest {
  plan?: string;
  billing_cycle?: "monthly" | "annual";
  payment_gateway?: string;
}

export interface CheckoutPreviewResponse {
  plan: string;
  billing_cycle: string;
  payment_gateway: string;
  currency: string;
  period: string;
  line_items: Array<{ description: string; quantity: number; unit_amount_cents: number; amount_cents: number }>;
  subtotal_cents: number;
  tax_cents: number;
  total_cents: number;
  gateway: string;
  supported_currencies: string[];
}

export interface CheckoutRequest {
  plan: string;
  billing_cycle: "monthly" | "annual";
  payment_gateway: string;
  payment_method_id?: string;
  idempotency_key?: string;
  billing_details?: Record<string, unknown>;
  terms_accepted: boolean;
}

export interface CheckoutResponse {
  subscription: SubscriptionDto | null;
  invoice: InvoiceResponse | null;
  transaction: TransactionResponse | null;
  replayed: boolean;
}

export async function previewCheckoutApi(
  payload: CheckoutPreviewRequest
): Promise<CheckoutPreviewResponse> {
  return postJson<CheckoutPreviewResponse>("/billing/checkout/preview", {
    plan: payload.plan ?? "Pro",
    billing_cycle: payload.billing_cycle ?? "monthly",
    payment_gateway: payload.payment_gateway ?? "stripe",
  });
}

export async function checkoutApi(
  payload: CheckoutRequest
): Promise<CheckoutResponse> {
  return postJson<CheckoutResponse>("/billing/checkout", {
    plan: payload.plan,
    billing_cycle: payload.billing_cycle,
    payment_gateway: payload.payment_gateway,
    payment_method_id: payload.payment_method_id,
    idempotency_key: payload.idempotency_key,
    billing_details: payload.billing_details,
    terms_accepted: payload.terms_accepted,
  });
}

// ---- Payment methods ----

export interface PaymentMethodRequest {
  type: string;
  details?: Record<string, unknown>;
  gateway_payment_method_id?: string;
}

export interface PaymentMethodResponse {
  id: string;
  org_id: string;
  type: string;
  details: Record<string, unknown>;
  is_default: boolean;
  gateway_payment_method_id: string | null;
  created_at: string;
}

export async function fetchPaymentMethods(): Promise<PaymentMethodResponse[]> {
  return getJson<PaymentMethodResponse[]>("/billing/payment-methods");
}

export async function addPaymentMethodApi(
  payload: PaymentMethodRequest
): Promise<PaymentMethodResponse> {
  return postJson<PaymentMethodResponse>("/billing/payment-methods", {
    type: payload.type,
    details: payload.details ?? {},
    gateway_payment_method_id: payload.gateway_payment_method_id,
  });
}

export async function deletePaymentMethodApi(paymentMethodId: string): Promise<{ message: string }> {
  return deleteJson<{ message: string }>(`/billing/payment-methods/${paymentMethodId}`);
}

export async function setDefaultPaymentMethodApi(paymentMethodId: string): Promise<{ message: string }> {
  return postJson<{ message: string }>(`/billing/payment-methods/${paymentMethodId}/default`, {});
}

export async function fetchInvoices(
  status?: string
): Promise<InvoiceResponse[]> {
  const params = status ? `?status=${status}` : "";
  return getJson<InvoiceResponse[]>(`/billing/invoices${params}`);
}

export async function fetchTransactions(
  status?: string
): Promise<TransactionResponse[]> {
  const params = status ? `?status=${status}` : "";
  return getJson<TransactionResponse[]>(`/billing/transactions${params}`);
}

export async function payInvoiceApi(
  invoice_id: string,
  payment_method_id: string
): Promise<TransactionResponse> {
  return postJson<TransactionResponse>(`/billing/invoices/${invoice_id}/pay`, {
    payment_method_id,
    terms_accepted: true,
  });
}

export async function fetchGateways(): Promise<GatewayOption[]> {
  const data = await getJson<{ gateways: GatewayOption[]; sandbox_mode?: boolean }>("/billing/gateways");
  return data.gateways;
}

/** Whether the server settles payments locally (development/test only). */
export async function fetchBillingSandbox(): Promise<boolean> {
  const data = await getJson<{ sandbox_mode?: boolean }>("/billing/gateways");
  return Boolean(data.sandbox_mode);
}

export interface EmployerBillingUsage {
  plan: string;
  billing_cycle: string;
  status: string;
  is_premium?: boolean;
  /** Owner or admin of the organisation — only they can change billing. */
  can_manage?: boolean;
  current_jobs?: number;
  job_limit?: number;
  remaining_jobs?: number | null;
  current_period_start: string | null;
  current_period_end: string | null;
  seats: number;
  current_placements: number;
  placement_limit: number;
  remaining_placements: number | null;
}

export async function fetchEmployerBillingUsage(): Promise<EmployerBillingUsage> {
  return getJson<EmployerBillingUsage>("/billing/usage");
}

export async function fetchStudentUsage(): Promise<StudentUsageDto> {
  return getJson<StudentUsageDto>("/billing/student/usage");
}

export interface PaymentDetailsPayload {
  method: "card" | "mobile_money";
  brand?: string;
  last4?: string;
  cardholder?: string;
  expiry?: string;
  network?: string;
  phone_last4?: string;
}

export async function checkoutStudentPlan(
  billing_email: string,
  idempotency_key: string,
  terms_accepted: boolean,
  payment_gateway: "stripe" | "flutterwave" = "stripe",
  payment_details?: PaymentDetailsPayload,
): Promise<StudentCheckoutResponse> {
  return postJson<StudentCheckoutResponse>("/billing/student/checkout", {
    billing_email,
    idempotency_key,
    terms_accepted,
    payment_gateway,
    ...(payment_details ? { payment_details } : {}),
  });
}

export async function cancelStudentSubscription(): Promise<StudentPlanDto> {
  return postJson<StudentPlanDto>("/billing/student/subscription/cancel", {});
}

export async function resumeStudentSubscription(): Promise<StudentPlanDto> {
  return postJson<StudentPlanDto>("/billing/student/subscription/resume", {});
}

export async function fetchStudentInvoices(): Promise<StudentInvoiceResponse[]> {
  return getJson<StudentInvoiceResponse[]>("/billing/student/invoices");
}

export async function payStudentInvoiceApi(
  invoice_id: string,
  payment_method_id: string,
  payment_gateway: "stripe" | "flutterwave" = "stripe",
  payment_details?: PaymentDetailsPayload,
): Promise<TransactionResponse> {
  return postJson<TransactionResponse>(`/billing/student/invoices/${invoice_id}/pay`, {
    payment_method_id,
    terms_accepted: true,
    payment_gateway,
    ...(payment_details ? { payment_details } : {}),
  });
}

export interface PaymentSessionResponse {
  hosted_url: string;
  reference: string;
  amount_cents: number;
  currency: string;
  gateway: string;
  mode: string;
  invoice_number: string;
}

export async function startPaymentSession(
  invoice_id: string,
  terms_accepted: boolean
): Promise<PaymentSessionResponse> {
  return postJson<PaymentSessionResponse>("/billing/payments/initialize", {
    invoice_id,
    terms_accepted,
  });
}

export async function voidInvoiceAdmin(invoice_id: string, reason: string): Promise<{ invoice_id: string; status: string }> {
  return postJson(`/billing/admin/invoices/${encodeURIComponent(invoice_id)}/void`, { reason });
}

export async function fetchPaymentStatus(invoice_id: string): Promise<{
  invoice_id: string;
  status: string;
  paid_at: string | null;
  amount_cents: number;
  currency: string;
  paid: boolean;
}> {
  return getJson(`/billing/payments/status?invoice_id=${encodeURIComponent(invoice_id)}`);
}

export async function startStudentPlusSession(payload: {
  billing_email?: string;
  idempotency_key: string;
  terms_accepted: boolean;
  payment_gateway?: "stripe" | "flutterwave";
}): Promise<{ session: PaymentSessionResponse; invoice: StudentInvoiceResponse }> {
  return postJson("/billing/student/plus/session", payload);
}

export async function startEmployerSubscriptionSession(payload: {
  plan?: "Pro";
  billing_cycle?: "monthly" | "annual";
  billing_email?: string;
  idempotency_key: string;
  terms_accepted: boolean;
  payment_gateway?: "stripe" | "flutterwave";
}): Promise<{ session: PaymentSessionResponse; invoice: InvoiceResponse }> {
  return postJson("/billing/employer/subscription/session", payload);
}

export async function fetchAdminRevenue(): Promise<AdminRevenueResponse> {
  return getJson<AdminRevenueResponse>("/billing/admin/revenue");
}

export async function fetchAdminInvoices(params?: {
  status?: string;
  org_id?: string;
}): Promise<InvoiceResponse[]> {
  const searchParams = new URLSearchParams();
  if (params?.status) searchParams.append("status", params.status);
  if (params?.org_id) searchParams.append("org_id", params.org_id);
  return getJson<InvoiceResponse[]>(`/billing/admin/invoices?${searchParams.toString()}`);
}

export interface AdminPayerRow {
  kind: "student" | "employer";
  id: string;
  name: string;
  email: string;
  plan: string;
  invoice_count: number;
  paid_count: number;
  total_paid_cents: number;
  outstanding_cents: number;
  last_payment_at: string | null;
}

export interface AdminPayerProfile {
  payer: AdminPayerRow & { kind: "student" | "employer"; id: string; name: string; email: string };
  plan: any;
  usage: any;
  invoices: InvoiceResponse[];
  transactions: TransactionResponse[];
}

export async function fetchAdminPayers(params?: {
  search?: string;
  kind?: "student" | "employer";
}): Promise<AdminPayerRow[]> {
  const searchParams = new URLSearchParams();
  if (params?.search) searchParams.append("search", params.search);
  if (params?.kind) searchParams.append("kind", params.kind);
  const query = searchParams.toString() ? `?${searchParams.toString()}` : "";
  return getJson<AdminPayerRow[]>(`/billing/admin/payers${query}`);
}

export async function fetchAdminPayerProfile(kind: "student" | "employer", payerId: string): Promise<AdminPayerProfile> {
  return getJson<AdminPayerProfile>(`/billing/admin/payers/${kind}/${encodeURIComponent(payerId)}`);
}

export async function fetchAdminRevenueStats(): Promise<AdminRevenueStatsResponse> {
  return getJson<AdminRevenueStatsResponse>("/billing/admin/stats");
}

export interface GatewayOption {
  id: string;
  name: string;
  currencies: string[];
  recommended?: boolean;
  live?: boolean;
}

export interface StudentUsageDto {
  id: string;
  month: string;
  application_count: number;
  billed_count: number;
  last_billed_at: string | null;
  free_limit: number;
  application_limit: number;
  plan: string;
  subscription_status: string;
  price_cents: number;
  checkout_enabled: boolean;
  current_period_start: string | null;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
  overage_apps: number;
  overage_cents: number;
  unpaid_invoice_id: string | null;
}

export interface StudentPlanDto {
  plan: string;
  status: string;
  billing_cycle: string | null;
  application_limit: number;
  price_cents: number;
  current_period_start: string | null;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
}

export interface StudentCheckoutResponse {
  plan: StudentPlanDto;
  invoice: StudentInvoiceResponse;
  transaction: TransactionResponse;
}

export interface StudentInvoiceResponse {
  id: string;
  amount_cents: number;
  currency: string;
  status: string;
  invoice_number: string;
  description: string | null;
  due_date: string | null;
  paid_at: string | null;
  payment_gateway: string | null;
  created_at: string;
}

export interface AdminRevenueResponse {
  total_revenue_cents: number;
  total_revenue_usd: number;
  period: { start: string; end: string };
  by_gateway: Array<{ gateway: string; count: number; revenue_cents: number; revenue_usd: number }>;
  by_plan: Array<{ plan: string; subscriptions: number }>;
}

export async function fetchAdminTransactions(params?: {
  status?: string;
  org_id?: string;
}): Promise<TransactionResponse[]> {
  const searchParams = new URLSearchParams();
  if (params?.status) searchParams.append("status", params.status);
  if (params?.org_id) searchParams.append("org_id", params.org_id);
  return getJson<TransactionResponse[]>(`/billing/admin/transactions?${searchParams.toString()}`);
}

export interface AdminRevenueStatsResponse {
  total_students: number;
  active_subscriptions: number;
  total_revenue_cents: number;
  overage_revenue_cents: number;
  collection_rate: number;
}

export interface InvoiceResponse {
  id: string;
  org_id: string | null;
  user_id?: string | null;
  subscription_id: string | null;
  amount_cents: number;
  currency: string;
  status: string;
  invoice_number: string;
  description: string | null;
  line_items: Record<string, unknown>[];
  metadata: Record<string, unknown>;
  due_date: string | null;
  paid_at: string | null;
  payment_gateway: string | null;
  gateway_invoice_id: string | null;
  gateway_payment_intent_id: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface TransactionResponse {
  id: string;
  org_id: string | null;
  user_id?: string | null;
  invoice_id: string | null;
  subscription_id: string | null;
  amount_cents: number;
  currency: string;
  type: string;
  status: string;
  payment_gateway: string;
  gateway_transaction_id: string | null;
  gateway_response: Record<string, unknown>;
  description: string | null;
  metadata: Record<string, unknown>;
  idempotency_key: string | null;
  created_at: string | null;
  processed_at: string | null;
}

// ---- AI advisor ------------------------------------------------------------

// POST /advisor -> a Groq-generated reply grounded by the server-side matcher.
// Throws when Groq isn't configured (503) so the caller can fall back to the
// built-in deterministic assistant.
export interface AdvisorAction {
  type: string;
  label: string;
  payload: Record<string, unknown>;
}

export interface AdvisorResponse {
  reply: string;
  actions: AdvisorAction[];
}

export async function askAdvisor(
  message: string,
  skills: string[],
  course: string,
  cgpa: number,
  role: string = "student",
  history: { id: string; who: string; text: string }[] = [],
  isFirstMessage: boolean = false
): Promise<AdvisorResponse> {
  const data = await postJson<AdvisorResponse>("/advisor", {
    message,
    skills,
    course,
    cgpa,
    role,
    history,
    is_first_message: isFirstMessage,
  });
  return data;
}

// ---- Admin document verification ------------------------------------------

export interface StudentDocumentRead {
  id: string;
  user_id: string;
  document_type: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  status: string;
  rejection_reason: string;
  uploaded_at: string;
  is_public: boolean;
}

export async function fetchAllStudentDocuments(
  status?: string
): Promise<StudentDocumentRead[]> {
  const params = status ? `?status=${status}` : "";
  return getJson<StudentDocumentRead[]>(`/admin/documents${params}`);
}

export async function fetchAdminStudentDocumentFile(
  documentId: string,
  download = false
): Promise<{ blob: Blob; contentType: string }> {
  const path = `/admin/documents/${encodeURIComponent(documentId)}/file${download ? "?download=true" : ""}`;
  const response = await fetch(`${API_BASE}${path}`, {
    headers: authHeader(),
  });
  if (!response.ok) await readError(response, path);
  const blob = await response.blob();
  return {
    blob,
    contentType: response.headers.get("content-type") || blob.type,
  };
}

export async function verifyStudentDocument(
  documentId: string,
  status: "verified" | "rejected",
  rejectionReason = ""
): Promise<StudentDocumentRead> {
  return patchJson<StudentDocumentRead>(`/admin/documents/${documentId}/verify`, {
    status,
    rejection_reason: rejectionReason,
  });
}

// ---- Admin dashboard ------------------------------------------------------

export interface AdminDashboardMetrics {
  open_placements: number;
  pending_documents: number;
  students_placed: number;
  placement_record_complete: number;
  total_users: number;
  users_by_role: Record<string, number>;
  total_organizations: number;
  total_applications: number;
  total_revenue_cents: number;
  verification_rate: number;
  org_types: Record<string, number>;
}

export interface AdminQueueItemRead {
  n: string;
  i: string;
  c: string;
  y: string;
  p: string;
  d: string;
  st: string;
}

export interface AdminQueueListResponse {
  total: number;
  items: AdminQueueItemRead[];
}

export interface AdminActivityItem {
  who: string;
  action: string;
  time: string;
}

export async function fetchAdminMetrics(): Promise<AdminDashboardMetrics> {
  return getJson<AdminDashboardMetrics>("/admin/metrics");
}

export async function fetchAdminQueue(): Promise<AdminQueueListResponse> {
  return getJson<AdminQueueListResponse>("/admin/queue");
}

export async function fetchAdminActivity(): Promise<AdminActivityItem[]> {
  return getJson<AdminActivityItem[]>("/admin/activity");
}

// ---- Admin Reports ------------------------------------------------------

export interface ReportFilters {
  start_date?: string;
  end_date?: string;
  org_id?: string;
  placement_id?: string;
}

export interface PlacementReportItem {
  placement_id: string;
  title: string;
  organization: string;
  org_type: string;
  status: string;
  review_status: string;
  published_at: string;
  closes_at: string;
  starts_at: string;
  slots: number;
  applicants: number;
  filled: number;
  stipend: string;
  location: string;
  mode: string;
}

export interface PlacementReportResponse {
  total: number;
  items: PlacementReportItem[];
  summary: Record<string, any>;
}

export interface ApplicationReportItem {
  application_id: string;
  type: string;
  user_id: string;
  user_name: string;
  user_email: string;
  user_role: string;
  placement_id?: string;
  placement_title?: string;
  job_id?: string;
  job_title?: string;
  organization?: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface ApplicationReportResponse {
  total: number;
  items: ApplicationReportItem[];
  summary: Record<string, any>;
}

export interface HireReportItem {
  application_id: string;
  user_id: string;
  user_name: string;
  user_email: string;
  placement_id: string;
  placement_title: string;
  organization: string;
  org_type: string;
  hired_at: string;
  stipend: string;
  duration: string;
}

export interface HireReportResponse {
  total: number;
  items: HireReportItem[];
  summary: Record<string, any>;
}

export interface VerificationReportItem {
  document_id: string;
  user_id: string;
  user_name: string;
  user_email: string;
  document_type: string;
  filename: string;
  status: string;
  uploaded_at: string;
  verified_at?: string;
  verified_by?: string;
  rejection_reason: string;
}

export interface VerificationReportResponse {
  total: number;
  items: VerificationReportItem[];
  summary: Record<string, any>;
}

export async function fetchPlacementsReport(filters?: ReportFilters): Promise<PlacementReportResponse> {
  return postJson<PlacementReportResponse>("/admin/reports/placements", filters || {});
}

export async function fetchApplicationsReport(filters?: ReportFilters): Promise<ApplicationReportResponse> {
  return postJson<ApplicationReportResponse>("/admin/reports/applications", filters || {});
}

export async function fetchHiresReport(filters?: ReportFilters): Promise<HireReportResponse> {
  return postJson<HireReportResponse>("/admin/reports/hires", filters || {});
}

export async function fetchVerificationReport(filters?: ReportFilters): Promise<VerificationReportResponse> {
  return postJson<VerificationReportResponse>("/admin/reports/verification", filters || {});
}

export async function exportPlacementsReportCsv(filters?: ReportFilters): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/export/reports/placements.csv`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/csv",
      ...authHeader(),
    },
    body: JSON.stringify(filters || {}),
  });
  if (!res.ok) throw new Error("Failed to export placements report");
  return res.blob();
}

export async function exportApplicationsReportCsv(filters?: ReportFilters): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/export/reports/applications.csv`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/csv",
      ...authHeader(),
    },
    body: JSON.stringify(filters || {}),
  });
  if (!res.ok) throw new Error("Failed to export applications report");
  return res.blob();
}

export async function exportHiresReportCsv(filters?: ReportFilters): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/export/reports/hires.csv`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/csv",
      ...authHeader(),
    },
    body: JSON.stringify(filters || {}),
  });
  if (!res.ok) throw new Error("Failed to export hires report");
  return res.blob();
}

export async function exportVerificationReportCsv(filters?: ReportFilters): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/export/reports/verification.csv`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/csv",
      ...authHeader(),
    },
    body: JSON.stringify(filters || {}),
  });
  if (!res.ok) throw new Error("Failed to export verification report");
  return res.blob();
}

export interface OrganizationRead {
  id: string;
  name: string;
  type: string;
  sector: string;
  loc: string;
  seal: string;
  about: string;
  billing_email: string | null;
  tax_id: string | null;
  billing_address: Record<string, any>;
  created_at: string;
  is_active: boolean;
}

export interface OrganizationListResponse {
  total: number;
  items: OrganizationRead[];
}

export interface OrganizationDetailResponse {
  organization: OrganizationRead;
  stats: Record<string, any>;
  active_placements: number;
  total_hired: number;
  total_revenue_cents: number;
  compliance_score: number;
  active_postings: number;
  subscription: {
    plan: string;
    billing: string;
    seats: number;
    status: string;
  };
  billing_email?: string;
  tax_id?: string;
}

export interface OrganizationSanctionRequest {
  action: "suspend" | "unsuspend" | "sanction";
  reason: string;
}

export interface OrganizationSanctionResponse {
  organization: OrganizationRead;
  action: string;
  reason: string;
  message: string;
}

export interface OrganizationListResponse {
  total: number;
  items: OrganizationRead[];
}

// ---- Admin dashboard ------------------------------------------------------

export interface AdminDashboardMetrics {
  open_placements: number;
  pending_documents: number;
  students_placed: number;
  placement_record_complete: number;
  total_users: number;
  users_by_role: Record<string, number>;
  total_organizations: number;
  total_applications: number;
  total_revenue_cents: number;
  verification_rate: number;
  org_types: Record<string, number>;
}

// ---- Organization Management ----------------------------------------------

export async function fetchOrganizationList(params?: {
  status?: string;
  orgType?: string;
  page?: number;
  pageSize?: number;
}): Promise<OrganizationListResponse> {
  const searchParams = new URLSearchParams();
  if (params?.status) searchParams.append("status", params.status);
  if (params?.orgType) searchParams.append("org_type", params.orgType);
  if (params?.page) searchParams.append("page", String(params.page));
  if (params?.pageSize) searchParams.append("page_size", String(params.pageSize));
  const query = searchParams.toString() ? `?${searchParams.toString()}` : "";
  return getJson<OrganizationListResponse>(`/admin/organizations${query}`);
}

export async function fetchOrganizationDetail(
  orgId: string
): Promise<any> {
  return getJson<any>(`/admin/organizations/${orgId}`);
}

export async function sanctionOrganization(
  orgId: string,
  payload: { action: "suspend" | "unsuspend" | "sanction"; reason: string }
): Promise<any> {
  return patchJson<any>(`/admin/organizations/${orgId}/sanction`, payload);
}

// ---- Employer dashboard ---------------------------------------------------

export async function fetchOrganizationApplicants(
  placementId: string
): Promise<ApplicationDto[]> {
  const data = await getJson<ApiListResponse<ApplicationDto>>(
    `/placements/${placementId}/applicants`
  );
  return data.items;
}

export async function fetchOrganizationShortlistedInternships(): Promise<ApplicationDto[]> {
  return getJson<ApplicationDto[]>("/organization/shortlisted");
}

export async function fetchOrganizationShortlistedJobs(): Promise<JobApplicationDto[]> {
  return getJson<JobApplicationDto[]>("/organization/shortlisted/jobs");
}

export async function fetchOrganizationProfile(): Promise<CompanyProfile> {
  return getJson<CompanyProfile>("/organization/profile");
}

export interface OrganizationProfileUpdate {
  name?: string;
  type?: string;
  sector?: string;
  loc?: string;
  seal?: string;
  about?: string;
  billing_email?: string;
  tax_id?: string;
  billing_address?: Record<string, unknown>;
}

export async function updateOrganizationProfile(
  payload: OrganizationProfileUpdate
): Promise<CompanyProfile> {
  return patchJson<CompanyProfile>("/organization/profile", payload);
}

export interface TalentSearchFilters {
  skills?: string[];
  course?: string;
  location?: string;
  university?: string;
  limit?: number;
  offset?: number;
}

export interface StudentProfileSearchResult {
  user_id: string;
  course: string;
  year: string;
  cgpa: number;
  university: string;
  skills: string[];
  talent_search_opt_in: boolean;
}

export async function searchStudentProfiles(
  filters: TalentSearchFilters
): Promise<StudentProfileSearchResult[]> {
  return postJson<StudentProfileSearchResult[]>("/organization/talent-search", filters);
}

export async function fetchTalentSearchCourses(): Promise<string[]> {
  return getJson<string[]>("/organization/talent-search/courses");
}

export async function fetchTalentSearchLocations(): Promise<string[]> {
  return getJson<string[]>("/organization/talent-search/locations");
}

export async function fetchTalentSearchUniversities(): Promise<string[]> {
  return getJson<string[]>("/organization/talent-search/universities");
}

export interface ApplicantMatchScore {
  score: number;
  matched_skills: string[];
  missing_skills: string[];
  course_fit: boolean;
  grade_fit: boolean;
}

export interface ApplicantDetail {
  application_id: string;
  application_type: "internship" | "job";
  /** Set when the placement's requirements changed and this applicant no longer meets them. */
  requirements_flag?: string;
  /** The applicant uploaded a CV file the employer can download. */
  has_resume?: boolean;
  status: string;
  statement: string;
  cover_letter: string;
  cv_url: string | null;
  github_url: string | null;
  linkedin_url: string | null;
  portfolio_url: string | null;
  academic_papers: any[];
  reference_1_name: string;
  reference_1_email: string;
  reference_1_phone: string;
  reference_1_relationship: string;
  reference_2_name: string;
  reference_2_email: string;
  reference_2_phone: string;
  reference_2_relationship: string;
  document_ids: string[];
  shortlisted: boolean;
  created_at: string;
  updated_at: string | null;
  student_id: string;
  student_name: string;
  student_email: string;
  student_course: string;
  student_year: string;
  student_cgpa: number;
  student_university: string;
  student_skills: string[];
  talent_search_opt_in: boolean;
  placement_id: string | null;
  placement_title: string | null;
  placement_opportunity_type: string | null;
  job_id: string | null;
  job_title: string | null;
  documents: any[];
  match_score: ApplicantMatchScore | null;
  verified_skills?: { skill: string; score: number; level: string; verified_at: string }[];
  stage?: string;
}

export async function downloadApplicantCv(applicationId: string): Promise<{ blob: Blob; filename: string }> {
  const path = `/organization/applicants/${encodeURIComponent(applicationId)}/cv`;
  const res = await fetch(`${API_BASE}${path}`, { headers: authHeader() });
  if (!res.ok) await readError(res, path);
  const disposition = res.headers.get("content-disposition") || "";
  const match = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  return { blob: await res.blob(), filename: match ? decodeURIComponent(match[1]) : "cv.pdf" };
}

export async function fetchApplicantDetail(
  applicationId: string
): Promise<ApplicantDetail> {
  return getJson<ApplicantDetail>(`/organization/applicants/${applicationId}/detail`);
}

export async function fetchJobApplications(): Promise<ApplicationDto[]> {
  const data = await getJson<ApiListResponse<ApplicationDto>>("/applications");
  return data.items;
}

// ---- Auth (real accounts + tokens) ----------------------------------------

export interface ApiUser {
  id: string;
  email: string;
  name: string;
  role: string;
  org_id?: string | null;
}

interface ApiAuthResponse {
  access_token: string;
  token_type: string;
  user: ApiUser;
  remember?: boolean;
  expires_in?: number;
}

// POST /auth/login -> stores the Bearer token and returns the safe user view.
// Throws ApiError(401, "Incorrect email or password") on bad credentials.
export async function loginApi(username: string, password: string, remember = false): Promise<ApiUser> {
  const data = await postJson<ApiAuthResponse>("/auth/login", { username, password, remember });
  setToken(data.access_token, Boolean(data.remember));
  return data.user;
}

/** Change password. Other sessions end; this one gets a fresh token. */
export async function changePasswordApi(current_password: string, new_password: string): Promise<void> {
  const data = await postJson<ApiAuthResponse>("/auth/change-password", { current_password, new_password });
  setToken(data.access_token, Boolean(data.remember));
}

/** Renew an active session's token (the server revokes the old one). */
export async function refreshSession(): Promise<boolean> {
  if (!_token) return false;
  try {
    const data = await postJson<ApiAuthResponse>("/auth/refresh", {});
    setToken(data.access_token, Boolean(data.remember));
    return true;
  } catch {
    return false;
  }
}

/** Sign out on the server (the token stops working everywhere), then locally. */
export async function logoutApi(everywhere = false): Promise<void> {
  if (_token) {
    try {
      await fetch(`${API_BASE}/auth/${everywhere ? "logout-all" : "logout"}`, {
        method: "POST",
        headers: authHeader(),
        keepalive: true,
      });
    } catch {
      /* offline: the token still expires on its own */
    }
  }
  setToken(null);
}

// POST /auth/register -> creates the account and signs straight in.
export interface RegisterOrgDetails {
  orgName: string;
  orgType: string;
  orgSector: string;
  orgLoc: string;
  orgAbout: string;
}

export async function registerApi(
  email: string,
  name: string,
  role: string,
  password: string,
  orgDetails?: RegisterOrgDetails
): Promise<ApiUser> {
  const data = await postJson<ApiAuthResponse>("/auth/register", {
    email,
    name,
    role,
    password,
    org_name: orgDetails?.orgName || "",
    org_type: orgDetails?.orgType || "",
    org_sector: orgDetails?.orgSector || "",
    org_loc: orgDetails?.orgLoc || "",
    org_about: orgDetails?.orgAbout || "",
  });
  // A new account starts as a normal session that ends with the tab.
  setToken(data.access_token, false);
  return data.user;
}

// GET /auth/me -> the current account for a stored token, or null when there is
// no token. Clears a token the server rejects so a stale session can't linger.
export async function fetchMe(): Promise<ApiUser | null> {
  if (!_token) await requestSharedToken();
  if (!_token) return null;
  try {
    return await getJson<ApiUser>("/auth/me");
  } catch (err) {
    if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
      setToken(null);
    }
    return null;
  }
}

// ---- User Management ------------------------------------------------------

export interface UserRead {
  id: string;
  email: string;
  name: string;
  role: string;
  org_id: string | null;
  created_at: string;
  is_active: boolean;
  deleted?: boolean;
}

export interface UserListResponse {
  total: number;
  items: UserRead[];
}

export interface UserDetailResponse {
  user: UserRead;
  stats: Record<string, number>;
  applications_count: number;
  documents_count: number;
  testimonials_count: number;
  applications: Array<{
    id: string;
    placement_id: string;
    placement_title: string;
    organization: string;
    status: string;
    created_at: string;
  }>;
  documents: Array<{
    id: string;
    document_type: string;
    filename: string;
    status: string;
    uploaded_at: string;
  }>;
  testimonials: Array<{
    id: string;
    filename: string;
    status: string;
    uploaded_at: string;
  }>;
  subscription: {
    plan: string;
    billing: string;
    seats: number;
    status: string;
  } | null;
}

export interface UserActionRequest {
  action: "suspend" | "activate" | "change_role";
  reason: string;
  new_role?: string;
}

export interface UserActionResponse {
  user: UserRead;
  action: string;
  reason: string;
  message: string;
}

export interface UserListResponse {
  total: number;
  items: UserRead[];
}

export interface UserDetailResponse {
  user: UserRead;
  stats: Record<string, number>;
  applications_count: number;
  documents_count: number;
  testimonials_count: number;
  applications: Array<{
    id: string;
    placement_id: string;
    placement_title: string;
    organization: string;
    status: string;
    created_at: string;
  }>;
  documents: Array<{
    id: string;
    document_type: string;
    filename: string;
    status: string;
    uploaded_at: string;
  }>;
  testimonials: Array<{
    id: string;
    filename: string;
    status: string;
    uploaded_at: string;
  }>;
  subscription: {
    plan: string;
    billing: string;
    seats: number;
    status: string;
  } | null;
}

export interface UserActionRequest {
  action: "suspend" | "activate" | "change_role";
  reason: string;
  new_role?: string;
}

export interface UserActionResponse {
  user: UserRead;
  action: string;
  reason: string;
  message: string;
}

export interface UserListResponse {
  total: number;
  items: UserRead[];
}

export async function fetchUserList(params?: {
  role?: string;
  status?: string;
  deleted?: "false" | "true" | "all";
  search?: string;
  page?: number;
  pageSize?: number;
}): Promise<UserListResponse> {
  const searchParams = new URLSearchParams();
  if (params?.role) searchParams.append("role", params.role);
  if (params?.status) searchParams.append("status", params.status);
  if (params?.deleted && params.deleted !== "all") searchParams.append("deleted", params.deleted);
  if (params?.search) searchParams.append("search", params.search);
  if (params?.page) searchParams.append("page", String(params.page));
  if (params?.pageSize) searchParams.append("page_size", String(params.pageSize));
  const query = searchParams.toString() ? `?${searchParams.toString()}` : "";
  return getJson<UserListResponse>(`/admin/users${query}`);
}

export async function fetchUserDetail(
  userId: string
): Promise<UserDetailResponse> {
  return getJson<UserDetailResponse>(`/admin/users/${userId}`);
}

export async function userAction(
  userId: string,
  payload:  { action: "suspend" | "activate" | "change_role" | "delete" | "restore"; reason: string; new_role?: string 
}
): Promise<UserActionResponse> {
  return patchJson<UserActionResponse>(`/admin/users/${userId}/action`, payload);
}

// ---- Organization Team Management ------------------------------------

export interface OrganizationMember {
  id: string;
  org_id: string;
  user_id: string;
  user_name: string;
  user_email: string;
  role: string;
  invited_by: string | null;
  invited_at: string;
  joined_at: string | null;
  status: string;
  created_at: string;
  updated_at: string | null;
}

export interface OrganizationMemberListResponse {
  total: number;
  items: OrganizationMember[];
}

export interface InviteMemberRequest {
  email: string;
  role: "owner" | "admin" | "recruiter" | "member";
}

export interface InviteMemberResponse {
  member: OrganizationMember;
  message: string;
}

export interface UpdateMemberRoleRequest {
  role: "owner" | "admin" | "recruiter" | "member";
}

export interface UpdateMemberRoleResponse {
  member: OrganizationMember;
  message: string;
}

export interface RemoveMemberResponse {
  message: string;
}

export async function fetchOrganizationMembers(): Promise<OrganizationMemberListResponse> {
  return getJson<OrganizationMemberListResponse>("/organization/members");
}

export async function inviteOrganizationMember(
  payload: InviteMemberRequest
): Promise<InviteMemberResponse> {
  return postJson<InviteMemberResponse>("/organization/members/invite", payload);
}

export async function updateOrganizationMemberRole(
  memberId: string,
  payload: UpdateMemberRoleRequest
): Promise<UpdateMemberRoleResponse> {
  return patchJson<UpdateMemberRoleResponse>(`/organization/members/${memberId}/role`, payload);
}

export async function removeOrganizationMember(
  memberId: string
): Promise<RemoveMemberResponse> {
  return deleteJson<RemoveMemberResponse>(`/organization/members/${memberId}`);
}

// ---- Hiring Funnel Analytics ------------------------------------

export interface FunnelStageMetrics {
  stage: string;
  count: number;
  conversion_rate: number;
  avg_days_in_stage: number | null;
}

export interface AdminHiringFunnelAnalytics {
  period_start: string;
  period_end: string;
  total_organizations: number;
  total_postings: number;
  total_applications: number;
  applications_by_type: Record<string, number>;
  applications_by_status: Record<string, number>;
  overall_stages: FunnelStageMetrics[];
  avg_time_to_hire_days: number | null;
  top_organizations_by_hires: Array<{ organization_id: string; organization_name: string; hires: number }>;
  top_skills_platform: Array<{ skill: string; count: number }>;
  conversion_by_org_type: Record<string, number>;
  conversion_by_opportunity_type: Record<string, number>;
}

export interface EmployerHiringFunnelAnalytics {
  organization_id: string;
  period_start: string;
  period_end: string;
  total_postings: number;
  total_applications: number;
  applications_by_status: Record<string, number>;
  applications_by_type: Record<string, number>;
  stages: FunnelStageMetrics[];
  avg_time_to_hire_days: number | null;
  top_skills_in_demand: Array<{ skill: string; count: number }>;
  conversion_by_posting: Array<{
    placement_id: string;
    placement_title: string;
    opportunity_type: string;
    total_applications: number;
    accepted: number;
    conversion_rate: number;
  }>;
}

export interface AdminHiringFunnelRequest {
  period_start: string;
  period_end: string;
  org_type?: string;
  opportunity_type?: string;
}

export interface EmployerHiringFunnelRequest {
  period_start: string;
  period_end: string;
  placement_id?: string;
}

export async function fetchAdminHiringFunnelAnalytics(
  params: AdminHiringFunnelRequest
): Promise<AdminHiringFunnelAnalytics> {
  const searchParams = new URLSearchParams();
  searchParams.append("period_start", params.period_start);
  searchParams.append("period_end", params.period_end);
  if (params.org_type) searchParams.append("org_type", params.org_type);
  if (params.opportunity_type) searchParams.append("opportunity_type", params.opportunity_type);
  return getJson<AdminHiringFunnelAnalytics>(`/admin/analytics/hiring-funnel?${searchParams.toString()}`);
}

export async function fetchEmployerHiringFunnelAnalytics(
  params: EmployerHiringFunnelRequest
): Promise<EmployerHiringFunnelAnalytics> {
  const searchParams = new URLSearchParams();
  searchParams.append("period_start", params.period_start);
  searchParams.append("period_end", params.period_end);
  if (params.placement_id) searchParams.append("placement_id", params.placement_id);
  return getJson<EmployerHiringFunnelAnalytics>(`/organization/analytics/hiring-funnel?${searchParams.toString()}`);
}

// ---- Learning resources ----------------------------------------------------

export interface LearningResourceDto {
  id: string;
  title: string;
  url: string;
  provider: string;
  description: string;
  skill: string;
  placement_id: string;
  level: string;
  resource_type: string;
  duration: string;
  created_at: string;
}

export interface LearningResourceListDto {
  total: number;
  items: LearningResourceDto[];
}

export interface LearningResourceInput {
  title: string;
  url: string;
  provider: string;
  description: string;
  skill: string;
  placement_id: string;
  level: string;
  resource_type: string;
  duration: string;
}

export function mapLearningResource(r: LearningResourceDto): LearningResource {
  return {
    id: r.id,
    title: r.title,
    url: r.url,
    provider: r.provider,
    description: r.description,
    skill: r.skill,
    placementId: r.placement_id,
    level: r.level,
    resourceType: r.resource_type,
    duration: r.duration,
    createdAt: r.created_at,
  };
}

export async function fetchLearningResources(params?: {
  skill?: string;
  placementId?: string;
}): Promise<LearningResource[]> {
  const searchParams = new URLSearchParams();
  if (params?.skill) searchParams.append("skill", params.skill);
  if (params?.placementId) searchParams.append("placement_id", params.placementId);
  const query = searchParams.toString() ? `?${searchParams.toString()}` : "";
  const data = await getJson<LearningResourceListDto>(`/learning-resources${query}`);
  return data.items.map(mapLearningResource);
}

export async function createLearningResource(
  input: LearningResourceInput
): Promise<LearningResource> {
  const data = await postJson<LearningResourceDto>("/learning-resources", input);
  return mapLearningResource(data);
}

export async function updateLearningResource(
  id: string,
  input: LearningResourceInput
): Promise<LearningResource> {
  const data = await putJson<LearningResourceDto>(
    `/learning-resources/${id}`,
    input
  );
  return mapLearningResource(data);
}

export async function deleteLearningResource(id: string): Promise<void> {
  const res = await fetch(`${API_BASE}/learning-resources/${id}`, {
    method: "DELETE",
    headers: { Accept: "application/json", ...authHeader() },
  });
  if (!res.ok) await readError(res, `/learning-resources/${id}`);
}

// ---- Testimonials (public) --------------------------------------------------

export interface TestimonialDto {
  id: string;
  uploaded_at: string;
  author_role: string;
  testimonial_text: string;
}

export async function fetchPublicTestimonials(limit = 10, role?: string): Promise<TestimonialDto[]> {
  const params = new URLSearchParams();
  params.append("limit", String(limit));
  if (role) params.append("role", role);
  return getJson<TestimonialDto[]>(`/admin/testimonials?${params.toString()}`);
}

// ---- Contact info -----------------------------------------------------------

export interface ContactInfoDto {
  email: string;
  whatsapp: string;
}

export async function fetchContactInfo(): Promise<ContactInfoDto> {
  return getJson<ContactInfoDto>("/contact/info");
}

// ---- Featured placements (for home page) ------------------------------------

export interface FeaturedPlacementDto {
  id: string;
  title: string;
  organization: string;
  organization_type: string;
  location: string;
  mode: string;
  duration: string;
  stipend: string;
  deadline: string;
  opportunity_type: string;
  skills_required: string[];
}

export async function fetchFeaturedPlacements(limit = 6): Promise<FeaturedPlacementDto[]> {
  return getJson<FeaturedPlacementDto[]>(`/placements?limit=${limit}`);
}

// ---- Student learning tracking ----------------------------------------------

export interface LearningProgressDto {
  course_id: string;
  course_name: string;
  completed_modules: number;
  total_modules: number;
  progress_percentage: number;
  last_accessed: string;
  badge_earned: string | null;
}

export interface StudentLearningProfileDto {
  user_id: string;
  completed_courses: LearningProgressDto[];
  in_progress_courses: LearningProgressDto[];
  achievements: Array<{
    id: string;
    name: string;
    description: string;
    earned_at: string;
    badge_icon: string;
  }>;
  badges: Array<{
    id: string;
    name: string;
    icon: string;
    earned: boolean;
    earned_at?: string;
  }>;
}

export async function fetchStudentLearningProfile(): Promise<StudentLearningProfileDto> {
  return getJson<StudentLearningProfileDto>("/student/learning/profile");
}

export async function markModuleComplete(courseId: string, moduleId: string): Promise<{ success: boolean; badge_earned?: string }> {
  const data = await postJson<{ success: boolean; badge_earned?: string }>("/student/learning/complete-module", {
    course_id: courseId,
    module_id: moduleId,
  });
  return data;
}

// ---- Home page stats --------------------------------------------------------

export interface HomeStatsDto {
  total_placements: number;
  total_organizations: number;
  total_students: number;
  total_applications: number;
  recent_placements: Array<{
    id: string;
    title: string;
    organization: string;
    organization_type: string;
    opportunity_type: string;
    deadline: string;
  }>;
  org_counts: Record<string, number>;
}

export async function fetchHomeStats(): Promise<HomeStatsDto> {
  return getJson<HomeStatsDto>("/home/stats");
}

// ---- Notifications ---------------------------------------------------------

export async function fetchNotifications(unreadOnly = false): Promise<NotificationListDto> {
  const q = unreadOnly ? "?unread_only=true" : "";
  return getJson<NotificationListDto>(`/notifications${q}`);
}

export async function fetchUnreadNotificationCount(): Promise<{ unread: number }> {
  return getJson<{ unread: number }>("/notifications/unread-count");
}

export async function markNotificationRead(id: string): Promise<NotificationDto> {
  return postJson<NotificationDto>(`/notifications/${id}/read`, {});
}

export async function markAllNotificationsRead(): Promise<{ marked: number }> {
  return postJson<{ marked: number }>("/notifications/read-all", {});
}

export async function fetchNotificationPreferences(): Promise<NotificationPreferencesDto> {
  return getJson<NotificationPreferencesDto>("/notifications/preferences");
}

export async function updateNotificationPreferences(
  patch: Partial<NotificationPreferencesDto>
): Promise<NotificationPreferencesDto> {
  return putJson<NotificationPreferencesDto>("/notifications/preferences", patch);
}

// ---- Application timeline ---------------------------------------------------

export async function fetchApplicationTimeline(applicationId: string): Promise<ApplicationTimelineDto> {
  return getJson<ApplicationTimelineDto>(`/applications/${applicationId}/timeline`);
}

export async function transitionApplication(
  applicationId: string,
  stage: string,
  note = ""
): Promise<ApplicationTimelineDto> {
  return postJson<ApplicationTimelineDto>(`/applications/${applicationId}/transition`, { stage, note });
}

// ---- Saved searches ---------------------------------------------------------

export async function fetchSavedSearches(): Promise<SavedSearchListDto> {
  return getJson<SavedSearchListDto>("/saved-searches");
}

export async function createSavedSearch(payload: {
  name: string;
  scope: string;
  filters: Record<string, any>;
  alerts_enabled?: boolean;
}): Promise<SavedSearchDto> {
  return postJson<SavedSearchDto>("/saved-searches", payload);
}

export async function deleteSavedSearch(id: string): Promise<{ deleted: boolean }> {
  return deleteJson<{ deleted: boolean }>(`/saved-searches/${id}`);
}

export async function fetchSavedSearchMatches(id: string): Promise<SavedSearchMatchesDto> {
  return getJson<SavedSearchMatchesDto>(`/saved-searches/${id}/matches`);
}

// ---------- Employer Applicants screen ----------
export type PostingKind = "internship" | "job";
export interface EmployerPosting {
  id: string;
  kind: PostingKind;
  title: string;
  opportunity_type: string;
  review_status: string;
  status: string;
  closes_at: string | null;
  total: number;
  by_stage: Record<string, number>;
  shortlisted: number;
}
export interface ApplicantRow {
  id: string;
  kind: PostingKind;
  posting_id: string;
  posting_title: string;
  user_id: string;
  name: string;
  email: string;
  course: string;
  year: string;
  university: string;
  cgpa: number | null;
  status: string;
  stage: string;
  stage_label: string;
  next_stages: string[];
  shortlisted: boolean;
  created_at: string;
  documents: number;
  has_cv: boolean;
  fit: number | null;
  requirements_flag: string;
  ai_interview: { status: string; score: number | null; recommendation: string | null; decision?: string } | null;
}
export async function fetchEmployerPostings(): Promise<EmployerPosting[]> {
  return getJson<EmployerPosting[]>("/organization/postings");
}
export async function fetchApplicantRows(kind: PostingKind | "shortlisted", postingId?: string): Promise<ApplicantRow[]> {
  const q = new URLSearchParams({ kind });
  if (postingId) q.set("posting_id", postingId);
  return getJson<ApplicantRow[]>(`/organization/applicant-rows?${q.toString()}`);
}

// ---------- Employer: an applicant's documents (open + read; verifying is the admin's) ----------
export interface EmployerApplicantDocument {
  id: string;
  document_type: string;
  label: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  uploaded_at: string;
  status: "verified" | "pending";
  status_text: string;
  required: boolean;
  attached: boolean;
  summary: string;
}
export async function fetchEmployerApplicantDocuments(applicationId: string) {
  return getJson<{ items: EmployerApplicantDocument[]; missing_required: string[]; verified: number; pending: number }>(
    `/employer/applications/${encodeURIComponent(applicationId)}/documents`
  );
}
export async function fetchEmployerApplicantDocumentFile(applicationId: string, documentId: string, download = false) {
  const path = `/employer/applications/${encodeURIComponent(applicationId)}/documents/${encodeURIComponent(documentId)}/file${download ? "?download=true" : ""}`;
  const response = await fetch(`${API_BASE}${path}`, { headers: authHeader() });
  if (!response.ok) await readError(response, path);
  const blob = await response.blob();
  return { blob, contentType: response.headers.get("content-type") || blob.type };
}
export async function fetchEmployerApplicantDocumentReading(applicationId: string, documentId: string) {
  return getJson<import("./talent").DocReport & { status: string; status_text: string }>(
    `/employer/applications/${encodeURIComponent(applicationId)}/documents/${encodeURIComponent(documentId)}/reading`
  );
}
