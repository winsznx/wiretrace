from __future__ import annotations

from typing import Literal

import pytest
from wiretrace_runner.compare import _stage_views
from wiretrace_runner.contracts import TraceEvent


def reply(seq: int, stage: str, status: Literal["ok", "error"]) -> TraceEvent:
    return TraceEvent(seq=seq, side="reference", source="stdio_observer", stage=stage, direction="s2c",
                      method="x", jsonrpc_id=str(seq), status=status, utc="", summary="response to x")


@pytest.mark.parametrize(("replies", "expected"), [
    ([("legacy_initialize", "error"), ("discovery", "ok")], "ok"),
    ([("discovery", "ok"), ("legacy_initialize", "error")], "error"),
])
def test_handshake_status_follows_the_last_reply(
    replies: list[tuple[str, Literal["ok", "error"]]], expected: str,
) -> None:
    events = [reply(i, stage, status) for i, (stage, status) in enumerate(replies, 1)]
    assert _stage_views(events)["handshake"].status == expected
