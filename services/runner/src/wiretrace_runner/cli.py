"""`wiretrace` command line.

    wiretrace doctor
    wiretrace run --config mcp.json --server NAME --tool TOOL [--args JSON] [--expect-text TEXT]
    wiretrace reproduce --manifest manifest.json --expect target-failure|repair-pass [--yes] [--json]
    wiretrace runner --api URL --token TOKEN
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import signal
import sys
from pathlib import Path
from typing import Any

import anyio

from . import __version__
from .canonical import sha256_bytes
from .contracts import FailureSignature, OracleOutcome, ProbeSpec, ServerConfig
from .engine import oracle, run_baseline
from .kiro import kiro_status
from .reference import sdk_version
from .secrets import load_local_secrets
from .trial import TrialContext

EXIT_MATCH, EXIT_MISMATCH, EXIT_UNRESOLVED, EXIT_CANCELLED = 0, 1, 2, 130


def _ctx(require_kiro: bool = True) -> tuple[TrialContext | None, str]:
    status = kiro_status()
    if require_kiro and (not status.binary or not status.authenticated):
        return None, status.detail
    return TrialContext(
        secrets=load_local_secrets(),
        kiro_binary=status.binary,
        kiro_version=status.version,
        kiro_model=os.environ.get("KIRO_MODEL_ID") or None,
    ), status.detail


def cmd_doctor(_ns: argparse.Namespace) -> int:
    status = kiro_status()
    report = {
        "wiretrace_runner": __version__,
        "python": platform.python_version(),
        "platform": f"{platform.system()} {platform.machine()}",
        "mcp_sdk": sdk_version(),
        "kiro_cli": {"binary": status.binary, "version": status.version, "authenticated": status.authenticated,
                     "detail": status.detail},
    }
    print(json.dumps(report, indent=2))
    return 0 if status.authenticated else EXIT_UNRESOLVED


def load_server(config_path: Path, name: str) -> ServerConfig:
    from .importer import parse_mcp_json

    parsed = parse_mcp_json(config_path.read_text(encoding="utf-8"))
    for entry in parsed.entries:
        if entry.name == name:
            if entry.config is None:
                raise SystemExit(f"server {name!r} is not valid: {entry.errors}")
            return entry.config
    raise SystemExit(f"server {name!r} not found; available: {[e.name for e in parsed.entries]}")


def cmd_run(ns: argparse.Namespace) -> int:
    server = load_server(Path(ns.config), ns.server)
    probe = ProbeSpec(tool=ns.tool, arguments=json.loads(ns.args), protocol_mode=ns.mode,
                      expected={"text_contains": ns.expect_text} if ns.expect_text else {},
                      timeout_ms=ns.timeout_ms)
    ctx, detail = _ctx()
    if ctx is None:
        print(json.dumps({"blocked": detail}), file=sys.stderr)
        return EXIT_UNRESOLVED
    baseline = anyio.run(run_baseline, server, probe, ctx, ns.repetitions)
    out = {
        "outcome": baseline.outcome.value,
        "stable": baseline.stable,
        "summary": baseline.summary,
        "target_signature": baseline.target_signature.model_dump() if baseline.target_signature else None,
        "pairs": [{
            "reference": p.ref_out.trial.result.model_dump(mode="json"),
            "kiro": p.kiro_out.trial.result.model_dump(mode="json"),
            "first_divergence": p.comparison.first_divergence.model_dump() if p.comparison.first_divergence else None,
        } for p in baseline.pairs],
    }
    print(json.dumps(out, indent=2))
    return 0


def _verify_files(manifest_path: Path, manifest: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    root = manifest_path.parent.resolve()
    for entry in manifest.get("files", []):
        path = (root / entry["path"]).resolve()
        if root not in path.parents:
            problems.append(f"unsafe path {entry['path']}")
            continue
        if not path.is_file():
            problems.append(f"missing {entry['path']}")
            continue
        if sha256_bytes(path.read_bytes()) != entry["sha256"]:
            problems.append(f"digest mismatch {entry['path']}")
    return problems


def cmd_reproduce(ns: argparse.Namespace) -> int:
    manifest_path = Path(ns.manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    def emit(code: int, **fields: Any) -> int:
        payload = {"exit_code": code, "expected_mode": ns.expect,
                   "expected_signature": manifest.get("expected", {}).get("signature"), **fields}
        print(json.dumps(payload, indent=2) if ns.json else payload.get("message", ""))
        return code

    problems = _verify_files(manifest_path, manifest)
    if problems:
        return emit(EXIT_UNRESOLVED, message="bundle integrity check failed", problems=problems)
    server = ServerConfig.model_validate(manifest["server"])
    probe = ProbeSpec.model_validate(manifest["probe"])
    if server.fingerprint() != manifest["config_hash"] or probe.fingerprint() != manifest["probe_hash"]:
        return emit(EXIT_UNRESOLVED, message="configuration or probe hash does not match the manifest")
    if probe.allowed_effects != "read_only":
        return emit(EXIT_UNRESOLVED, message="only read-only probes can be reproduced")
    if not ns.yes:
        print(f"This will start `{server.command} {' '.join(server.args)}` twice per trial and call the read-only "
              f"tool `{probe.tool}` through the reference client and Kiro CLI. Continue? [y/N] ", end="", flush=True)
        if sys.stdin.readline().strip().lower() not in ("y", "yes"):
            return emit(EXIT_CANCELLED, message="cancelled by operator")
    ctx, detail = _ctx()
    if ctx is None:
        return emit(EXIT_UNRESOLVED, message=detail)
    missing = [s for s in manifest.get("required_secrets", []) if s not in ctx.secrets]
    if missing:
        return emit(EXIT_UNRESOLVED, message=f"missing local secrets: {', '.join(missing)}")

    signature_data = manifest.get("expected", {}).get("signature")
    if ns.expect == "target-failure":
        if not signature_data:
            return emit(EXIT_UNRESOLVED, message="the manifest has no target failure signature")
        target = FailureSignature.model_validate(signature_data)
        verdict = anyio.run(oracle, server, probe, target, ctx, 2)
        code = {OracleOutcome.TARGET_FAIL: EXIT_MATCH, OracleOutcome.UNRESOLVED: EXIT_UNRESOLVED}.get(
            verdict.outcome, EXIT_MISMATCH)
    else:
        repaired = manifest.get("repaired_server")
        if not repaired:
            return emit(EXIT_UNRESOLVED, message="the manifest has no repaired configuration")
        target = FailureSignature.model_validate(signature_data) if signature_data else FailureSignature(
            side="kiro", stage="none", operation="none", failure_class="none", error_pattern="",
            protocol_era="unknown", probe_fingerprint=probe.fingerprint())
        verdict = anyio.run(oracle, ServerConfig.model_validate(repaired), probe, target, ctx, 2)
        code = {OracleOutcome.PASS: EXIT_MATCH, OracleOutcome.UNRESOLVED: EXIT_UNRESOLVED}.get(
            verdict.outcome, EXIT_MISMATCH)
    trials = [{"reference": p.ref_out.trial.result.model_dump(mode="json"),
               "kiro": p.kiro_out.trial.result.model_dump(mode="json")} for p in verdict.pairs]
    return emit(code, message=f"oracle: {verdict.outcome.value} ({verdict.reason})", oracle=verdict.outcome.value,
                trials=trials)


def cmd_runner(ns: argparse.Namespace) -> int:
    from .worker import run_worker

    return anyio.run(run_worker, ns.api, ns.token, ns.name)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wiretrace", description="MCP integration debugger")
    parser.add_argument("--version", action="version", version=f"wiretrace {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="check the runner, MCP SDK and Kiro CLI").set_defaults(fn=cmd_doctor)

    run = sub.add_parser("run", help="run a baseline comparison from an mcp.json file")
    run.add_argument("--config", required=True)
    run.add_argument("--server", required=True)
    run.add_argument("--tool", required=True)
    run.add_argument("--args", default="{}")
    run.add_argument("--expect-text", default=None)
    run.add_argument("--mode", choices=["auto", "legacy", "2026-07-28"], default="auto")
    run.add_argument("--repetitions", type=int, default=2)
    run.add_argument("--timeout-ms", type=int, default=120_000)
    run.set_defaults(fn=cmd_run)

    rep = sub.add_parser("reproduce", help="rerun an exported reproduction bundle")
    rep.add_argument("--manifest", required=True)
    rep.add_argument("--expect", choices=["target-failure", "repair-pass"], required=True)
    rep.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    rep.add_argument("--json", action="store_true")
    rep.set_defaults(fn=cmd_reproduce)

    runner = sub.add_parser("runner", help="pair with a Wiretrace API and execute approved jobs")
    runner.add_argument("--api", default=os.environ.get("API_BASE_URL", "http://127.0.0.1:8000"))
    runner.add_argument("--token", default=os.environ.get("WIRETRACE_RUNNER_TOKEN"))
    runner.add_argument("--name", default=platform.node() or "local-runner")
    runner.set_defaults(fn=cmd_runner)

    ns = parser.parse_args(argv)
    try:
        return int(ns.fn(ns))
    except KeyboardInterrupt:
        return EXIT_CANCELLED


def _sigterm(_signum: int, _frame: Any) -> None:
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _sigterm)
    sys.exit(main())
