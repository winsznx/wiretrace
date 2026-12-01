"""Local secret store. Values stay on the runner host and are injected only into trial processes.

Sources, later wins:
1. `~/.wiretrace/secrets.json` (mode 0600), a flat {"NAME": "value"} object
2. environment variables `WIRETRACE_SECRET_<NAME>`
"""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

PREFIX = "WIRETRACE_SECRET_"


def store_path() -> Path:
    return Path(os.environ.get("WIRETRACE_HOME", Path.home() / ".wiretrace")) / "secrets.json"


def load_local_secrets() -> dict[str, str]:
    secrets: dict[str, str] = {}
    path = store_path()
    if path.is_file():
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode & 0o077:
            raise PermissionError(f"{path} must not be readable by group or others (chmod 600)")
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            secrets.update({str(k): str(v) for k, v in data.items()})
    for key, value in os.environ.items():
        if key.startswith(PREFIX) and len(key) > len(PREFIX):
            secrets[key[len(PREFIX):]] = value
    return secrets


def save_local_secrets(updates: dict[str, str]) -> list[str]:
    """Merge values into the local store with 0600 permissions. Returns the stored names."""
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    current: dict[str, str] = {}
    if path.is_file():
        current = json.loads(path.read_text(encoding="utf-8"))
    current.update(updates)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(current, fh, indent=2, sort_keys=True)
    os.replace(tmp, path)
    return sorted(updates)


def known_names() -> list[str]:
    return sorted(load_local_secrets())
