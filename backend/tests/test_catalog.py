import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.game.errors import InvalidGameConfiguration
from app.import_songs import import_catalog
from app.song_repository import SongRepository
from app.songs import Song


SONG = Song("song-001", "Title", "Artist", 2001, "Track.mp3", 30, 8, 60, 30)


def test_repository(catalog_sessions):
    with catalog_sessions.begin() as session:
        repo = SongRepository(session)
        repo.add(SONG)
        assert repo.list() == (SONG,)
        updated = replace(SONG, title="Updated")
        assert repo.update(updated)
        assert repo.get(SONG.id) == updated
        assert repo.delete(SONG.id)
    with catalog_sessions() as session:
        assert SongRepository(session).list() == ()


def test_import_retries_and_updates(tmp_path, catalog_sessions):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps([asdict(SONG)]), encoding="utf-8")
    assert import_catalog(path)["added"] == 1
    with catalog_sessions.begin() as session:
        SongRepository(session).add(replace(SONG, id="other"))
    changed = replace(SONG, title="Updated")
    path.write_text(json.dumps([asdict(changed)]), encoding="utf-8")
    assert import_catalog(path)["skipped"] == 1
    with catalog_sessions() as session:
        assert SongRepository(session).get(SONG.id) == SONG
    assert import_catalog(path, update_existing=True)["updated"] == 1
    with catalog_sessions() as session:
        assert SongRepository(session).get(SONG.id) == changed
        assert SongRepository(session).get("other") is not None


@pytest.mark.parametrize("second", [SONG, replace(SONG, id="two", preview_duration=0)])
def test_invalid_import_leaves_database_empty(tmp_path, catalog_sessions, second):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps([asdict(SONG), asdict(second)]), encoding="utf-8")
    with pytest.raises(InvalidGameConfiguration):
        import_catalog(path)
    with catalog_sessions() as session:
        assert SongRepository(session).list() == ()


def test_initial_migration(tmp_path):
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    engine = create_engine(f"sqlite:///{(tmp_path / 'migration.sqlite3').as_posix()}")
    config.attributes["engine"] = engine
    try:
        command.upgrade(config, "head")
        assert {c["name"] for c in inspect(engine).get_columns("songs")} == {
            *asdict(SONG), "created_at", "updated_at",
        }
        command.downgrade(config, "base")
        assert not inspect(engine).has_table("songs")
    finally:
        engine.dispose()
