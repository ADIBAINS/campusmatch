"use client";

import { useEffect } from "react";

export default function ErrorPage({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    document.title = "Something went wrong — CampusMatch";
  }, []);

  return <main className="redirect-state">
    <h1>Something went wrong</h1>
    <p role="alert">This page could not be loaded. Try again.</p>
    <button className="secondary" type="button" onClick={reset}>Try again</button>
    <a href="/search/">Return to search</a>
  </main>;
}
