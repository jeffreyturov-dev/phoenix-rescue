from __future__ import annotations

import pytest

from phoenix_rescue.redaction import MAX_ERROR_CHARS, redact_json, redact_text

SYNTHETIC_SECRET = "SYNTHETIC_INVALID_VALUE_123456"  # pragma: allowlist secret


@pytest.mark.parametrize(
    ("raw", "forbidden"),
    [
        ("api_key=SYNTHETIC_INVALID_VALUE_123456", SYNTHETIC_SECRET),  # pragma: allowlist secret
        ("Authorization: Bearer abcdef1234567890", "abcdef1234567890"),  # pragma: allowlist secret
        (
            "ghp_SYNTHETICVALUE1234567890",  # pragma: allowlist secret
            "ghp_SYNTHETICVALUE1234567890",  # pragma: allowlist secret
        ),  # pragma: allowlist secret
        ("sk-SYNTHETICVALUE1234567890", "sk-SYNTHETICVALUE1234567890"),  # pragma: allowlist secret
        ("rk_test_SYNTHETIC123456", "rk_test_SYNTHETIC123456"),  # pragma: allowlist secret
        (
            "eyJheader1.eyJpayload1.signature1",
            "eyJheader1.eyJpayload1.signature1",
        ),  # pragma: allowlist secret
        (
            "https://synthetic-user:synthetic-pass@example.invalid/path",  # noqa: E501  # pragma: allowlist secret
            "synthetic-pass",
        ),  # pragma: allowlist secret
        (
            "-----BEGIN PRIVATE KEY-----\nsynthetic\n-----END PRIVATE KEY-----",  # noqa: E501  # pragma: allowlist secret
            "synthetic",
        ),
    ],
)
def test_common_secret_shapes_are_redacted(raw: str, forbidden: str) -> None:
    safe = redact_text(raw)
    assert forbidden not in safe
    assert "[REDACTED]" in safe


def test_nested_json_values_and_keys_are_redacted() -> None:
    raw = {
        "message": "password=SYNTHETIC_INVALID_VALUE_123456",  # pragma: allowlist secret
        "nested": ["token=SYNTHETIC_INVALID_VALUE_123456"],  # pragma: allowlist secret
        "api_key=SYNTHETIC_INVALID_VALUE_123456": "value",  # pragma: allowlist secret
    }
    safe = redact_json(raw)
    serialized = str(safe)
    assert SYNTHETIC_SECRET not in serialized
    assert safe["nested"][0] == "token=[REDACTED]"


def test_non_string_json_values_keep_their_type() -> None:
    assert redact_json({"code": 401, "retry": False, "nothing": None}) == {
        "code": 401,
        "retry": False,
        "nothing": None,
    }


def test_error_text_is_bounded() -> None:
    assert len(redact_text("x" * (MAX_ERROR_CHARS + 100))) == MAX_ERROR_CHARS


def test_benign_error_is_not_modified() -> None:
    error = "Additional property 'legacy_body' is not allowed"
    assert redact_text(error) == error
