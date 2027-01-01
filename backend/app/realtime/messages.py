from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

ScreenCommand = Literal[
    "continue_audio", "pause_chorus", "resume_chorus", "replay_chorus", "play_song", "stop_music",
]


class RoomEvent(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    type: Literal["room.connected", "room.updated"]
    room_code: str
    version: int


class ScreenCommandEvent(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    type: Literal["screen.command"] = "screen.command"
    room_code: str
    command: ScreenCommand
    round_id: str


def room_connected(room_code: str, version: int) -> RoomEvent:
    return RoomEvent(
        type="room.connected",
        room_code=room_code,
        version=version,
    )


def room_updated(room_code: str, version: int) -> RoomEvent:
    return RoomEvent(
        type="room.updated",
        room_code=room_code,
        version=version,
    )


def screen_command(room_code: str, command: ScreenCommand, round_id: str) -> ScreenCommandEvent:
    return ScreenCommandEvent(room_code=room_code, command=command, round_id=round_id)
