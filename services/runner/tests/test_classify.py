"""Classification rules: failures need positive evidence; an idle agent is unresolved."""

from __future__ import annotations

from wiretrace_runner.classify import SideFacts, classify
from wiretrace_runner.contracts import ProbeSpec, TrialCode

PROBE = ProbeSpec(tool="get_status")


def observer(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {"process_started": True, "first_s2c": True, "methods_c2s": ["server/discover", "tools/list"],
                               "responses": {"1": {"method": "server/discover"}, "2": {"method": "tools/list"}},
                               "tool_calls": [], "stderr": []}
    base.update(overrides)
    return base


def test_deadline_after_listing_tools_is_unresolved() -> None:
    r = classify("t", "kiro", PROBE, observer(), SideFacts(timed_out=True), 120_000, {})
    assert r.code is TrialCode.UNRESOLVED
    assert r.failure_class == "client_not_invoked"


def test_deadline_before_handshake_is_a_failure() -> None:
    r = classify("t", "kiro", PROBE, observer(first_s2c=False, methods_c2s=["server/discover"], responses={}),
                 SideFacts(timed_out=True), 9_000, {})
    assert r.code is TrialCode.FAIL
    assert r.stage == "transport_ready"


def test_startup_exit_code_is_a_failure_at_the_observed_stage() -> None:
    r = classify("t", "kiro", PROBE, observer(first_s2c=False, methods_c2s=["initialize"], responses={}),
                 SideFacts(kiro_startup_failed=True, exit_code=3), 8_000, {})
    assert r.code is TrialCode.FAIL
    assert r.failure_class == "mcp_startup_failed"


def test_no_call_without_deadline_is_unresolved() -> None:
    r = classify("t", "kiro", PROBE, observer(), SideFacts(exit_code=0), 20_000, {})
    assert r.code is TrialCode.UNRESOLVED
    assert r.failure_class == "client_not_invoked"


def test_changed_arguments_are_a_probe_mismatch() -> None:
    calls = [{"name": "get_status", "arguments": {"x": 1}, "id": "3"}]
    r = classify("t", "kiro", PROBE, observer(tool_calls=calls), SideFacts(exit_code=0), 20_000, {})
    assert r.code is TrialCode.UNRESOLVED
    assert r.failure_class == "probe_mismatch"
