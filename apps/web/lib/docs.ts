import { readFile } from "node:fs/promises";
import path from "node:path";

export const DOCS = [
  { slug: "setup", title: "Setup" },
  { slug: "architecture", title: "Architecture" },
  { slug: "security", title: "Security" },
  { slug: "crew", title: "Kiro Crew app" },
  { slug: "verification", title: "Verification and evidence" },
  { slug: "limitations", title: "Known limitations" },
] as const;

const DOCS_DIR = process.env.WIRETRACE_DOCS_DIR ?? path.join(process.cwd(), "..", "..", "docs");

export async function readDoc(slug: string): Promise<string | null> {
  if (!DOCS.some((d) => d.slug === slug)) return null;
  try {
    return await readFile(path.join(DOCS_DIR, `${slug}.md`), "utf8");
  } catch {
    return null;
  }
}
