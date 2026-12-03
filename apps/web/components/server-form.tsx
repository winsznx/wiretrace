"use client";

import { useState } from "react";
import { Button, ErrorNote, Field, KeyValue, Panel, Status, inputCls } from "./ui/primitives";
import { apiSend, type ApiError } from "@/lib/api";
import type { ServerConfig } from "@/lib/types";

type Entry = { name: string; valid: boolean; config: ServerConfig | null; errors: { path: string; message: string }[]; unsupported_fields: string[]; warnings: string[]; secret_refs: string[] };
type Validation = { entries: Entry[]; errors: { path: string; message: string }[]; executed: false };

const DRAFT_KEY = "wt-server-draft";

/** Paste or upload mcp.json, pick one entry, preview the normalized result. Never executes. */
export function ServerForm({ initialJson, initialEntry, submitLabel, onSubmit }: { initialJson?: string; initialEntry?: string; submitLabel: string; onSubmit: (body: { config_json: string; entry: string; optional_arg_groups: number[][]; description: string }) => Promise<void> }) {
  // Unsent drafts are kept locally, but only when they hold no value that looks like a credential.
  const [json, setJson] = useState(() => initialJson ?? (typeof window === "undefined" ? "" : localStorage.getItem(DRAFT_KEY) ?? ""));
  const [entry, setEntry] = useState(initialEntry ?? "");
  const [description, setDescription] = useState("");
  const [validation, setValidation] = useState<Validation | null>(null);
  const [optional, setOptional] = useState<number[][]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  function saveDraft(text: string) {
    setJson(text);
    setValidation(null);
    if (!/(token|secret|password|key|authorization)"\s*:\s*"[^"$]/i.test(text)) localStorage.setItem(DRAFT_KEY, text);
    else localStorage.removeItem(DRAFT_KEY);
  }

  async function validate() {
    setBusy("validate");
    setError(null);
    try {
      const res = await apiSend<Validation>("POST", "/configs/validate", { config_json: json });
      setValidation(res.data);
      const first = res.data.entries.find((e) => e.valid);
      if (!entry && first) setEntry(first.name);
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(null);
    }
  }

  const selected = validation?.entries.find((e) => e.name === entry);
  const args = selected?.config?.args ?? [];

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Panel title="Configuration">
        <div className="space-y-4">
          <Field label="mcp.json contents" htmlFor="json" hint="Paste a Kiro mcp.json, or upload one. Importing never runs a command.">
            <textarea id="json" rows={14} spellCheck={false} className={inputCls + " font-mono text-[12.5px]"} value={json} onChange={(e) => saveDraft(e.target.value)} placeholder={'{\n  "mcpServers": {\n    "my-server": { "command": "uvx", "args": ["my-mcp-server"] }\n  }\n}'} />
          </Field>
          <input
            type="file"
            accept=".json,application/json"
            aria-label="Upload mcp.json"
            className="text-sm"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              if (f) saveDraft(await f.text());
            }}
          />
          <Button onClick={validate} busy={busy === "validate"} disabled={!json.trim()}>
            Validate configuration
          </Button>
          {error ? <ErrorNote error={error} /> : null}
        </div>
      </Panel>
      <Panel title="Review">
        {!validation ? (
          <p className="text-sm text-muted">Choose an MCP server entry. Validate the configuration to see its entries.</p>
        ) : validation.errors.length ? (
          <ErrorNote error={{ problem: { title: "Configuration invalid", detail: validation.errors.map((e) => `${e.path}: ${e.message}`).join("; "), status: 422 } }} />
        ) : (
          <div className="space-y-4">
            <Field label="Server entry" htmlFor="entry">
              <select id="entry" className={inputCls} value={entry} onChange={(e) => { setEntry(e.target.value); setOptional([]); }}>
                {validation.entries.map((e) => <option key={e.name} value={e.name}>{e.name}{e.valid ? "" : " (invalid)"}</option>)}
              </select>
            </Field>
            {selected && !selected.valid ? (
              <ul className="list-disc pl-5 text-sm text-fail">{selected.errors.map((e) => <li key={e.path}><code className="font-mono text-[12px]">{e.path}</code>: {e.message}</li>)}</ul>
            ) : null}
            {selected?.config ? (
              <>
                <Status tone="pass">Configuration valid. Review permissions before testing.</Status>
                <KeyValue
                  items={[
                    ["Transport", selected.config.transport],
                    ["Executable", <code key="c" className="font-mono text-[12.5px]">{selected.config.command ?? selected.config.url}</code>],
                    ["Environment keys", Object.keys(selected.config.env).length ? <code key="e" className="font-mono text-[12px]">{Object.keys(selected.config.env).join(", ")}</code> : "None"],
                    ["Local secrets", selected.secret_refs.length ? selected.secret_refs.join(", ") : "None"],
                    ["Timeout", selected.config.timeout ? `${selected.config.timeout} ms` : "Not set"],
                    ["Unsupported fields", selected.unsupported_fields.length ? selected.unsupported_fields.join(", ") : "None"],
                  ]}
                />
                {selected.warnings.length ? <ul className="list-disc pl-5 text-[13px] text-warn">{selected.warnings.map((w) => <li key={w}>{w}</li>)}</ul> : null}
                {args.length ? (
                  <fieldset>
                    <legend className="text-sm font-medium">Optional arguments</legend>
                    <p className="text-[13px] text-muted">Mark argument groups that are safe to remove during reduction. Unmarked arguments are never removed.</p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {args.map((a, i) => {
                        const inGroup = optional.some((g) => g.includes(i));
                        return (
                          <button
                            type="button"
                            key={i}
                            aria-pressed={inGroup}
                            onClick={() => setOptional((prev) => (inGroup ? prev.filter((g) => !g.includes(i)) : [...prev, a.startsWith("-") && i + 1 < args.length && !args[i + 1]!.startsWith("-") ? [i, i + 1] : [i]]))}
                            className={`rounded border px-2 py-0.5 font-mono text-[12px] ${inGroup ? "border-kiro bg-kiro-soft text-kiro" : "border-line text-muted"}`}
                          >
                            {a}
                          </button>
                        );
                      })}
                    </div>
                  </fieldset>
                ) : null}
                <Field label="Description" htmlFor="desc">
                  <input id="desc" className={inputCls} value={description} onChange={(e) => setDescription(e.target.value)} />
                </Field>
                <Button
                  variant="primary"
                  busy={busy === "save"}
                  onClick={async () => {
                    setBusy("save");
                    setError(null);
                    try {
                      await onSubmit({ config_json: json, entry, optional_arg_groups: optional, description });
                      localStorage.removeItem(DRAFT_KEY);
                    } catch (e) {
                      setError(e as ApiError);
                    } finally {
                      setBusy(null);
                    }
                  }}
                >
                  {submitLabel}
                </Button>
              </>
            ) : null}
          </div>
        )}
      </Panel>
    </div>
  );
}
