"""End-to-end smoke: local session -> pair runner -> curated example -> approve -> start -> evidence.

    uv run python scripts/smoke.py [--api http://127.0.0.1:8000] [--scenario healthy-status] [--spawn-runner]

Uses the real API, the real runner and real clients. Exits non-zero when the run does not reach
a terminal state or when the observed outcome differs from --expect (if given).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

import httpx


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--scenario", default="healthy-status")
    ap.add_argument("--spawn-runner", action="store_true")
    ap.add_argument("--expect", default=None)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--full", action="store_true", help="also reduce, verify the first repair and export")
    ns = ap.parse_args()

    c = httpx.Client(base_url=ns.api + "/api/v1", timeout=30)
    s = c.post("/sessions/local").json()["data"]
    h = {"x-csrf-token": s["csrf_token"]}
    runner = None
    if ns.spawn_runner:
        tok = c.post("/runners/pairing-tokens", json={"purpose": "runner"}, headers=h).json()["data"]
        env = {**os.environ, "WIRETRACE_HOME": os.environ.get("WIRETRACE_HOME", "/tmp/wiretrace-smoke-home")}
        runner = subprocess.Popen([sys.executable, "-m", "wiretrace_runner.cli", "runner", "--api", ns.api, "--token",
                                   tok["pairing_token"], "--name", "smoke-runner"], env=env)
        for _ in range(30):
            if c.get("/setup/status").json()["data"]["runner_connected"]:
                break
            time.sleep(1)
    try:
        print("setup:", c.get("/setup/status").json()["data"]["message"])
        inv = c.post(f"/examples/{ns.scenario}/run", headers=h).json()["data"]
        print("investigation", inv["id"], inv["state"], "scope", inv["scope_hash"][:12])
        appr = c.post(f"/investigations/{inv['id']}/approvals", headers=h, json={
            "type": "baseline", "scope_hash": inv["scope_hash"], "expected_version": inv["version"],
            "decision": "approved"}).json()["data"]
        started = c.post(f"/investigations/{inv['id']}/start", headers=h, json={"approval_id": appr["id"]})
        print("start:", started.status_code, started.json()["data"]["message"])
        deadline = time.time() + ns.timeout
        state = None
        while time.time() < deadline:
            data = c.get(f"/investigations/{inv['id']}").json()["data"]
            if data["state"] != state:
                state = data["state"]
                print("state:", state)
            if state in ("completed", "baseline_complete", "failed", "interrupted", "cancelled"):
                break
            time.sleep(1)
        print("outcome:", data["outcome"])
        print("summary:", data["summary"])
        print("divergence:", data["first_divergence"] and data["first_divergence"]["explanation"])
        for t in data["trials"]:
            print(f"  pair {t['pair_index']} {t['side']:9} {t['code']:10} {t['stage']} {t['duration_ms']}ms "
                  f"proto={t['protocol_version']} :: {t['reason']}")
        if ns.full and state == "baseline_complete":
            full_loop(c, h, inv["id"], deadline)
            data = c.get(f"/investigations/{inv['id']}").json()["data"]
            state = data["state"]
        if ns.expect and data["outcome"] != ns.expect:
            print(f"FAIL: expected {ns.expect}")
            return 1
        return 0 if state in ("completed", "baseline_complete") else 1
    finally:
        if runner:
            runner.terminate()
            runner.wait(timeout=10)


def wait(c: httpx.Client, inv_id: str, states: set[str], deadline: float) -> dict:
    last = None
    while time.time() < deadline:
        data = c.get(f"/investigations/{inv_id}").json()["data"]
        if data["state"] != last:
            last = data["state"]
            print("state:", last)
        if data["state"] in states:
            return data
        time.sleep(2)
    raise SystemExit("timed out")


def full_loop(c: httpx.Client, h: dict, inv_id: str, deadline: float) -> None:
    scopes = c.get(f"/investigations/{inv_id}/scopes").json()["data"]
    appr = c.post(f"/investigations/{inv_id}/approvals", headers=h, json={
        "type": "experiments", "scope_hash": scopes["experiments"], "expected_version": scopes["version"],
        "decision": "approved"}).json()["data"]
    r = c.post(f"/investigations/{inv_id}/reduce", headers=h, json={"approval_id": appr["id"]})
    print("reduce:", r.status_code, r.json().get("data"))
    data = wait(c, inv_id, {"baseline_complete", "awaiting_repair_approval", "failed", "interrupted"}, deadline)
    red = data["reduction"]
    print(f"reduction: {red['status']} removed {red['removed_count']}/{red['original_count']} kept {red['final_atoms']}"
          f" tests {red['tests_completed']} unresolved {red['unresolved']} cache {red['cache_hits']}")
    if not data["repairs"]:
        print("no repair proposals")
        return
    repair = data["repairs"][0]
    print("repair diff:\n" + repair["diff"])
    scopes = c.get(f"/investigations/{inv_id}/scopes", params={"repair_id": repair["id"]}).json()["data"]
    appr = c.post(f"/investigations/{inv_id}/approvals", headers=h, json={
        "type": "repair_test", "scope_hash": scopes["repair_test"], "expected_version": scopes["version"],
        "decision": "approved", "repair_id": repair["id"]}).json()["data"]
    r = c.post(f"/repairs/{repair['id']}/verify", headers=h, json={"approval_id": appr["id"]})
    print("verify:", r.status_code)
    data = wait(c, inv_id, {"completed", "awaiting_repair_approval", "failed", "interrupted"}, deadline)
    rep = next(x for x in data["repairs"] if x["id"] == repair["id"])
    print("repair:", rep["status"], "|", (rep["verification"] or {}).get("summary"))
    art = c.post(f"/investigations/{inv_id}/artifacts", headers=h, json={"kind": "reproduction_zip"})
    print("export:", art.status_code, art.json().get("data", {}).get("sha256") or art.json())


if __name__ == "__main__":
    sys.exit(main())
