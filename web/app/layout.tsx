import type { Metadata } from "next";
import "./styles.css";
export const metadata: Metadata = {
  title: "CampusMatch — Internship search",
  description: "Find engineering internships and check the employer evidence behind each match.",
};
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
