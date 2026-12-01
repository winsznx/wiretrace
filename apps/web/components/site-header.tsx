import Link from "next/link";
import { LINKS } from "@/lib/links";
import { Brand } from "./brand";

export function SiteHeader() {
  return (
    <header className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-5">
      <Brand />
      <nav aria-label="Site" className="flex flex-wrap items-center gap-5 text-sm text-muted">
        <Link href="/#how-it-works" className="hover:text-text">How it works</Link>
        <Link href="/app/examples" className="hover:text-text">Examples</Link>
        <Link href="/docs" className="hover:text-text">Docs</Link>
        <a href={LINKS.repo} className="hover:text-text" rel="noopener noreferrer">GitHub</a>
      </nav>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="border-t border-line">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-8 text-[13px] text-muted">
        <span>Wiretrace is open source under the MIT license.</span>
        <nav aria-label="Footer" className="flex flex-wrap gap-5">
          <a href={LINKS.license} className="hover:text-text" rel="noopener noreferrer">License</a>
          <Link href="/docs/security" className="hover:text-text">Security policy</Link>
          <Link href="/docs/limitations" className="hover:text-text">Known limitations</Link>
          <a href={LINKS.repo} className="hover:text-text" rel="noopener noreferrer">Source</a>
        </nav>
      </div>
    </footer>
  );
}
