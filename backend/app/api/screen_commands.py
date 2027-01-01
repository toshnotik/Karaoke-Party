from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.api.auth import require_host
from app.game.errors import InvalidGameState
from app.game.modes.guess_song import GuessSongRoundState
from app.game.state import GameStatus, RoundPhase
from app.realtime.manager import connection_manager
from app.realtime.messages import ScreenCommand
from app.rooms.models import Room
from app.rooms.store import RoomNotFoundError, room_store


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class ScreenCommandRequest(ApiModel):
    command: ScreenCommand
    round_id: str | None = None


class ScreenCommandResponse(ApiModel):
    command: ScreenCommand


router = APIRouter(prefix="/rooms/{room_code}/screen/commands", tags=["screen"])


def _validate_command(room: Room, request: ScreenCommandRequest) -> str:
    round_state = room.game.current_round
    if (
        room.game.status is not GameStatus.PLAYING
        or room.game.mode != "guess_song"
        or round_state is None
        or not isinstance(round_state.mode_state, GuessSongRoundState)
    ):
        raise InvalidGameState("Audio can only continue during an active Guess Song round")
    if request.round_id is not None and request.round_id != round_state.id:
        raise InvalidGameState("The round has changed")
    if request.command == "continue_audio":
        if round_state.phase is not RoundPhase.ACTIVE:
            raise InvalidGameState("Preview requires an active round")
        if round_state.mode_state.current_responder_id is not None:
            raise InvalidGameState("Judge the current responder before continuing audio")
    elif (
        request.round_id is None
        or round_state.phase is not RoundPhase.REVEAL
    ):
        raise InvalidGameState("Music controls require the current reveal round")
    elif request.command == "replay_chorus" and round_state.mode_state.song.chorus_start is None:
        raise InvalidGameState("No chorus is configured")
    return round_state.id


@router.post("", response_model=ScreenCommandResponse, status_code=status.HTTP_202_ACCEPTED)
async def send_screen_command(
    room_code: str,
    request: ScreenCommandRequest,
    _: Annotated[None, Depends(require_host)],
) -> ScreenCommandResponse:
    try:
        mutation = room_store.mutate_room(room_code, lambda room: _validate_command(room, request))
    except RoomNotFoundError as error:
        raise HTTPException(status_code=404, detail="Room not found") from error
    except InvalidGameState as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    await connection_manager.broadcast_screen_command(room_code, request.command, mutation.value)
    return ScreenCommandResponse(command=request.command)
