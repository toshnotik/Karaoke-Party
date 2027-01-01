import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import import_songs, song_repository
from app.api import admin, media
from app.database import Base


@pytest.fixture(autouse=True)
def catalog_sessions(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'test.sqlite3').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    for module in (import_songs, song_repository, media, admin):
        monkeypatch.setattr(module, "SessionFactory", factory)
    yield factory
    engine.dispose()
