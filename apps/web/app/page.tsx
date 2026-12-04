import { ArrowRight, Bot, CalendarClock, Check, ExternalLink, Sparkles, Users } from "lucide-react";
import Link from "next/link";
import { Capabilities } from "@/components/landing/capabilities";
import { HeroStage } from "@/components/landing/hero-stage";
import { Steps } from "@/components/landing/steps";
import { SiteFooter, SiteHeader } from "@/components/site-header";
import { Chip, LinkButton } from "@/components/ui/primitives";
import { LINKS } from "@/lib/links";

const WORKERS = [
  ["Protocol", "Compares how each client connected and what it asked for"],
  ["Environment", "Checks start-up time, timeouts and settings"],
  ["Reduction", "Picks settings that look unrelated and tests removing them"],
  ["Review", "Checks the evidence and suggests the smallest fix"],
] as const;

export default function Landing() {
  return (
    <>
      <SiteHeader />
      <main id="main" className="bg-canvas">
        {/* 1. Hero */}
        <section className="pb-20 pt-16 md:pt-24">
          <div className="mx-auto max-w-4xl px-5 text-center">
            <Chip icon={<Sparkles size={14} />}>MCP integration debugger</Chip>
            <h1 className="display mx-auto mt-7 max-w-[16ch] text-[44px] md:text-[72px]">Find out why your MCP server works in one client and fails in Kiro.</h1>
            <p className="mx-auto mt-6 max-w-[58ch] text-[17px] leading-relaxed text-text-2">
              Run the same probe through a reference MCP client and Kiro. Compare real traffic, isolate the failing configuration, and export a reproduction another developer can run.
            </p>
            <div className="mt-9 flex flex-wrap justify-center gap-3">
              <LinkButton href="/app/examples" variant="primary" size="lg">Run a live example</LinkButton>
              <LinkButton href="/docs/setup" size="lg">Set up local runner</LinkButton>
            </div>
          </div>
          <HeroStage />
          <div className="mx-auto mt-14 flex max-w-6xl flex-wrap items-center justify-between gap-4 border-t border-line px-5 pt-6 text-[13px] text-text-2">
            <span>The official MCP client on one side. The real Kiro CLI on the other.</span>
            <span className="flex flex-wrap gap-2">
              {["MCP Python SDK 2.3", "Kiro CLI 3.8", "Kiro Crew 0.14"].map((t) => (
                <span key={t} className="rounded-full border border-line bg-surface px-3 py-1 font-mono text-[12px]">{t}</span>
              ))}
            </span>
          </div>
        </section>

        {/* 2. Problem */}
        <section className="border-t border-line bg-surface-muted">
          <div className="mx-auto grid max-w-6xl gap-10 px-5 py-20 md:grid-cols-[1fr_1fr] md:py-24">
            <div>
              <Chip>The problem</Chip>
              <h2 className="display mt-5 text-[34px] md:text-[44px]">A passing server test is not a passing client test.</h2>
            </div>
            <div className="space-y-4 self-end text-[16px] leading-relaxed">
              <p>
                A developer reported that their Python MCP server worked when they tested it directly, but timed out when Kiro started it. Both observations were true. Neither said where the difference was, or what to send the maintainer.
              </p>
              <p className="text-text-2">
                That report is Kiro issue #8031. Wiretrace recreates the pattern as a controlled example with both real clients, so you can watch it fail, find the cause and prove the fix.
              </p>
              <a href={LINKS.issue8031} className="inline-flex items-center gap-1.5 font-medium underline underline-offset-4" rel="noopener noreferrer">
                Read the issue <ExternalLink size={14} aria-hidden />
              </a>
            </div>
          </div>
        </section>

        {/* 3. How it works */}
        <section id="how-it-works" className="scroll-mt-20 border-t border-line">
          <div className="mx-auto max-w-6xl px-5 py-20 md:py-24">
            <div className="mb-10 grid gap-6 md:grid-cols-[1fr_1fr] md:items-end">
              <div>
                <Chip>How it works</Chip>
                <h2 className="display mt-5 text-[34px] md:text-[44px]">Compare, isolate, verify.</h2>
              </div>
              <p className="text-[16px] leading-relaxed text-text-2">
                Nothing runs until you approve it, and every change happens on a throwaway copy of your settings. Each step below shows what a recorded run measured.
              </p>
            </div>
            <Steps />
            <div className="mt-8">
              <LinkButton href="/app/investigations/new" variant="primary">
                Start an investigation <ArrowRight size={16} aria-hidden />
              </LinkButton>
            </div>
          </div>
        </section>

        {/* 4. Capabilities */}
        <section className="border-t border-line bg-surface-muted">
          <div className="mx-auto max-w-6xl px-5 py-20 md:py-24">
            <div className="mx-auto mb-12 max-w-3xl text-center">
              <Chip>What you get</Chip>
              <h2 className="display mt-5 text-[34px] md:text-[44px]">One investigation, all the evidence.</h2>
              <p className="mt-4 text-[16px] text-text-2">
                Messages from both clients, the experiments that were tried, the fix that held up, and a package you can hand to a maintainer. <Link href="/docs" className="font-medium text-text underline underline-offset-4">Read the docs</Link>.
              </p>
            </div>
            <Capabilities />
          </div>
        </section>

        {/* 5. Kiro Crew */}
        <section className="border-t border-line">
          <div className="mx-auto max-w-6xl px-5 py-20 md:py-24">
            <div className="mb-10 grid gap-6 md:grid-cols-[1fr_1fr] md:items-end">
              <div>
                <Chip icon={<Users size={14} />}>Kiro Crew app</Chip>
                <h2 className="display mt-5 text-[34px] md:text-[44px]">Investigate inside Kiro Crew.</h2>
              </div>
              <p className="text-[16px] leading-relaxed text-text-2">
                Start an investigation from Crew and a Conductor session hands the evidence to four workers. They suggest experiments. Wiretrace runs them within the limits you set, and you approve every change.
              </p>
            </div>
            <div className="grid gap-5 md:grid-cols-[1.25fr_1fr]">
              <article className="rounded-[var(--radius-card)] border border-line bg-surface p-6 shadow-card">
                <span aria-hidden className="grid h-10 w-10 place-items-center rounded-xl bg-kiro-soft text-kiro"><Users size={19} /></span>
                <h3 className="mt-5 text-[18px] font-semibold tracking-[-0.015em]">Workers suggest. You decide.</h3>
                <p className="mt-1.5 text-[14px] leading-relaxed text-text-2">Each worker can read the recorded evidence and suggest one experiment. None of them can approve, apply or run anything.</p>
                <ul className="mt-6 divide-y divide-line rounded-2xl border border-line">
                  {WORKERS.map(([name, desc]) => (
                    <li key={name} className="flex items-center gap-3 px-4 py-3">
                      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-surface-sunken text-[12px] font-semibold">{name[0]}</span>
                      <span className="min-w-0">
                        <span className="block text-[13.5px] font-medium">{name} worker</span>
                        <span className="block text-[12.5px] text-text-2">{desc}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </article>
              <article className="flex flex-col rounded-[var(--radius-card)] border border-line bg-surface p-6 shadow-card">
                <span aria-hidden className="grid h-10 w-10 place-items-center rounded-xl bg-ref-soft text-ref"><Bot size={19} /></span>
                <h3 className="mt-5 text-[18px] font-semibold tracking-[-0.015em]">A Bot keeps checking.</h3>
                <p className="mt-1.5 text-[14px] leading-relaxed text-text-2">Save a probe you approved and repeat it any time, or let a Crew Bot run it on a schedule you approve. You see when a new Kiro or server version changes the result.</p>
                <div className="mt-6 space-y-2 rounded-2xl bg-surface-muted p-3.5 text-[13px]">
                  <p className="flex items-center gap-2"><CalendarClock size={15} className="text-text-2" aria-hidden /> Runs on your own Crew gateway</p>
                  <p className="flex items-center gap-2"><Check size={15} className="text-pass" aria-hidden /> Refuses to run if the saved setup changed</p>
                  <p className="flex items-center gap-2"><Check size={15} className="text-pass" aria-hidden /> A missed schedule never counts as a pass</p>
                </div>
                <div className="mt-auto pt-6">
                  <LinkButton href={LINKS.crewRepo} variant="primary">Install Crew app</LinkButton>
                </div>
              </article>
            </div>
          </div>
        </section>

        {/* 6. Final call to action */}
        <section className="px-5 pb-20">
          <div className="stage mx-auto max-w-6xl rounded-[var(--radius-stage)] border border-line px-6 py-16 text-center md:py-20">
            <h2 className="display mx-auto max-w-[18ch] text-[36px] md:text-[52px]">Give maintainers a bug they can reproduce.</h2>
            <p className="mx-auto mt-4 max-w-[52ch] text-[16px] text-text-2">Run a live scenario in your browser, or run Wiretrace next to your own Kiro CLI.</p>
            <div className="mt-8 flex flex-wrap justify-center gap-3">
              <LinkButton href="/app/examples" variant="primary" size="lg">Run a live example</LinkButton>
              <LinkButton href="/docs/setup" size="lg">Read installation guide</LinkButton>
              <LinkButton href={LINKS.repo} size="lg">View source</LinkButton>
            </div>
          </div>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
