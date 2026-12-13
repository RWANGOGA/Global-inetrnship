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
  title: TITLE,
  description: DESCRIPTION,
  icons: {
    icon: [
      { url: "./favicon.svg", type: "image/svg+xml" },
      { url: "./favicon-32.png", sizes: "32x32", type: "image/png" },
    ],
    apple: "./apple-touch-icon.png",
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
  themeColor: "#BC2132",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
