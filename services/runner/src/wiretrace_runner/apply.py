"""Apply and roll back a verified repair on a local mcp.json, safely.

Rules: the exact file and its SHA-256 were approved; symlinks are refused; the file is locked,
backed up next to itself, written to a temp file in the same directory, fsynced and renamed
atomically with its original permissions. Only the approved server entry changes; unknown fields
in that entry are preserved. Rollback restores the backup only when the file still holds exactly
what Wiretrace wrote, so concurrent edits are never overwritten.
"""

from __future__ import annotations

import fcntl
import json
import os
import stat
import tempfile
import time
from pathlib import Path
from typing import Any

from .canonical import sha256_bytes

MAX_CONFIG_BYTES = 256 * 1024


class ApplyRefused(Exception):
    pass


def _check_path(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise ApplyRefused("the approved path must be absolute")
    if path.name != "mcp.json" and path.suffix != ".json":
        raise ApplyRefused("only JSON MCP configuration files can be edited")
    if path.is_symlink() or any(p.is_symlink() for p in path.parents if p != Path(p.anchor)):
        raise ApplyRefused("symlinked paths are refused")
    if not path.is_file():
        raise ApplyRefused("the approved file does not exist")
    if path.stat().st_size > MAX_CONFIG_BYTES:
        raise ApplyRefused("the configuration file is too large")
    return path


def file_hash(path: str) -> str:
    return sha256_bytes(_check_path(path).read_bytes())


def _atomic_write(path: Path, data: bytes, mode: int) -> None:
    fd, tmp = tempfile.mkstemp(prefix=".wiretrace-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def apply_repair(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        path = _check_path(payload["file_path"])
    except ApplyRefused as exc:
        return {"ok": False, "apply_status": "refused", "message": str(exc), "file_path": payload["file_path"]}
    with path.open("rb+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        original = fh.read()
        current = sha256_bytes(original)
        if current != payload["expected_hash"]:
            return {"ok": False, "apply_status": "blocked_stale", "file_path": str(path), "current_hash": current,
                    "message": "The file changed since the repair was approved. Review the new contents and approve "
                               "again."}
        doc = json.loads(original)
        servers = doc.get("mcpServers")
        name = payload["server_name"]
        if not isinstance(servers, dict) or name not in servers:
            return {"ok": False, "apply_status": "refused", "file_path": str(path),
                    "message": f"server {name!r} is not in this file"}
        entry = dict(servers[name])
        for key in ("timeout", "args", "env", "autoApprove", "disabledTools"):
            if key in payload["entry"]:
                entry[key] = payload["entry"][key]
            elif key in entry and key in ("timeout",):
                entry.pop(key)
        servers[name] = entry
        new = (json.dumps(doc, indent=2) + "\n").encode()
        mode = stat.S_IMODE(path.stat().st_mode)
        backup = path.with_name(f".{path.name}.wiretrace-backup-{int(time.time())}")
        fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
        with os.fdopen(fd, "wb") as bf:
            bf.write(original)
            bf.flush()
            os.fsync(bf.fileno())
        _atomic_write(path, new, mode)
    return {"ok": True, "apply_status": "applied", "file_path": str(path), "backup_path": str(backup),
            "original_hash": current, "applied_hash": sha256_bytes(new),
            "message": "Repair applied. Rerun the approved probe to confirm it in your environment."}


def rollback_repair(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        path = _check_path(payload["file_path"])
        backup = Path(payload["backup_path"])
        if backup.is_symlink() or backup.parent != path.parent or not backup.is_file():
            raise ApplyRefused("backup file is missing or not next to the configuration")
    except ApplyRefused as exc:
        return {"ok": False, "apply_status": "rollback_refused", "message": str(exc)}
    with path.open("rb+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        current = sha256_bytes(fh.read())
        if current != payload["applied_hash"]:
            return {"ok": False, "apply_status": "applied", "file_path": str(path), "current_hash": current,
                    "message": "The file changed after the repair was applied. Wiretrace will not overwrite your "
                               "edits. Restore the backup manually if needed.", "backup_path": str(backup)}
        mode = stat.S_IMODE(path.stat().st_mode)
        _atomic_write(path, backup.read_bytes(), mode)
    return {"ok": True, "apply_status": "rolled_back", "file_path": str(path), "backup_path": str(backup),
            "restored_hash": sha256_bytes(path.read_bytes()), "applied_hash": payload["applied_hash"],
            "message": "Rolled back to the original configuration."}
