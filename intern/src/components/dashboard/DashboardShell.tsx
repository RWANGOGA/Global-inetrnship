"use client";

import { userIsActive } from "../../lib/activity";
import { AdminChatReports } from "./admin/AdminChatReports";
import React, { useEffect, useState } from "react";
import { useApp } from "../../context/AppContext";
import { NAV, ROLE_META } from "../../data";
import { DashboardView, UserRole } from "../../types";
import { Icon } from "../icons/Icons";
import { InstallAppButton } from "../common/InstallAppButton";
import { listThreads } from "../../lib/chat";
import { MessagesView } from "./common/MessagesView";
import { NotificationsView } from "./common/NotificationsView";
import { SavedSearchesView } from "./common/SavedSearchesView";
import { AssessmentsView } from "./common/AssessmentsView";
import { OffersView } from "./common/OffersView";
import { ResumeImport } from "./student/ResumeImport";
import { EmployerOffers } from "./employer/EmployerOffers";
import { EmployerTalentPools } from "./employer/EmployerTalentPools";
import { EmployerReferrals } from "./employer/EmployerReferrals";
import { EmployerBranding } from "./employer/EmployerBranding";

// Views
import { AdminOverview } from "./admin/AdminOverview";
import { AdminPlacements } from "./admin/AdminPlacements";
import { AdminApplications } from "./admin/AdminApplications";
import { AdminRequirements } from "./admin/AdminRequirements";
import { AdminLearning } from "./admin/AdminLearning";
import { AdminStudents } from "./admin/AdminStudents";
import { AdminDocuments } from "./admin/AdminDocuments";
import { AdminTestimonial } from "./admin/AdminTestimonial";
import { OrganizationManagement } from "./admin/OrganizationManagement";
import { UserManagement } from "./admin/UserManagement";
import { AdminActionLogs } from "./admin/AdminActionLogs";
import { AdminReports } from "./admin/AdminReports";
import { AdminAnalytics } from "./admin/AdminAnalytics";

import { StudentOverview } from "./student/StudentOverview";
import { StudentApplications } from "./student/StudentApplications";
import { SkillProfile } from "./student/SkillProfile";
import { StudentLearning } from "./student/StudentLearning";
import { StudentPlacements } from "./student/StudentPlacements";
import { StudentDocs } from "./student/StudentDocs";
import { VerificationStatus } from "./student/VerificationStatus";
import { StudentPack } from "./student/StudentPack";
import { StudentTestimonial } from "./student/StudentTestimonial";

import { EmployerOverview } from "./employer/EmployerOverview";
import { EmployerPlacements } from "./employer/EmployerPlacements";
import { EmployerApplicants } from "./employer/EmployerApplicants";
import { EmployerJobs } from "./employer/EmployerJobs";
import { EmployerTestimonial } from "./employer/EmployerTestimonial";
import { EmployerProfile } from "./employer/EmployerProfile";
import { EmployerTalentSearch } from "./employer/EmployerTalentSearch";
import { EmployerTeam } from "./employer/EmployerTeam";
import { EmployerAnalytics } from "./employer/EmployerAnalytics";
import { EmployerBilling } from "./employer/EmployerBilling";

import { EmployeeTestimonial } from "./employee/EmployeeTestimonial";
import { EmployeeOverview } from "./employee/EmployeeOverview";
import { EmployeeBilling } from "./employee/EmployeeBilling";
import { AdminPartners } from "./admin/AdminPartners";
import { ChangePasswordForm } from "../account/ChangePasswordForm";
import { AdminActivity } from "./admin/AdminActivity";

import { JobSeekerOverview } from "./jobseeker/JobSeekerOverview";
import { JobSeekerRoles } from "./jobseeker/JobSeekerRoles";
import { JobSeekerApps } from "./jobseeker/JobSeekerApps";
import { GraduateSurvey } from "./jobseeker/GraduateSurvey";
import { AdminTracer } from "./admin/AdminTracer";
import { AdminPolls } from "./admin/AdminPolls";
import { AdminRunAnalytics } from "./admin/AdminRunAnalytics";
import { AdminCareerGuides } from "./admin/AdminCareerGuides";
import { CareerGuidance } from "./shared/CareerGuidance";
import { InterviewsView } from "./shared/InterviewsView";

// Billing dashboards
import { StudentBilling } from "./student/StudentBilling";
import { AdminBilling } from "./admin/AdminBilling";

export function DashboardShell() {
  const {
    role,
    dash,
    dashGo,
    go,
    session,
    signOut,
    openModal,
    closeModal,
    isSideDrawerOpen,
    openSide,
    closeSide,
    toast,
  } = useApp();

  // Tab title follows the dashboard page, e.g. "Billing · Dashboard — BrighterWorks".
  useEffect(() => {
    const label = String(dash || "overview").replace(/-/g, " ");
    document.title = `${label.charAt(0).toUpperCase()}${label.slice(1)} · Dashboard — BrighterWorks`;
  }, [dash]);

  const meta = ROLE_META[role] || ROLE_META.student;
  const navItems = NAV[role] || NAV.student;

  // Unread badge for the Messages item. Counted from the inbox endpoint rather
  // than pushed, so it stays right after a reload or a second device.
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    let alive = true;
    const load = () => {
      listThreads()
        .then((list) => {
          if (alive) setUnread(list.reduce((sum, t) => sum + (t.unread_count || 0), 0));
        })
        .catch(() => undefined);
    };
    load();
    // Only while someone is looking: an idle or hidden tab must not keep the database awake.
    const timer = window.setInterval(() => { if (userIsActive()) load(); }, 120000);
    const onVisible = () => { if (document.visibilityState === "visible") load(); };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      alive = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [dash]);

  // Identity shown in the sidebar / "me" chip comes from the signed-in account,
  // not the hardcoded ROLE_META name. Falls back only if somehow unauthed.
  const initials = (n: string) => {
    const parts = n.trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return "··";
    return parts.length === 1
      ? parts[0].slice(0, 2).toUpperCase()
      : (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  };
  const displayName = session ? session.name : meta[1];
  const displayMono = session ? initials(session.name) : meta[2];

  const titles: Record<string, string> = {
    overview: "Overview",
    skills: "Skills profile",
    placements: "Placements",
    applications: "Applications",
    requirements: "Requirements",
    tracer: role === "admin" ? "Tracer studies" : "Graduate survey",
    polls: "Polls",
    "run-analytics": "Run analytics",
    "career-guides": "Career guides",
    "chat-reports": "Chat reports",
    careers: "Career guidance",
    interviews: "Interviews",
    learning: "Learning resources",
    students: "Students",
    documents: "Documents",
    verification: "Verification status",
    testimonial: "Testimonial",
    pack: "Application pack",
    roles: "Graduate roles",
    apps: "Applications",
    applicants: "Applicants",
    organizations: "Organizations",
    users: "Users",
    "action-logs": "Action Logs",
    reports: "Reports",
    analytics: "Hiring Analytics",
    profile: "Organization Profile",
    "talent-search": "Talent Search",
    team: "Team Members",
    messages: "Messages",
    billing: "Billing",
    notifications: "Notifications",
    "saved-searches": "Saved searches",
    resume: "Resume import",
    assessments: "Skill assessments",
    offers: "Offers",
    pools: "Talent pools",
    referrals: "Referrals",
    branding: "Employer brand",
    activity: "System activity",
    jobs: "My jobs",
  };

  const currentTitle = titles[dash] || "Overview";
  const crumb = `/ ${role === "admin" ? "placement office" : role}`;

  const renderActiveView = () => {
    // Messaging is a workspace of its own, not a per-role screen, so it answers
    // before the role switch below.
    if (dash === "messages") return <MessagesView />;
    if (dash === "notifications") return <NotificationsView />;
    if (dash === "saved-searches") return <SavedSearchesView />;
    if (dash === "assessments" && role !== "employer" && role !== "admin") return <AssessmentsView />;
    if (dash === "offers" && role !== "employer" && role !== "admin") return <OffersView />;
    if (dash === "careers" && role !== "employer" && role !== "admin") return <CareerGuidance />;
    if (dash === "interviews" && role !== "employer" && role !== "admin") return <InterviewsView />;

    if (role === "admin") {
      switch (dash) {
        case "overview":
          return <AdminOverview />;
        case "placements":
          return <AdminPlacements />;
        case "applications":
          return <AdminApplications />;
        case "requirements":
          return <AdminRequirements />;
        case "learning":
          return <AdminLearning />;
        case "students":
          return <AdminStudents />;
        case "documents":
          return <AdminDocuments />;
        case "testimonial":
          return <AdminTestimonial />;
        case "organizations":
          return <OrganizationManagement />;
        case "users":
          return <UserManagement />;
        case "action-logs":
          return <AdminActionLogs />;
        case "reports":
          return <AdminReports />;
        case "analytics":
          return <AdminAnalytics />;
        case "partners":
          return <AdminPartners />;
        case "tracer":
          return <AdminTracer />;
        case "polls":
          return <AdminPolls />;
        case "run-analytics":
          return <AdminRunAnalytics />;
        case "career-guides":
          return <AdminCareerGuides />;
        case "chat-reports":
          return <AdminChatReports />;
        case "activity":
          return <AdminActivity />;
        case "billing":
          return <AdminBilling />;
        default:
          return <AdminOverview />;
      }
    } else if (role === "student") {
      switch (dash) {
        case "overview":
          return <StudentOverview />;
        case "skills":
          return <SkillProfile />;
        case "learning":
          return <StudentLearning />;
        case "placements":
          return <StudentPlacements />;
        case "applications":
          return <StudentApplications />;
        case "documents":
          return <StudentDocs />;
        case "verification":
          return <VerificationStatus />;
        case "pack":
          return <StudentPack />;
        case "testimonial":
          return <StudentTestimonial />;
        case "resume":
          return <ResumeImport />;
        case "billing":
          return <StudentBilling />;
        default:
          return <StudentOverview />;
      }
    } else if (role === "employer") {
      switch (dash) {
        case "overview":
          return <EmployerOverview />;
        case "placements":
          return <EmployerPlacements />;
        case "applicants":
          return <EmployerApplicants />;
        case "jobs":
          return <EmployerJobs />;
        case "talent-search":
          return <EmployerTalentSearch />;
        case "offers":
          return <EmployerOffers />;
        case "pools":
          return <EmployerTalentPools />;
        case "referrals":
          return <EmployerReferrals />;
        case "branding":
          return <EmployerBranding />;
        case "profile":
          return <EmployerProfile />;
        case "team":
          return <EmployerTeam />;
        case "analytics":
          return <EmployerAnalytics />;
        case "testimonial":
          return <EmployerTestimonial />;
        case "billing":
          return <EmployerBilling />;
        default:
          return <EmployerOverview />;
      }
    } else if (role === "employee") {
      switch (dash) {
        case "overview":
          return <EmployeeOverview />;
        case "testimonial":
          return <EmployeeTestimonial />;
        case "billing":
          return <EmployeeBilling />;
        default:
          return <EmployeeOverview />;
      }
    } else {
      switch (dash) {
        case "overview":
          return <JobSeekerOverview />;
        case "roles":
          return <JobSeekerRoles />;
        case "apps":
          return <JobSeekerApps />;
        case "tracer":
          return <GraduateSurvey />;
        case "billing":
          // Job seekers share the candidate allowance and Plus plan.
          return <StudentBilling />;
        default:
          return <JobSeekerOverview />;
      }
    }
  };

  const sidebarContent = (
    <>
      <div className="logo" style={{ padding: "0 18px 16px" }}>
        <i></i>
        <span>
          <b>BrighterWorks</b>
          <small>PLACEMENT SYSTEM</small>
        </span>
      </div>
      <div className="rolechip">
        <span className="rc">{displayMono}</span>
        <div>
          <b>{displayName}</b>
          <span>{meta[0]}</span>
        </div>
      </div>
      <nav className="snav">
        {navItems.map(([id, label, n]) => (
          <a
            key={id}
            className={`sitem ${dash === id ? "on" : ""}`}
            href={`#dashboard-${role}-${id}`}
            onClick={(e) => {
              e.preventDefault();
              dashGo(id as DashboardView);
            }}
          >
            <span className="n">{n}</span>
            <span>{label}</span>
            {id === "messages" && unread > 0 && (
              <span className="snav-badge" aria-label={`${unread} unread messages`}>
                {unread > 99 ? "99+" : unread}
              </span>
            )}
          </a>
        ))}
      </nav>

      <div className="sfoot">
        {/* The sidebar is the desktop dashboard's persistent surface; mobile
            uses the sidedrawer copy of this same block. Keeping the install
            control here makes it available on every dashboard screen too. */}
        <InstallAppButton variant="sidebar" />
        <a
          className="slink"
          href="#home"
          onClick={(e) => {
            e.preventDefault();
            go("home");
          }}
        >
          <Icon name="home" size={13} /> Back to site
        </a>
        <a
          className="slink"
          href="#plans"
          onClick={(e) => {
            e.preventDefault();
            go("plans");
          }}
        >
          <Icon name="brief" size={13} /> Plans and billing
        </a>
        <a
          className="slink"
          href="#signin"
          onClick={(e) => {
            e.preventDefault();
            closeSide();
            signOut();
          }}
        >
          <Icon name="user" size={13} /> Sign out
        </a>
        <a
          className="slink"
          href="#signin"
          title="Ends your session on every phone, computer and browser"
          onClick={(e) => {
            e.preventDefault();
            closeSide();
            openModal(
              "Sign out on all devices?",
              <p style={{ fontSize: "13px", color: "var(--ink-2)" }}>
                Every session of this account ends — on this browser and on any phone or computer where you
                are still signed in. Use this if you signed in on a shared computer or think someone else has access.
              </p>,
              "Sign out everywhere",
              () => {
                closeModal();
                signOut({ everywhere: true, reason: "Signed out on all devices." });
              }
            );
          }}
        >
          <Icon name="shield-check" size={13} /> Sign out on all devices
        </a>
        <a
          className="slink"
          href="#change-password"
          onClick={(e) => {
            e.preventDefault();
            closeSide();
            openModal(
              "Change password",
              <ChangePasswordForm
                email={session?.email || ""}
                onDone={(message) => {
                  closeModal();
                  toast(message);
                }}
              />,
              null
            );
          }}
        >
          <Icon name="lock" size={13} /> Change password
        </a>
      </div>
    </>
  );

  const avBg =
    role === "admin"
      ? "var(--red)"
      : role === "employer"
      ? "var(--ink)"
      : "var(--blue)";

  return (
    <div id="app" className="on">
      <aside className="side" id="side">
        {sidebarContent}
      </aside>

      <div className="main">
        <div className="dash-top">
          <div className="left">
            <button
              type="button"
              className="iconbtn side-toggle"
              onClick={openSide}
              aria-label="Menu"
            >
              <Icon name="menu" size={15} />
            </button>
            <a
              href="#home"
              onClick={(e) => {
                e.preventDefault();
                go("home");
              }}
              className="iconbtn"
              title="Back to site"
            >
              <Icon name="home" size={14} />
            </a>
            <div className="sep"></div>
            <h1 id="dashTitle">{currentTitle}</h1>
            <span className="crumbs" id="dashCrumb">
              {crumb}
            </span>
          </div>

          <div className="dash-actions">
            {/* Visible beside the bell on every dashboard, phone and desktop.
                CSS tightens it to the icon on narrow screens so the top bar
                never overflows. */}
            <InstallAppButton variant="dashboard" />
            <button
              type="button"
              className="iconbtn"
              onClick={() => toast("No new notifications")}
              aria-label="Notifications"
            >
              <Icon name="bell" size={14} />
            </button>
            <div className="me">
              <span className="av" id="meAv" style={{ background: avBg }}>
                {displayMono}
              </span>
              <div>
                <b id="meName">{displayName}</b>
                <span id="meRole">{meta[0]}</span>
              </div>
            </div>
          </div>
        </div>

        <div className="dpane" id="dashMain">
          {renderActiveView()}
        </div>
      </div>

      <div
        className={`sidedrawer ${isSideDrawerOpen ? "on" : ""}`}
        id="sideDrawer"
      >
        {sidebarContent}
      </div>
      <div
        className={`drawer-veil ${isSideDrawerOpen ? "on" : ""}`}
        id="veil"
        onClick={closeSide}
      ></div>
    </div>
  );
}
