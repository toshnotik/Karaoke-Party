import json
import math
from dataclasses import dataclass
from pathlib import Path

from app.game.errors import InvalidGameConfiguration


@dataclass(frozen=True)
class Song:
    id: str
    title: str
    artist: str
    year: int | None
    audio_file: str
    preview_start: int
    preview_duration: int
    chorus_start: float | None = None
    chorus_duration: float | None = None


def validate_segments(song: Song) -> None:
    if (
        type(song.preview_start) is not int or type(song.preview_duration) is not int
        or song.preview_start < 0 or song.preview_duration <= 0
    ):
        raise InvalidGameConfiguration("Invalid preview segment")
    start, duration = song.chorus_start, song.chorus_duration
    if start is None and duration is None:
        return
    if (
        type(start) not in (int, float)
        or type(duration) not in (int, float)
        or not math.isfinite(start)
        or not math.isfinite(duration)
        or start < 0
        or duration <= 0
    ):
        raise InvalidGameConfiguration("Invalid chorus segment")


def load_songs(path: Path) -> tuple[Song, ...]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise InvalidGameConfiguration(f"Song manifest not found: {path}") from error
    except json.JSONDecodeError as error:
        raise InvalidGameConfiguration(f"Song manifest contains invalid JSON: {path}") from error

    if not isinstance(raw, list):
        raise InvalidGameConfiguration("Song manifest must contain a list")

    songs: list[Song] = []
    required = {
        "id",
        "title",
        "artist",
        "audio_file",
        "preview_start",
        "preview_duration",
    }
    for index, item in enumerate(raw):
        if not isinstance(item, dict) or not required.issubset(item):
            missing = sorted(required - set(item) if isinstance(item, dict) else required)
            raise InvalidGameConfiguration(
                f"Song at index {index} is missing required fields: {', '.join(missing)}"
            )
        try:
            start = item.get("chorus_start")
            duration = item.get("chorus_duration")
            if ("chorus_start" in item or "chorus_duration" in item) and (
                start is None or duration is None
            ):
                raise ValueError("Incomplete chorus segment")
            for key in ("id", "title", "artist", "audio_file"):
                if not isinstance(item[key], str) or not item[key].strip():
                    raise ValueError(f"Invalid {key}")
            if item.get("year") is not None and type(item["year"]) is not int:
                raise ValueError("Invalid year")
            song = Song(
                id=item["id"],
                title=item["title"],
                artist=item["artist"],
                year=item.get("year"),
                audio_file=item["audio_file"],
                preview_start=item["preview_start"],
                preview_duration=item["preview_duration"],
                chorus_start=start,
                chorus_duration=duration,
            )
            validate_segments(song)
            songs.append(song)
        except (InvalidGameConfiguration, TypeError, ValueError, OverflowError) as error:
            raise InvalidGameConfiguration(
                f"Song at index {index} contains invalid field values"
            ) from error

    if not songs:
        raise InvalidGameConfiguration("Song manifest must contain at least one song")
    return tuple(songs)
