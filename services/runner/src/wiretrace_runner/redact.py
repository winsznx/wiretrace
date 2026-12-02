"""Redaction applied at the capture boundary, before anything is persisted or exported.

Generic secret detection is never complete. This module removes what it can identify
(sensitive keys, known secret values and their common encodings, URL credentials,
recognizable token formats) and reports counts so the UI can show what changed.
"""

from __future__ import annotations

import base64
import re
import urllib.parse
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

REDACTED = "[REDACTED]"

SENSITIVE_WORDS = frozenset({
    "password", "passwd", "pwd", "secret", "token", "apikey", "authorization", "auth", "cookie", "credential",
    "credentials", "bearer", "signature", "passphrase", "privatekey",
})
SENSITIVE_PAIRS = frozenset({
    ("api", "key"), ("private", "key"), ("access", "key"), ("client", "secret"), ("session", "token"),
    ("refresh", "token"), ("access", "token"), ("secret", "key"), ("set", "cookie"),
})
_WORD_SPLIT = re.compile(r"[^A-Za-z0-9]+|(?<=[a-z0-9])(?=[A-Z])")


def _words(key: str) -> list[str]:
    return [w.lower() for w in _WORD_SPLIT.split(key) if w]


def sensitive_key(key: str) -> bool:
    """Whole-word match: `GITHUB_TOKEN`, `apiKey`, `X-Auth-Token` are sensitive; `sessionId`, `tokens` are not."""
    words = _words(key)
    if any(w in SENSITIVE_WORDS for w in words):
        return True
    return any((a, b) in SENSITIVE_PAIRS for a, b in zip(words, words[1:], strict=False))


TOKEN_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"xox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]{12,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)

URL_USERINFO = re.compile(r"(?P<scheme>[a-zA-Z][a-zA-Z0-9+.-]*://)(?P<userinfo>[^/@\s]+)@")
QUERY_SECRET = re.compile(
    r"(?P<key>[?&](?:access_token|token|api_key|apikey|key|sig|signature|code|secret)=)(?P<val>[^&#\s]+)",
    re.IGNORECASE,
)

MAX_DEPTH = 64


@dataclass
class RedactionReport:
    keys: int = 0
    values: int = 0
    patterns: int = 0
    urls: int = 0
    paths: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return self.keys + self.values + self.patterns + self.urls

    def merge(self, other: RedactionReport) -> None:
        self.keys += other.keys
        self.values += other.values
        self.patterns += other.patterns
        self.urls += other.urls
        self.paths.extend(other.paths)

    def as_dict(self) -> dict[str, Any]:
        return {
            "keys": self.keys,
            "values": self.values,
            "patterns": self.patterns,
            "urls": self.urls,
            "total": self.total,
            "paths": self.paths[:200],
        }


def _encodings(secret: str) -> set[str]:
    variants = {secret}
    raw = secret.encode("utf-8")
    variants.add(base64.b64encode(raw).decode("ascii"))
    variants.add(base64.urlsafe_b64encode(raw).decode("ascii").rstrip("="))
    variants.add(urllib.parse.quote(secret, safe=""))
    variants.add(raw.hex())
    return {v for v in variants if len(v) >= 6}


class Redactor:
    """Stateless with respect to inputs; holds the known secret values for one run."""

    def __init__(self, known_secrets: Iterable[str] = ()) -> None:
        secrets = sorted({s for s in known_secrets if s and len(s) >= 4}, key=len, reverse=True)
        variants: set[str] = set()
        for secret in secrets:
            variants |= _encodings(secret)
            variants.add(secret)
        self._known = sorted(variants, key=len, reverse=True)

    def text(self, value: str, report: RedactionReport | None = None, path: str = "$") -> str:
        report = report if report is not None else RedactionReport()
        out = value
        for secret in self._known:
            if secret in out:
                out = out.replace(secret, REDACTED)
                report.values += 1
                report.paths.append(path)
        for pattern in TOKEN_PATTERNS:
            out, n = pattern.subn(REDACTED, out)
            if n:
                report.patterns += n
                report.paths.append(path)
        out, n = URL_USERINFO.subn(lambda m: f"{m.group('scheme')}{REDACTED}@", out)
        if n:
            report.urls += n
            report.paths.append(path)
        out, n = QUERY_SECRET.subn(lambda m: f"{m.group('key')}{REDACTED}", out)
        if n:
            report.urls += n
            report.paths.append(path)
        return out

    def value(self, value: Any, report: RedactionReport | None = None, path: str = "$", depth: int = 0) -> Any:
        report = report if report is not None else RedactionReport()
        if depth > MAX_DEPTH:
            report.values += 1
            report.paths.append(path)
            return REDACTED
        if isinstance(value, str):
            return self.text(value, report, path)
        if isinstance(value, dict):
            result: dict[str, Any] = {}
            for key, item in value.items():
                child = f"{path}.{key}"
                safe_key = self.text(str(key), report, child)
                if sensitive_key(str(key)) and isinstance(item, (str, int, float)) and item != "":
                    result[safe_key] = REDACTED
                    report.keys += 1
                    report.paths.append(child)
                else:
                    result[safe_key] = self.value(item, report, child, depth + 1)
            return result
        if isinstance(value, (list, tuple)):
            return [self.value(item, report, f"{path}[{i}]", depth + 1) for i, item in enumerate(value)]
        return value

    def contains_secret(self, text: str) -> bool:
        if any(secret in text for secret in self._known):
            return True
        return any(pattern.search(text) for pattern in TOKEN_PATTERNS)


def is_sensitive_env_key(key: str) -> bool:
    return sensitive_key(key)
