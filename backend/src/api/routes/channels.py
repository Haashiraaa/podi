"""A signed-in person's notifier channels: where their signals go.

Secret settings (bot tokens) are encrypted before they reach the database and never come
back out. Another person's channel answers 404, like one that does not exist.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.src.api import quotas
from backend.src.api.deps import get_current_user
from backend.src.api.schemas import ChannelIn, ChannelOut, ChannelPatch, ChannelTestOut
from backend.src.db import queries
from backend.src.db.orm.tables import NotifierChannel, User
from backend.src.db.session import get_db
from backend.src.exceptions.errors import NotifierError, UnknownPlugin
from backend.src.notifiers.base import Notifier
from backend.src.notifiers.channels import channel_choice, seal, secrets_set, split_settings, unseal
from backend.src.schemas import Resource

router = APIRouter(prefix="/channels", tags=["channels"])

NAME_TAKEN = "You already have a channel with that name"
NOT_FOUND = "No such channel"
TEST_MESSAGE = "podi: this channel works"


def shown(channel: NotifierChannel) -> ChannelOut:
    return ChannelOut(
        id=channel.id, name=channel.name, kind=channel.kind, settings=channel.settings,
        secrets_set=secrets_set(channel), created_at=channel.created_at, updated_at=channel.updated_at,
    )


def checked(kind: str, settings: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """(public settings, sealed secrets) once the notifier accepts the settings."""
    try:
        Notifier.get(kind)(settings)
    except UnknownPlugin as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"wrong channel settings: {exc.errors(include_url=False, include_input=False)}") from None
    public, secret = split_settings(kind, settings)
    return public, seal(secret)


def own_channel(channel_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> NotifierChannel:
    channel = queries.user_channel(db, user.id, channel_id)
    if channel is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return channel


def commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, NAME_TAKEN) from None


@router.get("", response_model=list[ChannelOut])
def list_channels(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[ChannelOut]:
    return [shown(channel) for channel in queries.user_channels(db, user.id)]


@router.post("", response_model=ChannelOut, status_code=status.HTTP_201_CREATED)
def create_channel(body: ChannelIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ChannelOut:
    public, sealed = checked(body.kind, body.settings)
    quotas.require_room(db, user, Resource.CHANNELS)
    try:
        channel = queries.add_channel(db, user.id, body.name, body.kind, public, sealed)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, NAME_TAKEN) from None
    commit_or_conflict(db)
    return shown(channel)


@router.get("/{channel_id}", response_model=ChannelOut)
def get_channel(channel: NotifierChannel = Depends(own_channel)) -> ChannelOut:
    return shown(channel)


@router.patch("/{channel_id}", response_model=ChannelOut)
def edit_channel(body: ChannelPatch, channel: NotifierChannel = Depends(own_channel),
                 db: Session = Depends(get_db)) -> ChannelOut:
    if body.settings is not None:
        merged = {**channel.settings, **unseal(channel.secrets), **body.settings}
        channel.settings, channel.secrets = checked(channel.kind, merged)
    if body.name is not None:
        channel.name = body.name
    commit_or_conflict(db)
    db.refresh(channel)
    return shown(channel)


@router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_channel(channel: NotifierChannel = Depends(own_channel), db: Session = Depends(get_db)) -> Response:
    users = queries.setups_using(db, channel.id)
    if users:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Used by setups: {', '.join(users)}")
    db.delete(channel)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{channel_id}/test", response_model=ChannelTestOut)
def test_channel(channel: NotifierChannel = Depends(own_channel)) -> ChannelTestOut:
    """Sends a short message through the channel, to check its settings."""
    try:
        sent = Notifier.from_choice(channel_choice(channel)).send(TEST_MESSAGE)
    except NotifierError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return ChannelTestOut(sent=sent)
