import { Button, Input, message, type InputRef } from 'antd'
import { useRef } from 'react'
import { Link, useParams } from 'react-router-dom'

import { useRoomSynchronization } from '../../realtime/useRoomSynchronization'
import { Brand } from '../../shared/components/Brand/Brand'
import { ConnectionStatus } from '../../shared/components/ConnectionStatus/ConnectionStatus'
import { PlayerRoster } from '../../shared/components/PlayerRoster/PlayerRoster'
import { RoomPageState } from '../../shared/components/RoomPageState/RoomPageState'
import { getHostToken } from '../../shared/storage/roomTokens'
import { useRoomStore } from '../../stores/roomStore'
import { HostGamePanel } from './HostGamePanel'
import styles from './HostPage.module.scss'

export function HostPage() {
  const roomCode = useParams().roomCode?.toUpperCase() ?? ''
  const hostToken = getHostToken(roomCode)
  const hasHostAccess = hostToken !== null
  const { room, loading, error, realtimeStatus } = useRoomStore()
  useRoomSynchronization(roomCode, hasHostAccess && roomCode.length > 0, hostToken ?? undefined)
  const screenInput = useRef<InputRef>(null)

  if (!hasHostAccess) {
    return (
      <RoomPageState
        title="Нет доступа ведущего"
        message="Создайте новую игру на главной странице этого браузера."
      />
    )
  }
  if (loading && room === null) return <RoomPageState loading />
  if (error || room === null) {
    return <RoomPageState message={error?.message} />
  }

  const screenUrl = `${window.location.origin}/screen/${roomCode}`
  const copyScreen = async () => {
    try {
      await navigator.clipboard.writeText(screenUrl)
      void message.success('Ссылка скопирована')
    } catch {
      screenInput.current?.focus({ cursor: 'all' })
      if (document.execCommand('copy')) void message.success('Ссылка скопирована')
      else void message.info('Скопируйте выделенную ссылку')
    }
  }

  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <Brand compact />
        <ConnectionStatus status={realtimeStatus} />
      </header>

      <section className={styles.roomHeader}>
        <div>
          <p className={styles.kicker}>Панель ведущего</p>
          <h1>Комната <span>{room.roomCode}</span></h1>
          <p>Игроков: {room.players.length}</p>
        </div>
        <div className={styles.screenLink}>
          <Input ref={screenInput} aria-label="Ссылка на экран" readOnly value={screenUrl} onFocus={(event) => event.target.select()} />
          <Button size="large" href={screenUrl} target="_blank" rel="noopener noreferrer">Открыть экран</Button>
          <Button size="large" onClick={() => void copyScreen()}>Копировать ссылку</Button>
        </div>
      </section>

      {(room.game.status === 'lobby' || room.game.status === 'ready') && <section className={styles.lobby}>
        <div className={styles.sectionHeading}>
          <div><p>Лобби</p><h2>Участники</h2></div>
          <span>{room.players.length}</span>
        </div>
        <PlayerRoster players={room.players} />
      </section>}

      {(room.game.mode === null || room.game.mode === 'guess_song') && hostToken && (
        <HostGamePanel key={room.game.currentRound?.id ?? room.game.status} room={room} hostToken={hostToken} realtimeStatus={realtimeStatus} />
      )}

      <footer className={styles.actions}>
        <Link to="/">На главную</Link>
      </footer>
    </main>
  )
}
