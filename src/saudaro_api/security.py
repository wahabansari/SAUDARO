"""Password rule, breach check and field encryption."""

import base64
import hashlib
import hmac
import os
from typing import Protocol

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from saudaro_api.logging import get_logger

log = get_logger(__name__)

PASSWORD_MIN = 12
PASSWORD_MAX = 128


class BreachChecker(Protocol):
    async def is_breached(self, password: str) -> bool: ...


class HibpBreachChecker:
    """Have I Been Pwned range query: only the first 5 hex characters of the SHA-1 leave this server."""

    def __init__(self, client: httpx.AsyncClient, base_url: str) -> None:
        self._client = client
        self._base_url = base_url.rstrip("/")

    async def is_breached(self, password: str) -> bool:
        digest = hashlib.sha1(password.encode(), usedforsecurity=False).hexdigest().upper()
        prefix, suffix = digest[:5], digest[5:]
        try:
            response = await self._client.get(
                f"{self._base_url}/{prefix}", headers={"Add-Padding": "true"}, timeout=3.0
            )
            response.raise_for_status()
        except httpx.HTTPError:
            # The service being down must not block sign-ups; length rules still apply.
            log.warning("breach_check_unavailable")
            return False
        for line in response.text.splitlines():
            candidate, _, count = line.partition(":")
            if candidate.strip() == suffix and count.strip() not in {"", "0"}:
                return True
        return False


class NoBreachChecker:
    """Used when the breach check is switched off (tests, offline development)."""

    async def is_breached(self, password: str) -> bool:
        return False


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class FieldCrypto:
    """AES-256-GCM with versioned keys. Format: 1 byte key version, 12 byte nonce, ciphertext+tag.

    Keys come from FIELD_ENC_KEYS as "1:<base64 32 bytes>,2:<...>"; the highest version encrypts, any listed
    version still decrypts, so a key can be rotated without losing old data.
    """

    def __init__(self, spec: str) -> None:
        self._keys: dict[int, bytes] = {}
        for item in spec.split(","):
            version, _, encoded = item.strip().partition(":")
            key = base64.b64decode(encoded)
            if len(key) != 32 or not version.isdigit() or not 0 < int(version) < 256:
                raise ValueError("FIELD_ENC_KEYS must look like '1:<base64 of 32 bytes>'")
            self._keys[int(version)] = key
        self._current = max(self._keys)

    def encrypt(self, plain: str, *, context: str) -> bytes:
        nonce = os.urandom(12)
        body = AESGCM(self._keys[self._current]).encrypt(nonce, plain.encode(), context.encode())
        return bytes([self._current]) + nonce + body

    def decrypt(self, blob: bytes, *, context: str) -> str:
        data = bytes(blob)
        key = self._keys[data[0]]
        return AESGCM(key).decrypt(data[1:13], data[13:], context.encode()).decode()


def last4(value: str) -> str:
    compact = "".join(ch for ch in value if ch.isalnum())
    return compact[-4:]


def mask(last_four: str | None) -> str | None:
    return None if not last_four else "••••" + last_four


def keyed_hash(secret: bytes, *parts: str) -> str:
    """HMAC-SHA256 of the parts: the same input gives the same answer, but nobody can work back from it."""
    return hmac.new(secret, "\x1f".join(parts).encode(), hashlib.sha256).hexdigest()
