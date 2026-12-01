"""Reproduction bundle builder.

The bundle is generated from stored evidence, never from model prose. Every file is listed in
`manifest.json` with its SHA-256. A secret scan runs over every file before anything is written;
a hit blocks the export.
"""

from __future__ import annotations

import io
import json
import stat
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Any

from .canonical import canonical_json, sha256_bytes
from .redact import Redactor

MANIFEST_VERSION = "wiretrace.bundle.v1"
MAX_UNCOMPRESSED = 100 * 1024 * 1024
MAX_FILES = 64
ROOT = "wiretrace-reproduction"


class ExportBlocked(Exception):
    def __init__(self, findings: list[str]) -> None:
        super().__init__("export blocked: potential secret detected")
        self.findings = findings


@dataclass
class Bundle:
    files: dict[str, bytes]
    manifest: dict[str, Any]

    def zip_bytes(self) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(self.files):
                info = zipfile.ZipInfo(f"{ROOT}/{path}", date_time=(2026, 1, 1, 0, 0, 0))
                mode = 0o755 if path.endswith((".sh",)) else 0o644
                info.external_attr = (stat.S_IFREG | mode) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, self.files[path])
        return buf.getvalue()


def _jsonl(items: list[dict[str, Any]]) -> bytes:
    return ("\n".join(json.dumps(i, sort_keys=True, ensure_ascii=False) for i in items) + "\n").encode()


def _pretty(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def safe_member(name: str) -> bool:
    path = PurePosixPath(name)
    return not path.is_absolute() and ".." not in path.parts and "\\" not in name and name.startswith(f"{ROOT}/")


def _report_md(ev: dict[str, Any]) -> str:
    inv = ev["investigation"]
    lines = [f"# {inv['title']}", ""]
    if ev.get("scenario_label") == "controlled":
        lines += ["> Controlled test scenario, based on a reported failure pattern. This is not evidence that the "
                  "historical defect still exists.", ""]
    lines += [
        "## Summary", "", inv["summary"], "",
        "This report describes the tested configuration and environment, not all Kiro installations.", "",
        "## Observed vs expected", "",
        f"- Expected: the tool `{ev['probe']['tool']}` returns a result meeting the probe expectation in both clients.",
        f"- Observed: {inv['observed']}", "",
        "## Environment", "",
    ]
    for key, value in sorted(ev["environment"].items()):
        lines.append(f"- {key}: `{value}`")
    lines += ["", "## Failure signature", ""]
    sig = inv.get("failure_signature")
    if sig:
        lines += ["```json", json.dumps(sig, indent=2, sort_keys=True), "```", ""]
    else:
        lines += ["No stable failure signature.", ""]
    div = inv.get("first_divergence")
    if div:
        lines += ["## First observed divergence", "",
                  f"Stage `{div['stage']}`: reference {div['reference']['status']}, Kiro {div['kiro']['status']}.",
                  "", f"- Reference: {div['reference']['summary']}", f"- Kiro: {div['kiro']['summary']}", "",
                  "`first_divergence` is the earliest comparable stage where the observed traces differ. It is not "
                  "necessarily the root cause.", ""]
    exps = ev.get("experiments") or []
    lines += ["## Experiments", ""]
    if exps:
        lines += ["| # | Change | Outcome | Cached |", "|---|---|---|---|"]
        for i, e in enumerate(exps, 1):
            lines.append(f"| {i} | {e.get('label', '')} | {e.get('outcome', '')} | {e.get('cached', False)} |")
        lines.append("")
    else:
        lines += ["No experiments were run.", ""]
    red = ev.get("reduction")
    if red:
        lines += ["## Reduction", "",
                  f"Removed {red['removed_count']} of {red['original_count']} optional configuration elements while "
                  f"preserving the target failure. Status: `{red['status']}` ({red['reason']}). Tests attempted: "
                  f"{red['tests_attempted']}, unresolved: {red['unresolved']}, cache hits: {red['cache_hits']}.", ""]
    rep = ev.get("repair")
    if rep:
        lines += ["## Repair", "", rep["summary"], "", "```diff", rep.get("diff", ""), "```", ""]
    else:
        lines += ["## Repair", "", "The failure was reproduced, but no repair was verified. The reproduction and "
                  "failed experiments are included." if sig else "No repair was proposed.", ""]
    lines += ["## Reproduce", "", "```bash", "./reproduce.sh", "```", "",
              "`reproduce.sh` runs `wiretrace reproduce --manifest manifest.json --expect "
              f"{ev['expect']}`. Exit codes: 0 matches, 1 observed mismatch, 2 unresolved or missing prerequisites, "
              "130 cancelled.", "",
              "## Limitations", "",
              "- Results apply to the tested versions and environment listed above.",
              "- Kiro CLI results are not proof of Kiro IDE behavior.",
              "- Review the redacted report before sharing. Some servers require your own local credentials and "
              "dependencies to rerun.", ""]
    for secret in ev.get("required_secrets", []):
        lines.append(f"- Requires local secret `{secret}` (value not included).")
    return "\n".join(lines) + "\n"


def _readme(ev: dict[str, Any]) -> str:
    return (
        "# Wiretrace reproduction\n\n"
        f"Generated {ev['generated_at']} from investigation `{ev['investigation']['id']}`.\n\n"
        "## Prerequisites\n\n"
        "- Python 3.13 and the Wiretrace runner: `uv tool install git+https://github.com/"
        f"{ev['source_repo']}#subdirectory=services/runner` (pinned commit `{ev['source_commit']}`)\n"
        "- Kiro CLI, signed in (`kiro-cli login`)\n"
        f"- {ev.get('server_prerequisite', 'The MCP server command listed in mcp.config.redacted.json')}\n\n"
        "## Run\n\n```bash\n./reproduce.sh\n```\n\nSee REPORT.md for the observed evidence.\n"
    )


def _reproduce_sh(expect: str) -> str:
    return (
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'cd "$(dirname "$0")"\n'
        'if ! command -v wiretrace >/dev/null 2>&1; then\n'
        '  echo "wiretrace CLI not found. See README.md for installation." >&2\n'
        "  exit 2\n"
        "fi\n"
        f'exec wiretrace reproduce --manifest manifest.json --expect {expect} "$@"\n'
    )


def _regression_test(expect: str) -> str:
    return f"""import {{ spawnSync }} from "node:child_process";
import {{ readFileSync }} from "node:fs";
import {{ dirname, join }} from "node:path";
import {{ fileURLToPath }} from "node:url";
import {{ expect, test }} from "vitest";

const here = dirname(fileURLToPath(import.meta.url));
const bundle = join(here, "..");
const manifest = JSON.parse(readFileSync(join(bundle, "manifest.json"), "utf8"));

test("MCP probe still matches the recorded expectation: {expect}", () => {{
  const result = spawnSync("wiretrace", ["reproduce", "--manifest", join(bundle, "manifest.json"),
    "--expect", "{expect}", "--yes", "--json"], {{ encoding: "utf8", timeout: 600_000 }});
  if (result.status === 2) {{
    throw new Error(`prerequisites missing or result unresolved: ${{result.stdout}}${{result.stderr}}`);
  }}
  const report = JSON.parse(result.stdout);
  expect(report.expected_signature).toEqual(manifest.expected.signature);
  expect(result.status).toBe(0);
}});
"""


def build_bundle(ev: dict[str, Any], known_secrets: list[str] | None = None) -> Bundle:
    """`ev` is the stored evidence snapshot assembled by the API. See tests for the shape."""
    expect = ev["expect"]
    files: dict[str, bytes] = {
        "REPORT.md": _report_md(ev).encode(),
        "README.md": _readme(ev).encode(),
        "environment.json": _pretty(ev["environment"]),
        "mcp.config.redacted.json": _pretty({"mcpServers": ev["config_redacted"]}),
        "probe.json": _pretty(ev["probe"]),
        "reference-trace.jsonl": _jsonl(ev["reference_trace"]) if ev["reference_trace"] else
        b'{"absent": true, "reason": "no reference trace was captured"}\n',
        "kiro-trace.jsonl": _jsonl(ev["kiro_trace"]) if ev["kiro_trace"] else
        b'{"absent": true, "reason": "no Kiro trace was captured"}\n',
        "experiments.json": _pretty(ev.get("experiments") or []),
        "evidence.json": _pretty(ev["evidence"]),
        "reproduce.sh": _reproduce_sh(expect).encode(),
        "tests/regression.test.ts": _regression_test(expect).encode(),
    }
    if ev.get("repair") and ev["repair"].get("diff"):
        files["proposed-fix.patch"] = (ev["repair"]["diff"] + "\n").encode()
    if ev.get("reduced_config"):
        files["mcp.config.reduced.json"] = _pretty({"mcpServers": ev["reduced_config"]})

    redactor = Redactor(known_secrets or [])
    findings = [path for path, data in files.items() if redactor.contains_secret(data.decode("utf-8", "replace"))]
    if findings:
        raise ExportBlocked(findings)

    manifest = {
        "schema": MANIFEST_VERSION,
        "generated_at": ev["generated_at"],
        "investigation_id": ev["investigation"]["id"],
        "status": ev["investigation"]["outcome"],
        "scenario_label": ev.get("scenario_label", "observed"),
        "source": {"repo": ev["source_repo"], "commit": ev["source_commit"]},
        "environment": ev["environment"],
        "protocol_version": ev["environment"].get("protocol_version"),
        "required_secrets": ev.get("required_secrets", []),
        "server": ev["server"],
        "probe": ev["probe"],
        "config_hash": ev["config_hash"],
        "probe_hash": ev["probe_hash"],
        "repaired_server": ev.get("repaired_server"),
        "expected": {"mode": expect, "signature": ev["investigation"].get("failure_signature")},
        "minimality": (ev.get("reduction") or {}).get("status"),
        "redaction": ev.get("redaction", {}),
        "reproduction_command": f"wiretrace reproduce --manifest manifest.json --expect {expect}",
        "files": [{"path": p, "size": len(d), "sha256": sha256_bytes(d)} for p, d in sorted(files.items())],
    }
    files["manifest.json"] = _pretty(manifest)
    if sum(len(d) for d in files.values()) > MAX_UNCOMPRESSED or len(files) > MAX_FILES:
        raise ExportBlocked(["bundle exceeds size or file count limits"])
    return Bundle(files=files, manifest=manifest)


def verify_zip(data: bytes) -> dict[str, Any]:
    """Independent integrity check: safe paths, sizes, ratios and manifest digests."""
    problems: list[str] = []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_FILES:
            problems.append("too many files")
        total = 0
        contents: dict[str, bytes] = {}
        for info in infos:
            if not safe_member(info.filename):
                problems.append(f"unsafe path {info.filename}")
                continue
            if stat.S_ISLNK(info.external_attr >> 16):
                problems.append(f"symlink {info.filename}")
                continue
            if info.compress_size and info.file_size / info.compress_size > 200:
                problems.append(f"suspicious compression ratio {info.filename}")
            total += info.file_size
            if total > MAX_UNCOMPRESSED:
                problems.append("uncompressed size limit exceeded")
                break
            contents[info.filename[len(ROOT) + 1:]] = zf.read(info)
    manifest = json.loads(contents.get("manifest.json", b"{}") or b"{}")
    for entry in manifest.get("files", []):
        data_bytes = contents.get(entry["path"])
        if data_bytes is None:
            problems.append(f"missing {entry['path']}")
        elif sha256_bytes(data_bytes) != entry["sha256"]:
            problems.append(f"digest mismatch {entry['path']}")
    return {"ok": not problems, "problems": problems, "files": len(contents),
            "manifest_digest": sha256_bytes(canonical_json(manifest).encode())}


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
