import type { Metadata } from "next";
import localFont from "next/font/local";
import "./styles.css";

const inter = localFont({
  src: "./fonts/Inter-Variable.woff2",
  variable: "--font-inter",
  display: "swap",
  weight: "100 900",
});
const jakarta = localFont({
  src: "./fonts/PlusJakartaSans-Variable.woff2",
  variable: "--font-jakarta",
  display: "swap",
  weight: "200 800",
});

export const metadata: Metadata = {
  title: "CampusMatch — Internship search",
  description: "Find engineering internships and check the employer evidence behind each match.",
  other: {
    "campusmatch-build-revision": process.env.NEXT_PUBLIC_BUILD_REVISION ?? "unknown",
  },
};
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body className={`${inter.variable} ${jakarta.variable}`}>{children}</body></html>;
}
