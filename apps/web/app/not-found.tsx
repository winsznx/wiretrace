import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto max-w-xl px-5 py-24">
      <h1 className="text-3xl font-semibold tracking-tight">This page could not be found.</h1>
      <p className="mt-3 text-muted">Check the address, or go back to the workbench.</p>
      <Link href="/app" className="mt-6 inline-block text-ref underline underline-offset-4">Open the workbench</Link>
    </main>
  );
}
