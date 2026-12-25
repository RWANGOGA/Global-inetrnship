"use client";

import React from "react";
import { AppProvider, useApp } from "../context/AppContext";
import { InstallProvider } from "../context/InstallContext";
import { SvgDefs } from "../components/icons/Icons";
import { PublicSite } from "../components/public/PublicSite";
import { DashboardShell } from "../components/dashboard/DashboardShell";
import { MobileMenu } from "../components/common/MobileMenu";
import { Modal } from "../components/common/Modal";
import { Toast } from "../components/common/Toast";
import { AssistantWidget } from "../components/common/AssistantWidget";

function MainApp() {
  const { route } = useApp();
  const isDash = route === "dashboard";

  // Both surfaces are painted by the stylesheet: body takes --paper, and the
  // dashboard shell paints its own white. The inline override used to set a
  // third colour (#FAF9F5) directly on body, which fought the header and footer.
  return (
    <>
      <SvgDefs />

      {/* Public Site */}
      <div id="site" className={!isDash ? "on" : ""}>
        <PublicSite />
      </div>

      {/* Dashboard Shell */}
      {isDash && <DashboardShell />}

      {/* Mobile Drawer Menu */}
      <MobileMenu />

      {/* Global Modals */}
      <Modal />

      {/* Toast Notifications */}
      <Toast />

      {/* Virtual Assistant */}
      <AssistantWidget />
    </>
  );
}

/*
  InstallProvider lives inside AppProvider so it can reuse the existing Modal
  and Toast overlays for the install guide and install confirmation. It wraps
  the whole app so the header, mobile menu and every dashboard can render the
  always-visible install control.
*/
export default function Page() {
  return (
    <AppProvider>
      <InstallProvider>
        <MainApp />
      </InstallProvider>
    </AppProvider>
  );
}
