"""A signed-in person's scan setups and the signals each one found.

Another person's setup answers 404, the same as one that does not exist.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.src.api import quotas
from backend.src.api.deps import get_current_user
from backend.src.api.plugin_configs import plugin_problem, secret_in, without_secrets
from backend.src.api.schemas import SetupIn, SetupOut, SetupPatch, SignalOut
from backend.src.db import queries
from backend.src.db.orm.tables import ScanSetup, SignalRow, User
from backend.src.db.session import get_db
from backend.src.schemas import Resource, ScanConfig

router = APIRouter(prefix="/setups", tags=["setups"])

NAME_TAKEN = "You already have a setup with that name"
NOT_FOUND = "No such setup"


def shown(setup: ScanSetup) -> SetupOut:
    out = SetupOut.model_validate(setup)
    return out.model_copy(update={"config": without_secrets(setup.config)})


def check_config(config: ScanConfig) -> None:
    problem = plugin_problem(config)  # first: secret_in needs known plug-ins
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    secret = secret_in(config)
    if secret:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"{secret} can't be saved in a setup; notifier channels will hold it")


def channel_for(db: Session, user: User, channel_id: int | None) -> int | None:
    """The channel id to store: one of the user's own channels, or None (0 means none)."""
    if not channel_id:
        return None
    if queries.user_channel(db, user.id, channel_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "No such channel")
    return channel_id


def own_setup(setup_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ScanSetup:
    setup = queries.user_setup(db, user.id, setup_id)
    if setup is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return setup


def commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:  # the only unique key a person can hit is (user, name)
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, NAME_TAKEN) from None


@router.get("", response_model=list[SetupOut])
def list_setups(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[SetupOut]:
    return [shown(setup) for setup in queries.user_setups(db, user.id)]


@router.post("", response_model=SetupOut, status_code=status.HTTP_201_CREATED)
def create_setup(body: SetupIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> SetupOut:
    check_config(body.config)
    channel_id = channel_for(db, user, body.channel_id)
    quotas.require_room(db, user, Resource.SETUPS)
    try:
        setup = queries.add_setup(db, user.id, body.name, body.config)  # flushes: a taken name fails here
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, NAME_TAKEN) from None
    setup.enabled = body.enabled
    setup.channel_id = channel_id
    commit_or_conflict(db)
    return shown(setup)


@router.get("/{setup_id}", response_model=SetupOut)
def get_setup(setup: ScanSetup = Depends(own_setup)) -> SetupOut:
    return shown(setup)


@router.patch("/{setup_id}", response_model=SetupOut)
def edit_setup(body: SetupPatch, setup: ScanSetup = Depends(own_setup), db: Session = Depends(get_db),
               user: User = Depends(get_current_user)) -> SetupOut:
    if body.channel_id is not None:
        setup.channel_id = channel_for(db, user, body.channel_id)
    if body.config is not None:
        check_config(body.config)
        setup.config = body.config.model_dump(mode="json")
    if body.name is not None:
        setup.name = body.name
    if body.enabled is not None:
        setup.enabled = body.enabled
    commit_or_conflict(db)
    db.refresh(setup)
    return shown(setup)


@router.delete("/{setup_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_setup(setup: ScanSetup = Depends(own_setup), db: Session = Depends(get_db)) -> Response:
    db.delete(setup)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{setup_id}/signals", response_model=list[SignalOut])
def setup_signals(
    setup: ScanSetup = Depends(own_setup),
    db: Session = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=500),
) -> list[SignalRow]:
    return queries.recent_signals(db, setup.id, limit)
