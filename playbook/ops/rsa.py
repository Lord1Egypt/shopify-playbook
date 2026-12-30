"""RSA signature (PKCS #1 v1.5, SHA-256) for Google's service account key, in plain Python: Windows has no openssl program.

Used only on this machine to sign one login request an hour, never for a remote caller who could time it.
"""

from __future__ import annotations

import base64
import hashlib
import re
import secrets

SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")       # RFC 8017, 9.2 note 1


def _items(der: bytes) -> list[tuple[int, bytes]]:
    """(tag, content) of the DER values that stand one after the other."""
    out, i = [], 0
    while i < len(der):
        tag, n, i = der[i], der[i + 1], i + 2
        if n & 0x80:
            k = n & 0x7F
            n, i = int.from_bytes(der[i:i + k], "big"), i + k
        if i + n > len(der):
            raise ValueError("the private key is cut off")
        out.append((tag, der[i:i + n]))
        i += n
    return out


def load(pem: str) -> tuple[int, int]:
    """(modulus, private exponent) of a key in either of the two usual PEM forms."""
    m = re.search(r"-----BEGIN (RSA )?PRIVATE KEY-----(.+?)-----END", pem, re.S)
    if not m:
        raise ValueError("no private key in PEM form")
    try:
        parts = _items(_items(base64.b64decode(re.sub(r"\s", "", m[2])))[0][1])
        if not m[1]:        # PKCS #8 wraps the RSA key into an octet string
            parts = _items(_items(parts[2][1])[0][1])
        return int.from_bytes(parts[1][1], "big"), int.from_bytes(parts[3][1], "big")
    except IndexError:
        raise ValueError("the private key is damaged") from None


def sign(pem: str, data: bytes) -> bytes:
    n, d = load(pem)
    size = (n.bit_length() + 7) // 8
    end = SHA256 + hashlib.sha256(data).digest()
    return pow(int.from_bytes(b"\x00\x01" + b"\xff" * (size - len(end) - 3) + b"\x00" + end, "big"), d, n).to_bytes(size, "big")


def _prime(bits: int) -> int:
    while True:
        p = secrets.randbits(bits) | (3 << (bits - 2)) | 1
        if p % 65537 != 1 and all(p % x for x in (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)) and pow(2, p - 1, p) == 1 and pow(3, p - 1, p) == 1:
            return p


def throwaway(bits: int = 1024) -> str:
    """A key for the practice store, where nobody checks the signature. Too weak for anything real."""
    def der(tag: int, body: bytes) -> bytes:
        n = len(body)
        return bytes([tag]) + (bytes([n]) if n < 128 else bytes([0x80 | (k := (n.bit_length() + 7) // 8)]) + n.to_bytes(k, "big")) + body
    p, q = _prime(bits // 2), _prime(bits // 2)
    d = pow(65537, -1, (p - 1) * (q - 1))
    body = der(0x30, b"".join(der(2, x.to_bytes(x.bit_length() // 8 + 1, "big")) for x in (0, p * q, 65537, d, p, q, d % (p - 1), d % (q - 1), pow(q, -1, p))))
    return "-----BEGIN RSA PRIVATE KEY-----\n" + base64.encodebytes(body).decode() + "-----END RSA PRIVATE KEY-----\n"
