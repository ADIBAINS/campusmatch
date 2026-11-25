"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "./types";

export function ClientRedirect({ to }: { to: string }) {
  const router = useRouter();
  useEffect(() => { router.replace(to); }, [router, to]);
  return <main className="redirect-state" role="status">Opening <a href={to}>the requested page</a>…</main>;
}

export function AccountRedirect() {
  const router = useRouter();
  const [error, setError] = useState("");
  const redirect = useCallback(async () => {
    try {
      setError("");
      const account = await api<{ account_id?: string | null; username: string | null }>("/account");
      router.replace(account.account_id || account.username ? "/settings/" : "/signin/");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not check your account.");
    }
  }, [router]);
  useEffect(() => { void redirect(); }, [redirect]);
  return <main className="redirect-state">
    {error ? <><p role="alert">{error}</p><button className="secondary" type="button" onClick={() => void redirect()}>Retry</button><a href="/signin/">Sign in</a></> :
      <p role="status">Opening your account…</p>}
  </main>;
}
