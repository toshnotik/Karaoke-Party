import pytest
from fastapi.testclient import TestClient

from app.api import admin
from app.main import app
from app.rooms.store import room_store


@pytest.fixture
def setup(tmp_path, monkeypatch):
    room_store.clear()
    admin._sessions.clear()
    admin._attempts.clear()
    monkeypatch.setenv("ADMIN_PASSWORD", "test-password")
    monkeypatch.setattr(admin, "settings", type("Settings", (), {"song_media_path": tmp_path})())
    for name in ("test.mp3", "other.mp3"):
        (tmp_path / name).write_bytes(b"fixture")
    with TestClient(app) as client:
        yield client
    room_store.clear()


def test_admin_session(setup, monkeypatch):
    client = setup
    assert client.get("/api/admin/songs").status_code == 401
    monkeypatch.delenv("ADMIN_PASSWORD")
    assert client.post("/api/admin/login", json={"password": "test-password"}).status_code == 503
    monkeypatch.setenv("ADMIN_PASSWORD", "test-password")
    token = client.post("/api/admin/login", json={"password": "test-password"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/admin/me", headers=headers).status_code == 200
    assert client.post("/api/admin/logout", headers=headers).status_code == 204
    assert client.get("/api/admin/me", headers=headers).status_code == 401
    for _ in range(5):
        assert client.post("/api/admin/login", json={"password": "wrong"}).status_code == 401
    assert client.post("/api/admin/login", json={"password": "test-password"}).status_code == 429


def test_admin_catalog_guards_ready_game_and_preserves_media(setup, tmp_path):
    client = setup
    token = client.post("/api/admin/login", json={"password": "test-password"}).json()["token"]
    auth = {"Authorization": f"Bearer {token}"}
    body = dict(title="Title (zaycev.net)", artist="Artist", audio_file="test.mp3",
                preview_start=0, preview_duration=8)
    url = "/api/admin/songs"
    assert client.post(url, headers=auth, json={**body, "audio_file": "../test.mp3"}).status_code == 422
    assert client.post(url, headers=auth, json={**body, "chorus_start": 30}).status_code == 422
    created = client.post(url, headers=auth, json=body)
    assert created.status_code == 201
    assert created.json()["title"] == "Title"
    assert client.post(url, headers=auth, json=body).status_code == 409
    target = f"{url}/{created.json()['id']}"
    room = client.post("/api/rooms").json()
    host = {"Authorization": f"Bearer {room['hostToken']}"}
    game = f"/api/rooms/{room['roomCode']}/game"
    assert client.get(url, headers=host).status_code == 401
    assert client.post(f"{game}/configure", headers=host, json={"mode": "guess_song"}).status_code == 200
    assert client.delete(target, headers=auth).status_code == 409
    assert client.patch(target, headers=auth, json={**body, "audio_file": "other.mp3"}).status_code == 409
    assert client.patch(target, headers=auth, json={"title": "New"}).status_code == 200
    mode = room_store.get_room(room["roomCode"]).game.mode_instance
    assert mode.create_round(1).mode_state.song.title == "Title"
    room_store.clear()
    assert client.delete(target, headers=auth).status_code == 204
    assert client.get(target, headers=auth).status_code == 404
    assert (tmp_path / "test.mp3").is_file()
