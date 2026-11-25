import type { Metadata } from "next";

export const metadata: Metadata = { title: "Hiring programmes" };

export default function ProgrammesLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
