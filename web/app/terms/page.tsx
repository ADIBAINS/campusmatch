import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Terms" };

export default function TermsPage() {
  return <main className="landing-page legal-page">
    <header className="public-nav">
      <Link href="/" className="public-wordmark">CampusMatch</Link>
      <Link href="/search/" className="public-signin">Search roles</Link>
    </header>
    <article className="legal-copy">
      <p className="legal-status">Draft · Needs human review</p>
      <h1>Terms</h1>
      <p>This draft is not final terms of service and needs review before public launch.</p>
      <h2>Search information</h2>
      <p>CampusMatch helps you discover early-career roles and inspect employer-provided evidence. Listing availability, eligibility, compensation, and application status can change. Check the employer's current posting before applying.</p>
      <h2>Your account</h2>
      <p>Keep your sign-in details secure. You can use the account settings to sign out sessions, export your data, or request account deletion. Guest sessions expire after seven days.</p>
      <h2>Acceptable use</h2>
      <p>Use the service for personal job search. Do not attempt to access another person's searches or account, interfere with the service, or use listings in a way that violates the employer's own terms.</p>
      <h2>Contact</h2>
      <p>Questions about this draft can be sent to <a href="mailto:adilbains.work@gmail.com">Adil Bains</a>.</p>
      <p>Operator identity, governing terms, liability language, and applicable jurisdiction need human review.</p>
    </article>
    <footer className="public-footer">
      <span>CampusMatch</span>
      <nav aria-label="Legal"><Link href="/privacy/">Privacy</Link><Link href="/search/">Search roles</Link></nav>
    </footer>
  </main>;
}
