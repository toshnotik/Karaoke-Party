from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api import game as game_api
from app.main import app
from app.realtime.manager import connection_manager
from app.rooms.store import room_store
from app.songs import Song
from app.song_repository import SongRepository


TEST_SONGS = (
    Song("song-1", "Hidden Title", "Hidden Artist", 2001, "secret/path.mp3", 10, 8),
    Song("song-2", "Next Title", "Next Artist", None, "next.mp3", 20, 9),
)


@pytest.fixture(autouse=True)
def runtime(catalog_sessions, monkeypatch) -> None:
    monkeypatch.setattr(game_api, "sample", lambda songs, k: list(songs))
    room_store.clear()
    connection_manager.clear()
    game_api.modes.pop("guess_song", None)
    with catalog_sessions.begin() as session:
        for song in TEST_SONGS:
            SongRepository(session).add(song)


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


def bearer(token: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def create_room(client: TestClient) -> dict[str, object]:
    return client.post("/api/rooms").json()


def join(client: TestClient, room: dict[str, object], name: str) -> dict[str, object]:
    response = client.post(f"/api/rooms/{room['roomCode']}/join", json={"name": name})
    assert response.status_code == 201
    return response.json()


def host_command(
    client: TestClient,
    room: dict[str, object],
    path: str,
    payload: dict[str, object] | None = None,
    token: object | None = None,
):
    return client.post(
        f"/api/rooms/{room['roomCode']}/game/{path}",
        headers=bearer(token if token is not None else room["hostToken"]),
        json=payload,
    )


def buzz(client: TestClient, room: dict[str, object], player: dict[str, object]):
    return client.post(
        f"/api/rooms/{room['roomCode']}/game/actions",
        headers=bearer(player["playerToken"]),
        json={"actionType": "buzz"},
    )


def prepare_active_round(client: TestClient):
    room = create_room(client)
    first = join(client, room, "First")
    second = join(client, room, "Second")
    assert host_command(client, room, "configure", {"mode": "guess_song"}).status_code == 200
    assert host_command(client, room, "start").status_code == 200
    assert host_command(client, room, "round/activate").status_code == 200
    return room, first, second


def snapshot(client: TestClient, room: dict[str, object]) -> dict[str, object]:
    return client.get(f"/api/rooms/{room['roomCode']}").json()


def test_catalog_update_preserves_configured_game(client, catalog_sessions):
    room, player, _ = prepare_active_round(client)
    with catalog_sessions.begin() as session:
        SongRepository(session).update(replace(TEST_SONGS[0], title="New title", preview_start=99))
    assert client.get(f"/api/rooms/{room['roomCode']}/screen").json()["playback"]["previewStart"] == 10
    assert buzz(client, room, player).status_code == 200
    assert host_command(client, room, "round/judge", {"correct": True}).status_code == 200
    assert snapshot(client, room)["game"]["currentRound"]["result"]["song"]["title"] == "Hidden Title"


def test_rematch_and_chorus_lifecycle(client, monkeypatch):
    song = Song("fixture", "Title", "Artist", None, "private.mp3", 10, 8, 24.5, 6)
    monkeypatch.setattr(game_api, "list_catalog", lambda: (song,))
    room, player, _ = prepare_active_round(client)
    code = room["roomCode"]
    screen_url = f"/api/rooms/{code}/screen"
    commands_url = f"{screen_url}/commands"
    headers = bearer(room["hostToken"])
    active = snapshot(client, room)
    round_id = active["game"]["currentRound"]["id"]
    assert client.get(screen_url).json()["chorusPlayback"] is None
    assert host_command(client, room, "rematch").status_code == 409
    assert host_command(client, room, "rematch", token=player["playerToken"]).status_code == 401
    assert host_command(client, room, "rematch", token=create_room(client)["hostToken"]).status_code == 401
    assert client.post(f"/api/rooms/{code}/game/rematch").status_code == 401
    command = {"command": "replay_chorus", "roundId": round_id}
    assert client.post(commands_url, json=command, headers=headers).status_code == 409
    assert buzz(client, room, player).status_code == 200
    assert host_command(client, room, "round/judge", {"correct": True}).status_code == 200
    reveal = snapshot(client, room)
    assert reveal["game"]["currentRound"]["result"]["chorusAvailable"]
    assert "chorusPlayback" not in reveal
    assert "private.mp3" not in str(reveal)
    assert client.get(screen_url).json()["chorusPlayback"] == {
        "mediaUrl": "/api/media/songs/fixture", "start": 24.5, "duration": 6,
    }
    broadcast = AsyncMock()
    monkeypatch.setattr(connection_manager, "broadcast_screen_command", broadcast)
    assert client.post(commands_url, json=command).status_code == 401
    assert client.post(commands_url, json={**command, "roundId": "old"}, headers=headers).status_code == 409
    broadcast.assert_not_awaited()
    for action in ("pause_chorus", "resume_chorus", "replay_chorus"):
        assert client.post(commands_url, json={**command, "command": action}, headers=headers).status_code == 202
    assert broadcast.await_count == 3
    assert snapshot(client, room) == reveal
    assert host_command(client, room, "round/scoreboard").status_code == 200
    assert snapshot(client, room)["game"]["scores"][0]["points"] == 100
    assert host_command(client, room, "round/finish").status_code == 200
    finished = snapshot(client, room)
    updates = AsyncMock()
    monkeypatch.setattr(connection_manager, "broadcast_room_updated", updates)
    response = host_command(client, room, "rematch")
    assert response.status_code == 200
    lobby = response.json()
    assert lobby == snapshot(client, room)
    assert lobby["roomCode"] == code
    assert lobby["players"] == finished["players"]
    assert lobby["version"] == finished["version"] + 1
    assert lobby["game"]["status"] == "lobby"
    assert not lobby["game"]["scores"]
    assert lobby["game"]["currentRound"] is None
    assert lobby["game"]["mode"] is None
    assert room["hostToken"] not in response.text
    assert player["playerToken"] not in response.text
    assert host_command(client, room, "rematch").status_code == 409
    updates.assert_awaited_once_with(code, lobby["version"])
    assert host_command(client, room, "configure", {"mode": "guess_song"}).status_code == 200
    assert host_command(client, room, "start").status_code == 200
    assert host_command(client, room, "round/activate").status_code == 200
    assert snapshot(client, room)["game"]["currentRound"]["id"] != round_id
    assert buzz(client, room, player).status_code == 200


def test_host_snapshot_is_private_and_full_song_requires_reveal(client: TestClient) -> None:
    room, player, _ = prepare_active_round(client)
    base = f"/api/rooms/{room['roomCode']}"
    auth = bearer(room["hostToken"])
    assert client.get(f"{base}/host").status_code == 401
    assert client.get(f"{base}/host", headers=bearer(player["playerToken"])).status_code == 401
    assert client.get(f"{base}/host", headers=bearer(create_room(client)["hostToken"])).status_code == 401
    host = client.get(f"{base}/host", headers=auth)
    assert host.headers["cache-control"] == "no-store"
    assert host.json()["roundAnswer"] == {"title": "Hidden Title", "artist": "Hidden Artist", "year": 2001}
    for path in (base, f"{base}/screen"):
        response = client.get(path)
        assert "roundAnswer" not in response.json()
        assert "Hidden Title" not in response.text
        assert "Hidden Artist" not in response.text
    command = {"command": "play_song", "roundId": host.json()["game"]["currentRound"]["id"]}
    url = f"{base}/screen/commands"
    assert client.post(url, headers=auth, json=command).status_code == 409
    assert host_command(client, room, "round/reveal").status_code == 200
    reveal = client.get(f"{base}/screen").json()
    assert reveal["chorusPlayback"] is None
    assert reveal["revealMediaUrl"] == "/api/media/songs/song-1"
    assert client.post(url, json=command).status_code == 401
    assert client.post(url, headers=auth, json={**command, "roundId": "old"}).status_code == 409
    for action in ("play_song", "pause_chorus", "resume_chorus", "stop_music"):
        assert client.post(url, headers=auth, json={**command, "command": action}).status_code == 202
    assert client.get(f"{base}/screen").json() == reveal


def test_end_awards_pending_score_once_and_allows_rematch(client: TestClient) -> None:
    room, player, _ = prepare_active_round(client)
    assert buzz(client, room, player).status_code == 200
    assert host_command(client, room, "round/judge", {"correct": True}).status_code == 200
    assert host_command(client, room, "end", token=player["playerToken"]).status_code == 401
    assert host_command(client, room, "end").status_code == 200
    final = snapshot(client, room)
    assert final["status"] == "finished"
    assert final["game"]["scores"][0]["points"] == 100
    assert host_command(client, room, "end").status_code == 409
    assert host_command(client, room, "round/scoreboard").status_code == 409
    assert snapshot(client, room) == final
    assert host_command(client, room, "rematch").json()["game"]["scores"] == []


def test_shuffled_order_stays_fixed(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(game_api, "sample", lambda songs, k: list(reversed(songs)))
    room, _, _ = prepare_active_round(client)
    seen = []
    for _ in TEST_SONGS:
        screen_url = f"/api/rooms/{room['roomCode']}/screen"
        playback = client.get(screen_url).json()["playback"]
        assert client.get(screen_url).json()["playback"] == playback
        seen.append(playback["mediaUrl"])
        for action in ("reveal", "scoreboard", "finish"):
            assert host_command(client, room, f"round/{action}").status_code == 200
        if len(seen) < len(TEST_SONGS):
            assert host_command(client, room, "round/activate").status_code == 200
    assert seen == [f"/api/media/songs/{song.id}" for song in reversed(TEST_SONGS)]
    assert snapshot(client, room)["game"]["totalRounds"] == len(TEST_SONGS)


def test_configure_and_start_use_selected_order_and_hide_song(client: TestClient) -> None:
    room = create_room(client)
    join(client, room, "Player")
    configured = host_command(client, room, "configure", {"mode": "guess_song"})
    assert configured.status_code == 200
    assert host_command(client, room, "start").status_code == 200

    public = snapshot(client, room)
    serialized = str(public)
    assert public["game"]["mode"] == "guess_song"
    assert public["game"]["totalRounds"] == 2
    assert public["game"]["currentRound"]["number"] == 1
    assert "Hidden Title" not in serialized
    assert "Hidden Artist" not in serialized
    assert "2001" not in serialized
    assert "secret/path.mp3" not in serialized
    assert "playback" not in public


def test_screen_snapshot_exposes_safe_playback_only_while_active(client: TestClient) -> None:
    room, _, _ = prepare_active_round(client)

    response = client.get(f"/api/rooms/{room['roomCode']}/screen")

    assert response.status_code == 200
    screen = response.json()
    assert screen["playback"] == {
        "mediaUrl": "/api/media/songs/song-1",
        "previewStart": 10,
        "previewDuration": 8,
    }
    serialized = str(screen)
    assert "Hidden Title" not in serialized
    assert "Hidden Artist" not in serialized
    assert "secret/path.mp3" not in serialized

    assert host_command(client, room, "round/reveal").status_code == 200
    assert client.get(f"/api/rooms/{room['roomCode']}/screen").json()["playback"] is None


def test_configure_rejects_empty_songs(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    room = create_room(client)
    monkeypatch.setattr(game_api, "list_catalog", lambda: ())

    response = host_command(client, room, "configure", {"mode": "guess_song"})

    assert response.status_code == 400
    assert "catalog is empty" in response.json()["detail"]
    assert snapshot(client, room)["version"] == 1


def test_guess_song_start_requires_at_least_one_player_without_change_or_broadcast(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    room = create_room(client)
    assert host_command(client, room, "configure", {"mode": "guess_song"}).status_code == 200
    before = snapshot(client, room)
    broadcast = AsyncMock()
    monkeypatch.setattr(connection_manager, "broadcast_room_updated", broadcast)

    response = host_command(client, room, "start")

    assert response.status_code == 409
    assert response.json() == {"detail": "Guess Song requires at least one player"}
    assert snapshot(client, room)["version"] == before["version"]
    broadcast.assert_not_awaited()


def test_new_player_cannot_join_during_game_but_existing_player_can_reconnect(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    room = create_room(client)
    player = join(client, room, "Player")
    assert host_command(client, room, "configure", {"mode": "guess_song"}).status_code == 200
    assert host_command(client, room, "start").status_code == 200
    before = snapshot(client, room)
    broadcast = AsyncMock()
    monkeypatch.setattr(connection_manager, "broadcast_room_updated", broadcast)

    rejected = client.post(
        f"/api/rooms/{room['roomCode']}/join",
        json={"name": "Late player"},
    )
    reconnect = client.post(
        f"/api/rooms/{room['roomCode']}/join",
        json={"name": "Player", "playerToken": player["playerToken"]},
    )

    assert rejected.status_code == 409
    assert rejected.json() == {"detail": "New players cannot join after the game starts"}
    assert reconnect.status_code == 200
    assert reconnect.json()["player"]["id"] == player["player"]["id"]
    assert snapshot(client, room)["version"] == before["version"]
    broadcast.assert_not_awaited()


def test_buzz_judging_reveal_and_scoring_lifecycle(client: TestClient) -> None:
    room, first, second = prepare_active_round(client)
    active_version = snapshot(client, room)["version"]

    accepted = buzz(client, room, first)
    assert accepted.status_code == 200
    after_first = snapshot(client, room)
    assert accepted.json()["version"] == active_version + 1
    assert after_first["game"]["currentRound"]["modeState"] == {
        "currentResponderId": first["player"]["id"],
        "excludedPlayerIds": [],
    }

    rejected = buzz(client, room, second)
    assert rejected.status_code == 409
    assert snapshot(client, room)["version"] == accepted.json()["version"]

    wrong = host_command(client, room, "round/judge", {"correct": False})
    assert wrong.status_code == 200
    after_wrong = snapshot(client, room)
    round_state = after_wrong["game"]["currentRound"]
    assert round_state["phase"] == "active"
    assert round_state["modeState"]["currentResponderId"] is None
    assert round_state["modeState"]["excludedPlayerIds"] == [first["player"]["id"]]
    assert round_state["result"] is None
    assert after_wrong["game"]["scores"] == []

    repeat = buzz(client, room, first)
    assert repeat.status_code == 409
    assert snapshot(client, room)["version"] == wrong.json()["version"]

    assert buzz(client, room, second).status_code == 200
    correct = host_command(client, room, "round/judge", {"correct": True})
    assert correct.status_code == 200
    revealed = snapshot(client, room)
    result = revealed["game"]["currentRound"]["result"]
    assert revealed["game"]["currentRound"]["phase"] == "reveal"
    assert result["song"] == {
        "title": "Hidden Title",
        "artist": "Hidden Artist",
        "year": 2001,
    }
    assert result["winnerPlayerId"] == second["player"]["id"]
    assert "secret/path.mp3" not in str(revealed)

    assert host_command(client, room, "round/scoreboard").status_code == 200
    scored = snapshot(client, room)
    assert scored["game"]["scores"] == [{
        "targetType": "player",
        "targetId": second["player"]["id"],
        "points": 100,
    }]
    duplicate = host_command(client, room, "round/scoreboard")
    assert duplicate.status_code == 409
    assert snapshot(client, room)["game"]["scores"][0]["points"] == 100

    assert host_command(client, room, "round/finish").status_code == 200
    next_round = snapshot(client, room)
    assert next_round["game"]["roundNumber"] == 2
    assert next_round["game"]["currentRound"]["phase"] == "intro"


def test_no_winner_manual_reveal_scores_nobody_and_finishes(client: TestClient) -> None:
    room, first, second = prepare_active_round(client)
    for player in (first, second):
        assert buzz(client, room, player).status_code == 200
        assert host_command(client, room, "round/judge", {"correct": False}).status_code == 200

    no_winner = snapshot(client, room)
    assert no_winner["game"]["currentRound"]["modeState"]["currentResponderId"] is None
    assert host_command(client, room, "round/reveal").status_code == 200
    revealed = snapshot(client, room)
    assert revealed["game"]["currentRound"]["result"]["winnerPlayerId"] is None
    assert host_command(client, room, "round/scoreboard").status_code == 200
    assert snapshot(client, room)["game"]["scores"] == []
    assert host_command(client, room, "round/finish").status_code == 200

    assert host_command(client, room, "round/activate").status_code == 200
    assert host_command(client, room, "round/reveal").status_code == 200
    assert host_command(client, room, "round/scoreboard").status_code == 200
    assert host_command(client, room, "round/finish").status_code == 200
    finished = snapshot(client, room)
    assert finished["status"] == "finished"
    assert finished["game"]["currentRound"]["phase"] == "finished"


def test_judging_auth_and_pending_validation(client: TestClient) -> None:
    room, first, _ = prepare_active_round(client)
    other_room = create_room(client)

    no_responder = host_command(client, room, "round/judge", {"correct": True})
    assert no_responder.status_code == 409
    for token in ("invalid", first["playerToken"], other_room["hostToken"]):
        assert host_command(
            client, room, "round/judge", {"correct": True}, token=token
        ).status_code == 401

    assert buzz(client, room, first).status_code == 200
    version = snapshot(client, room)["version"]
    pending_reveal = host_command(client, room, "round/reveal")
    assert pending_reveal.status_code == 409
    assert snapshot(client, room)["version"] == version
    assert host_command(client, room, "round/judge", {"correct": False}).status_code == 200
    assert host_command(client, room, "round/reveal").status_code == 200


def test_rejected_buzz_does_not_broadcast(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    room, first, second = prepare_active_round(client)
    assert buzz(client, room, first).status_code == 200
    broadcast = AsyncMock()
    monkeypatch.setattr(connection_manager, "broadcast_room_updated", broadcast)
    version = snapshot(client, room)["version"]

    response = buzz(client, room, second)

    assert response.status_code == 409
    assert snapshot(client, room)["version"] == version
    broadcast.assert_not_awaited()


def test_concurrent_buzz_accepts_exactly_one_and_broadcasts_once(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    room, first, second = prepare_active_round(client)
    room_code = str(room["roomCode"])
    version = snapshot(client, room)["version"]
    broadcast = AsyncMock()
    monkeypatch.setattr(connection_manager, "broadcast_room_updated", broadcast)

    def submit(player: dict[str, object]):
        with TestClient(app) as thread_client:
            return buzz(thread_client, room, player)

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(submit, (first, second)))

    assert sorted(response.status_code for response in responses) == [200, 409]
    final = snapshot(client, room)
    accepted_index = next(i for i, response in enumerate(responses) if response.status_code == 200)
    accepted_player = (first, second)[accepted_index]
    assert final["version"] == version + 1
    assert final["game"]["currentRound"]["modeState"]["currentResponderId"] == accepted_player["player"]["id"]
    broadcast.assert_awaited_once_with(room_code, version + 1)
