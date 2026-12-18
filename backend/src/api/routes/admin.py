"""Admins only: see every account, set a person's limits, switch accounts off or on.

Make the first admin with `python -m scripts.setup.admin you@example.com`. An admin can't
switch off or demote their own account, so there is always someone left to undo a mistake.
A switched-off account can't sign in, and its setups stop running.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.src.api import quotas
from backend.src.api.deps import require_admin
from backend.src.api.schemas import AdminUserOut, AdminUserPatch, UserOut
from backend.src.db import queries
from backend.src.db.orm.tables import User
from backend.src.db.session import get_db
from backend.src.logger import logger

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

NOT_FOUND = "No such user"
NOT_YOURSELF = "You can't switch off or demote your own account"


def shown(db: Session, user: User) -> AdminUserOut:
    base = UserOut.model_validate(user).model_dump(exclude={"email_verified"})
    return AdminUserOut(**base, is_active=user.is_active, max_setups=user.max_setups,
                        max_channels=user.max_channels, limits=quotas.limits_of(db, user))


def target(user_id: int, db: Session = Depends(get_db)) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return user


@router.get("/users", response_model=list[AdminUserOut])
def list_users(db: Session = Depends(get_db)) -> list[AdminUserOut]:
    return [shown(db, user) for user in queries.all_users(db)]


@router.get("/users/{user_id}", response_model=AdminUserOut)
def get_user(user: User = Depends(target), db: Session = Depends(get_db)) -> AdminUserOut:
    return shown(db, user)


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def edit_user(body: AdminUserPatch, user: User = Depends(target), db: Session = Depends(get_db),
              admin: User = Depends(require_admin)) -> AdminUserOut:
    changes = body.model_dump(exclude_unset=True)
    if user.id == admin.id and (changes.get("is_active") is False or changes.get("is_admin") is False):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, NOT_YOURSELF)
    for flag in ("is_active", "is_admin"):
        if changes.get(flag) is None:
            changes.pop(flag, None)  # null for a yes/no field changes nothing
    for name, value in changes.items():
        setattr(user, name, value)
    db.commit()
    logger.info(f"admin={admin.id} changed user={user.id}: {changes}")
    return shown(db, user)
