"""Export bundles: every file is listed with its digest, and a known secret blocks the export."""

from __future__ import annotations

import io
import zipfile
from typing import Any

import pytest
from wiretrace_runner.export import ExportBlocked, build_bundle, verify_zip

SECRET = "canary-4f1d9c7be2a84d03"


def evidence(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "expect": "target-failure",
        "generated_at": "2026-12-04T00:00:00Z",
        "source_repo": "winsznx/wiretrace",
        "source_commit": "test",
        "scenario_label": "controlled",
        "investigation": {"id": "run-1", "title": "Slow startup", "summary": "Kiro stopped waiting.",
                          "observed": "Kiro exited with code 3.", "outcome": "failure_reproduced"},
        "environment": {"kiro_cli": "3.8.1", "protocol_version": "2026-07-28"},
        "config_redacted": {"status": {"command": "server"}},
        "server": {"name": "status", "command": "server"},
        "probe": {"tool": "get_status", "arguments": {}},
        "config_hash": "c",
        "probe_hash": "p",
        "reference_trace": [{"seq": 1}],
        "kiro_trace": [],
        "evidence": {},
    }
    return base | overrides


def test_manifest_lists_every_file_with_a_matching_digest() -> None:
    bundle = build_bundle(evidence())
    assert {f["path"] for f in bundle.manifest["files"]} == set(bundle.files) - {"manifest.json"}
    assert verify_zip(bundle.zip_bytes())["ok"]


def test_a_changed_file_fails_verification() -> None:
    original = build_bundle(evidence()).zip_bytes()
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(original)) as src, zipfile.ZipFile(out, "w") as dst:
        for info in src.infolist():
            data = src.read(info)
            dst.writestr(info.filename, data + b"edited" if info.filename.endswith("REPORT.md") else data)
    assert "digest mismatch REPORT.md" in verify_zip(out.getvalue())["problems"]


def test_known_secret_blocks_the_export() -> None:
    with pytest.raises(ExportBlocked):
        build_bundle(evidence(kiro_trace=[{"payload": f"token {SECRET}"}]), known_secrets=[SECRET])
