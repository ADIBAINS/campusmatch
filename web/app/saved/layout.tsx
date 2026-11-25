import type { Metadata } from "next";

export const metadata: Metadata = { title: "Saved roles" };

export default function SavedLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
