"""Parse Kiro-style mcp.json into normalized server entries. Parsing never executes anything."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from .contracts import SECRET_REF, ServerConfig
from .redact import is_sensitive_env_key

MAX_IMPORT_BYTES = 256 * 1024
MAX_ENTRIES = 50
ENV_REF = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_]*)\}$")

KNOWN_FIELDS = {"command", "args", "env", "url", "headers", "timeout", "timeoutMs", "disabled", "autoApprove",
                "disabledTools", "type", "cwd"}
UNSUPPORTED_REPORTED = {"oauth", "oauthScopes", "requestTimeout"}


@dataclass
class ImportEntry:
    name: str
    config: ServerConfig | None
    errors: list[dict[str, str]] = field(default_factory=list)
    unsupported_fields: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    extracted_secrets: dict[str, str] = field(default_factory=dict, repr=False)

    def public(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "valid": self.config is not None,
            "config": self.config.model_dump(mode="json") if self.config else None,
            "errors": self.errors,
            "unsupported_fields": self.unsupported_fields,
            "warnings": self.warnings,
            "secret_refs": self.config.secret_refs() if self.config else [],
        }


@dataclass
class ParsedImport:
    entries: list[ImportEntry]
    errors: list[dict[str, str]]


def _secret_name(server: str, key: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", f"{server}_{key}").upper()


def parse_entry(name: str, raw: Any) -> ImportEntry:
    entry = ImportEntry(name=name, config=None)
    if not isinstance(raw, dict):
        entry.errors.append({"path": f"mcpServers.{name}", "message": "server entry must be an object"})
        return entry
    data: dict[str, Any] = {"name": name}
    transport = raw.get("type")
    if transport not in (None, "stdio", "http", "streamable-http"):
        entry.errors.append({"path": f"mcpServers.{name}.type", "message": f"unsupported transport {transport!r}"})
        return entry
    data["transport"] = "http" if (transport in ("http", "streamable-http") or "url" in raw) else "stdio"
    for src, dst in (("command", "command"), ("url", "url"), ("cwd", "cwd"), ("disabled", "disabled")):
        if src in raw:
            data[dst] = raw[src]
    if "args" in raw:
        data["args"] = [str(a) for a in raw["args"]] if isinstance(raw["args"], list) else raw["args"]
    timeout = raw.get("timeout", raw.get("timeoutMs"))
    if timeout is not None:
        data["timeout"] = timeout
    if "timeout" in raw and "timeoutMs" in raw:
        entry.warnings.append("both timeout and timeoutMs are set; Kiro uses timeout")
    data["auto_approve"] = raw.get("autoApprove", [])
    data["disabled_tools"] = raw.get("disabledTools", [])

    env: dict[str, str] = {}
    for key, value in (raw.get("env") or {}).items():
        value = str(value)
        ref = ENV_REF.match(value)
        if SECRET_REF.match(value):
            env[key] = value
        elif ref:
            env[key] = f"${{secret:{ref.group(1)}}}"
            entry.warnings.append(f"env {key} references ${{{ref.group(1)}}}; provide it as a local secret")
        elif is_sensitive_env_key(key) and value:
            secret = _secret_name(name, key)
            entry.extracted_secrets[secret] = value
            env[key] = f"${{secret:{secret}}}"
            entry.warnings.append(f"env {key} looked like a credential; its value was moved to the local secret store")
        else:
            env[key] = value
    data["env"] = env
    headers: dict[str, str] = {}
    for key, value in (raw.get("headers") or {}).items():
        value = str(value)
        if is_sensitive_env_key(key) and value and not SECRET_REF.match(value):
            secret = _secret_name(name, key)
            entry.extracted_secrets[secret] = value
            headers[key] = f"${{secret:{secret}}}"
        else:
            headers[key] = value
    data["headers"] = headers
    extras = {k: v for k, v in raw.items() if k not in KNOWN_FIELDS}
    data["extras"] = extras
    entry.unsupported_fields = sorted(k for k in extras if k in UNSUPPORTED_REPORTED or k not in KNOWN_FIELDS)
    if "cwd" in raw:
        entry.warnings.append("cwd is used by the reference client; Kiro's mcp.json documents no cwd field")
    try:
        entry.config = ServerConfig.model_validate(data)
    except ValidationError as exc:
        for err in exc.errors():
            loc = ".".join(str(p) for p in err["loc"])
            entry.errors.append({"path": f"mcpServers.{name}.{loc}" if loc else f"mcpServers.{name}",
                                 "message": err["msg"]})
    return entry


def parse_mcp_json(text: str) -> ParsedImport:
    if len(text.encode("utf-8")) > MAX_IMPORT_BYTES:
        return ParsedImport([], [{"path": "$", "message": "configuration exceeds 256 KiB"}])
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as exc:
        return ParsedImport([], [{"path": f"line {exc.lineno} column {exc.colno}", "message": exc.msg}])
    if not isinstance(doc, dict):
        return ParsedImport([], [{"path": "$", "message": "expected a JSON object"}])
    servers = doc.get("mcpServers", doc if all(isinstance(v, dict) for v in doc.values()) else None)
    if not isinstance(servers, dict) or not servers:
        return ParsedImport([], [{"path": "mcpServers", "message": "Choose an MCP server entry. None were found."}])
    if len(servers) > MAX_ENTRIES:
        return ParsedImport([], [{"path": "mcpServers", "message": f"more than {MAX_ENTRIES} server entries"}])
    return ParsedImport([parse_entry(str(n), r) for n, r in servers.items()], [])
