"""Canonical JSON encoding and hashing.

Every hash Wiretrace stores or compares is computed here, so that the same logical
configuration or probe always produces the same digest regardless of key order.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

SCHEMA_VERSION = "wiretrace.v1"


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def content_hash(value: Any) -> str:
    """Versioned digest of a JSON-compatible value."""
    return sha256_text(canonical_json({"schema": SCHEMA_VERSION, "value": value}))
