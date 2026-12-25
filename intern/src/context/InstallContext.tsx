"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  ReactNode,
} from "react";
import { useApp } from "./AppContext";
import {
  InstallGuide,
  InstalledGuide,
  type InstallPlatform,
} from "../components/common/InstallGuide";

/*
  Chrome and Edge's install prompt is a non-standard event, so it is not in
  TypeScript's DOM library. Only the members we use are declared here.
*/
export interface BeforeInstallPromptEvent extends Event {
  readonly platforms: readonly string[];
  readonly userChoice: Promise<{
    outcome: "accepted" | "dismissed";
    platform: string;
  }>;
  prompt: () => Promise<void>;
}

declare global {
  interface Window {
    /*
      The inline capture script in app/layout.tsx parks the deferred prompt on
      window before React hydrates. InstallProvider reads it on mount, then
      clears it once consumed. The underscore-prefixed name keeps it clearly
      internal to this install flow.
    */
    __brighterworksInstallPrompt?: BeforeInstallPromptEvent;
  }

  interface WindowEventMap {
    beforeinstallprompt: BeforeInstallPromptEvent;
    appinstalled: Event;
  }
}

/*
  `display-mode` is how an installed PWA reports that it is running in its own
  window. `navigator.standalone` is the older iOS-specific flag, still needed
  because iOS Safari does not always mirror it into the media query.
*/
const STANDALONE_QUERIES = [
  "(display-mode: standalone)",
  "(display-mode: minimal-ui)",
  "(display-mode: fullscreen)",
  "(display-mode: window-controls-overlay)",
];

type NavigatorWithStandalone = Navigator & { standalone?: boolean };

function detectStandalone(): boolean {
  if (typeof window === "undefined") return false;

  if ((window.navigator as NavigatorWithStandalone).standalone === true) {
    return true;
  }

  if (typeof window.matchMedia !== "function") return false;
  return STANDALONE_QUERIES.some((query) => window.matchMedia(query).matches);
}

/*
  The manual guide is only needed when the browser did not hand us a native
  prompt. These checks run only inside a click handler, never during render,
  so server and first client render always agree.
*/
function detectInstallPlatform(): InstallPlatform {
  if (typeof navigator === "undefined") return "desktop";

  const ua = navigator.userAgent || "";

  // iPadOS 13+ reports a desktop Macintosh user agent, but still has a
  // touchscreen; treat that as iPad so iOS instructions are shown.
  const iPadOS =
    navigator.platform === "MacIntel" && (navigator.maxTouchPoints || 0) > 1;

  if (/iPad|iPhone|iPod/i.test(ua) || iPadOS) return "ios";
  if (/Android/i.test(ua)) return "android";

  // Desktop Safari identifies itself with Safari but not Chrome/Chromium,
  // Edge, Opera or Firefox. (iOS browsers were already handled above.)
  const isDesktopSafari =
    /Macintosh|Mac OS X/i.test(ua) &&
    /Safari/i.test(ua) &&
    !/Chrome|Chromium|CriOS|Edg|OPR|Firefox|FxiOS/i.test(ua);

  if (isDesktopSafari) return "mac-safari";
  return "desktop";
}

interface InstallContextValue {
  /*
    Opens the browser's own install prompt when one has been captured, or the
    platform-specific manual guide otherwise. Always safe to call; it decides
    between install, guide and "already installed" states itself.
  */
  requestInstall: () => Promise<void>;
  /* True when the app is running standalone OR this tab received appinstalled. */
  isInstalled: boolean;
  isStandalone: boolean;
  /* Testing/diagnostic signal: a deferred native prompt is currently held. */
  hasNativePrompt: boolean;
}

const InstallContext = createContext<InstallContextValue | null>(null);

export function InstallProvider({ children }: { children: ReactNode }) {
  // The modal and toast live in AppContext. InstallProvider is nested inside
  // AppProvider in app/page.tsx so it can reuse those global surfaces instead
  // of rendering a second modal stack.
  const { openModal, toast } = useApp();

  /*
    The deferred prompt must be kept in a ref, not React state: it is a live
    browser event object with a prompt() method, and re-rendering must not
    detach it. hasNativePrompt mirrors only the boolean for context consumers.
  */
  const deferredPromptRef = useRef<BeforeInstallPromptEvent | null>(null);
  const [hasNativePrompt, setHasNativePrompt] = useState(false);
  const [isStandalone, setIsStandalone] = useState(false);
  const [installedEvent, setInstalledEvent] = useState(false);

  // Keep standalone mode reactive (for example if a browser test or developer
  // toggles the display-mode emulation while the page is open).
  useEffect(() => {
    const updateStandalone = () => setIsStandalone(detectStandalone());
    updateStandalone();

    if (typeof window.matchMedia !== "function") return;

    const lists = STANDALONE_QUERIES.map((query) => window.matchMedia(query));
    lists.forEach((list) => {
      if (typeof list.addEventListener === "function") {
        list.addEventListener("change", updateStandalone);
      } else {
        // Safari < 14 only implemented addListener/removeListener.
        list.addListener(updateStandalone);
      }
    });

    return () => {
      lists.forEach((list) => {
        if (typeof list.removeEventListener === "function") {
          list.removeEventListener("change", updateStandalone);
        } else {
          list.removeListener(updateStandalone);
        }
      });
    };
  }, []);

  // Adopt the deferred install prompt and listen for install completion.
  useEffect(() => {
    const adoptPrompt = (event: BeforeInstallPromptEvent | undefined | null) => {
      if (!event || typeof event.prompt !== "function") return;
      deferredPromptRef.current = event;
      setHasNativePrompt(true);
    };

    /*
      If the event fired before hydration, the inline script in layout.tsx
      stored it on window. Adopt it now so the first click already has the
      native install prompt available.
    */
    adoptPrompt(window.__brighterworksInstallPrompt);

    const onBeforeInstallPrompt = (event: BeforeInstallPromptEvent) => {
      // Prevent the browser's own mini-infobar; the always-visible Install app
      // button in our UI is the single entry point on every surface.
      event.preventDefault();
      window.__brighterworksInstallPrompt = event;
      adoptPrompt(event);
    };

    const onAppInstalled = () => {
      // The event can only be used once; drop it and remember that this tab
      // has just installed the app.
      deferredPromptRef.current = null;
      window.__brighterworksInstallPrompt = undefined;
      setHasNativePrompt(false);
      setInstalledEvent(true);
      toast("BrighterWorks was installed on this device.");
    };

    window.addEventListener("beforeinstallprompt", onBeforeInstallPrompt);
    window.addEventListener("appinstalled", onAppInstalled);

    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstallPrompt);
      window.removeEventListener("appinstalled", onAppInstalled);
    };
  }, [toast]);

  const showInstalledGuide = useCallback(() => {
    openModal("BrighterWorks is installed", <InstalledGuide />, null);
  }, [openModal]);

  const showManualGuide = useCallback(() => {
    const platform = detectInstallPlatform();

    const titleByPlatform: Record<InstallPlatform, string> = {
      ios: "Add BrighterWorks to your Home Screen",
      android: "Install BrighterWorks on Android",
      "mac-safari": "Add BrighterWorks to the Dock",
      desktop: "Install BrighterWorks on your computer",
    };

    openModal(titleByPlatform[platform], <InstallGuide platform={platform} />, null);
  }, [openModal]);

  const requestInstall = useCallback(async () => {
    // Already running from the home screen / Dock, or this tab just installed
    // the app: keep the control useful by explaining where to open it.
    if (installedEvent || isStandalone) {
      showInstalledGuide();
      return;
    }

    const promptEvent = deferredPromptRef.current;

    if (!promptEvent) {
      /*
        No native prompt available. This is the normal path on iOS Safari, on
        Firefox desktop, and on Chrome/Edge before the browser has offered an
        install event. Show the right manual steps for the current device.
      */
      showManualGuide();
      return;
    }

    // A deferred prompt can only be prompted once. Consume it before awaiting
    // so a double-click cannot call prompt() twice on the same event.
    deferredPromptRef.current = null;
    window.__brighterworksInstallPrompt = undefined;
    setHasNativePrompt(false);

    try {
      // Called directly from the button's click stack, satisfying the browser's
      // requirement that prompt() runs during a user gesture.
      await promptEvent.prompt();
      const choice = await promptEvent.userChoice;

      if (choice.outcome === "dismissed") {
        // appinstalled will not fire after a dismissal. Tell the person the
        // button remains available rather than leaving them guessing.
        toast("Install cancelled. Press Install app again whenever you are ready.");
      }
      // On acceptance Chrome/Edge fire `appinstalled`, which updates the state
      // and shows the confirmation toast above.
    } catch {
      // A prompt can be rejected if the browser decides it is no longer valid.
      // Fall back to instructions instead of leaving the click with no result.
      toast("The browser could not open its install prompt. Showing the manual steps.");
      showManualGuide();
    }
  }, [installedEvent, isStandalone, showInstalledGuide, showManualGuide, toast]);

  const value = useMemo<InstallContextValue>(
    () => ({
      requestInstall,
      isInstalled: installedEvent || isStandalone,
      isStandalone,
      hasNativePrompt,
    }),
    [requestInstall, installedEvent, isStandalone, hasNativePrompt]
  );

  return <InstallContext.Provider value={value}>{children}</InstallContext.Provider>;
}

/*
  Shared by the header, mobile menu and dashboard install controls. Throwing
  when the provider is missing makes a wiring mistake obvious during
  development instead of silently disabling installation.
*/
export function useInstallApp(): InstallContextValue {
  const context = useContext(InstallContext);
  if (!context) {
    throw new Error("useInstallApp must be used inside InstallProvider");
  }
  return context;
}
