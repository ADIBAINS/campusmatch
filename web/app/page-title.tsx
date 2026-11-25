"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";

const titles: Record<string, string> = {
  "/": "Search roles",
  "/search": "Search roles",
  "/saved": "Saved roles",
  "/alerts": "Alerts",
  "/history": "Search history",
  "/programmes": "Hiring programmes",
  "/settings": "Settings",
  "/signin": "Sign in",
  "/signup": "Create account",
  "/forgot-password": "Forgot password",
  "/reset-password": "Reset password",
  "/verify-email": "Verify email",
  "/unsubscribe": "Unsubscribe from email alerts",
  "/privacy": "Privacy",
  "/terms": "Terms",
};

export function PageTitle() {
  const pathname = usePathname();
  useEffect(() => {
    const key = pathname.replace(/\/$/, "") || "/";
    if (titles[key]) document.title = `${titles[key]} — CampusMatch`;
  }, [pathname]);
  return null;
}
