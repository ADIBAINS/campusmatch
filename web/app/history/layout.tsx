import type { Metadata } from "next";

export const metadata: Metadata = { title: "Search history" };

export default function HistoryLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
