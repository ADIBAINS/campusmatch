"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Bell, Bookmark, Compass, History, Search, Settings, UserRound } from "lucide-react";
import { api, type Mode } from "./types";

const navigation = [
  { href: "/search/", label: "Search", icon: Search },
  { href: "/saved/", label: "Saved", icon: Bookmark },
  { href: "/alerts/", label: "Alerts", icon: Bell },
  { href: "/history/", label: "History", icon: History },
];

export function AppShell({ children, workspace = false, active, signedIn, modalOpen = false }: {
  children: ReactNode;
  workspace?: boolean;
  active?: string;
  signedIn?: boolean;
  modalOpen?: boolean;
}) {
  const pathname = usePathname();
  const current = active ?? (pathname === "/settings/" ? "settings" : navigation.find((item) => item.href === pathname)?.label.toLowerCase() ?? "search");
  const [mode, setMode] = useState<Mode | null>(null);
  const [modeError, setModeError] = useState("");

  const readMode = useCallback(async () => {
    try {
      setModeError("");
      setMode(await api<Mode>("/health/ready"));
    } catch (failure) {
      setModeError(failure instanceof Error ? failure.message : "Could not read runtime mode.");
    }
  }, []);

  useEffect(() => { void readMode(); }, [readMode]);

  const link = (item: { href: string; label: string; icon: typeof Search }) => {
    const Icon = item.icon;
    const selected = current === item.label.toLowerCase() || (item.label === "Account" && current === "settings");
    return <Link key={item.href} href={item.href} className={`app-nav-link${selected ? " is-active" : ""}`}
      aria-label={item.label} aria-current={selected ? "page" : undefined} title={item.label} data-label={item.label}>
      <Icon size={20} strokeWidth={1.75}/><span>{item.label}</span>
    </Link>;
  };
  const accountItem = { href: "/settings/", label: "Account", icon: UserRound };

  return <div className={`app-shell${workspace ? " app-shell-workspace" : ""}`}>
    <a className="skip-link" href="#main-content" inert={modalOpen}>Skip to content</a>
    <header className="app-topbar" inert={modalOpen}>
      <div className="app-topbar-inner">
        <Link className="app-wordmark" href="/" aria-label="CampusMatch home">
          <Compass size={22} strokeWidth={1.75}/><span>CampusMatch</span>
        </Link>
        <nav className="app-top-nav" aria-label="Primary">
          {navigation.map(link)}
        </nav>
        {signedIn === false ? <Link href="/signin/" className="secondary app-signin">Sign in</Link> :
          link({ href: "/settings/", label: "Settings", icon: Settings })}
      </div>
    </header>
    <div className="app-content">
      {mode?.data_mode === "fixture" && <div className="fixture-banner" role="note">
        <strong>Fixture demo</strong><span>These listings are fictional.</span>
      </div>}
      {modeError && <p className="app-shell-error" role="alert">
        {modeError}<button type="button" className="text-button" onClick={() => void readMode()}>Retry</button>
      </p>}
      <div id={workspace ? undefined : "main-content"} className={`app-main${workspace ? " app-main-workspace" : ""}`}>{children}</div>
    </div>
    <nav inert={modalOpen} className="mobile-nav" aria-label="Primary">
      {navigation.map(link)}
      {link(accountItem)}
    </nav>
  </div>;
}
