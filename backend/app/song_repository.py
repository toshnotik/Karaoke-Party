from dataclasses import asdict
from datetime import datetime

from sqlalchemy import DateTime, String, Float, Integer, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.database import Base, SessionFactory
from app.songs import Song, validate_segments


class SongRecord(Base):
    __tablename__ = "songs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str]
    artist: Mapped[str]
    year: Mapped[int | None]
    audio_file: Mapped[str]
    preview_start: Mapped[int] = mapped_column(Integer)
    preview_duration: Mapped[int] = mapped_column(Integer)
    chorus_start: Mapped[float | None] = mapped_column(Float)
    chorus_duration: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.current_timestamp())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.current_timestamp(), onupdate=func.current_timestamp(),
    )

    def to_song(self) -> Song:
        return Song(
            self.id, self.title, self.artist, self.year, self.audio_file,
            self.preview_start, self.preview_duration, self.chorus_start, self.chorus_duration,
        )


class SongRepository:
    def __init__(self, session: Session):
        self.session = session

    def list(self) -> tuple[Song, ...]:
        rows = self.session.scalars(select(SongRecord).order_by(SongRecord.created_at, SongRecord.id))
        return tuple(row.to_song() for row in rows)

    def get(self, song_id: str) -> Song | None:
        row = self.session.get(SongRecord, song_id)
        return row.to_song() if row else None

    def add(self, song: Song) -> None:
        validate_segments(song)
        self.session.add(SongRecord(**asdict(song)))

    def update(self, song: Song) -> bool:
        validate_segments(song)
        row = self.session.get(SongRecord, song.id)
        if row is None:
            return False
        for key, value in asdict(song).items():
            setattr(row, key, value)
        return True

    def delete(self, song_id: str) -> bool:
        row = self.session.get(SongRecord, song_id)
        if row is None:
            return False
        self.session.delete(row)
        return True


def list_catalog() -> tuple[Song, ...]:
    with SessionFactory() as session:
        return SongRepository(session).list()
