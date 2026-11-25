import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  return <main className="landing-page legal-page">
    <header className="public-nav">
      <Link href="/" className="public-wordmark">CampusMatch</Link>
      <Link href="/search/" className="public-signin">Search roles</Link>
    </header>
    <article className="legal-copy">
      <p className="legal-status">Draft · Needs human review</p>
      <h1>Privacy</h1>
      <p>This draft describes the current CampusMatch application. It is not a final privacy notice.</p>
      <h2>Information used</h2>
      <p>CampusMatch stores search conversations, filters, saved and hidden roles, and preferences needed to provide the service. An account stores a stable account identifier, an optional legacy username, an email address when added, a password hash, and browser-session records. Passwords are not stored in plain text.</p>
      <p>Guest sessions expire seven days after creation. Cleanup is lazy, so expired records may remain in storage until a later cleanup operation. Account deletion removes the account owner's CampusMatch data.</p>
      <h2>Listings and providers</h2>
      <p>Fixture listings are fictional. Live listings come from configured, allowlisted employer boards. If an operator enables an external language-model provider, search and refinement text may be sent to that configured provider. The service's runtime mode is shown in its health response.</p>
      <p>When email delivery is enabled, Resend receives the destination email address and message content for verification, password recovery, or an opted-in alert digest. A digest contains matching role titles and employer names, links to CampusMatch role details, and an unsubscribe link. Email delivery is disabled until the operator configures a Resend API key and verified sender address.</p>
      <p>Telegram is optional. Linking it shares the account's saved roles, preferences, and search history with the linked Telegram identity.</p>
      <h2>Choices</h2>
      <p>You can search as a guest, opt in to in-app alerts, and delete an account from Settings. Email alerts are off by default and require a verified email address and configured delivery provider.</p>
      <h2>Contact</h2>
      <p>Questions about this draft can be sent to <a href="mailto:adilbains.work@gmail.com">Adil Bains</a>.</p>
      <p>Retention periods for account data and Resend's provider-side processing, plus the final contact and controller details, need human confirmation before launch.</p>
    </article>
    <footer className="public-footer">
      <span>CampusMatch</span>
      <nav aria-label="Legal"><Link href="/terms/">Terms</Link><Link href="/search/">Search roles</Link></nav>
    </footer>
  </main>;
}
