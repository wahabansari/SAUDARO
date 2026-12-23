"""RFC 6238 one-time codes (SHA-1, 6 digits, 30 seconds). Supabase checks the real ones; this is for the in-memory
test double and for tests that need to produce a valid code. Nothing here is used to accept a login."""

import base64
import hashlib
import hmac
import struct
import time

STEP = 30
DIGITS = 6


def code_at(secret_b32: str, moment: float | None = None) -> str:
    key = base64.b32decode(secret_b32.upper() + "=" * (-len(secret_b32) % 8))
    counter = int((time.time() if moment is None else moment) // STEP)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 10**DIGITS
    return f"{value:0{DIGITS}d}"


def verify(secret_b32: str, code: str, *, moment: float | None = None, window: int = 1) -> bool:
    now = time.time() if moment is None else moment
    return any(hmac.compare_digest(code_at(secret_b32, now + d * STEP), code) for d in range(-window, window + 1))
