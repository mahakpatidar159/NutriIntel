"""
Password hashing and access-token encode/decode for Phase 7
(Authentication and User Management).

Deliberately stdlib-only (`hashlib`/`hmac`/`base64`/`json`/`secrets`/
`time`) rather than adding `passlib`/`python-jose`/`PyJWT` as new
project dependencies. This is a documented choice, not an oversight:
this sandbox has no network access and `pip install` fails for every
package not already present (confirmed again this phase — see
HANDOFF.md §8), so any new dependency added to `pyproject.toml` would
be entirely unverified here. The stdlib primitives below need nothing
new installed, and — unlike the FastAPI/SQLAlchemy layers built on
top of them — could actually be executed and checked in this sandbox
(see `tests/test_security.py` and this phase's HANDOFF entry for
which parts of Phase 7 are genuinely runtime-verified vs. static
only).

  - Password hashing: PBKDF2-HMAC-SHA256 (`hashlib.pbkdf2_hmac`), the
    same primitive Django uses by default, with a random per-password
    salt (`secrets.token_bytes`) and a configurable iteration count.
    The encoded form is `pbkdf2_sha256$<iterations>$<salt_b64>$<hash_b64>`
    so the iteration count travels with the hash — a future increase
    to `Settings.PASSWORD_HASH_ITERATIONS` never breaks verification
    of hashes written under the old count.
  - Access tokens: a minimal HS256 JWT encoder/decoder. Standard
    base64url-encoded header/payload, HMAC-SHA256 signature checked
    with `hmac.compare_digest` (constant-time, to avoid a timing
    side-channel on signature comparison), `exp` claim checked on
    decode. This *is* the HS256 JWT spec, implemented directly rather
    than through a library wrapper — no custom/non-standard crypto
    scheme is invented here.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any


class InvalidTokenError(Exception):
    pass


def hash_password(password: str, *, iterations: int) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return (
        f"pbkdf2_sha256${iterations}"
        f"${base64.urlsafe_b64encode(salt).decode('ascii')}"
        f"${base64.urlsafe_b64encode(derived).decode('ascii')}"
    )


def verify_password(password: str, password_hash: str) -> bool:
    """Returns False (never raises) for any malformed/unrecognized
    hash — a corrupt stored hash should fail closed, not 500."""
    try:
        algorithm, iterations_str, salt_b64, hash_b64 = password_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iterations_str)
        salt = base64.urlsafe_b64decode(salt_b64)
        expected = base64.urlsafe_b64decode(hash_b64)
    except (ValueError, TypeError):
        return False

    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def encode_token(payload: dict[str, Any], secret_key: str, *, algorithm: str = "HS256") -> str:
    if algorithm != "HS256":
        raise ValueError("only HS256 is supported")

    header = {"alg": algorithm, "typ": "JWT"}
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"


def decode_token(token: str, secret_key: str, *, algorithm: str = "HS256") -> dict[str, Any]:
    if algorithm != "HS256":
        raise ValueError("only HS256 is supported")

    parts = token.split(".")
    if len(parts) != 3:
        raise InvalidTokenError("malformed token")
    header_b64, payload_b64, signature_b64 = parts

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_signature = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    try:
        actual_signature = _b64url_decode(signature_b64)
    except Exception as exc:
        raise InvalidTokenError("malformed signature") from exc

    if not hmac.compare_digest(expected_signature, actual_signature):
        raise InvalidTokenError("signature verification failed")

    try:
        payload = json.loads(_b64url_decode(payload_b64))
    except Exception as exc:
        raise InvalidTokenError("malformed payload") from exc

    exp = payload.get("exp")
    if exp is not None and time.time() > exp:
        raise InvalidTokenError("token expired")

    return payload
