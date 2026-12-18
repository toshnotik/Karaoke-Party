import argparse
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.database import SessionFactory
from app.game.errors import InvalidGameConfiguration
from app.settings import settings
from app.song_repository import SongRepository
from app.songs import load_songs


def import_catalog(path: Path, *, update_existing: bool = False) -> dict[str, int]:
    songs = load_songs(path)
    if len({song.id for song in songs}) != len(songs):
        raise InvalidGameConfiguration("Song manifest contains duplicate IDs")
    counts = dict(added=0, updated=0, skipped=0)
    with SessionFactory.begin() as session:
        catalog = SongRepository(session)
        for song in songs:
            existing = catalog.get(song.id)
            if existing is None:
                catalog.add(song)
                counts["added"] += 1
            elif update_existing and existing != song:
                catalog.update(song)
                counts["updated"] += 1
            else:
                counts["skipped"] += 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Import a song manifest into SQLite")
    parser.add_argument("path", nargs="?", type=Path, default=settings.song_manifest_path)
    parser.add_argument("--update-existing", action="store_true")
    args = parser.parse_args()
    try:
        counts = import_catalog(args.path, update_existing=args.update_existing)
    except (InvalidGameConfiguration, OSError) as error:
        parser.exit(1, f"Import failed: {error}\n")
    except SQLAlchemyError:
        parser.exit(1, "Import failed: verify DATABASE_URL and run alembic upgrade head.\n")
    print(", ".join(f"{key}={value}" for key, value in counts.items()))


if __name__ == "__main__":
    main()
