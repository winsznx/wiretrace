import Link from "next/link";
import { LINKS } from "@/lib/links";
import { Brand, Mark } from "./brand";

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-40 border-b border-line bg-canvas/85 backdrop-blur">
      <div className="mx-auto flex h-[68px] max-w-6xl items-center justify-between gap-6 px-5">
        <Brand />
        <nav aria-label="Site" className="hidden items-center gap-8 text-[14px] text-text-2 md:flex">
          <Link href="/#how-it-works" className="hover:text-text">How it works</Link>
          <Link href="/app/examples" className="hover:text-text">Examples</Link>
          <Link href="/docs" className="hover:text-text">Docs</Link>
          <a href={LINKS.repo} className="hover:text-text" rel="noopener noreferrer">GitHub</a>
        </nav>
        <div className="flex items-center gap-4">
          <Link href="/app" className="hidden text-[14px] text-text-2 hover:text-text sm:block">Open app</Link>
          <Link href="/app/examples" className="inline-flex h-10 items-center rounded-full bg-primary px-4 text-[14px] font-medium text-primary-fg hover:opacity-90">
            Run a live example
          </Link>
        </div>
      </div>
    </header>
  );
}

const FOOTER = [
  { title: "Product", links: [["Live examples", "/app/examples"], ["Workbench", "/app"], ["Documentation", "/docs"]] },
  { title: "Run it yourself", links: [["Installation guide", "/docs/setup"], ["Security", "/docs/security"], ["Known limitations", "/docs/limitations"]] },
  { title: "Source", links: [["Wiretrace on GitHub", LINKS.repo], ["Kiro Crew app", LINKS.crewRepo], ["MIT license", LINKS.license]] },
] as const;

export function SiteFooter() {
  return (
    <footer className="border-t border-line bg-canvas">
      <div className="mx-auto grid max-w-6xl gap-10 px-5 py-14 md:grid-cols-[1.4fr_1fr_1fr_1fr]">
        <div>
          <span className="inline-flex items-center gap-2.5 text-[16px] font-semibold tracking-[-0.02em]">
            <Mark /> Wiretrace
          </span>
          <p className="mt-3 max-w-[32ch] text-[13.5px] text-text-2">Turn broken MCP integrations into reproducible bug reports and verified fixes.</p>
        </div>
        {FOOTER.map((col) => (
          <div key={col.title}>
            <p className="text-[13px] font-semibold">{col.title}</p>
            <ul className="mt-3 space-y-2 text-[13.5px] text-text-2">
              {col.links.map(([label, href]) => (
                <li key={href}>
                  {href.startsWith("http") ? (
                    <a href={href} className="hover:text-text" rel="noopener noreferrer">{label}</a>
                  ) : (
                    <Link href={href} className="hover:text-text">{label}</Link>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-3 border-t border-line px-5 py-5 text-[12.5px] text-muted">
        <span>© 2026 Wiretrace contributors</span>
        <span>Built for Kiroween 2026</span>
      </div>
    </footer>
  );
}
