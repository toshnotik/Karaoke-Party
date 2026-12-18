import mimetypes

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.database import SessionFactory
from app.settings import settings
from app.song_repository import SongRepository


router = APIRouter(prefix="/media/songs", tags=["media"])


@router.get("/{song_id}", response_class=FileResponse)
def get_song_media(song_id: str) -> FileResponse:
    with SessionFactory() as session:
        song = SongRepository(session).get(song_id)
    if song is None:
        raise HTTPException(status_code=404, detail="Song media not found")

    media_root = settings.song_media_path.resolve()
    media_path = (media_root / song.audio_file).resolve()
    if media_path.parent != media_root or not media_path.is_file():
        raise HTTPException(status_code=404, detail="Song media not found")

    media_type, _ = mimetypes.guess_type(media_path.name)
    return FileResponse(media_path, media_type=media_type or "application/octet-stream")
