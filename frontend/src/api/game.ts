import { apiRequest } from './client'
import type { CommandResponse, RoomSnapshot } from './types'
import type { ScreenCommand } from '../realtime/events'

type ActionValue = string | number | boolean | null

function authorization(token: string): Record<string, string> {
  return { Authorization: `Bearer ${token}` }
}

function hostCommand<T = CommandResponse>(
  roomCode: string,
  hostToken: string,
  path: string,
  body?: object,
): Promise<T> {
  return apiRequest(
    `/api/rooms/${encodeURIComponent(roomCode)}/game/${path}`,
    {
      method: 'POST',
      headers: {
        ...authorization(hostToken),
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    },
  )
}

export function rematchGame(roomCode: string, hostToken: string): Promise<RoomSnapshot> {
  return hostCommand<RoomSnapshot>(roomCode, hostToken, 'rematch')
}

export function endGame(roomCode: string, hostToken: string): Promise<CommandResponse> {
  return hostCommand(roomCode, hostToken, 'end')
}

export function configureGame(
  roomCode: string,
  hostToken: string,
  mode: string,
): Promise<CommandResponse> {
  return hostCommand(roomCode, hostToken, 'configure', { mode })
}

export function startGame(
  roomCode: string,
  hostToken: string,
): Promise<CommandResponse> {
  return hostCommand(roomCode, hostToken, 'start')
}

export function activateRound(
  roomCode: string,
  hostToken: string,
): Promise<CommandResponse> {
  return hostCommand(roomCode, hostToken, 'round/activate')
}

export function revealRound(
  roomCode: string,
  hostToken: string,
): Promise<CommandResponse> {
  return hostCommand(roomCode, hostToken, 'round/reveal')
}

export function showScoreboard(
  roomCode: string,
  hostToken: string,
): Promise<CommandResponse> {
  return hostCommand(roomCode, hostToken, 'round/scoreboard')
}

export function finishRound(
  roomCode: string,
  hostToken: string,
): Promise<CommandResponse> {
  return hostCommand(roomCode, hostToken, 'round/finish')
}

export function judgeRound(
  roomCode: string,
  hostToken: string,
  correct: boolean,
): Promise<CommandResponse> {
  return hostCommand(roomCode, hostToken, 'round/judge', { correct })
}

export function submitPlayerAction(
  roomCode: string,
  playerToken: string,
  actionType: string,
  value?: ActionValue,
): Promise<CommandResponse> {
  return apiRequest(
    `/api/rooms/${encodeURIComponent(roomCode)}/game/actions`,
    {
      method: 'POST',
      headers: {
        ...authorization(playerToken),
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        actionType,
        ...(value === undefined ? {} : { value }),
      }),
    },
  )
}

export function continueScreenAudio(
  roomCode: string,
  hostToken: string,
  roundId?: string,
): Promise<{ command: ScreenCommand }> {
  return sendScreenCommand(roomCode, hostToken, 'continue_audio', roundId)
}

export function sendScreenCommand(
  roomCode: string, hostToken: string, command: ScreenCommand, roundId?: string,
): Promise<{ command: ScreenCommand }> {
  return apiRequest(
    `/api/rooms/${encodeURIComponent(roomCode)}/screen/commands`,
    {
      method: 'POST',
      headers: {
        ...authorization(hostToken),
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ command, roundId }),
    },
  )
}
