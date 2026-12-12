"""RFC 6238, six digits and a 30-second window for managed accounts."""

import base64
import hmac


def code(secret: str, counter: int) -> str:
    raw = secret.strip().upper().rstrip("=")
    key = base64.b32decode(raw + "=" * (-len(raw) % 8))
    if len(key) < 20:
        raise ValueError("Invalid TOTP configuration")
    digest = hmac.digest(key, counter.to_bytes(8, "big"), "sha1")
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start : start + 4], 'big') & 0x7FFFFFFF) % 1000000:06d}"
