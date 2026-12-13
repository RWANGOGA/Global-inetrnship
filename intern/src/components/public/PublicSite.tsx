"use client";

import React, { useEffect } from "react";
import { ResetPasswordView } from "./ResetPasswordView";
import { useApp } from "../../context/AppContext";
import { Header } from "../common/Header";
import { Footer } from "../common/Footer";

import { HomeView } from "./HomeView";
import { PlacementsView } from "./PlacementsView";
import { PlacementDetailView } from "./PlacementDetailView";
import { AboutView } from "./AboutView";
import { UniversitiesView } from "./UniversitiesView";
import { EmployersView } from "./EmployersView";
import { ContactView } from "./ContactView";
import { PlansView } from "./PlansView";
import { SignInView } from "./SignInView";
import { PrivacyView, AccessibilityView } from "./LegalView";
import { PortalView } from "./PortalView";

// Browser-tab titles and descriptions per page (every page used to share one).
const PAGE_META: Record<string, [string, string]> = {
  home: ["BrighterWorks — verified internships and jobs", "Verified internships and jobs for students and graduates. Requirements are stated before you apply."],
  internships: ["Internships — BrighterWorks", "Internships from verified companies, government agencies, NGOs and universities."],
  placements: ["Find internships — BrighterWorks", "Search verified internships by course, organisation type and location, with requirements shown up front."],
  jobs: ["Jobs — BrighterWorks", "Graduate and entry-level jobs from verified organisations."],
  about: ["About — BrighterWorks", "Why BrighterWorks exists and the rules every listing follows."],
  universities: ["For universities — BrighterWorks", "Publish placements, verify documents and track outcomes in one placement office."],
  employers: ["For employers — BrighterWorks", "Post internships and jobs, review verified candidates and hire."],
  contact: ["Contact — BrighterWorks", "Talk to the BrighterWorks office in Kampala."],
  plans: ["Plans and pricing — BrighterWorks", "Free to browse; 30 free applications a month; organisations post free up to a limit. Pro is $30/month."],
  signin: ["Sign in — BrighterWorks", "Sign in or create a BrighterWorks account."],
  reset: ["Reset password — BrighterWorks", "Choose a new password."],
  privacy: ["Privacy policy — BrighterWorks", "How BrighterWorks handles your data."],
  accessibility: ["Accessibility — BrighterWorks", "Accessibility at BrighterWorks and how to ask for another format."],
};

export function PublicSite() {
  const { route, pid, getPlacement } = useApp();

  useEffect(() => {
    if (typeof document === "undefined" || route === "dashboard") return;
    let [title, description] = PAGE_META[route] || PAGE_META.home;
    if (route === "placement") {
      const p = pid ? getPlacement(pid) : undefined;
      title = p ? `${p.title} — BrighterWorks` : "Placement — BrighterWorks";
      description = "Requirements, documents and dates for this placement.";
    }
    document.title = title;
    let tag = document.querySelector('meta[name="description"]');
    if (!tag) {
      tag = document.createElement("meta");
      tag.setAttribute("name", "description");
      document.head.appendChild(tag);
    }
    tag.setAttribute("content", description);
  }, [route, pid, getPlacement]);

  const renderContent = () => {
    switch (route) {
      case "home":
        return <HomeView />;
      case "internships":
        return <PortalView portal="internships" />;
      case "jobs":
        return <PortalView portal="jobs" />;
      case "placements":
        return <PlacementsView />;
      case "placement":
        return <PlacementDetailView />;
      case "about":
        return <AboutView />;
      case "universities":
        return <UniversitiesView />;
      case "employers":
        return <EmployersView />;
      case "contact":
        return <ContactView />;
      case "plans":
        return <PlansView />;
      case "signin":
        return <SignInView />;
      case "reset":
        return <ResetPasswordView />;
      case "privacy":
        return <PrivacyView />;
      case "accessibility":
        return <AccessibilityView />;
      default:
        return <HomeView />;
    }
  };

  return (
    <>
      <Header />
      <main id="siteMain">{renderContent()}</main>
      <Footer />
    </>
  );
}
