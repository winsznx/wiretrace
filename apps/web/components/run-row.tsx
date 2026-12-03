import Link from "next/link";
import { OUTCOME_LABEL, STATE_LABEL, outcomeTone, shortId, when } from "@/lib/format";
import type { Investigation } from "@/lib/types";
import { Status } from "./ui/primitives";

export function RunRow({ inv }: { inv: Investigation }) {
  return (
    <li>
      <Link href={`/app/investigations/${inv.id}`} className="grid grid-cols-[1fr_auto] items-center gap-3 rounded-md px-3 py-2.5 hover:bg-surface-muted md:grid-cols-[minmax(0,1fr)_180px_150px_150px]">
        <span className="min-w-0">
          <span className="block truncate font-medium">
            {inv.scenario_id ? inv.scenario_id.replace(/-/g, " ") : inv.server_name ?? "Investigation"}
            {inv.scenario_label === "controlled" ? <span className="ml-2 rounded border border-warn/50 px-1.5 text-[11px] font-normal text-warn">controlled</span> : null}
          </span>
          <span className="block truncate font-mono text-[12px] text-muted">{shortId(inv.id)}</span>
        </span>
        <span className="hidden text-sm text-muted md:block">{STATE_LABEL[inv.state] ?? inv.state}</span>
        <span className="hidden md:block">{inv.outcome ? <Status tone={outcomeTone(inv.outcome)}>{OUTCOME_LABEL[inv.outcome] ?? inv.outcome}</Status> : <span className="text-sm text-muted">Pending</span>}</span>
        <span className="text-right text-[13px] text-muted md:text-left">{when(inv.created_at)}</span>
      </Link>
    </li>
  );
}
