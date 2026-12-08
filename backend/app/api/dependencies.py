from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import Permission, Role, RolePermission, User, UserShopRole

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required."
        )
    try:
        user_id = decode_access_token(credentials.credentials)
    except (ValueError, TypeError, jwt.InvalidTokenError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        ) from None

    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user.")
    return user


def require_shop_permission(
    user: User,
    shop_id: UUID,
    permission_code: str,
    session: Session,
) -> None:
    assignment = session.scalar(
        select(UserShopRole.role_id)
        .join(RolePermission, RolePermission.role_id == UserShopRole.role_id)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .where(
            UserShopRole.organization_id == user.organization_id,
            UserShopRole.user_id == user.id,
            UserShopRole.shop_id == shop_id,
            Permission.code == permission_code,
        )
        .limit(1)
    )
    if assignment is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied.")


def get_user_shop_ids(user: User, session: Session) -> list[UUID]:
    return list(
        session.scalars(
            select(UserShopRole.shop_id).where(
                UserShopRole.organization_id == user.organization_id,
                UserShopRole.user_id == user.id,
            )
        )
    )


def is_administrator(user: User, session: Session) -> bool:
    role_id = session.scalar(
        select(UserShopRole.role_id)
        .join(Role, Role.id == UserShopRole.role_id)
        .where(
            UserShopRole.organization_id == user.organization_id,
            UserShopRole.user_id == user.id,
            Role.name == "Administrator",
            Role.is_active.is_(True),
        )
    )
    return role_id is not None
