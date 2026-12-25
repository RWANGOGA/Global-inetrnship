"use client";

import React from "react";
import { Icon } from "../icons/Icons";

/*
  The install steps shown when the browser has not handed us a native install
  prompt (iOS Safari never does, and desktop/Android browsers may only offer
  one after certain engagement or security conditions). The copy is plain
  text with the shared SVG icon set on purpose: no emoji anywhere in the
  install flow, on phones or desktops.
*/
export type InstallPlatform = "ios" | "android" | "mac-safari" | "desktop";

type Step = {
  title: string;
  detail: string;
};

type PlatformGuide = {
  lead: string;
  steps: Step[];
};

const GUIDES: Record<InstallPlatform, PlatformGuide> = {
  ios: {
    lead: "On iPhone and iPad, add BrighterWorks to the home screen from Safari's Share menu.",
    steps: [
      {
        title: "Open this page in Safari",
        detail: "Safari's Share menu is the reliable way to install a web app on iOS and iPadOS.",
      },
      {
        title: "Tap the Share button",
        detail: "It is the square with the upward arrow in the toolbar or browser menu.",
      },
      {
        title: "Choose Add to Home Screen",
        detail: "Scroll through the share sheet if needed. On some iOS versions it sits under More.",
      },
      {
        title: "Tap Add",
        detail: "BrighterWorks appears on your home screen with its own icon and opens in a full-screen window.",
      },
    ],
  },
  android: {
    lead: "On Android, install BrighterWorks from the browser menu so it opens in its own window.",
    steps: [
      {
        title: "Open the browser menu",
        detail: "Tap the menu in Chrome, Edge or Samsung Internet.",
      },
      {
        title: "Choose Install app or Add to Home screen",
        detail: "The label depends on the browser. If both appear, choose Install app.",
      },
      {
        title: "Confirm the install",
        detail: "BrighterWorks appears with your apps and on your home screen, and opens in its own window.",
      },
    ],
  },
  "mac-safari": {
    lead: "On a Mac, Safari can add BrighterWorks to the Dock as a standalone web app.",
    steps: [
      {
        title: "Open the File menu in Safari",
        detail: "This option is available in macOS Sonoma and later.",
      },
      {
        title: "Choose Add to Dock",
        detail: "Confirm the name BrighterWorks, then click Add.",
      },
      {
        title: "Open BrighterWorks from the Dock",
        detail: "It runs in its own window without the Safari toolbar. If Add to Dock is not in your File menu, open this site in Chrome or Edge and use Install BrighterWorks instead.",
      },
    ],
  },
  desktop: {
    lead: "On a computer, install BrighterWorks from your browser so it opens in its own window.",
    steps: [
      {
        title: "Look for the install icon in the address bar",
        detail: "Chrome and Edge show an install icon at the right end of the address bar when the app is ready to install.",
      },
      {
        title: "Or open the browser menu and choose Install BrighterWorks",
        detail: "In Chrome or Edge, look for Install BrighterWorks or Install app. Some browsers call it Create shortcut and offer to open it as a window.",
      },
      {
        title: "Confirm Install",
        detail: "BrighterWorks opens in its own window and is listed with your computer's applications. If your browser has no install option, open this site in Chrome or Edge.",
      },
    ],
  },
};

export function InstallGuide({ platform }: { platform: InstallPlatform }) {
  const guide = GUIDES[platform];

  return (
    <div className="install-guide">
      <p className="install-lead">{guide.lead}</p>

      <ol className="install-steps">
        {guide.steps.map((step, index) => (
          <li className="install-step" key={step.title}>
            {/* A plain two-digit counter, not a decorative emoji or icon. */}
            <span className="install-step-no" aria-hidden="true">
              {String(index + 1).padStart(2, "0")}
            </span>
            <div>
              <b>{step.title}</b>
              <span className="install-step-detail">{step.detail}</span>
            </div>
          </li>
        ))}
      </ol>

      <div className="install-note">
        <Icon name="shield-check" size={16} />
        <p>
          The installed app uses the same BrighterWorks account, listings and live data as this
          website. An internet connection is still needed to sign in and load live information.
        </p>
      </div>
    </div>
  );
}

/*
  Shown when someone presses the install control after the app is already
  installed (including when BrighterWorks is running in standalone mode from
  the home screen). The control deliberately stays in place instead of
  disappearing, so the feature is always discoverable on every surface.
*/
export function InstalledGuide() {
  return (
    <div className="install-installed">
      <span className="install-installed-mark" aria-hidden="true">
        <Icon name="check" size={22} />
      </span>
      <p className="install-lead">
        BrighterWorks is installed on this device. Open it from your home screen, applications
        list or Dock to use it without the browser toolbar.
      </p>
      <div className="install-note">
        <Icon name="shield-check" size={16} />
        <p>
          The installed app stays signed in with the same account and shows the same live listings
          and dashboards as the website. An internet connection is still needed for live data.
        </p>
      </div>
    </div>
  );
}
