"""Change the platform admin's sign-in email and password.

Run from apps/api:  .venv/Scripts/python scripts/set_admin.py

Asks for everything, so the password never lands in a file or shell history.
"""

from __future__ import annotations

import asyncio
import getpass
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402, F401  (registers every model)
from app.modules.auth.adapter import LocalTestIdentityAdapter  # noqa: E402
from app.modules.auth.models import PasswordResetToken, UserSession  # noqa: E402
from app.modules.tenancy.models import User  # noqa: E402

MIN_PASSWORD_LENGTH = 12


async def main() -> str:
    engine = create_async_engine(Settings().database_url)
    try:
        async with AsyncSession(engine) as db:
            admins = list(await db.scalars(select(User).where(User.is_platform_operator.is_(True))))
            if not admins:
                return "No platform admin exists. Nothing changed."
            admin = admins[0]
            if len(admins) > 1:
                print("Admins:", ", ".join(str(a.email) for a in admins))
                wanted = input("Email of the admin to change: ").strip().lower()
                match = [a for a in admins if (a.email or "").lower() == wanted]
                if not match:
                    return "No admin has that email. Nothing changed."
                admin = match[0]

            print(f"Current admin email: {admin.email}")
            email = input("New email (press Enter to keep it): ").strip().lower() or admin.email
            local, _, domain = (email or "").partition("@")
            if not local or "." not in domain or "@" in domain or " " in domain + local:
                return "That is not a valid email. Nothing changed."
            taken = await db.scalar(
                select(User.id).where(func.lower(User.email) == email.lower(), User.id != admin.id)
            )
            if taken is not None:
                return "Another account already uses that email. Nothing changed."

            password = getpass.getpass("New password (hidden while you type): ")
            if len(password) < MIN_PASSWORD_LENGTH:
                return f"Use at least {MIN_PASSWORD_LENGTH} characters. Nothing changed."
            if getpass.getpass("Type it again: ") != password:
                return "The passwords do not match. Nothing changed."

            now = datetime.now(timezone.utc)
            if email != admin.email:
                admin.email = email
                admin.email_verified_at = None
            admin.password_hash = LocalTestIdentityAdapter().hash_password(password)
            # Old sessions and reset links must not outlive the old password.
            await db.execute(
                update(UserSession)
                .where(UserSession.user_id == admin.id, UserSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            await db.execute(
                update(PasswordResetToken)
                .where(PasswordResetToken.user_id == admin.id, PasswordResetToken.consumed_at.is_(None))
                .values(consumed_at=now)
            )
            await db.commit()
            return f"Done. Sign in at /admin/login as {email}."
    finally:
        await engine.dispose()


if __name__ == "__main__":
    # psycopg's async mode does not work with the default Windows event loop.
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    print(asyncio.run(main(), loop_factory=factory))
