import type { Metadata, Viewport } from "next";
// Fonts are bundled with the site (Latin subset, only the weights we use).
// Loading them from Google blocked text rendering until a third-party
// request finished, and failed entirely where Google is unreachable.
import "@fontsource/inter/latin-400.css";
import "@fontsource/inter/latin-500.css";
import "@fontsource/inter/latin-600.css";
import "@fontsource/inter/latin-700.css";
import "@fontsource/plus-jakarta-sans/latin-600.css";
import "@fontsource/plus-jakarta-sans/latin-700.css";
import "@fontsource/plus-jakarta-sans/latin-800.css";
import "@fontsource/jetbrains-mono/latin-400.css";
import "@fontsource/jetbrains-mono/latin-500.css";
import "@fontsource/jetbrains-mono/latin-600.css";
import "./globals.css";

// Absolute address used for link previews (WhatsApp, LinkedIn, X). Set
// NEXT_PUBLIC_SITE_URL at build time if the site moves.
const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL || "https://rwangoga.github.io/Global-inetrnship/").replace(/\/?$/, "/");
const TITLE = "BrighterWorks — verified internships and jobs";
const DESCRIPTION =
  "BrighterWorks connects students, graduates, universities and employers through verified internships and jobs. Requirements are stated before you apply.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  // The manifest is a static file in public/ so it survives `output: "export"`
  // unchanged. Every URL inside it is relative (`./`), which lets the same
  // build work at the nginx root and under GitHub Pages' /Global-inetrnship/
  // project subpath without a build-time basePath.
  manifest: "./manifest.webmanifest",
  applicationName: "BrighterWorks",
  title: TITLE,
  description: DESCRIPTION,
  // iOS reads these instead of most of the manifest. `capable` makes a saved
  // home-screen shortcut open without Safari chrome; `title` is the label iOS
  // puts under the icon; `default` keeps the status bar readable and prevents
  // the page from sliding under the clock.
  appleWebApp: {
    capable: true,
    title: "BrighterWorks",
    statusBarStyle: "default",
  },
  // Some Android browsers still consult the legacy meta tag even though the
  // manifest's `display: "standalone"` is the modern source of truth.
  other: {
    "mobile-web-app-capable": "yes",
  },
  icons: {
    icon: [
      { url: "./favicon.svg", type: "image/svg+xml" },
      { url: "./favicon-32.png", sizes: "32x32", type: "image/png" },
    ],
    // Opaque 180x180 full-bleed square: iOS applies its own rounded mask, so
    // transparent corners would turn black on the home screen.
    apple: [{ url: "./apple-touch-icon.png", sizes: "180x180", type: "image/png" }],
  },
  openGraph: {
    type: "website",
    siteName: "BrighterWorks",
    title: TITLE,
    description: DESCRIPTION,
    url: SITE_URL,
    images: [{ url: `${SITE_URL}og-image.jpg`, width: 1200, height: 630, alt: "BrighterWorks — verified internships and jobs" }],
  },
  twitter: {
    card: "summary_large_image",
    title: TITLE,
    description: DESCRIPTION,
    images: [`${SITE_URL}og-image.jpg`],
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  // `cover` lets the installed app paint behind notches/home indicators in
  // landscape and standalone mode. The safe-area utilities in globals.css keep
  // controls clear of those cutouts. Pinch-zoom is intentionally not disabled.
  viewportFit: "cover",
  // BrighterWorks is a light-only interface (there is no dark stylesheet), so
  // the brand red is the correct browser/status-bar colour in both schemes.
  themeColor: "#BC2132",
};

/*
  Chrome and Edge fire `beforeinstallprompt` once the manifest and icons are
  valid. The event is only usable during a user gesture, so it must be saved
  until someone presses the always-visible "Install app" button. Capturing it
  in this tiny inline script before React hydrates avoids losing the event if
  it arrives while the JS bundle is still loading. InstallProvider adopts the
  saved event after mount; the listener also stays registered as a fallback for
  browsers that fire it later.
*/
const INSTALL_PROMPT_CAPTURE = `
(function () {
  window.addEventListener("beforeinstallprompt", function (event) {
    event.preventDefault();
    window.__brighterworksInstallPrompt = event;
  });
})();
`;

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <head>
        <script dangerouslySetInnerHTML={{ __html: INSTALL_PROMPT_CAPTURE }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
