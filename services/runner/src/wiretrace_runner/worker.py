"""Runner worker: pairs with a Wiretrace API, claims leased jobs and executes them with real clients.

The runner connects outbound only. It never accepts inbound commands. Every job payload is
validated again here: hosted workers only execute configurations derived from their own
curated catalog, and local workers only touch files inside the approved path.
"""

from __future__ import annotations

import json
import logging
import os
import platform
from pathlib import Path
from typing import Any

import anyio
import httpx

from . import __version__
from .contracts import FailureSignature, OracleOutcome, ProbeSpec, ServerConfig
from .engine import oracle, run_baseline
from .kiro import kiro_status
from .reduce import extract_atoms, reduce_config
from .reference import sdk_version
from .repair import propose_repairs, verify_repair
from .secrets import load_local_secrets
from .trial import TrialContext, TrialOutput

log = logging.getLogger("wiretrace.runner")
POLL_SECONDS = 2.0
HEARTBEAT_SECONDS = 10.0


class JobCancelled(Exception):
    pass


def state_path() -> Path:
    return Path(os.environ.get("WIRETRACE_HOME", Path.home() / ".wiretrace")) / "runner.json"


def capabilities() -> dict[str, Any]:
    status = kiro_status()
    return {
        "kiro": {"binary": bool(status.binary), "version": status.version, "authenticated": status.authenticated,
                 "detail": status.detail},
        "transports": ["stdio"],
        "protocol_modes": ["auto", "legacy", "2026-07-28"],
        "platform": f"{platform.system()} {platform.release()} {platform.machine()}",
        "mode": os.environ.get("WIRETRACE_WORKER_MODE", "local"),
    }


def versions() -> dict[str, str]:
    return {"wiretrace_runner": __version__, "mcp_sdk": sdk_version(), "python": platform.python_version()}


def _save_state(data: dict[str, Any]) -> None:
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh)


def _load_state(api: str) -> dict[str, Any] | None:
    path = state_path()
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if data.get("api") == api else None


class Api:
    def __init__(self, base: str, credential: str) -> None:
        self.client = httpx.AsyncClient(base_url=base.rstrip("/") + "/api/v1", timeout=30,
                                        headers={"Authorization": f"Bearer {credential}"})

    async def post(self, path: str, body: dict[str, Any] | None = None) -> httpx.Response:
        for attempt in range(5):
            try:
                resp = await self.client.post(path, json=body or {})
                if resp.status_code >= 500:
                    raise httpx.HTTPStatusError("server error", request=resp.request, response=resp)
                return resp
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                if attempt == 4:
                    raise
                log.warning("API call %s failed (%s); retrying", path, exc)
                await anyio.sleep(1.5 * (attempt + 1))
        raise RuntimeError("unreachable")


async def pair(base: str, token: str, name: str) -> dict[str, Any]:
    async with httpx.AsyncClient(base_url=base.rstrip("/") + "/api/v1", timeout=30) as client:
        if os.environ.get("WIRETRACE_WORKER_MODE") == "hosted":
            resp = await client.post("/runners/pair-hosted", json={"pairing_secret": token, "name": name,
                                                                   "platform": platform.platform()})
        else:
            resp = await client.post("/runners/pair", json={"pairing_token": token, "name": name,
                                                            "platform": platform.platform(),
                                                            "capabilities": capabilities(), "versions": versions()})
        if resp.status_code != 200:
            raise SystemExit(f"pairing failed: {resp.status_code} {resp.text}")
        data = resp.json()["data"]
    state = {"api": base, "runner_id": data["runner_id"], "credential": data["credential"]}
    _save_state(state)
    return state


def hosted_allowlist() -> list[ServerConfig]:
    path = Path(os.environ.get("WIRETRACE_SCENARIO_CATALOG", "examples/catalog/scenarios.json"))
    data = json.loads(path.read_text(encoding="utf-8"))
    return [ServerConfig.model_validate(s["server"]) for s in data["scenarios"]]


def check_hosted(server: ServerConfig) -> None:
    """Hosted workers execute only configurations derived from their own curated catalog."""
    if os.environ.get("WIRETRACE_WORKER_MODE") != "hosted":
        return
    for base in hosted_allowlist():
        if (server.command == base.command and server.transport == base.transport and server.cwd is None
                and set(server.env.items()) <= set(base.env.items())
                and _is_subsequence(server.args, base.args)):
            return
    raise PermissionError("hosted worker refused a configuration that is not derived from the curated catalog")


def _is_subsequence(items: list[str], base: list[str]) -> bool:
    it = iter(base)
    return all(any(x == y for y in it) for x in items)


class JobRunner:
    def __init__(self, api: Api, job: dict[str, Any], ctx: TrialContext) -> None:
        self.api = api
        self.job = job
        self.payload = job["payload"]
        self.ctx = ctx
        self.cancelled = False

    async def heartbeat_loop(self, scope: anyio.CancelScope) -> None:
        while True:
            await anyio.sleep(HEARTBEAT_SECONDS)
            resp = await self.api.post(f"/runner/jobs/{self.job['id']}/heartbeat")
            if resp.status_code != 200:
                log.warning("lease lost for job %s: %s", self.job["id"], resp.text)
                self.cancelled = True
                scope.cancel()
                return
            if resp.json()["data"]["cancel_requested"]:
                self.cancelled = True
                scope.cancel()
                return

    async def post_trial(self, out: TrialOutput, pair_index: int, phase: str, experiment_id: str | None = None,
                         repair_id: str | None = None) -> None:
        body = {"phase": phase, "pair_index": pair_index, "trial": out.trial.model_dump(mode="json"),
                "details": out.details, "redaction": out.redaction.as_dict(), "experiment_id": experiment_id,
                "repair_id": repair_id}
        resp = await self.api.post(f"/runner/jobs/{self.job['id']}/trials", body)
        if resp.status_code != 200:
            raise RuntimeError(f"could not store trial: {resp.status_code} {resp.text[:300]}")
        if resp.json()["data"].get("cancel_requested"):
            raise JobCancelled()

    async def event(self, type_: str, payload: dict[str, Any]) -> None:
        await self.api.post(f"/runner/jobs/{self.job['id']}/events", {"type": type_, "payload": payload})

    def progress(self, phase: str, experiment_id: str | None = None, repair_id: str | None = None) -> Any:
        async def fn(kind: str, data: dict[str, Any]) -> None:
            if kind == "trial.finished":
                await self.post_trial(data["trial"], data["pair"], phase, experiment_id, repair_id)
            elif kind == "trial.started":
                await self.event("trial.started", {"pair": data["pair"], "side": data["side"], "phase": phase,
                                                   "message": "Running the reference probe..." if data["side"] ==
                                                   "reference" else "Running the Kiro probe..."})
        return fn

    async def run(self) -> dict[str, Any]:
        kind = self.job["kind"]
        if kind in ("apply_repair", "rollback_repair"):
            from .apply import apply_repair, rollback_repair

            fn = apply_repair if kind == "apply_repair" else rollback_repair
            return fn(self.payload)
        probe = ProbeSpec.model_validate(self.payload["probe"])
        reps = int(self.payload.get("repetitions", 2))
        if kind == "baseline":
            server = ServerConfig.model_validate(self.payload["server"])
            check_hosted(server)
            baseline = await run_baseline(server, probe, self.ctx, reps, self.progress("baseline"))
            first = baseline.pairs[0].comparison.first_divergence if baseline.pairs else None
            return {
                "outcome": baseline.outcome.value, "stable": baseline.stable, "summary": baseline.summary,
                "target_signature": baseline.target_signature.model_dump() if baseline.target_signature else None,
                "first_divergence": first.model_dump() if first else None,
                "explanatory": baseline.pairs[0].comparison.explanatory if baseline.pairs else [],
                "repair_proposals": [p.model_dump(mode="json") for p in propose_repairs(server, baseline)]
                if baseline.stable else [],
            }
        target = FailureSignature.model_validate(self.payload["target_signature"])
        if kind == "experiment":
            server = ServerConfig.model_validate(self.payload["server"])
            check_hosted(server)
            verdict = await oracle(server, probe, target, self.ctx, reps,
                                   self.progress("experiment", self.payload["experiment_id"]))
            return {"outcome": verdict.outcome.value, "reason": verdict.reason}
        if kind == "reduce":
            return await self.reduce(probe, target, reps)
        if kind == "verify_repair":
            original = ServerConfig.model_validate(self.payload["original"])
            repaired = ServerConfig.model_validate(self.payload["repaired"])
            check_hosted(original)
            check_hosted(repaired)
            repair_id = self.payload["repair_id"]
            result = await verify_repair(original, repaired, probe, target, self.ctx, reps,
                                         self._repair_progress(repair_id, reps))
            return {"verified": result.verified, "summary": result.summary,
                    "original_target_reproduced": result.original_target_reproduced,
                    "original_total": result.original_total, "repaired_both_passed": result.repaired_both_passed,
                    "repaired_total": result.repaired_total}
        raise ValueError(f"unknown job kind {kind}")

    def _repair_progress(self, repair_id: str, reps: int) -> Any:
        async def fn(kind: str, data: dict[str, Any]) -> None:
            phase = "repair_original" if data["pair"] < reps else "repair_candidate"
            await self.progress(phase, None, repair_id)(kind, data)
        return fn

    async def reduce(self, probe: ProbeSpec, target: FailureSignature, reps: int) -> dict[str, Any]:
        server = ServerConfig.model_validate(self.payload["server"])
        check_hosted(server)
        atoms = extract_atoms(server, self.payload.get("optional_arg_groups", []))
        counter = {"pair": 0}

        async def oracle_fn(candidate: ServerConfig, _key: str) -> OracleOutcome:
            check_hosted(candidate)
            verdict = await oracle(candidate, probe, target, self.ctx, reps, self.progress("reduction"),
                                   counter["pair"])
            counter["pair"] += len(verdict.pairs)
            return verdict.outcome

        async def on_step(step: Any) -> None:
            await self.event("reduction.progress", {"phase": step.phase, "keep": step.candidate_atoms,
                                                    "outcome": step.outcome, "cached": step.cached})

        result = await reduce_config(server, atoms, oracle_fn, int(self.payload.get("budget_tests", 8)), on_step)
        confirmation: dict[str, Any] | None = None
        if result.final_atoms != result.original_atoms:
            verdict = await oracle(result.final_config, probe, target, self.ctx, reps, self.progress("confirm"),
                                   counter["pair"])
            confirmation = {"outcome": verdict.outcome.value, "reason": verdict.reason}
            if verdict.outcome is not OracleOutcome.TARGET_FAIL:
                result.status = "reduced_not_proven_minimal"
                result.reason = f"fresh confirmation did not reproduce the target: {verdict.reason}"
        return {"reduction": result.as_dict(), "final_config": result.final_config.model_dump(mode="json"),
                "confirmation": confirmation}


async def run_worker(api_base: str, token: str | None, name: str) -> int:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    state = _load_state(api_base)
    if token and (state is None or token.startswith(("wtp_",)) or os.environ.get("WIRETRACE_WORKER_MODE") == "hosted"):
        state = await pair(api_base, token, name)
        log.info("paired runner %s with %s", state["runner_id"], api_base)
    if state is None:
        raise SystemExit("not paired: create a pairing token in Wiretrace (Setup) and run "
                         "`wiretrace runner --api URL --token TOKEN`")
    api = Api(api_base, state["credential"])
    caps = capabilities()
    await api.post("/runner/heartbeat", {"capabilities": caps, "versions": versions()})
    log.info("runner ready. Kiro: %s", caps["kiro"]["detail"])
    last_beat = anyio.current_time()
    while True:
        now = anyio.current_time()
        if now - last_beat > HEARTBEAT_SECONDS:
            caps = capabilities()
            resp = await api.post("/runner/heartbeat", {"capabilities": caps, "versions": versions()})
            if resp.status_code == 401:
                raise SystemExit("runner credential revoked; pair again")
            last_beat = now
        resp = await api.post("/runner/jobs/claim")
        if resp.status_code == 204:
            await anyio.sleep(POLL_SECONDS)
            continue
        if resp.status_code != 200:
            log.warning("claim failed: %s %s", resp.status_code, resp.text[:300])
            await anyio.sleep(POLL_SECONDS * 2)
            continue
        job = resp.json()["data"]["job"]
        await execute(api, job)


async def execute(api: Api, job: dict[str, Any]) -> None:
    status = kiro_status()
    ctx = TrialContext(secrets=load_local_secrets() if os.environ.get("WIRETRACE_WORKER_MODE") != "hosted" else {},
                       kiro_binary=status.binary if status.authenticated else None, kiro_version=status.version,
                       kiro_model=os.environ.get("KIRO_MODEL_ID") or None)
    runner = JobRunner(api, job, ctx)
    log.info("job %s (%s) started", job["id"], job["kind"])
    result: dict[str, Any] | None = None
    error: str | None = None
    final = "done"
    try:
        async with anyio.create_task_group() as tg:
            with anyio.CancelScope() as scope:
                tg.start_soon(runner.heartbeat_loop, scope)
                try:
                    result = await runner.run()
                except JobCancelled:
                    runner.cancelled = True
                finally:
                    tg.cancel_scope.cancel()
    except PermissionError as exc:
        final, error = "failed", str(exc)
    except Exception as exc:  # noqa: BLE001 - report every execution failure to the API with evidence preserved
        log.exception("job %s failed", job["id"])
        final, error = "failed", f"{type(exc).__name__}: {exc}"[:3000]
    if runner.cancelled and final == "done" and result is None:
        final = "cancelled"
    await api.post(f"/runner/jobs/{job['id']}/complete", {"status": final, "result": result, "error": error})
    log.info("job %s finished: %s", job["id"], final)
