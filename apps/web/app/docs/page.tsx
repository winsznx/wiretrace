import Link from "next/link";
import { DOCS } from "@/lib/docs";

export const metadata = { title: "Docs" };

export default function DocsIndex() {
  return (
    <div className="prose-wt">
      <h1>Wiretrace documentation</h1>
      <p>Wiretrace compares the same MCP server through the official MCP SDK and the installed Kiro CLI, isolates a reproducible failure with controlled experiments, and exports a reproduction another developer can run.</p>
      <ul>
        {DOCS.map((d) => (
          <li key={d.slug}><Link href={`/docs/${d.slug}`}>{d.title}</Link></li>
        ))}
      </ul>
    </div>
  );
}
