"""Real Kiro CLI trial. Opt in with WIRETRACE_LIVE_KIRO=1 on a machine where Kiro CLI is signed in."""

from __future__ import annotations

import os
import sys

import pytest
from wiretrace_runner.contracts import ProbeSpec, ServerConfig, TrialCode
from wiretrace_runner.kiro import kiro_status
from wiretrace_runner.trial import TrialContext, run_trial

pytestmark = [
    pytest.mark.kiro,
    pytest.mark.skipif(os.environ.get("WIRETRACE_LIVE_KIRO") != "1", reason="set WIRETRACE_LIVE_KIRO=1 to run"),
]


async def test_kiro_stops_when_the_server_starts_after_its_timeout() -> None:
    status = kiro_status()
    assert status.authenticated, status.detail
    server = ServerConfig(name="status", command=sys.executable, timeout=3000,
                          args=["-m", "wiretrace_runner.fixtures.status_server", "--startup-delay-ms", "8000"])
    ctx = TrialContext(kiro_binary=status.binary, kiro_version=status.version)

    result = (await run_trial("kiro", server, ProbeSpec(tool="get_status"), ctx)).trial.result

    assert result.code is TrialCode.FAIL, result.reason
    assert result.exit_code == 3
