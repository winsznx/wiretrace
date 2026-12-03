"""Security boundaries of the control plane, exercised through the real FastAPI app and PostgreSQL."""

from __future__ import annotations

import json
import uuid

from fastapi.testclient import TestClient
from wiretrace_api.auth import COOKIE, create_session
from wiretrace_api.db import session_factory
from wiretrace_api.models import Job, Workspace

CONFIG = json.dumps({"mcpServers": {"demo": {"command": "definitely-not-a-real-binary-xyz", "args": ["--x"],
                                             "env": {"LOG_LEVEL": "info", "API_TOKEN": "canary-secret-value-123"}}}})


def make_server(s) -> dict:  # type: ignore[no-untyped-def]
    res = s.post("/servers", {"config_json": CONFIG, "entry": "demo"})
    assert res.status_code == 201, res.text
    return res.json()["data"]


def make_investigation(s) -> dict:  # type: ignore[no-untyped-def]
    server = make_server(s)
    probe = s.post("/probes", {"server_id": server["id"], "tool": "get_status", "read_only_confirmed": True})
    assert probe.status_code == 201, probe.text
    inv = s.post("/investigations", {"probe_id": probe.json()["data"]["id"]})
    assert inv.status_code == 201, inv.text
    return inv.json()["data"]


def test_mutations_require_csrf(local) -> None:  # type: ignore[no-untyped-def]
    res = local.client.post("/api/v1/servers", json={"config_json": CONFIG, "entry": "demo"})
    assert res.status_code == 403
    assert res.json()["code"] == "csrf_failed"
    assert res.headers["content-type"].startswith("application/problem+json")


def test_foreign_origin_rejected(local) -> None:  # type: ignore[no-untyped-def]
    res = local.post("/servers", {"config_json": CONFIG, "entry": "demo"}, headers={"origin": "https://evil.example"})
    assert res.status_code == 403
    assert res.json()["code"] == "origin_rejected"


def test_import_never_executes_and_moves_secrets(local) -> None:  # type: ignore[no-untyped-def]
    ws = uuid.UUID(_workspace(local))
    with session_factory()() as db:
        before = db.query(Job).filter(Job.workspace_id == ws).count()
    server = make_server(local)
    rev = server["revision"]
    assert rev["config"]["env"]["API_TOKEN"] == "${secret:DEMO_API_TOKEN}"
    assert "canary-secret-value-123" not in json.dumps(server)
    with session_factory()() as db:
        assert db.query(Job).filter(Job.workspace_id == ws).count() == before


def _workspace(s) -> str:  # type: ignore[no-untyped-def]
    return s.get("/session").json()["data"]["workspace"]["id"]


def test_other_workspace_gets_404(client: TestClient, local) -> None:  # type: ignore[no-untyped-def]
    inv = make_investigation(local)
    with session_factory()() as db:
        other = Workspace(mode="guest", name="other")
        db.add(other)
        db.flush()
        raw, row = create_session(db, other, "guest", __import__("datetime").timedelta(hours=1))
        db.commit()
    stranger = TestClient(client.app, base_url="http://127.0.0.1:8000")
    stranger.cookies.set(COOKIE, raw)
    for path in (f"/api/v1/investigations/{inv['id']}", f"/api/v1/investigations/{inv['id']}/traces"):
        assert stranger.get(path).status_code == 404


def test_approval_bound_to_exact_scope(local) -> None:  # type: ignore[no-untyped-def]
    inv = make_investigation(local)
    bad = local.post(f"/investigations/{inv['id']}/approvals", {
        "type": "baseline", "scope_hash": "0" * 64, "expected_version": inv["version"], "decision": "approved"})
    assert bad.status_code == 403
    assert bad.json()["code"] == "approval_scope_mismatch"
    stale = local.post(f"/investigations/{inv['id']}/approvals", {
        "type": "baseline", "scope_hash": inv["scope_hash"], "expected_version": inv["version"] + 5,
        "decision": "approved"})
    assert stale.status_code == 409


def test_start_requires_approval_and_consumes_it_once(local) -> None:  # type: ignore[no-untyped-def]
    inv = make_investigation(local)
    missing = local.post(f"/investigations/{inv['id']}/start", {"approval_id": str(uuid.uuid4())})
    assert missing.status_code == 404
    appr = local.post(f"/investigations/{inv['id']}/approvals", {
        "type": "baseline", "scope_hash": inv["scope_hash"], "expected_version": inv["version"],
        "decision": "approved"}).json()["data"]
    first = local.post(f"/investigations/{inv['id']}/start", {"approval_id": appr["id"]})
    assert first.status_code == 202
    again = local.post(f"/investigations/{inv['id']}/start", {"approval_id": appr["id"]})
    assert again.status_code == 409
    cancel = local.post(f"/investigations/{inv['id']}/cancel")
    assert cancel.status_code == 202


def test_pairing_token_is_single_use(local) -> None:  # type: ignore[no-untyped-def]
    tok = local.post("/runners/pairing-tokens", {"purpose": "runner"}).json()["data"]["pairing_token"]
    body = {"pairing_token": tok, "name": "t", "platform": "test"}
    assert local.client.post("/api/v1/runners/pair", json=body).status_code == 200
    assert local.client.post("/api/v1/runners/pair", json=body).status_code == 401


def test_runner_cannot_claim_without_credential(client: TestClient) -> None:
    assert client.post("/api/v1/runner/jobs/claim").status_code == 401
    res = client.post("/api/v1/runner/jobs/claim", headers={"Authorization": "Bearer wtr_forged"})
    assert res.status_code == 401


def test_crew_can_propose_but_not_approve(local) -> None:  # type: ignore[no-untyped-def]
    inv = make_investigation(local)
    tok = local.post("/runners/pairing-tokens", {"purpose": "crew"}).json()["data"]["pairing_token"]
    cred = local.client.post("/api/v1/crew/pair", json={"pairing_token": tok, "name": "crew"}).json()["data"]
    crew = {"Authorization": f"Bearer {cred['credential']}"}
    assert local.client.get(f"/api/v1/crew/investigations/{inv['id']}", headers=crew).status_code == 200
    exp = local.client.post(f"/api/v1/crew/investigations/{inv['id']}/experiments", headers=crew,
                            json={"mutation_ids": ["timeout"], "rationale": "test"})
    assert exp.status_code == 403
    assert exp.json()["code"] == "approval_missing"
    # The Crew credential is not a browser session and cannot reach approval routes.
    appr = local.client.post(f"/api/v1/investigations/{inv['id']}/approvals", headers=crew, json={
        "type": "baseline", "scope_hash": inv["scope_hash"], "expected_version": 1, "decision": "approved"})
    assert appr.status_code in (401, 403)


def test_hosted_only_and_local_only_routes(client: TestClient) -> None:
    assert client.post("/api/v1/sessions/guest").status_code == 403


def test_problem_details_on_validation(local) -> None:  # type: ignore[no-untyped-def]
    res = local.post("/probes", {"server_id": "not-a-uuid"})
    assert res.status_code == 422
    body = res.json()
    assert body["code"] == "validation_failed" and body["field_errors"]


def test_shared_runs_are_opt_in(client: TestClient, local) -> None:  # type: ignore[no-untyped-def]
    inv = make_investigation(local)
    anon = TestClient(client.app, base_url="http://127.0.0.1:8000")
    assert anon.get(f"/api/v1/public/runs/{inv['id']}").status_code == 404
    early = local.post(f"/investigations/{inv['id']}/publish")
    assert early.status_code == 409, "an unfinished run cannot be shared"
    local.post(f"/investigations/{inv['id']}/approvals", {
        "type": "baseline", "scope_hash": inv["scope_hash"], "expected_version": inv["version"],
        "decision": "rejected"})
    assert local.post(f"/investigations/{inv['id']}/publish").status_code == 200
    shared = anon.get(f"/api/v1/public/runs/{inv['id']}")
    assert shared.status_code == 200
    body = shared.json()["data"]
    assert body["config"] is None, "local runs never expose their configuration"
    assert "canary-secret-value-123" not in shared.text
    assert local.client.delete(f"/api/v1/investigations/{inv['id']}/publish",
                               headers={"x-csrf-token": local.csrf}).status_code == 200
    assert anon.get(f"/api/v1/public/runs/{inv['id']}").status_code == 404
