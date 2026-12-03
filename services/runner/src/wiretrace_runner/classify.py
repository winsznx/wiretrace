"""Trial classification. PASS and FAIL both require positive observed evidence."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .canonical import canonical_json
from .contracts import ProbeSpec, Side, TrialCode, TrialResult

_NUM = re.compile(r"\d+")
_PATH = re.compile(r"(/[^\s'\"]+)+")
_SPACE = re.compile(r"\s+")


def normalize_error(text: str) -> str:
    """Stable error pattern: drop paths, numbers and whitespace runs so repeated runs compare equal."""
    out = _PATH.sub("<path>", text)
    out = _NUM.sub("N", out)
    out = _SPACE.sub(" ", out).strip().lower()
    return out[:160]


def _result_text(result: Any) -> str:
    if not isinstance(result, dict):
        return ""
    parts: list[str] = []
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text":
            parts.append(str(item.get("text", "")))
    if result.get("structuredContent") is not None:
        parts.append(canonical_json(result["structuredContent"]))
    return "\n".join(parts)


def arguments_match(observed: Any, approved: dict[str, Any]) -> bool:
    observed = observed if isinstance(observed, dict) else ({} if observed in (None, "") else observed)
    return canonical_json(observed) == canonical_json(approved)


@dataclass
class SideFacts:
    """Facts outside the observer log: client exceptions, exit codes, timeouts, Kiro records."""

    timed_out: bool = False
    exit_code: int | None = None
    client_error: str | None = None
    client_error_type: str | None = None
    protocol_version: str | None = None
    kiro_startup_failed: bool = False
    kiro_tool_uses: list[dict[str, Any]] = field(default_factory=list)
    kiro_run_error: dict[str, Any] | None = None
    notes: list[str] = field(default_factory=list)


def _era(observer: dict[str, Any], side: SideFacts) -> str:
    methods = observer.get("methods_c2s", [])
    if "initialize" in methods:
        return "legacy"
    if "server/discover" in methods:
        return "modern"
    if side.protocol_version:
        return "legacy" if side.protocol_version < "2026-07-28" else "modern"
    return "unknown"


def _last_stage(observer: dict[str, Any]) -> str:
    if observer.get("process_started") is None:
        return "process_start"
    if observer.get("process_started") is False:
        return "process_start"
    if not observer.get("first_s2c"):
        return "transport_ready"
    methods = observer.get("methods_c2s", [])
    responses = {r["method"] for r in observer.get("responses", {}).values()}
    if "initialize" in methods and "initialize" not in responses:
        return "legacy_initialize"
    if "tools/list" not in responses:
        return "list"
    return "invoke"


def classify(
    trial_id: str,
    side: Side,
    probe: ProbeSpec,
    observer: dict[str, Any],
    facts: SideFacts,
    duration_ms: int,
    versions: dict[str, str],
) -> TrialResult:
    era = _era(observer, facts)
    base: dict[str, Any] = {
        "trial_id": trial_id,
        "side": side,
        "duration_ms": duration_ms,
        "versions": versions,
        "protocol_version": facts.protocol_version,
        "protocol_era": era,
        "exit_code": facts.exit_code,
        "notes": list(facts.notes),
        "stderr_excerpt": "\n".join(observer.get("stderr", []))[-2000:] or None,
    }
    completeness = "complete" if observer.get("process_started") is not None else "partial"
    base["completeness"] = completeness

    if observer.get("process_started") is False:
        return TrialResult(code=TrialCode.FAIL, reason="server process could not be started", stage="process_start",
                           failure_class="spawn_failed", error_pattern="spawn_failed", **base)

    calls = [c for c in observer.get("tool_calls", []) if c.get("name") == probe.tool]
    if not calls:
        stage = _last_stage(observer)
        if facts.kiro_startup_failed:
            return TrialResult(code=TrialCode.FAIL, reason="Kiro CLI reported MCP startup failure (exit 3)",
                               stage=stage, failure_class="mcp_startup_failed",
                               error_pattern=f"exit_3_at_{stage}", **base)
        if facts.timed_out and stage == "invoke":
            # The protocol worked (tools were listed); the agent just did not act before the deadline.
            # That is not evidence about the server, so it is unresolved rather than a failure.
            return TrialResult(code=TrialCode.UNRESOLVED,
                               reason="the client listed the tools but did not call the selected tool before the "
                                      "trial deadline", stage=stage, failure_class="client_not_invoked", **base)
        if facts.timed_out:
            return TrialResult(code=TrialCode.FAIL, reason=f"trial deadline reached at stage {stage}", stage=stage,
                               failure_class="timeout", error_pattern=f"timeout_at_{stage}", **base)
        if facts.client_error and side == "reference":
            return TrialResult(code=TrialCode.FAIL, reason=f"reference client error: {facts.client_error}",
                               stage=stage, failure_class=facts.client_error_type or "client_error",
                               error_pattern=normalize_error(facts.client_error), **base)
        if facts.kiro_run_error is not None:
            message = str(facts.kiro_run_error.get("message", ""))
            return TrialResult(code=TrialCode.UNRESOLVED, reason=f"Kiro run error before invocation: {message}",
                               stage=stage, failure_class="kiro_run_error", error_pattern=normalize_error(message),
                               **base)
        tool_uses = [u.get("name") for u in facts.kiro_tool_uses]
        detail = f" Kiro tool uses observed: {', '.join(map(str, tool_uses))}." if tool_uses else ""
        return TrialResult(code=TrialCode.UNRESOLVED, reason=f"the selected tool was not invoked.{detail}",
                           stage=stage, failure_class="client_not_invoked", **base)

    call = calls[0]
    base["invocation_observed"] = True
    if not arguments_match(call.get("arguments"), probe.arguments):
        return TrialResult(code=TrialCode.UNRESOLVED, reason="the client called the tool with different arguments",
                           stage="invoke", failure_class="probe_mismatch", **base)

    response = observer.get("responses", {}).get(call.get("id"))
    if response is None:
        if facts.timed_out:
            return TrialResult(code=TrialCode.FAIL, reason="no response to the tool call before the deadline",
                               stage="response", failure_class="timeout", error_pattern="timeout_at_response", **base)
        return TrialResult(code=TrialCode.UNRESOLVED, reason="the tool call response was not observed",
                           stage="response", failure_class="response_not_observed", **base)

    if response.get("error"):
        err = response["error"] or {}
        pattern = f"jsonrpc_{err.get('code')}:{normalize_error(str(err.get('message', '')))}"
        return TrialResult(code=TrialCode.FAIL, reason=f"JSON-RPC error {err.get('code')}: {err.get('message')}",
                           stage="response", failure_class="jsonrpc_error", error_pattern=pattern,
                           response_excerpt=str(err)[:1000], **base)

    result = response.get("result")
    text = _result_text(result)
    base["response_excerpt"] = text[:1000]
    is_error = bool(isinstance(result, dict) and result.get("isError"))
    if is_error != probe.expected.is_error:
        if is_error:
            return TrialResult(code=TrialCode.FAIL, reason="the tool returned an error result", stage="response",
                               failure_class="tool_error", error_pattern=normalize_error(text), **base)
        return TrialResult(code=TrialCode.FAIL, reason="expected an error result but the tool succeeded",
                           stage="response", failure_class="semantic_mismatch", error_pattern="expected_error", **base)
    if probe.expected.text_contains and probe.expected.text_contains not in text:
        return TrialResult(code=TrialCode.FAIL, reason="response did not contain the expected text",
                           stage="response", failure_class="semantic_mismatch",
                           error_pattern=f"missing:{normalize_error(probe.expected.text_contains)}", **base)
    base["expected_matched"] = True
    return TrialResult(code=TrialCode.PASS, reason="tool call observed and response met the expected semantics",
                       stage="response", **base)
