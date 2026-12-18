import { useEffect, useRef, useState } from 'react'

import { getScreenRoom } from '../api/rooms'
import type { ScreenSnapshot } from '../api/types'
import type { RealtimeStatus } from '../stores/roomStore'
import { RoomSynchronizer } from './roomSynchronizer'
import type { ScreenCommandEvent } from './events'

type ScreenSynchronization = {
  screen: ScreenSnapshot | null
  loading: boolean
  error: string | null
  realtimeStatus: RealtimeStatus
}

export function useScreenSynchronization(
  roomCode: string,
  onCommand: (event: ScreenCommandEvent) => void,
): ScreenSynchronization {
  const screenRef = useRef<ScreenSnapshot | null>(null)
  const [state, setState] = useState<ScreenSynchronization>({
    screen: null,
    loading: true,
    error: null,
    realtimeStatus: 'disconnected',
  })

  useEffect(() => {
    screenRef.current = null
    setState({ screen: null, loading: true, error: null, realtimeStatus: 'disconnected' })
    const synchronizer = new RoomSynchronizer<ScreenSnapshot>({
      roomCode,
      getRoom: () => screenRef.current,
      loadRoom: async () => {
        try {
          const screen = await getScreenRoom(roomCode)
          screenRef.current = screen
          setState((current) => ({ ...current, screen, loading: false, error: null }))
          return screen
        } catch (error) {
          setState((current) => ({
            ...current,
            loading: false,
            error: error instanceof Error ? error.message : 'Не удалось загрузить экран',
          }))
          throw error
        }
      },
      setRealtimeStatus: (realtimeStatus) =>
        setState((current) => ({ ...current, realtimeStatus })),
      onScreenCommand: (event) => {
        const screen = screenRef.current
        if (screen?.roomCode === event.roomCode && screen.game.currentRound?.id === event.roundId) {
          if (event.command === 'continue_audio' ? screen.playback : screen.chorusPlayback) {
            onCommand(event)
          }
        }
      },
    })
    void synchronizer.start()
    return () => synchronizer.stop()
  }, [roomCode, onCommand])

  return state
}
