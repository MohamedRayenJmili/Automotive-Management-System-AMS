import sys

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import is_administrator
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User


def reset_admin_password() -> None:
    username = settings.bootstrap_admin_username.strip()
    password = settings.bootstrap_admin_password
    if not password or len(password) < 11:
        raise ValueError(
            "Set AMS_BOOTSTRAP_ADMIN_PASSWORD to the desired password "
            "(at least 11 characters) in backend/.env first."
        )
    if not username:
        raise ValueError("AMS_BOOTSTRAP_ADMIN_USERNAME must not be blank.")

    with SessionLocal.begin() as session:
        users = list(
            session.scalars(
                select(User).where(func.lower(User.username) == username.lower())
            )
        )
        if len(users) != 1:
            raise ValueError(
                f"Expected exactly one account named '{username}', found {len(users)}. "
                "No password was changed."
            )
        user = users[0]
        if not user.is_active:
            raise ValueError(
                f"Account '{username}' is inactive. No password was changed."
            )
        if not is_administrator(user, session):
            raise ValueError(
                f"Account '{username}' does not have the Administrator role. "
                "No password was changed."
            )
        user.password_hash = hash_password(password)


def main() -> int:
    if sys.argv[1:] != ["--confirm"]:
        print(
            "This changes the local admin password to the value in backend/.env.\n"
            "Run from the backend folder:\n"
            "  ..\\.venv\\Scripts\\python.exe ..\\scripts\\reset_admin_password.py --confirm",
            file=sys.stderr,
        )
        return 2
    try:
        reset_admin_password()
    except ValueError as error:
        print(f"Admin password was not changed: {error}", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print(
            "Could not update the admin password. Confirm PostgreSQL is running "
            "and check the database configuration.",
            file=sys.stderr,
        )
        return 1
    print(
        f"Password updated for administrator '{settings.bootstrap_admin_username}'. "
        "You can now sign in with the password configured in backend/.env."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
