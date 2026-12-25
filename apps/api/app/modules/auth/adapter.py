"""Identity adapter boundary.

LocalTestIdentityAdapter is for local development and automated testing only.
Production deployments must replace password hashing with Argon2id (e.g. argon2-cffi)
or delegate authentication to a maintained identity provider, and replace the test
MFA check with TOTP/WebAuthn.
"""

import hashlib
import hmac
import secrets
from typing import Protocol


from app.modules.auth.totp import decrypt_mfa_secret, verify_totp_code


class IdentityAdapter(Protocol):
    def hash_password(self, raw_password: str) -> str: ...
    def verify_password(self, raw_password: str, stored_hash: str) -> bool: ...
    def verify_mfa_code(self, secret: str | None, code: str) -> bool: ...


class LocalTestIdentityAdapter:
    """Deterministic local identity adapter using stdlib PBKDF2-HMAC-SHA256."""

    ITERATIONS = 120_000
    TEST_FALLBACK_MFA_CODE = "123456"

    def __init__(
        self,
        *,
        allow_test_mfa_fallback: bool = True,
        app_secret_key: str = "",
    ) -> None:
        self._allow_test_mfa_fallback = allow_test_mfa_fallback
        self._app_secret_key = app_secret_key

    def hash_password(self, raw_password: str) -> str:
        salt = secrets.token_hex(16)
        derived = hashlib.pbkdf2_hmac(
            "sha256", raw_password.encode("utf-8"), salt.encode("utf-8"), self.ITERATIONS
        ).hex()
        return f"pbkdf2_sha256${self.ITERATIONS}${salt}${derived}"

    def verify_password(self, raw_password: str, stored_hash: str) -> bool:
        try:
            scheme, iter_str, salt, expected = stored_hash.split("$", 3)
            if scheme != "pbkdf2_sha256":
                return False
            iterations = int(iter_str)
        except ValueError:
            return False

        derived = hashlib.pbkdf2_hmac(
            "sha256", raw_password.encode("utf-8"), salt.encode("utf-8"), iterations
        ).hex()
        return hmac.compare_digest(derived, expected)

    def verify_mfa_code(
        self,
        secret: str | None,
        code: str,
        *,
        last_used_step: int | None = None,
    ) -> bool:
        ok, _ = self.verify_mfa_with_step(secret, code, last_used_step=last_used_step)
        return ok

    def verify_mfa_with_step(
        self,
        secret: str | None,
        code: str,
        *,
        last_used_step: int | None = None,
    ) -> tuple[bool, int | None]:
        cleaned = code.strip()
        if not cleaned:
            return False, None
        if secret:
            plain_secret = decrypt_mfa_secret(secret, self._app_secret_key)
            if plain_secret:
                ok, step = verify_totp_code(plain_secret, cleaned, last_used_step=last_used_step)
                if ok:
                    return True, step
        if (
            self._allow_test_mfa_fallback
            and not secret
            and hmac.compare_digest(cleaned, self.TEST_FALLBACK_MFA_CODE)
        ):
            return True, None
        return False, None
