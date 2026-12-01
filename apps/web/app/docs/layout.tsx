import Link from "next/link";
import { SiteFooter, SiteHeader } from "@/components/site-header";
import { DOCS } from "@/lib/docs";

export default function DocsLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <SiteHeader />
      <div className="mx-auto grid max-w-6xl gap-8 px-5 pb-16 pt-4 md:grid-cols-[200px_1fr]">
        <nav aria-label="Documentation" className="flex flex-wrap gap-2 md:flex-col md:gap-1">
          <Link href="/docs" className="text-sm text-muted hover:text-text">Overview</Link>
          {DOCS.map((d) => (
            <Link key={d.slug} href={`/docs/${d.slug}`} className="text-sm text-muted hover:text-text">{d.title}</Link>
          ))}
        </nav>
        <main id="main" className="min-w-0">{children}</main>
      </div>
      <SiteFooter />
    </>
  );
}
