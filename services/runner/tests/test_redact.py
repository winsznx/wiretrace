"""Redaction removes known secrets from arbitrary nested structures."""

from __future__ import annotations

import base64
import json

from hypothesis import given, settings
from hypothesis import strategies as st
from wiretrace_runner.redact import REDACTED, Redactor

CANARY = "wt-canary-7f3a9c1e5b2d"

json_leaf = st.one_of(st.none(), st.booleans(), st.integers(), st.text(max_size=12))


def nested_with_canary() -> st.SearchStrategy[object]:
    canary_text = st.builds(lambda a, b: f"{a}{CANARY}{b}", st.text(max_size=6), st.text(max_size=6))
    leaf = st.one_of(json_leaf, canary_text)
    return st.recursive(leaf, lambda children: st.one_of(
        st.lists(children, max_size=4),
        st.dictionaries(st.text(min_size=1, max_size=8), children, max_size=4),
    ), max_leaves=20)


@settings(max_examples=300, deadline=None, derandomize=True)
@given(value=nested_with_canary())
def test_known_secret_never_survives(value: object) -> None:
    redactor = Redactor([CANARY])
    out = redactor.value(value)
    assert CANARY not in json.dumps(out, ensure_ascii=False)


def test_encoded_variants_are_redacted() -> None:
    redactor = Redactor([CANARY])
    encoded = base64.b64encode(CANARY.encode()).decode()
    assert encoded not in redactor.text(f"Authorization: Basic {encoded}")


def test_sensitive_keys_url_credentials_and_tokens() -> None:
    redactor = Redactor()
    out = redactor.value({
        "headers": {"Authorization": "Bearer abcdefghijklmnop", "accept": "json"},
        "url": "https://user:pass@example.com/mcp?token=abc123&x=1",
        "note": "key ghp_" + "a" * 36,
        "env": {"GITHUB_TOKEN": "x" * 10, "LOG_LEVEL": "debug"},
    })
    assert out["headers"]["Authorization"] == REDACTED
    assert out["headers"]["accept"] == "json"
    assert "user:pass" not in out["url"] and "abc123" not in out["url"]
    assert "ghp_" not in out["note"]
    assert out["env"]["GITHUB_TOKEN"] == REDACTED
    assert out["env"]["LOG_LEVEL"] == "debug"


def test_key_matching_is_whole_word() -> None:
    from wiretrace_runner.redact import sensitive_key

    for key in ("GITHUB_TOKEN", "apiKey", "api_key", "X-Auth-Token", "Authorization", "client_secret", "password",
                "AWS_SECRET_ACCESS_KEY", "Set-Cookie"):
        assert sensitive_key(key), key
    for key in ("sessionId", "sessionUpdate", "tokens", "LOG_LEVEL", "author", "keyboard"):
        assert not sensitive_key(key), key
