# Karaoke Party

Karaoke Party is a family browser party game with separate Screen, Host, Player, and Admin interfaces.

## Stack

- Frontend: React, TypeScript, Vite, React Router, Zustand, Ant Design, SCSS Modules
- Backend: Python, FastAPI, SQLAlchemy 2, SQLite, Alembic, pytest
- Development: Docker Compose

## Requirements

For local development without Docker:

- Node.js 22 or newer
- npm 10 or newer
- Python 3.12 or newer

Alternatively, use Docker Desktop with Docker Compose.

## Run Without Docker

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Backend:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
alembic upgrade head
python -m app.import_songs
uvicorn app.main:app --reload
```

On macOS or Linux, activate the environment with `source .venv/bin/activate`.

## Run With Docker Compose

```bash
docker compose build backend
docker compose run --rm backend alembic upgrade head
docker compose run --rm backend python -m app.import_songs
docker compose up -d
```

- Frontend: http://localhost:5173
- Backend: http://localhost:8000
- Health endpoint: http://localhost:8000/api/health

Stop the development services with `docker compose down`.

### Open From Another Device

Start the development services, find the computer's local network address, and
open `http://<local-ip>:5173` on a phone connected to the same Wi-Fi network.
Vite listens on the LAN interface, and the frontend uses the page hostname to
reach the backend on port `8000`. Development CORS accepts localhost and private
LAN addresses only; deployed environments should configure their explicit
public origins.

## Admin Catalog

Set `ADMIN_PASSWORD` in the root Compose `.env` or the backend environment.
Use a unique password. An empty value disables login. For Compose apply the
environment with `docker compose up -d --no-deps backend`, then open
`http://localhost:5173/admin`. Restarting the backend clears in-memory rooms
and admin sessions. Use HTTPS outside trusted local development.

The Admin API uses `POST /api/admin/login`, `POST /api/admin/logout`, and
`GET /api/admin/me`. Catalog endpoints are `GET/POST /api/admin/songs`,
`GET/PATCH/DELETE /api/admin/songs/{songId}`, and `GET /api/admin/media/files`.
Send the admin session token as `Authorization: Bearer <token>`.

Place MP3 files in `data/songs/media/`, then select a file and enter its metadata
and segment timings in Admin. Both chorus fields may be left blank.
Timings are checked for valid values, but file duration is not measured.
Admin writes only to SQLite. Deleting a record retains the file. Changing or
deleting the audio reference is blocked while a configured or playing game uses it.

## Room API

Open **Подключить экран** on Home and enter the room code, or open the Screen
link from Host. Host loads its active-round answer from the authenticated
`GET /api/rooms/{roomCode}/host` endpoint. During reveal, Host can play the whole
song, pause or resume music, stop it, or replay a configured chorus.

- `POST /api/rooms` creates an in-memory room and returns its host token.
- `GET /api/rooms/{roomCode}` returns the public room snapshot.
- `POST /api/rooms/{roomCode}/join` joins a remote player or reconnects one with a player token.

## Game Command API

Host game commands use `Authorization: Bearer <hostToken>` and expose explicit
configure, start, activate, reveal, scoreboard, and finish endpoints under
`/api/rooms/{roomCode}/game`. Player actions use the same Bearer scheme with
the player's token at `POST /api/rooms/{roomCode}/game/actions`; the backend
derives player identity from that token.

The technical `dummy` mode remains available for integration testing. Guess
Song is implemented as a backend/domain mode with deterministic song order,
atomic buzz handling, host judging, scoring, and role-specific gameplay UI.

## Development Songs

SQLite is the runtime catalog. Use `data/songs/songs.json` as an import source.
Each entry contains
an id, title, artist, optional year, audio filename, preview start, and preview
duration. Put local audio files in `data/songs/media/` using the manifest's
`audio_file` names. Media files in that directory are ignored by Git, and no
copyrighted MP3 files are stored in the repository.

To test audio locally:

1. Put a legally usable audio file in `data/songs/media/`.
2. Add or update its metadata and `audio_file` name in `data/songs/songs.json`.
3. Run `python -m app.import_songs` from the backend directory, or use the Compose
   command above. Add `--update-existing` to apply edits to existing IDs.

The import validates the entire file before writing. It reports added, updated,
and skipped records and preserves rows absent from the file. Backend startup
does not import the manifest.

`DATABASE_URL` defaults to `sqlite:///karaoke.sqlite3` for direct runs from
`backend/`. Compose uses `sqlite:////var/lib/karaoke/catalog.sqlite3` in the
`karaoke_database` volume by default. The volume survives container restarts
and ordinary `docker compose down`. The `/data` mount stays read-only.

The Screen is the only interface that plays audio and requires an explicit user
gesture to unlock playback. A fragment stops after its preview duration without
ending the round. The Host can continue with another segment of the same length;
the Screen resumes from its local position instead of returning to preview start.
Missing or unplayable media is shown on Screen without exposing its filesystem
location.

For this MVP, playback position is local to Screen. Refreshing Screen loses the
exact position and may restart the active song at preview start after audio is
unlocked again. Audio is not synchronized to Host or Player devices, and Screen
does not report playback or media errors back to Host automatically.

Active rooms are process-local and are cleared when the backend restarts.

## Realtime

After the final results, the Host can choose **Новая игра** to return everyone
to the same lobby with the same QR code and credentials. Scores reset, and the
Host selects the mode again.

To enable sing-along during reveal, add both optional fields to a song entry:

```json
{
  "id": "example",
  "title": "Example song",
  "artist": "Example artist",
  "audio_file": "example.mp3",
  "preview_start": 30,
  "preview_duration": 8,
  "chorus_start": 65,
  "chorus_duration": 30
}
```

Set the start and duration manually in seconds. Songs without both fields use
the ordinary reveal. After a Screen refresh, unlock audio again to play the
chorus from its start. Playback controls sent during a disconnect are lost.

Clients connect to `WS /ws/rooms/{roomCode}` and receive versioned
`room.connected` and `room.updated` events. An authenticated Host may also send
the ephemeral `screen.command` event for playback-only actions. It does not
change room state or version. Clients fetch `GET /api/rooms/{roomCode}` whenever
an announced room version is newer than their local snapshot.

Connections and rooms are held in one backend process. Multi-process realtime
coordination is not supported yet.

## Project Structure

```text
frontend/  React application and role-specific routes
backend/   FastAPI application and backend tests
docs/      Architecture documentation
```

See `docs/architecture.md` for system boundaries and the development roadmap.
