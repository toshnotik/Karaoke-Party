import json
from pathlib import Path

import pytest

from app.game.errors import InvalidGameConfiguration
from app.songs import load_songs


def write_manifest(path: Path, songs: object) -> None:
    path.write_text(json.dumps(songs), encoding="utf-8")


def valid_song() -> dict[str, object]:
    return {
        "id": "song-1",
        "title": "Test Song",
        "artist": "Test Artist",
        "year": 2001,
        "audio_file": "test-song.mp3",
        "preview_start": 12,
        "preview_duration": 8,
    }


def test_loads_valid_song_manifest(tmp_path: Path) -> None:
    path = tmp_path / "songs.json"
    write_manifest(path, [valid_song()])

    songs = load_songs(path)

    assert songs[0].title == "Test Song"
    assert songs[0].year == 2001
    assert songs[0].audio_file == "test-song.mp3"


@pytest.mark.parametrize(
    ("contents", "message"),
    [
        ("not-json", "invalid JSON"),
        (json.dumps([]), "at least one song"),
        (json.dumps([{"id": "song-1"}]), "missing required fields"),
    ],
)
def test_rejects_invalid_manifests(
    tmp_path: Path,
    contents: str,
    message: str,
) -> None:
    path = tmp_path / "songs.json"
    path.write_text(contents, encoding="utf-8")

    with pytest.raises(InvalidGameConfiguration, match=message):
        load_songs(path)


def test_rejects_missing_manifest(tmp_path: Path) -> None:
    with pytest.raises(InvalidGameConfiguration, match="not found"):
        load_songs(tmp_path / "missing.json")


@pytest.mark.parametrize("chorus", [
    {"chorus_start": 3},
    {"chorus_duration": 8},
    {"chorus_start": -1, "chorus_duration": 8},
    {"chorus_start": 0, "chorus_duration": 0},
    {"chorus_start": float("inf"), "chorus_duration": 8},
    {"chorus_start": 0, "chorus_duration": float("nan")},
    {"chorus_start": True, "chorus_duration": 8},
])
def test_rejects_invalid_chorus(tmp_path, chorus):
    path = tmp_path / "songs.json"
    write_manifest(path, [{**valid_song(), **chorus}])
    with pytest.raises(InvalidGameConfiguration, match="invalid field values"):
        load_songs(path)


def test_loads_optional_chorus(tmp_path):
    path = tmp_path / "songs.json"
    write_manifest(path, [{**valid_song(), "chorus_start": 0.5, "chorus_duration": 8}])
    song, = load_songs(path)
    assert (song.chorus_start, song.chorus_duration) == (0.5, 8)
