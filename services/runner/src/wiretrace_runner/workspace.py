"""Per-trial isolated workspaces and observer command construction."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from .contracts import SECRET_REF, ServerConfig, Side

# Environment keys a target process may inherit. Everything else is dropped so a trial never
# leaks the operator's shell environment into the server or into evidence.
BASE_ENV_ALLOWLIST = ("PATH", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "TZ")


class SecretResolutionError(Exception):
    def __init__(self, missing: list[str]) -> None:
        super().__init__(f"missing local secrets: {', '.join(missing)}")
        self.missing = missing


def resolve_env(env: dict[str, str], secrets: dict[str, str]) -> dict[str, str]:
    """Replace `${secret:NAME}` references with local secret values. Never persisted."""
    resolved: dict[str, str] = {}
    missing: list[str] = []
    for key, value in env.items():
        match = SECRET_REF.match(value)
        if match:
            name = match.group(1)
            if name not in secrets:
                missing.append(name)
                continue
            resolved[key] = secrets[name]
        else:
            resolved[key] = value
    if missing:
        raise SecretResolutionError(sorted(set(missing)))
    return resolved


def sanitized_base_env() -> dict[str, str]:
    return {k: os.environ[k] for k in BASE_ENV_ALLOWLIST if k in os.environ}


@dataclass
class TrialWorkspace:
    trial_id: str
    side: Side
    root: Path
    observer_log: Path

    @classmethod
    def create(cls, side: Side, base_dir: Path | None = None) -> TrialWorkspace:
        trial_id = str(uuid.uuid4())
        root = Path(tempfile.mkdtemp(prefix=f"wiretrace-{side}-", dir=base_dir))
        os.chmod(root, 0o700)
        return cls(trial_id=trial_id, side=side, root=root, observer_log=root / "observer.jsonl")

    def observer_argv(self, server: ServerConfig, cwd: str | None) -> list[str]:
        """argv that launches the observer, which launches the real server command."""
        assert server.command is not None
        argv = [
            sys.executable,
            "-m",
            "wiretrace_runner.observer",
            "--log",
            str(self.observer_log),
            "--side",
            self.side,
            "--trial",
            self.trial_id,
        ]
        if cwd:
            argv += ["--cwd", cwd]
        argv += ["--", server.command, *server.args]
        return argv

    def write_kiro_config(self, server: ServerConfig, resolved_env: dict[str, str]) -> Path:
        """Write `.kiro/settings/mcp.json` containing only the approved server, wrapped by the observer.

        Kiro's documented mcp.json has no `cwd` field, so the observer is not told a cwd here:
        the server starts wherever Kiro launches it. The difference is recorded, not hidden.
        """
        entry = server.to_kiro_entry()
        argv = self.observer_argv(server, cwd=None)
        entry["command"] = argv[0]
        entry["args"] = argv[1:]
        if resolved_env:
            entry["env"] = resolved_env
        else:
            entry.pop("env", None)
        settings = self.root / ".kiro" / "settings"
        settings.mkdir(parents=True, exist_ok=True)
        path = settings / "mcp.json"
        path.write_text(json.dumps({"mcpServers": {server.name: entry}}, indent=2), encoding="utf-8")
        os.chmod(path, 0o600)
        return path

    def read_observer_log(self) -> list[dict[str, object]]:
        if not self.observer_log.exists():
            return []
        records: list[dict[str, object]] = []
        with self.observer_log.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    records.append({"kind": "log_corrupt", "raw_excerpt": line[:512]})
        return records

    def cleanup(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)
