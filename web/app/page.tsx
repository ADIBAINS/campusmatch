"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowUpRight, Search } from "lucide-react";
import { api } from "./types";

type VisitState = "checking" | "guest" | "error";

export default function LandingPage() {
  const router = useRouter();
  const [visit, setVisit] = useState<VisitState>("checking");

  useEffect(() => {
    const url = new URL(window.location.href);
    if (url.searchParams.has("new") || url.searchParams.has("conversation")) {
      router.replace(`/search/${url.search}`);
      return;
    }
    api<{ account_id?: string | null; username: string | null }>("/account").then((account) => {
      if (account.account_id || account.username) router.replace("/search/");
      else setVisit("guest");
    }).catch(() => setVisit("error"));
  }, [router]);

  return <main className="landing-page">
    <header className="public-nav">
      <Link href="/" className="public-wordmark">CampusMatch</Link>
      <Link href="/signin/" className="public-signin">Sign in</Link>
    </header>
    <section className="landing-hero">
      <div className="landing-copy">
        <h1>Find a role. Check the source.</h1>
        <p>Search early-career engineering roles and see what the employer actually wrote.</p>
        <div className="landing-actions">
          <Link className="primary" href="/search/"><Search size={17}/> Search roles</Link>
          <Link className="secondary" href="/signup/">Create account</Link>
        </div>
        <p className="guest-retention">Guest data is kept for 7 days. <Link href="/signup/">Create an account to keep it.</Link></p>
        {visit === "checking" && <p className="landing-status" role="status">Checking your session…</p>}
        {visit === "error" && <p className="landing-status" role="status">You can search as a guest. Account status will be checked when you continue.</p>}
      </div>
      <figure className="landing-evidence">
        <figcaption>Fictional example from the local fixture set</figcaption>
        <p className="evidence-company">Pebble Systems</p>
        <blockquote>“<mark>Students graduating in 2028 can apply.</mark>”</blockquote>
        <p className="evidence-source">Employer eligibility. Fixture data.</p>
      </figure>
    </section>
    <section className="landing-capabilities" aria-label="What you can do">
      <article><h2>Search directly</h2><p>Use a keyword search or refine a request with your role, location and graduation year.</p></article>
      <article><h2>Check employer words</h2><p>Open the evidence behind eligibility, location, pay and skills instead of relying on a rewritten summary.</p></article>
      <article><h2>Keep your decisions</h2><p>Save roles and preferences in an account, or search first as a guest.</p></article>
    </section>
    <footer className="public-footer">
      <span>CampusMatch</span>
      <nav aria-label="Legal and contact">
        <Link href="/privacy/">Privacy</Link>
        <Link href="/terms/">Terms</Link>
        <a href="mailto:adilbains.work@gmail.com">Contact <ArrowUpRight size={14}/></a>
      </nav>
    </footer>
  </main>;
}
