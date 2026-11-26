"""
Tests for app.core.security (Phase 7).

Unlike every other test module in this project, these functions are
stdlib-only (no sqlalchemy/pydantic/fastapi import anywhere in the
call graph) — they were actually executed directly in this sandbox
before this file was written (see HANDOFF.md's Phase 7 entry for the
transcript), not just statically reviewed. This file exists so the
same checks run under `pytest` once a real environment is available,
and to pin the exact behaviors that were manually verified.
"""
import time

import pytest

from app.core.security import (
    InvalidTokenError,
    decode_token,
    encode_token,
    hash_password,
    verify_password,
)


# --- hash_password / verify_password ---

def test_verify_password_accepts_the_correct_password():
    hashed = hash_password("correct horse battery staple", iterations=10_000)
    assert verify_password("correct horse battery staple", hashed) is True


def test_verify_password_rejects_the_wrong_password():
    hashed = hash_password("correct horse battery staple", iterations=10_000)
    assert verify_password("wrong password", hashed) is False


def test_hash_password_uses_a_random_salt_so_two_hashes_of_the_same_password_differ():
    first = hash_password("same password", iterations=10_000)
    second = hash_password("same password", iterations=10_000)
    assert first != second
    assert verify_password("same password", first) is True
    assert verify_password("same password", second) is True


def test_hash_password_encodes_the_iteration_count_so_it_travels_with_the_hash():
    hashed = hash_password("some password", iterations=12_345)
    algorithm, iterations, _salt, _hash = hashed.split("$")
    assert algorithm == "pbkdf2_sha256"
    assert iterations == "12345"


def test_verify_password_fails_closed_on_a_malformed_stored_hash():
    assert verify_password("anything", "not-a-valid-hash-at-all") is False
    assert verify_password("anything", "pbkdf2_sha256$notanumber$abc$def") is False
    assert verify_password("anything", "bcrypt$12$abc$def") is False  # wrong algorithm tag


# --- encode_token / decode_token ---

def test_decode_token_recovers_the_original_payload():
    now = int(time.time())
    token = encode_token({"sub": "user-123", "iat": now, "exp": now + 60}, "secret")
    payload = decode_token(token, "secret")
    assert payload["sub"] == "user-123"


def test_decode_token_rejects_a_tampered_payload_segment():
    now = int(time.time())
    token = encode_token({"sub": "user-123", "exp": now + 60}, "secret")
    header_b64, payload_b64, signature_b64 = token.split(".")
    tampered = f"{header_b64}.{payload_b64}x.{signature_b64}"
    with pytest.raises(InvalidTokenError):
        decode_token(tampered, "secret")


def test_decode_token_rejects_the_wrong_secret_key():
    now = int(time.time())
    token = encode_token({"sub": "user-123", "exp": now + 60}, "right-secret")
    with pytest.raises(InvalidTokenError):
        decode_token(token, "wrong-secret")


def test_decode_token_rejects_an_expired_token():
    expired = encode_token({"sub": "user-123", "exp": int(time.time()) - 10}, "secret")
    with pytest.raises(InvalidTokenError):
        decode_token(expired, "secret")


def test_decode_token_accepts_a_token_with_no_exp_claim():
    # exp is optional by design (e.g. a caller might issue non-expiring
    # service tokens some day) — only checked "if present".
    token = encode_token({"sub": "user-123"}, "secret")
    payload = decode_token(token, "secret")
    assert payload["sub"] == "user-123"


def test_decode_token_rejects_a_malformed_token_with_wrong_segment_count():
    with pytest.raises(InvalidTokenError):
        decode_token("not-a-jwt", "secret")
    with pytest.raises(InvalidTokenError):
        decode_token("only.two-segments", "secret")


def test_encode_token_rejects_unsupported_algorithms():
    with pytest.raises(ValueError):
        encode_token({"sub": "x"}, "secret", algorithm="RS256")


def test_decode_token_rejects_unsupported_algorithms():
    token = encode_token({"sub": "x"}, "secret")
    with pytest.raises(ValueError):
        decode_token(token, "secret", algorithm="RS256")
