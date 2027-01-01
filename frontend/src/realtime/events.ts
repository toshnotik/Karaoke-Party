export type RoomConnectedEvent = {
  type: 'room.connected'
  roomCode: string
  version: number
}

export type RoomUpdatedEvent = {
  type: 'room.updated'
  roomCode: string
  version: number
}

export type ScreenCommand = 'continue_audio' | 'pause_chorus' | 'resume_chorus' | 'replay_chorus' | 'play_song' | 'stop_music'

export type ScreenCommandEvent = {
  type: 'screen.command'
  roomCode: string
  command: ScreenCommand
  roundId: string
}

export type RoomEvent = RoomConnectedEvent | RoomUpdatedEvent | ScreenCommandEvent

export function parseRoomEvent(data: string): RoomEvent | null {
  let value: unknown
  try {
    value = JSON.parse(data) as unknown
  } catch {
    return null
  }

  if (typeof value !== 'object' || value === null) {
    return null
  }

  const event = value as Record<string, unknown>
  if (event.type === 'screen.command') {
    const command = event.command
    if (typeof event.roomCode !== 'string' || typeof event.roundId !== 'string' ||
      (command !== 'continue_audio' && command !== 'pause_chorus' &&
        command !== 'resume_chorus' && command !== 'replay_chorus' && command !== 'play_song' && command !== 'stop_music')) {
      return null
    }
    return { type: event.type, roomCode: event.roomCode, command, roundId: event.roundId }
  }

  if ((event.type !== 'room.connected' && event.type !== 'room.updated') ||
      typeof event.roomCode !== 'string' || typeof event.version !== 'number') {
    return null
  }

  return {
    type: event.type,
    roomCode: event.roomCode,
    version: event.version,
  }
}
