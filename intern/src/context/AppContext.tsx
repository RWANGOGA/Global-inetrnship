"use client";

import React, {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  ReactNode,
} from "react";
import { courseMatches, DOC_LABELS, docState, requiredDocKeys } from "../lib/requirements";
import {
  Org,
  Placement,
  GradRole,
  Student,
  DocItem,
  AdminQueueItem,
  ActivityItem,
  ApplicationPack,
  UserRole,
  DashboardView,
  ChatMessage,
  ModalConfig,
  Subscription,
  Portal,
} from "../types";
import {
  INITIAL_PACK,
} from "../data";
import { matchPlacement, setSkillTables } from "../lib/skills";
import {
  applyApi,
  applyToPlacement,
  askAdvisor,
  cancelSubscriptionApi,
  fetchAdminActivity,
  fetchAdminMetrics,
  fetchAdminQueue,
  fetchCatalog,
  fetchCatalogMeta,
  fetchApplications,
  fetchStudentProfile,
  fetchResume,
  fetchStudentDocuments,
  fetchApplicationPack,
  updateApplicationPack,
  fetchRecommendedInternships,
  fetchOrganizationInternships,
  fetchOrganizationApplicants,
  fetchSubscription,
  createSubscriptionApi,
  updateSubscriptionApi,
  resumeSubscriptionApi,
  updatePlacementRequirementsApi,
  fetchInvoices,
  fetchTransactions,
  fetchGateways,
  MatchResponse,
  fetchMe,
  isRememberedSession,
  logoutApi,
  onTokenChange,
  refreshSession,
  fetchSaved,
  isApiEnabled,
  loginApi,
  registerApi,
  setToken,
  toggleSavedApi,
  uploadResume,
  uploadStudentDocument,
  withdrawApplicationApi,
  updateStudentProfile,
  fetchOrganizationList,
  fetchOrganizationDetail,
  sanctionOrganization,
  fetchUserList,
  fetchUserDetail,
  userAction,
  type ApiUser,
  type CatalogMeta,
  type SubscriptionDto,
  type MatchDto,
  type ResumeDto,
  type StudentDocumentDto,
  type AdvisorResponse,
  type AdvisorAction,
  type InvoiceResponse,
  type TransactionResponse,
  type GatewayOption,
  type OrganizationRead,
  type OrganizationDetailResponse,
  type OrganizationListResponse,
  type OrganizationSanctionRequest,
  type OrganizationSanctionResponse,
  type UserRead,
  type UserDetailResponse,
  type UserListResponse,
  type UserActionRequest,
  type UserActionResponse,
  type PlacementRequirementsInput,
} from "../lib/api";
import type { ApplicationDto, JobApplicationDto } from "../types";
import { ApplicationForm } from "../components/dashboard/student/ApplicationForm";
import { RequirementsEditor } from "../components/dashboard/admin/RequirementsEditor";

// Placement-fee model. Free host organisations (seed org "o4") publish up to
// this many placements, then the fee applies. Mirrors the site's "first three
// placements free" promise and turns it into enforced behaviour.
const FREE_ALLOWANCE = 3;
const SUBSCRIPTION_KEY = "intern:subscription";

// The empty catalogue-meta shape. The UI renders nothing derived from it until
// GET /placements/meta fills it — there is no bundled fallback table.
const EMPTY_META: CatalogMeta = {
  courses: [],
  orgTypes: [],
  locations: [],
  gradeRules: {},
  docTypes: [],
  requiredSkills: {},
  skills: [],
};

// Maps the backend subscription DTO onto the UI's Subscription shape.
function toLocalSubscription(s: SubscriptionDto): Subscription {
  const validBillingCycles = ["monthly", "annual", ""] as const;
  const validGateways = [
    "stripe",
    "paypal",
    "flutterwave",
    "mpesa",
    "bank_transfer",
    "crypto",
    "",
  ] as const;
  const validStatuses = ["active", "trialing", "past_due", "cancelled", "expired", ""] as const;

  const billing_cycle = validBillingCycles.includes(
    s.billing_cycle as typeof validBillingCycles[number]
  )
    ? (s.billing_cycle as "monthly" | "annual" | "")
    : "";

  const payment_gateway = validGateways.includes(
    s.payment_gateway as typeof validGateways[number]
  )
    ? (s.payment_gateway as Subscription["payment_gateway"])
    : "";

  const status = validStatuses.includes(s.status as typeof validStatuses[number])
    ? (s.status as Subscription["status"])
    : "";

  return {
    plan: s.plan,
    billing_cycle,
    payment_gateway,
    seats: s.seats,
    since: s.since,
    status,
    current_period_start: s.current_period_start,
    current_period_end: s.current_period_end,
    cancel_at_period_end: s.cancel_at_period_end,
  };
}

// The four dashboards are selected by an account's role. Guard against a bad
// value from the API so role-dependent lookups stay total.
function mapApiRole(r: string): UserRole {
  // Every account gets its own dashboard. Employees used to fall through to
  // the student dashboard (which the API then refused); alumni use the job
  // seeker dashboard, which is where graduate roles live.
  if (r === "jobseeker" || r === "employer" || r === "admin" || r === "employee") return r;
  if (r === "alumni") return "jobseeker";
  return "student";
}

interface AppContextType {
  route: string;
  portal: Portal;
  catalogStatus: "loading" | "ready" | "error";
  applications: ApplicationDto[];
  resume: ResumeDto | null;
  recommendations: MatchResponse | null;
  dashboardDataStatus: "idle" | "loading" | "ready" | "error";
  pid: string | null;
  typeFilter: string;
  sectorFilter: string;
  courseFilter: string;
  searchQuery: string;
  opportunityFilter: string;
  planSeg: string;
  role: UserRole;
  dash: DashboardView;
  session: ApiUser | null;
  isAuthed: boolean;
  authReady: boolean;

  // Data
  orgs: Org[];
  placements: Placement[];
  setPlacements: (value: Placement[] | ((prev: Placement[]) => Placement[])) => void;
  meta: CatalogMeta;
  metaReady: boolean;
  student: Student;
  docs: DocItem[];
  documentsStatus: "idle" | "loading" | "ready" | "error";
  adminQueue: AdminQueueItem[];
  activity: ActivityItem[];
  pack: ApplicationPack;
  organizationPlacements: Placement[];

  // UI state
  isMenuOpen: boolean;
  isSideDrawerOpen: boolean;
  toastMessage: string | null;
  modal: ModalConfig | null;
  isChatOpen: boolean;
  chatMessages: ChatMessage[];
  handoffState: {
    step: "idle" | "collecting_email" | "collecting_phone" | "collecting_method" | "complete";
    email: string;
    phone: string;
    countryCode: string;
    preferredContact: "whatsapp" | "email" | "";
  };
  setHandoffState: (state: any) => void;

  // Setters & Actions
  setTypeFilter: (t: string) => void;
  setSectorFilter: (s: string) => void;
  setCourseFilter: (c: string) => void;
  setSearchQuery: (q: string) => void;
  setOpportunityFilter: (o: string) => void;
  setPlanSeg: (s: string) => void;
  setStatement: (statement: string) => void;

  // Skills profile
  addSkill: (name: string, source?: string) => void;
  removeSkill: (name: string) => void;
  toggleSkill: (name: string) => void;
  setSkills: (skills: string[]) => void;
  setSkillConfidence: (name: string, level: number) => void;
  // Replace the student record with a profile the server just saved (resume
  // import), so the autosave effect does not write stale values back.
  updateAcademics: (patch: { course?: string; year?: string; cgpa?: number; uni?: string }) => void;
  applyServerProfile: (profile: {
    course: string;
    year: string;
    cgpa: number;
    university: string;
    skills: string[];
    skills_confidence?: Record<string, number>;
    skills_source?: Record<string, string>;
  }) => void;

  go: (route: string) => void;
  enterPortal: (portal: Portal) => void;
  openPlacement: (id: string) => void;
  setType: (t: string) => void;
  signIn: (email: string, password: string, remember?: boolean) => Promise<void>;
  signUp: (
    email: string,
    name: string,
    role: UserRole,
    password: string,
    orgDetails?: {
      orgName: string;
      orgType: string;
      orgSector: string;
      orgLoc: string;
      orgAbout: string;
    }
  ) => Promise<void>;
  signOut: (options?: { everywhere?: boolean; reason?: string }) => void;
  openDashboardFor: (r: UserRole) => void;
  dashGo: (view: DashboardView) => void;

  openMenu: () => void;
  closeMenu: () => void;
  openSide: () => void;
  closeSide: () => void;
  toast: (msg: string) => void;
  openModal: (
    title: string,
    body: ReactNode,
    okLabel?: string | null,
    onOk?: (() => void) | null
  ) => void;
  closeModal: () => void;
  modalConfirm: () => void;

  openChat: () => void;
  closeChat: () => void;
  sendChat: (text: string) => void;
  askChat: (text: string) => void;

  // Domain Actions
  applyTo: (id: string) => void;
  reviewStudent: (name: string) => void;
  editRequirements: (id: string, placement?: Placement, onSaved?: (p: Placement) => void) => void;
  newPlacement: () => void;
  uploadDoc: (name: string) => void;
  uploadResumeFile: (file: File) => Promise<void>;
  uploadDocumentFile: (documentType: string, file: File) => Promise<void>;
  refreshStudentDocuments: () => Promise<void>;
  withdrawApplication: (applicationId: string) => Promise<void>;
  editPack: () => void;
  editPackTargets: () => void;
  previewPack: () => void;
  showEmbed: () => void;
  planAction: (tier: string) => void;

  // Billing / placement fees
  subscription: Subscription;
  isPremium: boolean;
  isApiEnabled: boolean;
  freeAllowance: number;
  employerLiveCount: number;
  fetchSubscription: () => Promise<SubscriptionDto>;
  createSubscriptionApi: (plan: string, billing_cycle: "monthly" | "annual", payment_gateway: string) => Promise<SubscriptionDto>;
  cancelSubscriptionApi: () => Promise<SubscriptionDto>;
  activatePlan: (
    plan: string,
    billing_cycle: "monthly" | "annual",
    payment_gateway: string,
    seats: number
  ) => void;
  applySubscription: (subscription: SubscriptionDto) => void;
  refreshSubscription: () => Promise<void>;
  cancelPlan: () => void;

  // Saved placements (bookmark, persisted to localStorage)
  saved: string[];
  toggleSave: (id: string) => void;
  isSaved: (id: string) => boolean;

  // Helpers
  getOrg: (id: string) => Org | undefined;
  getPlacement: (id: string) => Placement | undefined;
  isEligible: (p: Placement) => boolean;
  eligibilityIssues: (p: Placement) => string[];
  gradeRank: (g: string) => number;
}

const AppContext = createContext<AppContextType | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [route, setRoute] = useState<string>("home");
  const [portal, setPortal] = useState<Portal>("internships");
  const [pid, setPid] = useState<string | null>("p1");
  const [typeFilter, setTypeFilter] = useState<string>("All");
  const [sectorFilter, setSectorFilter] = useState<string>("All");
  const [courseFilter, setCourseFilter] = useState<string>("All");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [opportunityFilter, setOpportunityFilter] = useState<string>("All");
  const [planSeg, setPlanSeg] = useState<string>("candidates");
  const [role, setRole] = useState<UserRole>("student");
  const [dash, setDash] = useState<DashboardView>("overview");
  // The signed-in account (id/email/name/role). Null until /auth/me or a login
  // resolves. It is the single source of identity for the whole app now.
  const [session, setSession] = useState<ApiUser | null>(null);
  // True once the initial /auth/me check has finished, so we never flash a
  // "not signed in" redirect while the stored session is still being restored.
  const [authReady, setAuthReady] = useState<boolean>(false);

  // Catalogue comes only from the API now — no bundled seed fallback — so it
  // starts empty and fills from GET /placements on mount.
  const [orgs, setOrgs] = useState<Org[]>([]);
  const [placements, setPlacements] = useState<Placement[]>([]);
  const [catalogStatus, setCatalogStatus] = useState<
    "loading" | "ready" | "error"
  >(isApiEnabled ? "loading" : "error");
  const [applications, setApplications] = useState<ApplicationDto[]>([]);
  const [resume, setResume] = useState<ResumeDto | null>(null);
  const [recommendations, setRecommendations] = useState<MatchResponse | null>(null);
  const [dashboardDataStatus, setDashboardDataStatus] = useState<
    "idle" | "loading" | "ready" | "error"
  >("idle");
  // Catalogue metadata (courses/types/locations for filters, grade thresholds,
  // skill taxonomy, per-placement requirements) — served by GET
  // /placements/meta. Starts empty for the same reason as the catalog.
  const [meta, setMeta] = useState<CatalogMeta>(EMPTY_META);
  const [metaReady, setMetaReady] = useState<boolean>(false);
  const [student, setStudent] = useState<Student>({
    name: "",
    course: "",
    year: "",
    cgpa: 0,
    uni: "",
    skills: [],
    talent_search_opt_in: false,
    skillsConfidence: {},
    skillsSource: {},
  });
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [documentsStatus, setDocumentsStatus] = useState<
    "idle" | "loading" | "ready" | "error"
  >("idle");
  const [adminQueue, setAdminQueue] = useState<AdminQueueItem[]>([]);
  const [activity, setActivity] = useState<ActivityItem[]>([]);
  const [pack, setPack] = useState<ApplicationPack>(INITIAL_PACK);
  const [organizationPlacements, setOrganizationPlacements] = useState<Placement[]>([]);

  // Billing. Free host organisations publish up to FREE_ALLOWANCE placements,
  // then a placement fee unlocks unlimited posting. Persisted so refreshing
  // keeps the plan; in Phase 2 the FastAPI backend owns this record.
  const [subscription, setSubscription] = useState<Subscription>({
    plan: "Free",
    billing_cycle: "",
    payment_gateway: "",
    seats: 1,
    since: "",
    status: "",
    current_period_start: null,
    current_period_end: null,
    cancel_at_period_end: false,
  });

  // Bookmarked placements. Persisted so the shortlist survives reloads and is
  // shared across the public index, the card button and the dashboard.
  const [saved, setSaved] = useState<string[]>([]);

  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [isSideDrawerOpen, setIsSideDrawerOpen] = useState(false);
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const [modal, setModal] = useState<ModalConfig | null>(null);

  const [isChatOpen, setIsChatOpen] = useState(false);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([
    {
      id: "init",
      who: "INTERN",
      text: "Hi! I'm **BrighterWorks Virtual Assistant** — your career coach for BrighterWorks. I know your profile, all the placements, and can help with eligibility, applications, skill gaps, deadlines, and more. What can I help you with today?",
    },
  ]);
  
  // Human handoff state
  const [handoffState, setHandoffState] = useState<{
    step: "idle" | "collecting_email" | "collecting_phone" | "collecting_method" | "complete";
    email: string;
    phone: string;
    countryCode: string;
    preferredContact: "whatsapp" | "email" | "";
  }>({
    step: "idle",
    email: "",
    phone: "",
    countryCode: "+256",
    preferredContact: "",
  });

  const getOrg = useCallback(
    (id: string) => orgs.find((o) => o.id === id),
    [orgs]
  );

  const getPlacement = useCallback(
    (id: string) => placements.find((p) => p.id === id),
    [placements]
  );

  const gradeRank = useCallback(
    (g: string) => meta.gradeRules[g] || 0,
    [meta]
  );

  // Mirrors the server's apply check so "You qualify" never ends in a 403.
  const eligibilityIssues = useCallback(
    (p: Placement): string[] => {
      const issues: string[] = [];
      if (p.courses.length && !courseMatches(student.course, p.courses)) {
        issues.push(student.course ? `Your course (${student.course}) is not on the list` : "Add your course to your profile");
      }
      const threshold = meta.gradeRules[p.grade] || 0;
      if (threshold && !(student.cgpa >= threshold)) {
        issues.push(student.cgpa ? `Needs ${p.grade} — your CGPA is ${student.cgpa}` : "Add your CGPA to your profile");
      }
      for (const key of requiredDocKeys(p)) {
        const state = docState(key, docs);
        if (state === "missing") issues.push(`Upload your ${DOC_LABELS[key]}`);
        if (state === "rejected") issues.push(`Your ${DOC_LABELS[key]} was rejected — upload a new one`);
      }
      return issues;
    },
    [student, meta, docs]
  );

  const isEligible = useCallback((p: Placement) => eligibilityIssues(p).length === 0, [eligibilityIssues]);

  const toast = useCallback((msg: string) => {
    setToastMessage(msg);
    setTimeout(() => {
      setToastMessage((cur) => (cur === msg ? null : cur));
    }, 2800);
  }, []);

  const uploadResumeFile = useCallback(
    async (file: File) => {
      if (!isApiEnabled || !session || role !== "student") {
        throw new Error("Sign in as a student to upload a resume.");
      }
      const saved = await uploadResume(file);
      setResume(saved);
    },
    [role, session]
  );

  const uploadDocumentFile = useCallback(
    async (documentType: string, file: File) => {
      if (!isApiEnabled || !session || role !== "student") {
        throw new Error("Sign in as a student to upload documents.");
      }
      const saved = await uploadStudentDocument(documentType, file);
      setDocs((current) => [
        ...current.filter((doc) => doc.name !== documentType),
        {
          name: documentType,
          status: saved.status,
          file: saved.filename,
          size: `${Math.ceil(saved.size_bytes / 1024)} KB`,
          id: saved.id,
          uploadedAt: saved.uploaded_at,
          contentType: saved.content_type,
          rejectionReason: saved.rejection_reason,
        },
      ]);
      setDocumentsStatus("ready");
    },
    [role, session]
  );

  const refreshStudentDocuments = useCallback(async () => {
    setDocumentsStatus("loading");
    try {
      const documents = await fetchStudentDocuments();
      setDocs(
        documents.map((document) => ({
          name: document.document_type,
          status: document.status,
          file: document.filename,
          size: `${Math.ceil(document.size_bytes / 1024)} KB`,
          id: document.id,
          uploadedAt: document.uploaded_at,
          contentType: document.content_type,
          rejectionReason: document.rejection_reason,
        }))
      );
      setDocumentsStatus("ready");
    } catch (error) {
      setDocumentsStatus("error");
      throw error;
    }
  }, []);

  const withdrawApplication = useCallback(
    async (applicationId: string) => {
      try {
        const updated = await withdrawApplicationApi(applicationId);
        setApplications((current) =>
          current.map((application) =>
            application.id === updated.id ? updated : application
          )
        );
        toast("Application withdrawn.");
      } catch (error) {
        toast(
          error instanceof Error ? error.message : "Application withdrawal failed."
        );
        throw error;
      }
    },
    [toast]
  );

  const openMenu = useCallback(() => {
    setIsMenuOpen(true);
    document.body.style.overflow = "hidden";
  }, []);

  const closeMenu = useCallback(() => {
    setIsMenuOpen(false);
    document.body.style.overflow = "";
  }, []);

  const openSide = useCallback(() => {
    setIsSideDrawerOpen(true);
  }, []);

  const closeSide = useCallback(() => {
    setIsSideDrawerOpen(false);
  }, []);

  const openModal = useCallback(
    (
      title: string,
      body: ReactNode,
      okLabel: string | null = "Save",
      onOk: (() => void) | null = null
    ) => {
      setModal({ title, body, okLabel, onOk });
    },
    []
  );

  const closeModal = useCallback(() => {
    setModal(null);
  }, []);

  const modalConfirm = useCallback(() => {
    if (modal?.onOk) {
      modal.onOk();
    }
    setModal(null);
  }, [modal]);

  const openChat = useCallback(() => {
    setIsChatOpen(true);
    document.body.style.overflow = "hidden";
  }, []);

  const closeChat = useCallback(() => {
    setIsChatOpen(false);
    document.body.style.overflow = "";
  }, []);

  // Sync hash routing
  const navigateByHash = useCallback((hashStr: string) => {
    const raw = hashStr.replace("#", "");
    if (!raw) {
      setRoute("home");
      return;
    }
    if (raw.startsWith("reset-")) {
      setRoute("reset");
      return;
    }
    if (raw.startsWith("placement-")) {
      const id = raw.split("-")[1];
      setPid(id);
      setRoute("placement");
      setPortal("internships");
    } else if (raw === "internships" || raw.startsWith("internships-")) {
      setPortal("internships");
      setRoute(raw === "internships" ? "internships" : raw.slice("internships-".length));
    } else if (raw === "jobs" || raw.startsWith("jobs-")) {
      setPortal("jobs");
      setRoute(raw === "jobs" ? "jobs" : raw.slice("jobs-".length));
    } else if (raw.startsWith("dashboard")) {
      const parts = raw.split("-");
      const r = (parts[1] as UserRole) || "student";
      // View ids can contain hyphens (action-logs, talent-search), so join
      // everything after the role instead of reading only the third segment.
      const d = (parts.slice(2).join("-") as DashboardView) || "overview";
      // A signed-in account can never open another role's dashboard shell.
      // Checking here (not only after the route changes) stops a hand-edited
      // hash from swapping the UI to another role before the guard effect runs.
      const accountRole = session ? mapApiRole(session.role) : null;
      if (accountRole && r !== accountRole) {
        setRole(accountRole);
        setDash("overview");
        setPortal(accountRole === "jobseeker" ? "jobs" : "internships");
        setRoute("dashboard");
        if (typeof window !== "undefined") {
          window.history.replaceState(
            null,
            "",
            `#dashboard-${accountRole}-overview`
          );
        }
        return;
      }
      setRole(r);
      setDash(d);
      setPortal(r === "jobseeker" ? "jobs" : "internships");
      setRoute("dashboard");
    } else if (raw === "ask") {
      setRoute("home");
      setTimeout(() => setIsChatOpen(true), 300);
    } else if (raw === "top") {
      // In-page fragment used by the footer "Back to top" link. It is not a
      // route: without this guard an unknown hash falls through to the
      // public-site switch and silently sends the visitor to Home.
      window.scrollTo({ top: 0, behavior: "smooth" });
    } else {
      setRoute(raw);
    }
  }, [session]);

  useEffect(() => {
    const handleHashChange = () => {
      navigateByHash(window.location.hash);
    };

    if (typeof window !== "undefined") {
      if (window.location.hash) {
        navigateByHash(window.location.hash);
      }
      window.addEventListener("hashchange", handleHashChange);
      return () => window.removeEventListener("hashchange", handleHashChange);
    }
  }, [navigateByHash]);

  // Catalog read: the placements and organisations come from the database via
  // GET /placements. There is no seed fallback, so the catalogue is only ever
  // what the backend reports (empty when the API isn't configured/reachable).
  useEffect(() => {
    if (!isApiEnabled) {
      setCatalogStatus("error");
      return;
    }
    // The filter tabs show title-case labels ("Gig", "Entry-level") while the
    // API enum is lowercase snake_case ("gig", "entry_level"). Sending the raw
    // label silently filtered every tab to zero results.
    const opportunityType =
      opportunityFilter === "All"
        ? undefined
        : opportunityFilter.toLowerCase().replace(/-/g, "_");
    let cancelled = false;
    fetchCatalog(opportunityType)
      .then(({ placements: fromApi, orgs: apiOrgs }) => {
        if (cancelled) return;
        setPlacements(fromApi);
        setOrgs(apiOrgs);
        setCatalogStatus("ready");
      })
      .catch(() => {
        if (!cancelled) setCatalogStatus("error");
      });
    return () => {
      cancelled = true;
    };
  }, [opportunityFilter]);

  // Catalogue metadata read: GET /placements/meta. The filter values and the
  // matching tables (grade thresholds, skill taxonomy, per-placement required
  // skills) are the ones the backend domain owns; feeding them to setSkillTables
  // keeps the local scorer at parity with the server without any bundled copy.
  useEffect(() => {
    if (!isApiEnabled) {
      setMetaReady(true);
      return;
    }
    let cancelled = false;
    fetchCatalogMeta()
      .then((m) => {
        if (cancelled) return;
        setMeta(m);
        setSkillTables(m);
      })
      .catch(() => {
        /* backend unreachable — filters and scoring degrade to empty tables */
      })
      .finally(() => {
        if (!cancelled) setMetaReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Restore the session once from a stored token. /auth/me is the anchor: it
  // both validates the token and returns the account whose role drives which
  // dashboard the user sees.
  useEffect(() => {
    if (!isApiEnabled) {
      setAuthReady(true);
      return;
    }
    fetchMe()
      .then((user) => {
        if (user) {
          setSession(user);
          setRole(mapApiRole(user.role));
        }
      })
      .finally(() => setAuthReady(true));
  }, []);

  // The dashboard now requires a real, signed-in account: if the session has
  // resolved to nothing and a dashboard is opened (deep link included), route to
  // the sign-in screen instead of showing an identity-less dashboard.
  useEffect(() => {
    if (
      isApiEnabled &&
      authReady &&
      !session &&
      route === "dashboard" &&
      typeof window !== "undefined"
    ) {
      window.location.hash = "#signin";
      setRoute("signin");
    }
  }, [isApiEnabled, authReady, session, route]);

  useEffect(() => {
    if (
      !isApiEnabled ||
      !authReady ||
      !session ||
      route !== "dashboard" ||
      typeof window === "undefined"
    ) {
      return;
    }
    const requestedRole = window.location.hash.split("-")[1];
    const accountRole = mapApiRole(session.role);
    if (requestedRole && requestedRole !== accountRole) {
      setRole(accountRole);
      setDash("overview");
      window.location.hash = `#dashboard-${accountRole}-overview`;
    }
  }, [authReady, route, session]);

  const go = useCallback(
    (newRoute: string) => {
      closeMenu();
      setRoute(newRoute);
      if (newRoute === "internships" || newRoute === "placements" || newRoute === "placement") {
        setPortal("internships");
      } else if (newRoute === "jobs") {
        setPortal("jobs");
      }
      if (typeof window !== "undefined") {
        if (newRoute === "dashboard") {
          window.location.hash = `#dashboard-${role}-${dash}`;
        } else if (newRoute === "placement" && pid) {
          window.location.hash = `#placement-${pid}`;
        } else {
          window.location.hash = `#${newRoute}`;
        }
        window.scrollTo({ top: 0, behavior: "instant" });
      }
    },
    [closeMenu, role, dash, pid]
  );

  const enterPortal = useCallback((nextPortal: Portal) => {
    setPortal(nextPortal);
    setRoute(nextPortal);
    if (typeof window !== "undefined") {
      window.location.hash = `#${nextPortal}`;
      window.scrollTo({ top: 0, behavior: "instant" });
    }
  }, []);

  const openPlacement = useCallback(
    (id: string) => {
      setPid(id);
      setRoute("placement");
      if (typeof window !== "undefined") {
        window.location.hash = `#placement-${id}`;
        window.scrollTo({ top: 0, behavior: "instant" });
      }
    },
    []
  );

  const setType = useCallback(
    (t: string) => {
      setTypeFilter(t);
      setRoute("placements");
      if (typeof window !== "undefined") {
        window.location.hash = "#placements";
        window.scrollTo({ top: 0, behavior: "instant" });
      }
    },
    []
  );

  const openDashboardFor = useCallback((r: UserRole) => {
    setDash("overview");
    setRoute("dashboard");
    setPortal(r === "jobseeker" ? "jobs" : "internships");
    if (typeof window !== "undefined") {
      window.location.hash = `#dashboard-${r}-overview`;
      window.scrollTo({ top: 0, behavior: "instant" });
    }
  }, []);

  // Real login: authenticate against the backend, persist the Bearer token, and
  // let the account's own role drive which dashboard opens. Throws on failure
  // so the sign-in screen can surface the backend's error message.
  const signIn = useCallback(
    async (email: string, password: string, remember = false) => {
      if (!isApiEnabled) throw new Error("Sign-in needs the backend API.");
      const user = await loginApi(email, password, remember);
      const r = mapApiRole(user.role);
      setSession(user);
      setRole(r);
      if (r === "student") setStudent((prev) => ({ ...prev, name: user.name }));
      openDashboardFor(r);
    },
    [openDashboardFor]
  );

  const signUp = useCallback(
    async (
      email: string,
      name: string,
      userRole: UserRole,
      password: string,
      orgDetails?: {
        orgName: string;
        orgType: string;
        orgSector: string;
        orgLoc: string;
        orgAbout: string;
      }
    ) => {
      if (!isApiEnabled) throw new Error("Sign-up needs the backend API.");
      const user = await registerApi(email, name, userRole, password, orgDetails);
      const r = mapApiRole(user.role);
      setSession(user);
      setRole(r);
      if (r === "student") setStudent((prev) => ({ ...prev, name: user.name }));
      openDashboardFor(r);
    },
    [openDashboardFor]
  );

  // Signing out revokes the token on the server (a copied token stops
  // working) and signs out every open tab of this browser.
  const signOut = useCallback(
    (options?: { everywhere?: boolean; reason?: string }) => {
      void logoutApi(Boolean(options?.everywhere));
      setSession(null);
      setSaved([]);
      go("home");
      if (options?.reason) toast(options.reason);
    },
    [go, toast]
  );

  // Another tab signed out, or handed this tab its session.
  useEffect(() => {
    if (!isApiEnabled) return;
    return onTokenChange((token) => {
      if (!token) {
        setSession(null);
        setSaved([]);
        go("home");
      } else if (!session) {
        fetchMe().then((user) => {
          if (user) {
            setSession(user);
            setRole(mapApiRole(user.role));
          }
        });
      }
    });
  }, [isApiEnabled, session, go]);

  // Inactivity sign-out and token renewal.
  //  * Normal sessions sign out after 30 minutes without activity in any tab
  //    (a warning appears one minute before).
  //  * Active sessions renew their token every 20 minutes, so work is never
  //    cut off, while an unattended or stolen token still runs out.
  useEffect(() => {
    if (!isApiEnabled || !session || typeof window === "undefined") return;
    const IDLE_MS = 30 * 60 * 1000;
    const WARN_MS = 60 * 1000;
    const RENEW_MS = 20 * 60 * 1000;
    const KEY = "bw:lastActivity";
    const now = () => Date.now();
    const readLast = () => {
      try {
        return Number(window.localStorage.getItem(KEY)) || now();
      } catch {
        return now();
      }
    };
    let lastWrite = 0;
    const touch = () => {
      const t = now();
      if (t - lastWrite < 10000) return; // throttle
      lastWrite = t;
      try {
        window.localStorage.setItem(KEY, String(t));
      } catch {
        /* ignore */
      }
    };
    lastWrite = 0;
    touch();
    let renewedAt = now();
    let warned = false;
    const events = ["mousemove", "mousedown", "keydown", "scroll", "touchstart", "visibilitychange"];
    events.forEach((e) => window.addEventListener(e, touch, { passive: true }));

    const timer = window.setInterval(() => {
      const idle = now() - readLast();
      const remembered = isRememberedSession();
      if (!remembered && idle >= IDLE_MS) {
        window.clearInterval(timer);
        closeModal();
        signOut({ reason: "You were signed out after 30 minutes of inactivity." });
        return;
      }
      if (!remembered && idle >= IDLE_MS - WARN_MS && !warned) {
        warned = true;
        openModal(
          "Still there?",
          <p style={{ fontSize: "13px", color: "var(--ink-2)" }}>
            For your security you&apos;ll be signed out in about a minute because there has been no activity.
          </p>,
          "Stay signed in",
          () => {
            lastWrite = 0;
            touch();
            warned = false;
            closeModal();
          }
        );
      }
      if (idle < IDLE_MS - WARN_MS) warned = false;
      if (now() - renewedAt >= RENEW_MS && idle < RENEW_MS) {
        renewedAt = now();
        void refreshSession();
      }
    }, 15000);

    return () => {
      window.clearInterval(timer);
      events.forEach((e) => window.removeEventListener(e, touch));
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isApiEnabled, session?.id]);

  const dashGo = useCallback(
    (view: DashboardView) => {
      setDash(view);
      setIsSideDrawerOpen(false);
      setRoute("dashboard");
      if (typeof window !== "undefined") {
        window.location.hash = `#dashboard-${role}-${view}`;
        window.scrollTo({ top: 0, behavior: "instant" });
      }
    },
    [role]
  );

  // Chat assistant logic
  const answerChat = useCallback(
    (query: string): { reply: string; actions: AdvisorAction[] } => {
      const q = query.toLowerCase().trim();
      const currentRole = role;

      // Helper to extract country code from phone
      const extractCountryCode = (phone: string): string => {
        const match = phone.match(/^\+(\d{1,4})/);
        return match ? `+${match[1]}` : "+256";
      };

      // Handle handoff flow first
      if (handoffState.step !== "idle" && handoffState.step !== "complete") {
        if (handoffState.step === "collecting_email") {
          const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
          if (emailRegex.test(q)) {
            setHandoffState({ ...handoffState, email: q, step: "collecting_phone" });
            return { 
              reply: `Thanks! Now I need your phone number with country code (e.g., +256 700 123456).`, 
              actions: [] 
            };
          }
          return { 
            reply: `That doesn't look like a valid email. Could you please share your email address?`, 
            actions: [] 
          };
        }
        if (handoffState.step === "collecting_phone") {
          // More permissive phone regex - just needs + and digits
          const phoneRegex = /^\+[\d\s\-\(\)]{7,}$/;
          if (phoneRegex.test(q)) {
            const countryCode = extractCountryCode(q);
            setHandoffState({ ...handoffState, phone: q, countryCode, step: "collecting_method" });
            return { 
              reply: `Great! How would you like our team to reach you — **WhatsApp** or **email**?`, 
              actions: [] 
            };
          }
          return { 
            reply: `Please include your country code starting with + (e.g., +256 700 123456 or +1 555-123-4567).`, 
            actions: [] 
          };
        }
        if (handoffState.step === "collecting_method") {
          if (q.includes("whatsapp") || q.includes("whats")) {
            setHandoffState({ ...handoffState, preferredContact: "whatsapp", step: "complete" });
            const whatsappUrl = `https://wa.me/${handoffState.countryCode.replace("+", "")}${handoffState.phone.replace(/\D/g, "")}?text=Hello%20BrighterWorks%20Support%2C%20I%20need%20assistance.`;
            window.open(whatsappUrl, "_blank");
            return { 
              reply: `Perfect! I've opened WhatsApp for you. Our support team will message you there shortly. They have your email (${handoffState.email}) and phone (${handoffState.phone}).`, 
              actions: [] 
            };
          }
          if (q.includes("email") || q.includes("mail")) {
            setHandoffState({ ...handoffState, preferredContact: "email", step: "complete" });
            const mailtoUrl = `mailto:support@brightworks.com?subject=Support%20Request&body=Hello%20BrighterWorks%20Support%2C%0A%0AI%20need%20assistance.%0A%0AEmail%3A%20${encodeURIComponent(handoffState.email)}%0APhone%3A%20${encodeURIComponent(handoffState.phone)}`;
            window.open(mailtoUrl, "_blank");
            return { 
              reply: `Perfect! I've opened your email client. Our support team will reach out to ${handoffState.email} shortly. They also have your phone (${handoffState.phone}).`, 
              actions: [] 
            };
          }
          return { 
            reply: `Please choose **WhatsApp** or **email** for our team to contact you.`, 
            actions: [] 
          };
        }
      }

      // Reset handoff if user changes topic
      if (handoffState.step === "complete" && !q.includes("support") && !q.includes("human") && !q.includes("team")) {
        setHandoffState({ step: "idle", email: "", phone: "", countryCode: "+256", preferredContact: "" });
      }

      // Role-specific responses
      if (currentRole === "employer") {
        if (q.includes("applicant") || q.includes("candidate")) {
          return { reply: `You'll find all applicants in the Applicants tab — filter by placement, check match scores, and shortlist the ones you like.`, actions: [] };
        }
        if (q.includes("post") || q.includes("create") || q.includes("new internship")) {
          return { reply: `Head to the Placements tab, hit "New internship," and you'll walk through courses, grade, documents, dates — the works.`, actions: [] };
        }
        if (q.includes("dashboard") || q.includes("overview")) {
          return { reply: `Your dashboard shows live placements, how many applicants each has, who you've shortlisted, and your plan usage.`, actions: [] };
        }
      }

      if (currentRole === "admin") {
        if (q.includes("queue") || q.includes("review") || q.includes("pending")) {
          return { reply: `The Admin dashboard has a Review Queue for document verification. Pop into the Documents tab to verify or reject.`, actions: [] };
        }
        if (q.includes("metric") || q.includes("stat") || q.includes("report")) {
          return { reply: `Admin Overview gives you open placements, pending docs, students placed, and completion rates at a glance.`, actions: [] };
        }
        if (q.includes("user") || q.includes("student") || q.includes("organisation")) {
          return { reply: `Use the Students and Organisations tabs to manage platform users and host orgs.`, actions: [] };
        }
      }

      if (currentRole === "jobseeker") {
        if (q.includes("job") || q.includes("role") || q.includes("application")) {
          return { reply: `Your Applications tab tracks every job application. Browse Roles to find new opportunities.`, actions: [] };
        }
        if (q.includes("profile") || q.includes("cv") || q.includes("resume")) {
          return { reply: `Your profile and CV drive the matching — keep your skills and experience current for best results.`, actions: [] };
        }
      }

      // Build ranked placements for context
      const ranked = placements
        .map((p) => ({
          p,
          m: matchPlacement(p, student.skills, student.course, student.cgpa, student.skillsConfidence),
        }))
        .sort((a, b) => b.m.score - a.m.score);

      const skillImpact = (): { skill: string; count: number }[] => {
        const have = new Set(student.skills);
        const tally = new Map<string, number>();
        for (const { p, m } of ranked) {
          if (!m.courseFit || !m.gradeFit) continue;
          for (const miss of m.missing) {
            if (have.has(miss)) continue;
            tally.set(miss, (tally.get(miss) || 0) + 1);
          }
        }
        return [...tally.entries()].map(([skill, count]) => ({ skill, count })).sort((a, b) => b.count - a.count);
      };

      // Skill gap questions
      if (q.includes("learn") || q.includes("skill") || q.includes("improve") || q.includes("gap") || q.includes("boost") || q.includes("stronger") || q.includes("increase")) {
        const impact = skillImpact();
        if (!impact.length) {
          const top = ranked[0];
          return { reply: `You're in great shape — you've got all the required skills for your top match${top ? ` (${top.p.title})` : ""}. Want to explore more? Check the Skills tab and add adjacent skills from placements that catch your eye.`, actions: [] };
        }
        const lead = impact.slice(0, 2);
        return { reply: `The biggest unlocks for you: **${lead[0].skill}** (opens ${lead[0].count} more placements)${lead[1] ? ` and **${lead[1].skill}** (opens ${lead[1].count} more)` : ""}. Add them to your Skills profile and watch your matches climb.`, actions: [] };
      }

      // Best fit / recommendation questions
      if (q.includes("best") || q.includes("recommend") || q.includes("where do i fit") || q.includes("most match") || q.includes("top match") || q.includes("should i apply") || q.includes("fits me") || q.includes("good for me") || q.includes("which placement")) {
        const top = ranked[0];
        if (!top) return { reply: `Ask me about a specific role and I'll score it against your skills, course, and grade.`, actions: [] };
        const org = getOrg(top.p.orgId);
        const near = ranked[1];
        const gapText = top.m.missing.length ? ` Missing: ${top.m.missing.join(", ")}.` : ` You match every required skill.`;
        return { reply: `Your strongest match is **${top.p.title} at ${org?.name || "the organisation"}** — ${top.m.score}% match, deadline ${top.p.deadline}.${gapText}${near ? ` Next up: ${near.p.title} (${near.m.score}%).` : ""}`, actions: [] };
      }

      // Match score explanation
      if (q.includes("match") || q.includes("score") || q.includes("how are you ranking") || q.includes("how do you calculate")) {
        return { reply: `It's 60% skill coverage, 25% course fit, 15% CGPA. Every placement shows exactly which skills you have and which you're missing — fully transparent.`, actions: [] };
      }

      // Eligibility questions
      if (q.includes("eligible") || q.includes("qualify") || q.includes("can i apply")) {
        const found = placements.find((x) => q.includes(x.title.toLowerCase().split(" ")[0].toLowerCase())) || (pid ? getPlacement(pid) : null) || placements[1] || placements[0];
        const targetP = found;
        if (!targetP) return { reply: `Catalog not loaded yet. Open Placements and ask again once the live list appears.`, actions: [] };
        const ok = isEligible(targetP);
        const courseOk = !targetP.courses.length || courseMatches(student.course, targetP.courses);
        const targetOrg = getOrg(targetP.orgId);
        const orgName = targetOrg ? targetOrg.name : "the organisation";
        return ok
          ? { reply: `**Yes** — you're eligible for **${targetP.title} at ${orgName}**. Your course (${student.course}) and CGPA (${student.cgpa}) check out. Your documents are in place. Deadline: ${targetP.deadline}.`, actions: [] }
          : { reply: `**Not yet** for **${targetP.title}**${courseOk ? "" : " (your course isn't listed)"}: ${eligibilityIssues(targetP).join("; ")}. Your uni can request an exception through the placement office.`, actions: [] };
      }

      // Document questions
      if (q.includes("document") || q.includes("upload") || q.includes("need")) {
        const missing = docs.filter((d) => d.status === "missing").map((d) => d.name);
        return { reply: `You've got ${docs.filter((d) => d.status === "verified").length} verified, ${missing.length} missing${missing.length ? ` (${missing.join(", ")})` : ""}. Upload from Documents (PDF/JPG, ≤10 MB). Office reviews in ~48 hrs.`, actions: [] };
      }

      // Government placements
      if (q.includes("government") || q.includes("ministry") || q.includes("agency")) {
        const gov = placements.filter((p) => getOrg(p.orgId)?.type === "Government");
        const orgNames = Array.from(new Set(gov.map((p) => getOrg(p.orgId)?.name || ""))).filter(Boolean).slice(0, 3).join(", ");
        return { reply: `${gov.length} government placements live (e.g., ${orgNames}). Same requirements as companies — courses, grade, documents, testimonial.`, actions: [] };
      }

      // Verification
      if (q.includes("verification") || q.includes("verify") || q.includes("transcript")) {
        return { reply: `Transcripts and student IDs are verified by the placement office (not employers). Officer checks against uni records — median 48 hrs. Employers only see verified files.`, actions: [] };
      }

      // Deadlines
      if (q.includes("deadline") || q.includes("closing") || q.includes("close")) {
        const soon = placements.slice().sort((a, b) => new Date(a.deadline).getTime() - new Date(b.deadline).getTime()).slice(0, 3);
        return { reply: `Coming up: ${soon.map((p) => `${p.title} (${p.deadline})`).join(", ")}. Want me to check eligibility for any of these?`, actions: [] };
      }

      // Cost
      if (q.includes("cost") || q.includes("pay") || q.includes("free") || q.includes("price")) {
        return { reply: `Applying is completely free — universities and host orgs fund the service. No premium tiers, no fees to unlock placements.`, actions: [] };
      }

      // Contact info
      if (q.includes("contact") || q.includes("office") || q.includes("phone") || q.includes("email")) {
        return { reply: `Office: Plot 9, Nkrumah Road, Kampala — Mon–Fri 08:30–17:00 EAT. Nairobi & Berlin offices on the Contact page.`, actions: [] };
      }

      // What is BrighterWorks
      if (q.includes("what is intern") || q.includes("about") || q.includes("how does it work")) {
        return { reply: `BrighterWorks = separate internship & jobs portals. Unis publish placements from companies, gov agencies, NGOs with eligible courses, min grade, docs, testimonial rule. Students see eligibility before applying; office verifies docs; employers get qualified files only.`, actions: [] };
      }

      // Identity
      if (q.includes("who are you") || q.includes("what are you") || q.includes("identity")) {
        return { reply: `I'm **BrighterWorks Virtual Assistant** — your career coach. I use your actual profile (skills, course, CGPA) to rank placements, suggest skills to learn, check eligibility, list missing documents, and show deadlines. Ask me anything!`, actions: [] };
      }

      // Human handoff triggers
      if (
        (q.includes("account") && (q.includes("lock") || q.includes("access") || q.includes("password") || q.includes("login"))) ||
        (q.includes("technical") && (q.includes("issue") || q.includes("problem") || q.includes("bug") || q.includes("error"))) ||
        q.includes("billing") || q.includes("subscription") || q.includes("payment") ||
        q.includes("privacy") || q.includes("data deletion") || q.includes("gdpr") ||
        q.includes("complaint") || q.includes("escalat") || q.includes("speak to human") || q.includes("talk to person") ||
        q.includes("special request") || q.includes("exception") || q.includes("appeal") ||
        (q.includes("human") && (q.includes("help") || q.includes("assist") || q.includes("support"))) ||
        (q.includes("manager") || q.includes("employer") || q.includes("contact")) && (q.includes("email") || q.includes("phone") || q.includes("reach"))
      ) {
        setHandoffState({ ...handoffState, step: "collecting_email" });
        return { 
          reply: `I'd be happy to connect you with our support team for that. Could you share your email address so they can reach out?`, 
          actions: [] 
        };
      }

      // General fallback
      return { reply: `I'm here to help with placement matching, eligibility, skill gaps, documents, deadlines, applications — whatever you need. What's on your mind?`, actions: [] };
    },
    [placements, pid, getPlacement, isEligible, eligibilityIssues, student, getOrg, docs, role, handoffState]
  );

  const sendChat = useCallback(
    (text: string) => {
      const trimmed = text.trim();
      if (!trimmed) return;
      const userMsgId = Date.now().toString();
      const typingMsgId = (Date.now() + 1).toString();

      setChatMessages((prev) => [
        ...prev,
        { id: userMsgId, who: "me", text: trimmed },
        { id: typingMsgId, who: "INTERN", text: "···", isTyping: true },
      ]);

      const finalize = (response: AdvisorResponse) =>
        setChatMessages((prev) =>
          prev
            .filter((m) => m.id !== typingMsgId)
            .concat({
              id: Date.now().toString(),
              who: "INTERN",
              text: response.reply,
              actions: response.actions,
            })
        );

      // Prepare history for the advisor (last 6 non-typing messages)
      const history = chatMessages
        .filter((m) => !m.isTyping)
        .slice(-6)
        .map((m) => ({ id: m.id, who: m.who, text: m.text }));

      // Prefer the Groq advisor (grounded by the server-side matcher). If the
      // API is off/unreachable or Groq isn't configured (503), fall back to the
      // built-in deterministic assistant so the chat always answers.
      const isFirstMessage = chatMessages.length <= 1;
      if (isApiEnabled) {
        askAdvisor(trimmed, student.skills, student.course, student.cgpa, role, history, isFirstMessage)
          .then(finalize)
          .catch(() => {
            const fallback = answerChat(trimmed);
            finalize({ reply: fallback.reply, actions: fallback.actions });
          });
        return;
      }

      setTimeout(() => {
        const fallback = answerChat(trimmed);
        finalize({ reply: fallback.reply, actions: fallback.actions });
      }, 650);
    },
    [answerChat, student, role, chatMessages]
  );

  const askChat = useCallback(
    (text: string) => {
      sendChat(text);
    },
    [sendChat]
  );

  // Domain Actions
  const applyTo = useCallback(
    (id: string) => {
      const p = getPlacement(id);
      if (!p) return;
      // Only students apply to placements. Employers, admins and staff used to
      // reach the form (and the API accepted job applications from them).
      if (session && session.role !== "student") {
        toast(
          session.role === "employer"
            ? "Employers can't apply. Manage candidates from your Applicants page."
            : "Only student accounts can apply to placements."
        );
        return;
      }
      const o = getOrg(p.orgId);
      const orgName = o ? o.name : "the organisation";

      openModal(
        `Apply — ${p.title}`,
        <ApplicationForm
          placementId={id}
          onClose={() => closeModal()}
          onResolveLimit={() => {
            closeModal();
            dashGo("billing");
          }}
          onSubmit={async (input) => {
            if (!isApiEnabled) {
              toast(`Application sent to ${orgName}`);
              return;
            }
            if (!session) {
              toast("Please sign in to apply.");
              go("signin");
              return;
            }
            // The form closes itself once this resolves, and surfaces the
            // thrown error in place when it does not.
            const application = await applyToPlacement(id, input);
            setApplications((current) => [
              application,
              ...current.filter((item) => item.id !== application.id),
            ]);
            toast(`Application sent to ${orgName}`);
          }}
        />,
        null,
        null
      );
    },
    [
      getPlacement,
      getOrg,
      openModal,
      closeModal,
      toast,
      session,
      go,
      dashGo,
      isApiEnabled,
    ]
  );

  const reviewStudent = useCallback(
    (name: string) => {
      openModal(
        `Student record — ${name}`,
        <div style={{ display: "grid", gap: "10px" }}>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              fontSize: "12.5px",
            }}
          >
            <span style={{ color: "var(--muted)" }}>Course</span>
            <b>Design · Year 3</b>
          </div>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              fontSize: "12.5px",
            }}
          >
            <span style={{ color: "var(--muted)" }}>CGPA</span>
            <b>3.7</b>
          </div>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              fontSize: "12.5px",
            }}
          >
            <span style={{ color: "var(--muted)" }}>Placement</span>
            <b>Product Design Intern</b>
          </div>
          <div
            style={{
              border: "1px solid var(--rule)",
              padding: "10px",
              marginTop: "6px",
            }}
          >
            {[
              "Transcript — verified",
              "Student ID — verified",
              "Portfolio — pending review",
            ].map((t) => (
              <div
                key={t}
                style={{ fontSize: "11.5px", padding: "4px 0" }}
              >
                {t}
              </div>
            ))}
          </div>
        </div>,
        "Approve record",
        () => {
          setAdminQueue((prev) =>
            prev.map((item) =>
              item.n === name ? { ...item, st: "Ready", d: "3 of 3" } : item
            )
          );
          toast(`${name} approved for placement`);
        }
      );
    },
    [openModal, toast]
  );

  const editRequirements = useCallback(
    (id: string, given?: Placement, onSaved?: (p: Placement) => void) => {
      const p = given ?? getPlacement(id);
      if (!p) return;

      const handleSave = async (input: PlacementRequirementsInput) => {
        if (!isApiEnabled) {
          setPlacements((prev) =>
            prev.map((x) =>
              x.id === id
                ? { ...x, courses: input.courses ?? x.courses, grade: input.grade ?? x.grade, docs: input.docs ?? x.docs, testimonial: input.testimonial ?? x.testimonial }
                : x
            )
          );
          toast(`Requirements updated · ${p.title}`);
          closeModal();
          return;
        }
        try {
          const updated = await updatePlacementRequirementsApi(id, input);
          setPlacements((prev) =>
            prev.map((x) => (x.id === id ? updated : x))
          );
          onSaved?.(updated);
          toast(
            updated.reviewStatus === "pending_review" && p.reviewStatus === "approved"
              ? `Requirements saved · ${updated.title} is back in review until the placement office approves it`
              : `Requirements updated · ${updated.title}`
          );
          closeModal();
        } catch (err) {
          toast(err instanceof Error ? err.message : "Failed to update requirements");
        }
      };

      openModal(
        `Requirements — ${p.title}`,
        <RequirementsEditor
          placement={p}
          availableCourses={meta.courses}
          gradeOptions={Object.keys(meta.gradeRules)}
          docOptions={meta.docTypes}
          onSave={handleSave}
        />,
        null,
        null
      );
    },
    [
      getPlacement,
      openModal,
      closeModal,
      setPlacements,
      toast,
      isApiEnabled,
      updatePlacementRequirementsApi,
      meta,
    ]
  );

  // Billing actions and derived state. Declared before the domain actions so
  // newPlacement's placement-fee gate can read them.
  // Paid features only while the plan is actually paid up: an unpaid
  // (past_due) or ended (expired) plan used to count as premium here.
  const periodEnded = Boolean(
    subscription.current_period_end && new Date(subscription.current_period_end).getTime() <= Date.now()
  );
  const isPremium =
    subscription.plan !== "Free" &&
    (subscription.status === "active" || subscription.status === "trialing" || subscription.status === "") &&
    !periodEnded;
  const employerLiveCount = placements.filter(
    (p) => p.orgId === session?.org_id
  ).length;

  const validGateways = [
    "stripe",
    "paypal",
    "flutterwave",
    "mpesa",
    "bank_transfer",
    "crypto",
    "",
  ] as const;

  // Keep the signed-in account's plan in one place. Every checkout path
  // funnels the authoritative server subscription through here so the whole
  // workspace (placement limits, billing banners, sidebar) flips from Free to
  // the paid plan immediately — no reload required.
  const applySubscription = useCallback((dto: SubscriptionDto) => {
    setSubscription(toLocalSubscription(dto));
  }, []);

  const refreshSubscription = useCallback(async () => {
    if (!isApiEnabled) return;
    // The org is derived from the Bearer token, so only an employer has a
    // subscription record to load. Other roles have no plan to refresh.
    if (!session || session.role !== "employer" || !session.org_id) return;
    try {
      applySubscription(await fetchSubscription());
    } catch {
      /* backend unreachable — fall back to any stored plan */
      try {
        const raw = window.localStorage.getItem(SUBSCRIPTION_KEY);
        if (raw) setSubscription(JSON.parse(raw) as Subscription);
      } catch {
        /* ignore */
      }
    }
  }, [isApiEnabled, session, applySubscription]);

  const activatePlan = useCallback(
    (plan: string, billing_cycle: "monthly" | "annual", payment_gateway: string, seats: number) => {
      const now = new Date().toISOString();
      const periodEnd = new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString();
      const gateway = validGateways.includes(
        payment_gateway as typeof validGateways[number]
      )
        ? (payment_gateway as Subscription["payment_gateway"])
        : "";
      const optimistic: Subscription = {
        plan,
        billing_cycle,
        payment_gateway: gateway,
        seats: Math.max(1, seats),
        since: now.slice(0, 10),
        status: "active",
        current_period_start: now,
        current_period_end: periodEnd,
        cancel_at_period_end: false,
      };
      setSubscription(optimistic);
      toast(`${plan} plan active (${billing_cycle}) · placement fee applied`);
      if (!isApiEnabled) return;
      createSubscriptionApi(plan, billing_cycle, payment_gateway)
        .then((s) => applySubscription(s))
        .catch(() => {
          /* server unreachable — keep the optimistic plan for this session */
        });
    },
    [toast, isApiEnabled, applySubscription]
  );

  const cancelPlan = useCallback(() => {
    setSubscription({
      plan: "Free",
      billing_cycle: "",
      payment_gateway: "",
      seats: 1,
      since: "",
      status: "active",
      current_period_start: null,
      current_period_end: null,
      cancel_at_period_end: false,
    });
    toast("Moved to Free · posting capped at 3 placements");
    if (!isApiEnabled) return;
    cancelSubscriptionApi()
      .then((s) => applySubscription(s))
      .catch(() => {
        /* server unreachable — keep the optimistic Free plan */
      });
  }, [toast, isApiEnabled, applySubscription]);

  // Hydrate the live plan once: from the API when configured, otherwise from
  // localStorage. When the API owns the record we don't mirror to storage.
  useEffect(() => {
    if (isApiEnabled) {
      void refreshSubscription();
      return;
    }
    try {
      const raw = window.localStorage.getItem(SUBSCRIPTION_KEY);
      if (raw) setSubscription(JSON.parse(raw) as Subscription);
    } catch {
      /* ignore malformed storage */
    }
  }, [isApiEnabled, refreshSubscription]);

  useEffect(() => {
    if (!isApiEnabled || !session || role !== "student") {
      setApplications([]);
      setRecommendations(null);
      setDashboardDataStatus("idle");
      setDocumentsStatus("ready");
      return;
    }
    let cancelled = false;
    setDashboardDataStatus("loading");
    setDocumentsStatus("loading");

    (async () => {
      try {
        const results = await Promise.allSettled([
          fetchApplications(),
          fetchStudentProfile(),
          fetchResume(),
          fetchStudentDocuments(),
          fetchApplicationPack(),
        ]);
        if (cancelled) return;

        const apps = results[0].status === "fulfilled" ? results[0].value : [];
        const profile = results[1].status === "fulfilled" ? results[1].value : null;
        const currentResume = results[2].status === "fulfilled" ? results[2].value : null;
        const documents = results[3].status === "fulfilled" ? results[3].value : [];
        const apiPack = results[4].status === "fulfilled" ? results[4].value : { statement: "", targets: [] };

        if (results[3].status === "fulfilled") {
          setDocs(
            documents.map((document) => ({
              name: document.document_type,
              status: document.status,
              file: document.filename,
              size: `${Math.ceil(document.size_bytes / 1024)} KB`,
              id: document.id,
              uploadedAt: document.uploaded_at,
              contentType: document.content_type,
              rejectionReason: document.rejection_reason,
            }))
          );
          setDocumentsStatus("ready");
        } else {
          setDocumentsStatus("error");
        }

        if (results[1].status === "rejected") {
          console.error("Failed to fetch student profile:", results[1].reason);
          toast("Failed to load profile data");
        }
        if (results[3].status === "rejected") {
          console.error("Failed to fetch documents:", results[3].reason);
        }
        if (results[4].status === "rejected") {
          console.error("Failed to fetch application pack:", results[4].reason);
        }

        if (!profile) {
          setDashboardDataStatus("error");
          return;
        }

        const nextStudent: Student = {
          name: session.name,
          course: profile.course,
          year: profile.year,
          cgpa: profile.cgpa,
          uni: profile.university,
          skills: profile.skills,
          talent_search_opt_in: profile.talent_search_opt_in || false,
          skillsConfidence: profile.skills_confidence || {},
          skillsSource: profile.skills_source || {},
        };
        if (cancelled) return;
        setStudent(nextStudent);
        setResume(currentResume);
        const matches = await fetchRecommendedInternships(
          nextStudent.skills,
          nextStudent.course,
          nextStudent.cgpa,
          6,
          undefined,
          nextStudent.skillsConfidence
        );
        if (cancelled) return;
        setApplications(apps);
        setPack({
          statement: apiPack.statement,
          targets: apiPack.targets,
        });
        setRecommendations(matches);
        setDashboardDataStatus("ready");
      } catch (err) {
        console.error("Dashboard load failed:", err);
        if (!cancelled) setDashboardDataStatus("error");
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [session, role]);

  // Admin dashboard data: load queue and activity when admin is signed in
  useEffect(() => {
    if (!isApiEnabled || !session || role !== "admin") {
      setAdminQueue([]);
      setActivity([]);
      return;
    }
    let cancelled = false;
    Promise.all([fetchAdminQueue(), fetchAdminActivity()])
      .then(([queueRes, activityRes]) => {
        if (cancelled) return;
        setAdminQueue(queueRes.items);
        setActivity(activityRes);
      })
      .catch(() => {
        if (!cancelled) {
          setAdminQueue([]);
          setActivity([]);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [session, role]);

  // Employer dashboard data: load organization placements when employer is signed in
  useEffect(() => {
    if (!isApiEnabled || !session || role !== "employer") {
      setOrganizationPlacements([]);
      return;
    }
    let cancelled = false;
    fetchOrganizationInternships()
      .then((items) => {
        if (cancelled) return;
        setOrganizationPlacements(items);
      })
      .catch(() => {
        if (!cancelled) setOrganizationPlacements([]);
      });
    return () => {
      cancelled = true;
    };
  }, [session, role]);

  useEffect(() => {
    if (
      !isApiEnabled ||
      !session ||
      role !== "student" ||
      dashboardDataStatus !== "ready"
    ) {
      return;
    }
    updateStudentProfile({
      course: student.course,
      year: student.year,
      cgpa: student.cgpa,
      university: student.uni,
      skills: student.skills,
      skills_confidence: student.skillsConfidence,
      skills_source: student.skillsSource,
    }).catch((err) => {
      console.error("Failed to save profile:", err);
      toast("Failed to save profile changes");
    });
  }, [
    dashboardDataStatus,
    isApiEnabled,
    role,
    session,
    student.course,
    student.cgpa,
    student.uni,
    student.skills,
    student.skillsConfidence,
    student.skillsSource,
    student.year,
  ]);

  useEffect(() => {
    if (isApiEnabled) return; // the database is the source of truth
    try {
      window.localStorage.setItem(SUBSCRIPTION_KEY, JSON.stringify(subscription));
    } catch {
      /* storage may be unavailable (private mode) — plan still works in-session */
    }
  }, [subscription]);

  const toggleSave = useCallback(
    (id: string) => {
      if (!isApiEnabled) return;
      if (!session) {
        toast("Sign in to save placements.");
        go("signin");
        return;
      }
      // Optimistic flip, then reconcile with the server's authoritative list.
      setSaved((prev) =>
        prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
      );
      toggleSavedApi(id)
        .then(({ savedIds }) => setSaved(savedIds))
        .catch(() => {
          /* server unreachable — keep the optimistic local change */
        });
    },
    [session, toast, go]
  );

  const isSaved = useCallback((id: string) => saved.includes(id), [saved]);

  // The shortlist is per-account and comes only from the API. It re-hydrates
  // whenever the signed-in account changes (login, logout, switch).
  useEffect(() => {
    if (!isApiEnabled) return;
    // /saved is student/jobseeker-only. Calling it for an admin or employer
    // only produced a 403 in the console on every dashboard load.
    if (!session || (session.role !== "student" && session.role !== "jobseeker")) {
      setSaved([]);
      return;
    }
    fetchSaved()
      .then(setSaved)
      .catch(() => setSaved([]));
  }, [session]);

  const openNewPlacementForm = useCallback(() => {
    openModal(
      "New placement",
      <div className="form">
        <div className="row2">
          <div className="field">
            <label>Organisation type</label>
            <select id="npType" defaultValue="Company">
              <option>Company</option>
              <option>Government agency</option>
              <option>NGO</option>
              <option>University department</option>
            </select>
          </div>
          <div className="field">
            <label>Organisation</label>
            <select id="npOrg" defaultValue={session?.org_id || orgs[0]?.id || ""}>
              {orgs.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name} — {o.type}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="row2">
          <div className="field">
            <label>Placement title</label>
            <input id="npTitle" placeholder="Data Analyst Intern" />
          </div>
          <div className="field">
            <label>Location</label>
            <input id="npLoc" placeholder="Kampala" />
          </div>
        </div>
        <div className="row3">
          <div className="field">
            <label>Duration</label>
            <input id="npDuration" placeholder="6 months" />
          </div>
          <div className="field">
            <label>Stipend</label>
            <input id="npStipend" placeholder="UGX 1,200,000 / month" />
          </div>
          <div className="field">
            <label>Slots</label>
            <input id="npSlots" type="number" defaultValue={4} />
          </div>
        </div>
        <div className="field">
          <label>Eligible courses</label>
          <div className="checks" id="npCourses">
            {meta.courses.map((c) => (
              <label key={c}>
                <input type="checkbox" />
                {c}
              </label>
            ))}
          </div>
        </div>
        <div className="row2">
          <div className="field">
            <label>Minimum grade</label>
            <select id="npGrade">
              {Object.keys(meta.gradeRules).map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Closing date</label>
            <input id="npDeadline" type="date" />
          </div>
        </div>
        <div className="field">
          <label>Required documents</label>
          <div className="checks" id="npDocs">
            {[
              "Transcript",
              "Student ID",
              "National ID",
              "Recommendation letter",
              "Portfolio",
              "CV",
              "Writing sample",
              "Testimonial",
            ].map((d) => (
              <label key={d}>
                <input type="checkbox" defaultChecked={d === "Transcript"} />
                {d}
              </label>
            ))}
          </div>
        </div>
      </div>,
      "Publish placement",
      () => {
        const val = (id: string) =>
          (document.getElementById(id) as HTMLInputElement | null)?.value?.trim() ||
          "";
        const checked = (containerId: string) => {
          const el = document.getElementById(containerId);
          if (!el) return [] as string[];
          return Array.from(
            el.querySelectorAll('input[type="checkbox"]:checked')
          ).map(
            (cb) =>
              (cb.closest("label")?.textContent || "").trim()
          );
        };

        const title = val("npTitle") || "Untitled placement";
        const orgId =
          (document.getElementById("npOrg") as HTMLSelectElement | null)?.value ||
          session?.org_id ||
          orgs[0]?.id ||
          "";
        const grade =
          (document.getElementById("npGrade") as HTMLSelectElement | null)
            ?.value || "B";

        const placement: Placement = {
          id: `p${Date.now()}`,
          title,
          orgId,
          courses: checked("npCourses"),
          grade,
          loc: val("npLoc") || "Kampala",
          mode: "On-site",
          duration: val("npDuration") || "6 months",
          stipend: val("npStipend") || "Unpaid",
          deadline: val("npDeadline") || "—",
          slots: Number(val("npSlots")) || 1,
          status: "Open",
          applicants: 0,
          docs: checked("npDocs"),
          testimonial: false,
          about: `Newly published ${title.toLowerCase()} listing.`,
          duties: [],
          reviewStatus: "approved",
          publishedAt: new Date().toISOString().slice(0, 10),
          closesAt: val("npDeadline") || "",
          startsAt: "",
          requirements: [],
          reviewReason: "",
          opportunityType: "internship",
          durationHours: null,
          budgetRange: null,
          milestones: null,
          remoteOk: null,
          salaryRange: null,
          probationPeriod: null,
          trainingIncluded: null,
          careerPath: null,
          skillsRequired: null,
        };

        setPlacements((prev) => [placement, ...prev]);
        toast(`${title} published · visible to eligible students`);
      }
    );
  }, [openModal, orgs, session, toast]);

  const newPlacement = useCallback(() => {
    // Placement fee gate: free hosts publish up to FREE_ALLOWANCE, then pay.
    if (!isPremium && employerLiveCount >= FREE_ALLOWANCE) {
      openModal(
        `Placement fee · ${FREE_ALLOWANCE} free listings used`,
        <div className="form">
          <p style={{ fontSize: "13px", color: "var(--ink-2)", lineHeight: 1.6 }}>
            Your organisation has published its {FREE_ALLOWANCE} free placements.
            Additional listings require a placement fee. Students never pay —
            employers fund verification, search and reporting.
          </p>
          <div style={{ fontSize: "11.5px", color: "var(--muted)", lineHeight: 1.6 }}>
            Current plan: <b>{subscription.plan}</b>. Activating a plan unlocks
            unlimited postings and is billed per seat.
          </div>
        </div>,
        "Unlock unlimited postings",
        () => {
          activatePlan("Pro", "monthly", "stripe", 3);
          openNewPlacementForm();
        }
      );
      return;
    }
    openNewPlacementForm();
  }, [
    isPremium,
    employerLiveCount,
    subscription.plan,
    openModal,
    activatePlan,
    openNewPlacementForm,
  ]);


  const uploadDoc = useCallback(
    (name: string) => {
      setDocs((prev) => {
        const target = prev.find((x) => x.name === name) || prev[3];
        return prev.map((d) =>
          d === target
            ? {
                ...d,
                status: "pending",
                file: "recommendation-letter.pdf",
                size: "640 KB",
              }
            : d
        );
      });
      toast(`${name} uploaded · pending verification`);
    },
    [toast]
  );

  const setStatement = useCallback((statement: string) => {
    setPack((prev) => ({ ...prev, statement }));
  }, []);

  // Skills profile. Mutated on the student record so it persists across
  // dashboard views; the profile PUT effect above syncs it to the backend.
  const setSkills = useCallback((skills: string[]) => {
    setStudent((prev) => {
      const owned = new Set(skills);
      const keep = (record: Record<string, string | number>) =>
        Object.fromEntries(
          Object.entries(record).filter(([name]) => owned.has(name))
        );
      return {
        ...prev,
        skills,
        skillsConfidence: keep(prev.skillsConfidence) as Record<string, number>,
        skillsSource: keep(prev.skillsSource) as Record<string, string>,
      };
    });
  }, []);

  // Course, year, university and CGPA, edited by the student. The profile
  // auto-save effect sends the change to the server.
  const updateAcademics = useCallback((patch: { course?: string; year?: string; cgpa?: number; uni?: string }) => {
    setStudent((prev) => ({ ...prev, ...patch }));
  }, []);

  const applyServerProfile = useCallback<AppContextType["applyServerProfile"]>((profile) => {
    setStudent((prev) => ({
      ...prev,
      course: profile.course,
      year: profile.year,
      cgpa: profile.cgpa,
      uni: profile.university,
      skills: profile.skills,
      skillsConfidence: profile.skills_confidence || {},
      skillsSource: profile.skills_source || {},
    }));
  }, []);

  const addSkill = useCallback((name: string, source = "manual") => {
    setStudent((prev) =>
      prev.skills.includes(name)
        ? prev
        : {
            ...prev,
            skills: [...prev.skills, name],
            skillsSource: { ...prev.skillsSource, [name]: source },
          }
    );
  }, []);

  const removeSkill = useCallback((name: string) => {
    setStudent((prev) => {
      const skillsConfidence = { ...prev.skillsConfidence };
      const skillsSource = { ...prev.skillsSource };
      delete skillsConfidence[name];
      delete skillsSource[name];
      return {
        ...prev,
        skills: prev.skills.filter((s) => s !== name),
        skillsConfidence,
        skillsSource,
      };
    });
  }, []);

  const toggleSkill = useCallback((name: string) => {
    setStudent((prev) => {
      if (!prev.skills.includes(name)) {
        return {
          ...prev,
          skills: [...prev.skills, name],
          skillsSource: { ...prev.skillsSource, [name]: "manual" },
        };
      }
      const skillsConfidence = { ...prev.skillsConfidence };
      const skillsSource = { ...prev.skillsSource };
      delete skillsConfidence[name];
      delete skillsSource[name];
      return {
        ...prev,
        skills: prev.skills.filter((s) => s !== name),
        skillsConfidence,
        skillsSource,
      };
    });
  }, []);

  const setSkillConfidence = useCallback((name: string, level: number) => {
    setStudent((prev) => {
      if (!prev.skills.includes(name)) return prev;
      return {
        ...prev,
        skillsConfidence: { ...prev.skillsConfidence, [name]: level },
      };
    });
  }, []);

  const editPack = useCallback(() => {
    let currentVal = pack.statement;
    openModal(
      "Edit your statement",
      <div className="form">
        <div className="field">
          <label>Statement (max 600 characters)</label>
          <textarea
            id="packText"
            style={{ height: "140px" }}
            defaultValue={pack.statement}
            onChange={(e) => {
              currentVal = e.target.value;
            }}
          />
        </div>
        <div style={{ fontSize: "11px", color: "var(--muted)" }}>
          Used for every application. The placement title and closing date are
          appended automatically.
        </div>
      </div>,
      "Save statement",
      () => {
        updateApplicationPack({ ...pack, statement: currentVal })
          .then((saved) => {
            setPack({ statement: saved.statement, targets: saved.targets });
            toast("Statement saved · pack updated");
          })
          .catch((error) => {
            toast(error instanceof Error ? error.message : "Pack update failed.");
          });
      }
    );
  }, [pack, openModal, toast]);

  const editPackTargets = useCallback(() => {
    let currentVal = pack.targets.join(", ");
    openModal(
      "Edit target roles",
      <div className="form">
        <div className="field">
          <label>Roles, separated by commas</label>
          <input
            id="packTargets"
            defaultValue={currentVal}
            onChange={(e) => {
              currentVal = e.target.value;
            }}
          />
        </div>
        <div style={{ fontSize: "11px", color: "var(--muted)" }}>
          Used to rank your recommendations. Up to eight roles.
        </div>
      </div>,
      "Save roles",
      () => {
        const targets = currentVal
          .split(",")
          .map((role) => role.trim())
          .filter(Boolean)
          .slice(0, 8);
        if (!targets.length) {
          toast("Add at least one role.");
          return;
        }
        updateApplicationPack({ ...pack, targets })
          .then((saved) => {
            setPack({ statement: saved.statement, targets: saved.targets });
            toast("Target roles saved · pack updated");
          })
          .catch((error) => {
            toast(error instanceof Error ? error.message : "Pack update failed.");
          });
      }
    );
  }, [pack, openModal, toast]);

  const previewPack = useCallback(() => {
    const attached = docs.filter((d) => d.status !== "missing");
    const averageMatch = recommendations?.items.length
      ? Math.round(
          recommendations.items.reduce((sum, item) => sum + item.match.score, 0) /
            recommendations.items.length
        )
      : null;
    openModal(
      "What the employer receives",
      <div style={{ border: "1px solid var(--rule)", padding: "16px", background: "#fff" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
          <div>
            <b style={{ fontSize: "14px" }}>{student.name}</b>
            <div style={{ fontSize: "11.5px", color: "var(--muted)" }}>
              {student.course || "Student"} · {student.uni || "University"} · {student.year || "Year not set"}
            </div>
          </div>
          <span className="tg green">
            {averageMatch === null ? "Match pending" : `${averageMatch}% match`}
          </span>
        </div>
        <p style={{ fontSize: "12.5px", lineHeight: 1.65, marginTop: "12px" }}>
          {pack.statement}
        </p>
        <div style={{ borderTop: "1px solid var(--rule)", marginTop: "12px", paddingTop: "10px" }}>
          {attached.map((d) => (
            <div key={d.name} style={{ fontSize: "11px", padding: "3px 0" }}>
              ✓ {d.name} — {d.status}
            </div>
          ))}
        </div>
        <div style={{ fontSize: "10px", color: "var(--muted)", marginTop: "10px" }}>
          Sent from BrighterWorks · placement reference appended automatically
        </div>
      </div>,
      null
    );
  }, [docs, pack.statement, openModal, recommendations, resume, student]);

  const showEmbed = useCallback(() => {
    openModal(
      "Career page embed",
      <div>
        <p style={{ fontSize: "12.5px", color: "var(--ink-2)", lineHeight: 1.65, marginBottom: "12px" }}>
          Paste this where your careers page should show live BrighterWorks placements. It updates whenever you publish or close a placement.
        </p>
        <div className="embedpre">
          &lt;div id=&quot;intern-placements&quot;
          <br />
          &nbsp;&nbsp;data-org=<b>&quot;lumen-labs&quot;</b>
          <br />
          &nbsp;&nbsp;data-theme=<b>&quot;light&quot;</b>
          <br />
          &nbsp;&nbsp;data-limit=<b>&quot;6&quot;</b>&gt;&lt;/div&gt;
          <br />
          &lt;script src=<b>&quot;https://embed.intern.africa/v1.js&quot;</b>&gt;&lt;/script&gt;
          <button
            type="button"
            className="copybtn"
            onClick={() => toast("Snippet copied")}
          >
            Copy
          </button>
        </div>
        <div style={{ fontSize: "11px", color: "var(--muted)", marginTop: "10px" }}>
          Included in Premium and Enterprise. The free widget carries BrighterWorks branding and caps at 10 roles.
        </div>
      </div>,
      "Done"
    );
  }, [openModal, toast]);

  const planAction = useCallback(
    (tier: string) => {
      if (tier === "Free" || tier === "Student") {
        cancelPlan();
        go("signin");
        return;
      }
      if (
        tier === "Enterprise" ||
        tier === "Ministry" ||
        tier === "Consortium" ||
        tier === "Network"
      ) {
        // High-touch sales tiers are quoted, not self-served.
        go("contact");
        return;
      }

      openModal(
        `Start the ${tier} plan`,
        <div className="form">
          <div className="row2">
            <div className="field">
              <label>Billing cycle</label>
              <select id="planBillingCycle" defaultValue="monthly">
                <option value="monthly">Monthly ($30/mo)</option>
                <option value="annual">Annual ($300/yr - save 17%)</option>
              </select>
            </div>
            <div className="field">
              <label>Payment method</label>
              <select id="planPaymentGateway" defaultValue="stripe">
                <option value="stripe">Stripe (Cards)</option>
                <option value="paypal">PayPal</option>
                <option value="flutterwave">Flutterwave (Africa)</option>
                <option value="mpesa">M-Pesa (Mobile Money)</option>
                <option value="bank_transfer">Bank Transfer</option>
                <option value="crypto">Crypto (USDC/USDT)</option>
              </select>
            </div>
          </div>
          <div className="row2">
            <div className="field">
              <label>Seats</label>
              <input id="planSeats" type="number" min={1} defaultValue={3} />
            </div>
            <div className="field">
              <label>Organisation</label>
              <input id="planOrg" placeholder="Lumen Labs" />
            </div>
          </div>
          <div style={{ fontSize: "11.5px", color: "var(--muted)", lineHeight: 1.6 }}>
            You&apos;re charged when you confirm. Cancel any time from Billing — the plan runs to the end of the paid period.
          </div>
        </div>,
        "Continue",
        () => {
          const seats = Number(
            (document.getElementById("planSeats") as HTMLInputElement | null)?.value
          );
          const billing_cycle = (
            document.getElementById("planBillingCycle") as HTMLSelectElement | null
          )?.value as "monthly" | "annual";
          const payment_gateway = (
            (document.getElementById("planPaymentGateway") as HTMLSelectElement | null)?.value
          ) ?? "stripe";
          activatePlan(tier, billing_cycle, payment_gateway, Number.isFinite(seats) ? seats : 1);
        }
      );
    },
    [toast, go, openModal, cancelPlan, activatePlan]
  );

  return (
    <AppContext.Provider
      value={{
        route,
        portal,
        catalogStatus,
        applications,
        recommendations,
        dashboardDataStatus,
        pid,
        typeFilter,
        sectorFilter,
        courseFilter,
        searchQuery,
        opportunityFilter,
        planSeg,
        role,
        dash,
        session,
        isAuthed: !!session,
        authReady,

        orgs,
        placements,
        setPlacements,
        meta,
        metaReady,
        student,
        docs,
        documentsStatus,
        resume,
        adminQueue,
        activity,
        pack,
        organizationPlacements,

        isMenuOpen,
        isSideDrawerOpen,
        toastMessage,
        modal,
        isChatOpen,
        chatMessages,
        handoffState,
        setHandoffState,

        setTypeFilter,
        setSectorFilter,
        setCourseFilter,
        setSearchQuery,
        setOpportunityFilter,
        setPlanSeg,
        setStatement,

        addSkill,
        removeSkill,
        toggleSkill,
        setSkills,
        applyServerProfile,
        updateAcademics,
        setSkillConfidence,

        go,
        enterPortal,
        openPlacement,
        setType,
        signIn,
        signUp,
        signOut,
        openDashboardFor,
        dashGo,

        openMenu,
        closeMenu,
        openSide,
        closeSide,
        toast,
        openModal,
        closeModal,
        modalConfirm,

        openChat,
        closeChat,
        sendChat,
        askChat,

        applyTo,
        reviewStudent,
        editRequirements,
        newPlacement,
        uploadDoc,
        uploadResumeFile,
        uploadDocumentFile,
        refreshStudentDocuments,
        withdrawApplication,
        editPack,
        editPackTargets,
        previewPack,
        showEmbed,
        planAction,

        subscription,
        isPremium,
        isApiEnabled,
        fetchSubscription,
        createSubscriptionApi,
        cancelSubscriptionApi,
        freeAllowance: FREE_ALLOWANCE,
        employerLiveCount,
        activatePlan,
        applySubscription,
        refreshSubscription,
        cancelPlan,

        saved,
        toggleSave,
        isSaved,

        getOrg,
        getPlacement,
        isEligible,
        eligibilityIssues,
        gradeRank,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const context = useContext(AppContext);
  if (!context) {
    throw new Error("useApp must be used within an AppProvider");
  }
  return context;
}
