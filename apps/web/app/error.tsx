"use client";

export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="mx-auto max-w-xl px-5 py-24" role="alert">
      <h1 className="font-display text-3xl font-semibold">Something went wrong.</h1>
      <p className="mt-3 text-muted">Retry or share reference {error.digest ?? "unavailable"}.</p>
      <button onClick={reset} className="mt-6 rounded-md bg-ref px-4 py-2 text-sm font-semibold text-field">Retry</button>
    </main>
  );
}
