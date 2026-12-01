import Link from "next/link";
import { LaneTrace } from "@/components/lane-trace";
import { SiteFooter, SiteHeader } from "@/components/site-header";
import { LinkButton } from "@/components/ui/primitives";
import { LINKS } from "@/lib/links";
import type { LaneCell } from "@/lib/stages";

const cell = (stage: LaneCell["stage"], status: LaneCell["status"]): LaneCell => ({ stage, status, events: [] });
const illustrationRef: LaneCell[] = [cell("process_start", "ok"), cell("transport_ready", "ok"), cell("handshake", "ok"), cell("list", "ok"), cell("invoke", "ok"), cell("response", "ok"), cell("close", "ok")];
const illustrationKiro: LaneCell[] = [cell("process_start", "ok"), cell("transport_ready", "not_observed"), cell("handshake", "incomplete"), cell("list", "not_observed"), cell("invoke", "not_observed"), cell("response", "not_observed"), cell("close", "ok")];

export default function Landing() {
  return (
    <>
      <SiteHeader />
      <main id="main">
        <section className="mx-auto max-w-6xl px-5 pb-16 pt-10 md:pt-16">
          <p className="text-sm text-ref">MCP integration debugger</p>
          <h1 className="mt-3 max-w-[18ch] font-display text-[42px] font-semibold leading-[1.05] md:text-[64px]">Find out why your MCP server works in one client and fails in Kiro.</h1>
          <p className="mt-5 max-w-[62ch] text-[17px] text-muted">
            Run the same probe through a reference MCP client and Kiro. Compare real traffic, isolate the failing configuration, and export a reproduction another developer can run.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <LinkButton href="/app/examples" variant="primary" className="h-11 px-5 text-[15px]">Run a live example</LinkButton>
            <LinkButton href="/docs/setup" className="h-11 px-5 text-[15px]">Set up local runner</LinkButton>
          </div>
          <div className="mt-12 rounded-xl border border-line bg-panel p-5 md:p-7">
            <LaneTrace reference={illustrationRef} kiro={illustrationKiro} divergence="transport_ready" caption="Illustration of how a comparison reads. Live and recorded runs show real observed events." />
          </div>
        </section>

        <section className="border-y border-line bg-panel">
          <div className="mx-auto grid max-w-6xl gap-8 px-5 py-16 md:grid-cols-[1fr_1.2fr]">
            <h2 className="font-display text-3xl font-semibold leading-tight">A passing server test is not a passing client test.</h2>
            <div className="space-y-4 text-[16px]">
              <p>
                A developer reported that their Python stdio MCP server worked when they tested it directly but timed out when Kiro launched it. Both observations were true. Neither told them where the difference was, or what to send the maintainer.
              </p>
              <p className="text-muted">
                The report is Kiro issue #8031, filed on Windows. Wiretrace uses it as inspiration for a controlled scenario. It is a historical report, and current Kiro versions may behave differently.
              </p>
              <a href={LINKS.issue8031} className="inline-block text-ref underline underline-offset-4" rel="noopener noreferrer">Read the issue</a>
            </div>
          </div>
        </section>

        <section id="how-it-works" className="mx-auto max-w-6xl px-5 py-16">
          <h2 className="font-display text-3xl font-semibold">Compare, isolate, verify.</h2>
          <ol className="mt-8 grid gap-8 md:grid-cols-3">
            <li>
              <p className="font-mono text-sm text-ref">1</p>
              <h3 className="mt-1 text-lg font-semibold">Compare</h3>
              <p className="mt-2 text-muted">The official MCP SDK and the installed Kiro CLI each call your approved read-only tool through a byte-transparent observer. Wiretrace aligns both traces by protocol stage and marks the first one that differs.</p>
            </li>
            <li>
              <p className="font-mono text-sm text-ref">2</p>
              <h3 className="mt-1 text-lg font-semibold">Isolate</h3>
              <p className="mt-2 text-muted">With your approval, Wiretrace removes optional configuration elements on disposable copies and keeps only the removals that still reproduce the exact failure signature, repeated in fresh runs.</p>
            </li>
            <li>
              <p className="font-mono text-sm text-ref">3</p>
              <h3 className="mt-1 text-lg font-semibold">Verify</h3>
              <p className="mt-2 text-muted">A proposed fix counts only after the original failure reproduces and both clients pass the repaired probe in repeated checks. Otherwise the report says it was not verified.</p>
            </li>
          </ol>
          <div className="mt-8"><LinkButton href="/app/investigations/new">Start an investigation</LinkButton></div>
        </section>

        <section className="border-y border-line bg-panel">
          <div className="mx-auto max-w-6xl px-5 py-16">
            <h2 className="font-display text-3xl font-semibold">One investigation, all the evidence.</h2>
            <dl className="mt-8 grid gap-x-10 gap-y-7 md:grid-cols-2">
              <div>
                <dt className="font-semibold">Wire traces from both clients</dt>
                <dd className="mt-1 text-muted">Every JSON-RPC frame in both directions, timestamped and redacted at capture. Stages that were not observed say so instead of guessing.</dd>
              </div>
              <div>
                <dt className="font-semibold">Controlled experiments</dt>
                <dd className="mt-1 text-muted">Each change runs fresh paired trials. Failed hypotheses stay in the log, with the result that contradicted them.</dd>
              </div>
              <div>
                <dt className="font-semibold">Approved repairs</dt>
                <dd className="mt-1 text-muted">A structured diff bound to the exact configuration it was tested on. Applying it is a separate approval with a backup and a rollback.</dd>
              </div>
              <div>
                <dt className="font-semibold">Reproductions maintainers can run</dt>
                <dd className="mt-1 text-muted">A ZIP with the report, traces, manifest digests, a reproduce script and a regression test. Credentials never leave your machine.</dd>
              </div>
            </dl>
            <p className="mt-8 text-sm"><Link href="/docs" className="text-ref underline underline-offset-4">Read the docs</Link></p>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-5 py-16">
          <div className="grid gap-8 md:grid-cols-[1.1fr_1fr]">
            <div>
              <h2 className="font-display text-3xl font-semibold">Investigate inside Kiro Crew.</h2>
              <p className="mt-4 max-w-[60ch] text-[16px]">
                The Wiretrace Crew app hands the evidence to a Conductor session. Protocol, environment and reduction workers propose experiments through scoped tools, and Wiretrace runs them under the limits you approved. Workers can propose. They cannot approve, apply or execute.
              </p>
              <p className="mt-3 max-w-[60ch] text-muted">A persistent Crew Bot can repeat a saved, approved probe on a schedule while your gateway runs, and Wiretrace records each regression check.</p>
              <div className="mt-6"><LinkButton href={LINKS.crewRepo} variant="primary">Install Crew app</LinkButton></div>
            </div>
            <pre className="self-start overflow-x-auto rounded-lg border border-line bg-panel p-4 font-mono text-[12.5px] leading-relaxed text-muted">
{`kirocrew app install \\
  ${LINKS.crewRepo}.git --ref main`}
            </pre>
          </div>
        </section>

        <section className="border-t border-line bg-panel">
          <div className="mx-auto max-w-6xl px-5 py-16">
            <h2 className="max-w-[22ch] font-display text-4xl font-semibold leading-tight">Give maintainers a bug they can reproduce.</h2>
            <div className="mt-7 flex flex-wrap gap-3">
              <LinkButton href="/app/examples" variant="primary" className="h-11 px-5">Run a live example</LinkButton>
              <LinkButton href="/docs/setup" className="h-11 px-5">Read installation guide</LinkButton>
              <LinkButton href={LINKS.repo} className="h-11 px-5">View source</LinkButton>
            </div>
          </div>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
