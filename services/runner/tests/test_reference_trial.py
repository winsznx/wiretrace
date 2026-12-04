"""Reference trials with the official MCP SDK against the bundled fixture server, through the real observer."""

from __future__ import annotations

import sys

import pytest
from wiretrace_runner.contracts import Expectation, ProbeSpec, ProtocolMode, ServerConfig, TrialCode
from wiretrace_runner.trial import TrialContext, run_trial


def status_server(*args: str) -> ServerConfig:
    return ServerConfig(name="status", command=sys.executable,
                        args=["-m", "wiretrace_runner.fixtures.status_server", *args])


@pytest.mark.parametrize(("mode", "era"), [("auto", "modern"), ("legacy", "legacy")])
async def test_reference_client_completes_the_probe(mode: ProtocolMode, era: str) -> None:
    probe = ProbeSpec(tool="get_status", expected=Expectation(text_contains='"status": "ok"'), protocol_mode=mode,
                      timeout_ms=30_000)
    result = (await run_trial("reference", status_server(), probe, TrialContext())).trial.result

    assert result.code is TrialCode.PASS, result.reason
    assert result.invocation_observed
    assert result.protocol_era == era
    assert result.protocol_version


async def test_tool_error_is_a_failure_with_evidence() -> None:
    probe = ProbeSpec(tool="get_status", timeout_ms=30_000)
    result = (await run_trial("reference", status_server("--mode", "tool-error"), probe, TrialContext())).trial.result

    assert result.code is TrialCode.FAIL
    assert result.failure_class == "tool_error"
