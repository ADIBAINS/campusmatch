"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "./types";

export type AuthView = "signin" | "signup" | "forgot" | "reset" | "verify" | "unsubscribe";

const headings: Record<AuthView, string> = {
  signin: "Sign in",
  signup: "Create an account",
  forgot: "Reset your password",
  reset: "Choose a new password",
  verify: "Verify your email",
  unsubscribe: "Turn off email alerts",
};

export function AuthForm({ view }: { view: AuthView }) {
  const router = useRouter();
  const [token, setToken] = useState("");
  const [emailAvailable, setEmailAvailable] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    setToken(new URL(window.location.href).searchParams.get("token") ?? "");
    api<{ email_available: boolean }>("/health/ready")
      .then((health) => setEmailAvailable(health.email_available))
      .catch(() => setEmailAvailable(null));
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (view === "signin") {
        const identifier = String(data.get("identifier") ?? "").trim();
        await api("/account/login", "POST", {
          ...(identifier.includes("@") ? { email: identifier } : { username: identifier }),
          password: data.get("password"),
        });
        router.replace("/search/");
        return;
      }
      if (view === "signup") {
        await api("/account/register", "POST", {
          email: data.get("email"),
          password: data.get("password"),
        });
        setNotice("If the address can receive email here, a verification link will arrive shortly.");
        form.reset();
        return;
      }
      if (view === "forgot") {
        await api("/account/password/forgot", "POST", { email: data.get("email") });
        setNotice("If the address belongs to a verified account, a reset link will arrive shortly.");
        form.reset();
        return;
      }
      if (view === "reset") {
        await api("/account/password/reset", "POST", {
          token,
          password: data.get("password"),
        });
        setNotice("Password reset. Sign in with your new password.");
        return;
      }
      if (view === "unsubscribe") {
        await api("/account/email-digest/unsubscribe", "POST", { token });
        setNotice("Email alerts are turned off.");
        return;
      }
      await api("/account/email/verify", "POST", { token });
      setNotice("Email verified. Your account is ready.");
      router.replace("/search/");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The request could not be completed.");
    } finally {
      setBusy(false);
    }
  }

  const passwordForm = view === "signin" || view === "signup" || view === "reset";
  const emailForm = view === "signup" || view === "forgot";
  const requiresToken = view === "reset" || view === "verify" || view === "unsubscribe";

  return <main className="public-auth">
    <header className="public-nav">
      <Link href="/" className="public-wordmark">CampusMatch</Link>
      <Link href="/search/" className="public-signin">Continue as guest</Link>
    </header>
    <section className="auth-panel" aria-labelledby="auth-heading">
      <h1 id="auth-heading">{headings[view]}</h1>
      {view === "signup" && <>
        <p>Keep searches, saved roles and preferences with an account.</p>
        <p className="guest-retention">Guest data is kept for 7 days. Create an account to keep it.</p>
        {emailAvailable === false && <p className="inline-error">Email delivery is not configured in this deployment. Email sign-up and recovery are unavailable.</p>}
      </>}
      {view === "signin" && <p>Use your email or your existing username.</p>}
      {view === "forgot" && <p>Enter your account email. We will not reveal whether it is registered.</p>}
      {view === "verify" && <p>Use the single-use link sent to your email address.</p>}
      {view === "reset" && <p>Choose a password with at least 12 characters. Resetting signs out every active session.</p>}
      {view === "unsubscribe" && <p>Confirm to stop future email alerts for this account.</p>}
      {error && <p role="alert" className="alert">{error}</p>}
      {notice && <p role="status" className="notice">{notice}</p>}
      <form className="filter-form auth-fields" onSubmit={(event) => void submit(event)}>
        {emailForm && <label>Email
          <input name="email" type="email" autoComplete="email" autoCapitalize="none" required/>
        </label>}
        {view === "signin" && <label>Email or username
          <input name="identifier" autoComplete="username" autoCapitalize="none" spellCheck={false} required/>
        </label>}
        {passwordForm && <label>{view === "reset" ? "New password" : "Password"}
          <input name="password" type="password"
            autoComplete={view === "signin" ? "current-password" : "new-password"}
            minLength={12} maxLength={256} required/>
        </label>}
        {requiresToken && !token && <p role="alert" className="alert">This link is missing its token. Open the full link from your email.</p>}
        {requiresToken && token && <input type="hidden" name="token" value={token}/>}
        <button className="primary" type="submit" disabled={busy || (requiresToken && !token) || (emailForm && emailAvailable === false)}>
          {busy ? "Working…" : headings[view]}
        </button>
      </form>
      <nav className="auth-links" aria-label="Account options">
        {view === "signin" && <><Link href="/signup/">Create account</Link><Link href="/forgot-password/">Forgot password?</Link></>}
        {view !== "signin" && view !== "verify" && <Link href="/signin/">Return to sign in</Link>}
        {view === "verify" && <Link href="/signin/">Sign in</Link>}
      </nav>
    </section>
  </main>;
}
