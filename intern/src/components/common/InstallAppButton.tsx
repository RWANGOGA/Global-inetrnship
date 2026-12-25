"use client";

import React from "react";
import { useInstallApp } from "../../context/InstallContext";
import { Icon } from "../icons/Icons";

type InstallButtonVariant = "header" | "menu" | "dashboard" | "sidebar";

interface InstallAppButtonProps {
  /*
    Each surface gets the same behaviour and state, but its own density:
    header is the always-visible public control, dashboard sits beside the
    notification bell, menu is a full-width action, and sidebar matches the
    other dashboard footer links. CSS only changes spacing/visibility, never
    whether the control exists.
  */
  variant: InstallButtonVariant;
  /* Runs before the install action; the mobile menu uses it to close itself. */
  onInvoke?: () => void;
}

/*
  The single install/download entry point for BrighterWorks.

  Why this is our own button instead of waiting for the browser's install UI:
  Chrome/Edge only fire `beforeinstallprompt` after their own heuristics, iOS
  Safari never fires it, and desktop browsers expose installation in different
  menus. Rendering this control on every public header, mobile menu and
  dashboard means the feature is always present on phones and desktops, even
  when the browser offers no automatic prompt. Clicking it either opens the
  captured native prompt or shows the matching step-by-step guide.

  No emoji is used here; the icon is the shared SVG sprite (download while
  available, check once installed).
*/
export function InstallAppButton({ variant, onInvoke }: InstallAppButtonProps) {
  const { requestInstall, isInstalled } = useInstallApp();

  const label = isInstalled ? "App installed" : "Install app";
  /*
    The visible label collapses to icon-only on phones, so the accessible name
    must always be present. It starts with the visible words ("Install app" /
    "App installed") so voice-control users can activate the button by the
    label they see, and still names BrighterWorks for screen readers.
  */
  const accessibleLabel = isInstalled
    ? "App installed — BrighterWorks"
    : "Install app — BrighterWorks";

  return (
    <button
      type="button"
      className={`install-btn install-btn-${variant}${isInstalled ? " is-installed" : ""}`}
      aria-label={accessibleLabel}
      title={isInstalled ? "BrighterWorks is installed on this device" : "Install BrighterWorks app"}
      data-install-state={isInstalled ? "installed" : "available"}
      onClick={() => {
        // Closing the menu first keeps the modal/prompt on an unobstructed
        // screen while still running inside this click's user gesture.
        onInvoke?.();
        void requestInstall();
      }}
    >
      <Icon name={isInstalled ? "check" : "download"} size={15} />
      <span className="install-label">{label}</span>
    </button>
  );
}
