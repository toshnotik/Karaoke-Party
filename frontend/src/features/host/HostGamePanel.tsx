import { Alert, Button } from 'antd'
import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import {
  activateRound,
  continueScreenAudio,
  configureGame,
  finishRound,
  judgeRound,
  rematchGame,
  sendScreenCommand,
  revealRound,
  showScoreboard,
  startGame,
} from '../../api/game'
import { ApiError } from '../../api/client'
import type { RoomSnapshot } from '../../api/types'
import { useRoomStore, type RealtimeStatus } from '../../stores/roomStore'
import type { ScreenCommand } from '../../realtime/events'
import { GameScoreboard } from '../../shared/components/GameScoreboard/GameScoreboard'
import styles from './HostGamePanel.module.scss'

type HostGamePanelProps = {
  room: RoomSnapshot
  hostToken: string
  realtimeStatus: RealtimeStatus
}

type CommandName =
  | 'configure-guess-song'
  | 'start'
  | 'activate'
  | 'reveal'
  | 'scoreboard'
  | 'finish'
  | 'judge-correct'
  | 'judge-wrong'
  | 'continue-audio'
  | 'rematch'
  | 'pause_chorus'
  | 'resume_chorus'
  | 'replay_chorus'

function availableCommands(room: RoomSnapshot): CommandName[] {
  if (room.game.status === 'lobby') return ['configure-guess-song']
  if (room.game.status === 'ready') return ['start']
  if (room.game.status === 'finished') return ['rematch']
  if (room.game.status !== 'playing') return []
  switch (room.game.currentRound?.phase) {
    case 'intro': return ['activate']
    case 'active':
      return room.game.currentRound.modeState?.currentResponderId
        ? ['judge-correct', 'judge-wrong']
        : ['continue-audio', 'reveal']
    case 'reveal': return ['scoreboard']
    case 'scoreboard': return ['finish']
    default: return []
  }
}

export function HostGamePanel({ room, hostToken, realtimeStatus }: HostGamePanelProps) {
  const [running, setRunning] = useState<CommandName | null>(null)
  const pending = useRef(false)
  const [error, setError] = useState<string | null>(null)
  const available = availableCommands(room)
  const round = room.game.currentRound
  const responder = room.players.find(
    (player) => player.id === round?.modeState?.currentResponderId,
  )
  const winner = room.players.find(
    (player) => player.id === round?.result?.winnerPlayerId,
  )
  const points = new Map(room.game.scores.filter((score) => score.targetType === 'player').map((score) => [score.targetId, score.points]))
  const highestScore = Math.max(0, ...room.players.map(({ id }) => points.get(id) ?? 0))
  const leaders = room.players.filter(({ id }) => (points.get(id) ?? 0) === highestScore)
  const commands: Array<{
    name: CommandName
    label: string
    run: () => Promise<unknown>
  }> = [
    {
      name: 'rematch',
      label: 'Новая игра',
      run: async () => {
        const snapshot = await rematchGame(room.roomCode, hostToken)
        const store = useRoomStore.getState()
        if (store.room?.roomCode === snapshot.roomCode && store.room.version <= snapshot.version) {
          store.setRoom(snapshot)
        }
      },
    },
    {
      name: 'continue-audio',
      label: 'Продолжить фрагмент',
      run: () => continueScreenAudio(room.roomCode, hostToken, round?.id),
    },
    {
      name: 'configure-guess-song',
      label: 'Угадай мелодию',
      run: () => configureGame(room.roomCode, hostToken, 'guess_song'),
    },
    {
      name: 'start',
      label: 'Начать игру',
      run: () => startGame(room.roomCode, hostToken),
    },
    {
      name: 'activate',
      label: 'Запустить фрагмент',
      run: () => activateRound(room.roomCode, hostToken),
    },
    {
      name: 'judge-correct',
      label: 'Верно',
      run: () => judgeRound(room.roomCode, hostToken, true),
    },
    {
      name: 'judge-wrong',
      label: 'Неверно',
      run: () => judgeRound(room.roomCode, hostToken, false),
    },
    {
      name: 'reveal',
      label: 'Показать ответ',
      run: () => revealRound(room.roomCode, hostToken),
    },
    {
      name: 'scoreboard',
      label: 'Показать результаты',
      run: () => showScoreboard(room.roomCode, hostToken),
    },
    {
      name: 'finish',
      label: room.game.roundNumber === room.game.totalRounds ? 'Завершить игру' : 'Следующий раунд',
      run: () => finishRound(room.roomCode, hostToken),
    },
  ]

  const execute = async (command: (typeof commands)[number]) => {
    if (pending.current) return
    pending.current = true
    setRunning(command.name)
    setError(null)
    try {
      await command.run()
    } catch (commandError) {
      setError(commandErrorMessage(command.name, commandError))
    } finally {
      pending.current = false
      setRunning(null)
    }
  }

  return (
    <section className={styles.panel} aria-labelledby="game-panel-title">
      <div>
        <p>Угадай мелодию · Раунд {room.game.roundNumber || '—'}</p>
        <h2 id="game-panel-title">
          {responder ? `Отвечает ${responder.name}` : panelTitle(room)}
        </h2>
      </div>
      {room.game.status === 'finished' && (
        <>
          {leaders.length > 0 && <p>{leaders.length === 1 ? 'Победитель' : 'Лидеры'}: {leaders.map(({ name }) => name).join(', ')} · {highestScore}</p>}
          <Link to="/">На главную</Link>
        </>
      )}
      <div className={styles.commands}>
        {commands.filter((command) => available.includes(command.name)).map((command) => (
          <Button
            key={command.name}
            disabled={running !== null || realtimeStatus !== 'connected' || (command.name === 'start' && room.players.length === 0)}
            loading={running === command.name}
            onClick={() => void execute(command)}
          >
            {command.label}
          </Button>
        ))}
      </div>
      {room.game.status === 'ready' && room.players.length === 0 && (
        <Alert type="warning" showIcon title="Для начала игры нужен хотя бы один игрок" />
      )}
      {round?.phase === 'reveal' && round.result?.song && (
        <div className={styles.reveal}>
          <strong>{round.result.song.title}</strong>
          <span>{round.result.song.artist}{round.result.song.year ? ` · ${round.result.song.year}` : ''}</span>
          <span>{winner ? `Угадал: ${winner.name} · +100 очков` : 'Никто не угадал'}</span>
          {round.result.chorusAvailable && (
            <section aria-label="Припев">
              <h3>Припев</h3>
              <div className={styles.commands}>
                {([
                  ['pause_chorus', 'Пауза'],
                  ['resume_chorus', 'Продолжить'],
                  ['replay_chorus', 'Повторить припев'],
                ] as const satisfies readonly (readonly [ScreenCommand, string])[]).map(([name, label]) => (
                  <Button key={name} disabled={running !== null || realtimeStatus !== 'connected'}
                    loading={running === name}
                    onClick={() => void execute({ name, label, run: () => sendScreenCommand(room.roomCode, hostToken, name, round.id) })}>
                    {label}
                  </Button>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
      {room.game.status !== 'lobby' && (
        <GameScoreboard players={room.players} scores={room.game.scores} compact />
      )}
      {error && <Alert type="error" showIcon title={error} />}
    </section>
  )
}

function commandErrorMessage(command: CommandName, error: unknown): string {
  if (error instanceof ApiError && error.status === 401) {
    return 'Нет доступа к управлению этой комнатой.'
  }
  if (command === 'start') {
    return 'Не удалось начать игру. Проверьте, что подключён хотя бы один игрок.'
  }
  if (command === 'continue-audio') {
    return 'Сначала дождитесь активного раунда или оцените ответ игрока.'
  }
  return 'Не удалось выполнить действие. Проверьте соединение и текущее состояние игры.'
}

function panelTitle(room: RoomSnapshot): string {
  if (room.game.status === 'lobby') return 'Выберите игру'
  if (room.game.status === 'ready') return 'Комната готова'
  if (room.game.status === 'finished') return 'Игра окончена'
  switch (room.game.currentRound?.phase) {
    case 'intro': return 'Раунд готов'
    case 'active': return 'Игроки слушают...'
    case 'reveal': return room.game.currentRound.result?.song?.title ?? 'Ответ открыт'
    case 'scoreboard': return 'Текущие результаты'
    default: return 'Управление игрой'
  }
}
