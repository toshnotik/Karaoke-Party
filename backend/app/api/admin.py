import os
import re
import secrets
from datetime import datetime
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.database import SessionFactory
from app.game.errors import InvalidGameConfiguration
from app.rooms.store import room_store
from app.settings import settings
from app.song_repository import SongRecord, SongRepository
from app.songs import Song, validate_segments
from sqlalchemy import select


router = APIRouter(prefix="/admin", tags=["admin"])
_lock = Lock()
_sessions: dict[str, float] = {}
_attempts: dict[str, tuple[int, float]] = {}
_ttl = 8 * 60 * 60


class Login(BaseModel):
    password: str = Field(max_length=1024)


def require_admin(authorization: str = Header(default="")) -> str:
    scheme, _, token = authorization.partition(" ")
    with _lock:
        expiry = _sessions.get(token, 0)
        if scheme.lower() == "bearer" and expiry > monotonic():
            return token
    raise HTTPException(401, "Требуется вход администратора")


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    password = os.getenv("ADMIN_PASSWORD")
    if not password:
        raise HTTPException(503, "Доступ администратора не настроен")
    client = request.client.host if request.client else "unknown"
    now = monotonic()
    with _lock:
        for key in [key for key, (_, until) in _attempts.items() if until <= now]:
            del _attempts[key]
        for key in [key for key, until in _sessions.items() if until <= now]:
            del _sessions[key]
        attempts, until = _attempts.get(client, (0, now + 60))
        if attempts >= 5:
            raise HTTPException(429, "Слишком много попыток. Попробуйте через минуту.")
        if not secrets.compare_digest(body.password.encode(), password.encode()):
            _attempts[client] = (attempts + 1, until)
            raise HTTPException(401, "Неверный пароль")
        _attempts.pop(client, None)
        token = secrets.token_urlsafe(32)
        _sessions[token] = now + _ttl
    response.headers["Cache-Control"] = "no-store"
    return {"token": token}


@router.post("/logout", status_code=204)
def logout(token: str = Depends(require_admin)):
    with _lock:
        _sessions.pop(token, None)
    return Response(status_code=204)


@router.get("/me", dependencies=[Depends(require_admin)])
def me():
    return {"authenticated": True}


class SongInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    title: str
    artist: str
    year: int | None = Field(default=None, ge=1, le=9999)
    audio_file: str
    preview_start: int = Field(ge=0)
    preview_duration: int = Field(gt=0)
    chorus_start: float | None = Field(default=None, ge=0)
    chorus_duration: float | None = Field(default=None, gt=0)


class SongPatch(SongInput):
    title: str = ""
    artist: str = ""
    audio_file: str = ""
    preview_start: int = Field(default=0, ge=0)
    preview_duration: int = Field(default=8, gt=0)


class SongOutput(SongInput):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    updated_at: datetime


def clean_metadata(value: str) -> str:
    value = re.sub(r"(?:https?://)?(?:www\.)?zaycev\.net", "", value, flags=re.I)
    value = re.sub(r"\(\s*\)|\[\s*\]", "", value)
    return re.sub(r"\s+", " ", value).strip(" |–—-")


def media_path(name: str):
    root = settings.song_media_path.resolve()
    if not name or any(char in name for char in "/\\:\x00"):
        return None
    path = (root / name).resolve()
    return path if path.parent == root and path.suffix.lower() == ".mp3" and path.is_file() else None


def save(song_id, body, session, previous=None):
    data = body.model_dump()
    for field in ("title", "artist"):
        data[field] = clean_metadata(data[field])
        if not data[field]:
            raise HTTPException(422, "Укажите название и исполнителя")
    song = Song(id=song_id, **data)
    try:
        validate_segments(song)
    except InvalidGameConfiguration as error:
        raise HTTPException(422, str(error)) from error
    path = media_path(song.audio_file)
    if path is None:
        raise HTTPException(422, "Выберите существующий MP3 из каталога")
    if any(other.id != song_id and media_path(other.audio_file) == path for other in SongRepository(session).list()):
        raise HTTPException(409, "Этот файл уже используется")
    catalog = SongRepository(session)
    if previous is None:
        catalog.add(song)
    else:
        catalog.update(song)
    session.flush()
    return SongOutput.model_validate(session.get(SongRecord, song_id))


@router.get("/songs", response_model=list[SongOutput], dependencies=[Depends(require_admin)])
def songs():
    with SessionFactory() as session:
        return [SongOutput.model_validate(row) for row in session.scalars(
            select(SongRecord).order_by(SongRecord.title, SongRecord.id)
        )]


def get_record(session, song_id):
    row = session.get(SongRecord, song_id)
    if row is None:
        raise HTTPException(404, "Песня не найдена")
    return row


@router.get("/songs/{song_id}", response_model=SongOutput, dependencies=[Depends(require_admin)])
def song(song_id: str):
    with SessionFactory() as session:
        return SongOutput.model_validate(get_record(session, song_id))


@router.post("/songs", response_model=SongOutput, status_code=201, dependencies=[Depends(require_admin)])
def create_song(body: SongInput):
    with room_store.catalog_guard(), SessionFactory.begin() as session:
        return save(str(uuid4()), body, session)


@router.patch("/songs/{song_id}", response_model=SongOutput, dependencies=[Depends(require_admin)])
def update_song(song_id: str, body: SongPatch):
    with room_store.catalog_guard() as used, SessionFactory.begin() as session:
        previous = get_record(session, song_id)
        merged = SongInput.model_validate({
            **{name: getattr(previous, name) for name in SongInput.model_fields},
            **body.model_dump(exclude_unset=True),
        })
        if previous.audio_file != merged.audio_file and used(song_id):
            raise HTTPException(409, "Песня используется в незавершённой игре")
        return save(song_id, merged, session, previous)


@router.delete("/songs/{song_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_song(song_id: str):
    with room_store.catalog_guard() as used, SessionFactory.begin() as session:
        get_record(session, song_id)
        if used(song_id):
            raise HTTPException(409, "Песня используется в незавершённой игре")
        SongRepository(session).delete(song_id)
    return Response(status_code=204)


@router.get("/media/files", dependencies=[Depends(require_admin)])
def media_files():
    root = settings.song_media_path
    with SessionFactory() as session:
        used = {media_path(song.audio_file) for song in SongRepository(session).list()}
    return [{"name": path.name, "used": media_path(path.name) in used}
            for path in sorted(root.iterdir()) if media_path(path.name)] if root.is_dir() else []
