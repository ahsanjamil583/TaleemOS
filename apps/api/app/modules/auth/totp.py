"""Pure-Python RFC 6238 TOTP and authenticated secret encryption at rest."""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote


def generate_totp_secret() -> str:
    """Return a 160-bit Base32 TOTP secret without padding."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def build_otpauth_uri(*, secret: str, account_name: str, issuer: str = "TaleemOS") -> str:
    label = f"{quote(issuer)}:{quote(account_name)}"
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"


def _hotp_value(secret: str, counter: int) -> str:
    try:
        padded = secret.strip().upper()
        padded += "=" * ((8 - len(padded) % 8) % 8)
        key = base64.b32decode(padded, casefold=True)
    except Exception:
        return ""
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{code_int % 1_000_000:06d}"


def verify_totp_code(
    secret: str,
    code: str,
    *,
    last_used_step: int | None = None,
    now_ts: float | None = None,
    valid_window: int = 1,
) -> tuple[bool, int | None]:
    """Verify a 6-digit RFC 6238 TOTP code with replay-window protection."""
    cleaned = code.strip()
    if len(cleaned) != 6 or not cleaned.isdigit():
        return False, None
    current_step = int((now_ts if now_ts is not None else time.time()) // 30)
    for delta in range(-valid_window, valid_window + 1):
        step = current_step + delta
        if step < 0:
            continue
        if last_used_step is not None and step <= last_used_step:
            continue
        if hmac.compare_digest(_hotp_value(secret, step), cleaned):
            return True, step
    return False, None


def _derive_enc_keys(app_secret_key: str) -> tuple[bytes, bytes]:
    enc_key = hashlib.sha256(f"totp-enc:{app_secret_key}".encode("utf-8")).digest()
    mac_key = hashlib.sha256(f"totp-mac:{app_secret_key}".encode("utf-8")).digest()
    return enc_key, mac_key


def encrypt_mfa_secret(plaintext_secret: str, app_secret_key: str) -> str:
    """Encrypt TOTP secret at rest using HMAC-authenticated SHA-256 CTR stream."""
    enc_key, mac_key = _derive_enc_keys(app_secret_key)
    nonce = secrets.token_bytes(16)
    plain = plaintext_secret.encode("utf-8")
    stream = bytearray()
    counter = 0
    while len(stream) < len(plain):
        block = hmac.new(enc_key, nonce + struct.pack(">I", counter), hashlib.sha256).digest()
        stream.extend(block)
        counter += 1
    ciphertext = bytes(a ^ b for a, b in zip(plain, stream[: len(plain)]))
    tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    return "enc1$" + base64.urlsafe_b64encode(nonce + ciphertext + tag).decode("ascii")


def decrypt_mfa_secret(stored_secret: str, app_secret_key: str) -> str | None:
    """Decrypt stored TOTP secret; supports legacy plaintext secrets during migration."""
    if not stored_secret:
        return None
    if not stored_secret.startswith("enc1$"):
        return stored_secret
    try:
        blob = base64.urlsafe_b64decode(stored_secret[5:].encode("ascii"))
        if len(blob) < 48:
            return None
        nonce, ciphertext, tag = blob[:16], blob[16:-32], blob[-32:]
        enc_key, mac_key = _derive_enc_keys(app_secret_key)
        expected_tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected_tag):
            return None
        stream = bytearray()
        counter = 0
        while len(stream) < len(ciphertext):
            block = hmac.new(enc_key, nonce + struct.pack(">I", counter), hashlib.sha256).digest()
            stream.extend(block)
            counter += 1
        return bytes(a ^ b for a, b in zip(ciphertext, stream[: len(ciphertext)])).decode("utf-8")
    except Exception:
        return None


def generate_recovery_codes(count: int = 8) -> list[str]:
    """Generate human-readable one-time MFA recovery codes."""
    return [f"{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}" for _ in range(count)]
