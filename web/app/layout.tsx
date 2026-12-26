import type { Metadata } from "next";
import localFont from "next/font/local";
import Script from "next/script";
import { PageTitle } from "./page-title";
import "./styles.css";

const instrument = localFont({
  src: "./fonts/InstrumentSans-Latin.woff2",
  variable: "--font-instrument",
  display: "swap",
  weight: "400 600",
});
const instrumentExt = localFont({
  src: "./fonts/InstrumentSans-LatinExt.woff2",
  variable: "--font-instrument-ext",
  display: "swap",
  weight: "400 600",
});
const newsreader = localFont({
  src: "./fonts/Newsreader-Latin.woff2",
  variable: "--font-newsreader",
  display: "swap",
  weight: "400 600",
});
const newsreaderExt = localFont({
  src: "./fonts/Newsreader-LatinExt.woff2",
  variable: "--font-newsreader-ext",
  display: "swap",
  weight: "400 600",
});

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000"),
  title: { default: "CampusMatch — Search roles", template: "%s — CampusMatch" },
  description: "Browse global tech jobs across experience levels and see where employers hire for remote roles.",
  applicationName: "CampusMatch",
  other: {
    "campusmatch-build-revision": process.env.NEXT_PUBLIC_BUILD_REVISION ?? "unknown",
  },
  icons: {
    icon: [
      { url: "/favicon-32.png", type: "image/png", sizes: "32x32" },
      { url: "/icon-192.png", type: "image/png", sizes: "192x192" },
      { url: "/favicon.svg?v=keycap", type: "image/svg+xml", sizes: "any" },
    ],
    apple: { url: "/apple-touch-icon.png", sizes: "180x180" },
  },
  openGraph: {
    title: "CampusMatch — Search roles",
    description: "Find engineering roles and check what employers actually wrote.",
    type: "website",
    siteName: "CampusMatch",
    images: [{
      url: "/opengraph-image.png",
      width: 1200,
      height: 630,
      alt: "CampusMatch — search roles and check employer evidence",
    }],
  },
  twitter: {
    card: "summary_large_image",
    title: "CampusMatch — Search roles",
    description: "Find engineering roles and check what employers actually wrote.",
    images: ["/opengraph-image.png"],
  },
};

export const viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  interactiveWidget: "resizes-content",
  colorScheme: "light dark",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#FFFEFA" },
    { media: "(prefers-color-scheme: dark)", color: "#101413" },
  ],
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" data-theme="system" suppressHydrationWarning
    className={`${instrument.variable} ${instrumentExt.variable} ${newsreader.variable} ${newsreaderExt.variable}`}>
    <head><Script src="/theme-init.js" strategy="beforeInteractive"/></head>
    <body>
      <PageTitle/>
      {children}
    </body>
  </html>;
}
