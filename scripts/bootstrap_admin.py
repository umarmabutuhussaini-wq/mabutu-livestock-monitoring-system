"""CLI Utility to provision or securely update the Super Administrator account.

Usage:
    # Interactive first-time bootstrap (prompts for email and hidden password):
    python scripts/bootstrap_admin.py

    # Non-interactive bootstrap from environment variables:
    SUPER_ADMIN_EMAIL=admin@farm.test SUPER_ADMIN_PASSWORD=SecretPassword123! python scripts/bootstrap_admin.py

    # Non-interactive bootstrap with explicit CLI flags:
    python scripts/bootstrap_admin.py --email admin@farm.test --password SecretPassword123!

    # Update existing account (requires explicit --force):
    python scripts/bootstrap_admin.py --force
"""

import argparse
import getpass
import re
import sys
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(backend_dir))

from sqlalchemy import or_, select
from app.core.config import get_settings
from app.core.security import hash_password
from app.database.models import User
from app.database.session import get_session_factory


EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


def validate_email(email: str) -> bool:
    """Validate standard email format."""
    return bool(EMAIL_REGEX.match(email.strip()))


def validate_password_policy(password: str) -> tuple[bool, str]:
    """Enforce minimum password complexity policy."""
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    return True, ""


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Provision or securely update the Super Administrator account."
    )
    parser.add_argument(
        "--email",
        type=str,
        default=None,
        help="Super Administrator email address (optional, will prompt or read environment if omitted)",
    )
    parser.add_argument(
        "--password",
        type=str,
        default=None,
        help="Super Administrator password (optional, will prompt or read environment if omitted)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        default=False,
        help="Explicitly permit updating an existing Super Administrator account",
    )
    args = parser.parse_args()

    settings = get_settings()

    # Determine email: CLI argument -> Environment variable -> Interactive prompt
    email = args.email or settings.super_admin_email or ""
    email = email.strip()

    # Determine password: CLI argument -> Environment variable -> Interactive hidden prompt
    password = args.password or settings.super_admin_password or ""

    if not email:
        try:
            email = input("Enter Super Admin email: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n[ABORTED] Operation cancelled by user.")
            return 1

    if not validate_email(email):
        print(f"[ERROR] Invalid email address format: '{email}'")
        return 1

    if not password:
        try:
            password = getpass.getpass("Enter Super Admin password: ")
            confirm = getpass.getpass("Confirm Super Admin password: ")
        except (KeyboardInterrupt, EOFError):
            print("\n[ABORTED] Operation cancelled by user.")
            return 1

        if password != confirm:
            print("[ERROR] Passwords do not match.")
            return 1

    valid, policy_err = validate_password_policy(password)
    if not valid:
        print(f"[ERROR] {policy_err}")
        return 1

    Session = get_session_factory()
    db = Session()
    try:
        existing_admin = db.scalar(
            select(User).where(
                or_(
                    User.role == "super_admin",
                    User.username == "superadmin",
                    User.email == email,
                )
            )
        )

        if existing_admin is not None:
            if not args.force:
                print(
                    f"[REFUSED] A Super Administrator account already exists ({existing_admin.email}).\n"
                    "Creation refused to prevent unauthorized overwrites.\n"
                    "To intentionally update this account, rerun with the --force flag."
                )
                return 1

            # Authorized force-update
            existing_admin.password_hash = hash_password(password)
            existing_admin.email = email
            existing_admin.role = "super_admin"
            existing_admin.is_active = True
            existing_admin.is_approved = True
            db.commit()
            print("[SUCCESS] Super Administrator account updated successfully.")
            return 0

        # First-time provisioning
        username = email.split("@")[0] if email.split("@")[0] else "superadmin"
        new_admin = User(
            full_name="Super Administrator",
            username=username,
            email=email,
            password_hash=hash_password(password),
            role="super_admin",
            is_active=True,
            is_approved=True,
        )
        db.add(new_admin)
        db.commit()
        print("[SUCCESS] Super Administrator account created successfully.")
        return 0

    except Exception as exc:
        db.rollback()
        print(f"[ERROR] Database operation failed: {type(exc).__name__}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
