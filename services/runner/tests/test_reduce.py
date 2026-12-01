"""Reducer invariants, including Hypothesis property tests."""

from __future__ import annotations

import anyio
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from wiretrace_runner.contracts import OracleOutcome, ServerConfig
from wiretrace_runner.reduce import apply_removal, extract_atoms, reduce_config

SETTINGS = settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow], derandomize=True)


def make_server(env_keys: list[str], timeout: bool = True, secret: bool = True) -> ServerConfig:
    env = {k: f"v-{k}" for k in env_keys}
    if secret:
        env["API_TOKEN"] = "${secret:API_TOKEN}"
    return ServerConfig(name="s", command="srv", args=["--a", "1"], env=env, timeout=3000 if timeout else None)


def oracle_requiring(required: set[str], unresolved: set[str] = frozenset()):  # type: ignore[assignment]
    async def oracle(candidate: ServerConfig, _key: str) -> OracleOutcome:
        present = {f"env:{k}" for k in candidate.env} | ({"timeout"} if candidate.timeout is not None else set())
        if present & unresolved and not required <= present:
            return OracleOutcome.UNRESOLVED
        return OracleOutcome.TARGET_FAIL if required <= present else OracleOutcome.PASS
    return oracle


def test_secret_env_is_never_an_atom() -> None:
    atoms = extract_atoms(make_server(["A", "B"]))
    assert "env:API_TOKEN" not in {a.id for a in atoms}
    assert {a.id for a in atoms} == {"env:A", "env:B", "timeout"}


def test_reduces_to_required_atom_and_proves_minimality() -> None:
    server = make_server(["A", "B", "C", "D", "E"])
    atoms = extract_atoms(server)
    result = anyio.run(reduce_config, server, atoms, oracle_requiring({"timeout"}), 50)
    assert result.final_atoms == ["timeout"]
    assert result.status == "1_minimal_for_declared_atoms"
    assert result.final_config.timeout == 3000
    assert result.final_config.env == {"API_TOKEN": "${secret:API_TOKEN}"}


def test_budget_exhaustion_is_reported() -> None:
    server = make_server([f"K{i}" for i in range(12)])
    atoms = extract_atoms(server)
    result = anyio.run(reduce_config, server, atoms, oracle_requiring({"timeout"}), 2)
    assert result.budget_exhausted
    assert result.status in ("reduced_not_proven_minimal", "not_reduced")
    assert result.tests_attempted <= 2


def test_unresolved_never_counts_as_preserving() -> None:
    server = make_server(["A", "B"])
    atoms = extract_atoms(server)

    async def always_unresolved(_c: ServerConfig, _k: str) -> OracleOutcome:
        return OracleOutcome.UNRESOLVED

    result = anyio.run(reduce_config, server, atoms, always_unresolved, 30)
    assert set(result.final_atoms) == {a.id for a in atoms}
    assert result.status != "1_minimal_for_declared_atoms"


@SETTINGS
@given(
    keys=st.lists(st.sampled_from([f"K{i}" for i in range(10)]), unique=True, max_size=8),
    required_idx=st.sets(st.integers(min_value=0, max_value=9), max_size=3),
    budget=st.integers(min_value=0, max_value=60),
)
def test_reduction_properties(keys: list[str], required_idx: set[int], budget: int) -> None:
    server = make_server(keys)
    atoms = extract_atoms(server)
    ids = [a.id for a in atoms]
    required = {ids[i] for i in required_idx if i < len(ids)}
    result = anyio.run(reduce_config, server, atoms, oracle_requiring(required), budget)
    # Output is a subset of the declared atoms, in original order.
    assert set(result.final_atoms) <= set(ids)
    assert result.final_atoms == [a for a in ids if a in result.final_atoms]
    # Required atoms are never removed, so the target failure is preserved.
    assert required <= set(result.final_atoms)
    # Credentials and the command survive every reduction.
    assert result.final_config.env.get("API_TOKEN") == "${secret:API_TOKEN}"
    assert result.final_config.command == server.command
    # Bounded termination.
    assert result.tests_attempted <= budget
    if result.status == "1_minimal_for_declared_atoms":
        assert set(result.final_atoms) == required


@SETTINGS
@given(keys=st.lists(st.sampled_from(["A", "B", "C", "D"]), unique=True), keep_mask=st.lists(st.booleans(), max_size=6))
def test_apply_removal_is_deterministic(keys: list[str], keep_mask: list[bool]) -> None:
    server = make_server(keys)
    atoms = extract_atoms(server)
    keep = {a.id for a, k in zip(atoms, keep_mask, strict=False) if k}
    first = apply_removal(server, atoms, keep)
    second = apply_removal(server, list(reversed(atoms)), keep)
    assert first.fingerprint() == second.fingerprint()
