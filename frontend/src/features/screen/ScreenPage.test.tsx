import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'

import type { ScreenSnapshot } from '../../api/types'
import type { ScreenCommandEvent } from '../../realtime/events'
import { roomSnapshot } from '../../test/fixtures'
import { ScreenPage } from './ScreenPage'

let currentScreen: ScreenSnapshot
let onCommand: (event: ScreenCommandEvent) => void
let changeAudioStatus: ((status: string) => void) | undefined
const continueSegment = vi.fn()
vi.mock('../../realtime/useScreenSynchronization', () => ({
  useScreenSynchronization: (_roomCode: string, handler: typeof onCommand) => {
    onCommand = handler
    return { screen: currentScreen, loading: false, error: null, realtimeStatus: 'connected' }
  },
}))
vi.mock('./audioController', () => ({
  GuessSongAudioController: class {
    constructor(_audio: HTMLAudioElement, onStatusChange: (status: string) => void) {
      changeAudioStatus = onStatusChange
    }
    unlock = vi.fn()
    sync = vi.fn()
    command = continueSegment
    retry = vi.fn()
    destroy = vi.fn()
  },
}))

const players = [
  { id: 'a', name: 'Аня', participationType: 'remote' as const },
  { id: 'b', name: 'Борис', participationType: 'remote' as const },
]

function makeScreen(): ScreenSnapshot {
  return { ...roomSnapshot(1, players), playback: null }
}

function renderScreen() {
  return render(<MemoryRouter initialEntries={['/screen/K7PM']}><Routes>
    <Route path="/screen/:roomCode" element={<ScreenPage />} />
  </Routes></MemoryRouter>)
}

beforeEach(() => {
  currentScreen = makeScreen()
  continueSegment.mockReset()
})

it('keeps lobby behind an explicit audio unlock', async () => {
  renderScreen()
  expect(screen.getByText('Включить игровой экран')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Готов к игре' }))
  expect(screen.getByText('Код комнаты')).toBeInTheDocument()
})

it('shows intro, listening, responder, and reveal states', async () => {
  currentScreen.status = 'playing'
  currentScreen.game = {
    mode: 'guess_song', status: 'playing', roundNumber: 1, totalRounds: 2, scores: [],
    currentRound: { id: 'r1', number: 1, phase: 'intro', prompt: 'Guess', result: null,
      modeState: { currentResponderId: null, excludedPlayerIds: [] } },
  }
  const view = renderScreen()
  await userEvent.click(screen.getByRole('button', { name: 'Готов к игре' }))
  expect(screen.getByText('Угадай мелодию')).toBeInTheDocument()
  expect(screen.queryByText('Песня')).not.toBeInTheDocument()

  currentScreen.game.currentRound!.phase = 'active'
  view.rerender(<MemoryRouter initialEntries={['/screen/K7PM']}><Routes><Route path="/screen/:roomCode" element={<ScreenPage />} /></Routes></MemoryRouter>)
  expect(screen.getByText('Слушаем...')).toBeInTheDocument()
  currentScreen.game.currentRound!.modeState!.currentResponderId = 'b'
  view.rerender(<MemoryRouter initialEntries={['/screen/K7PM']}><Routes><Route path="/screen/:roomCode" element={<ScreenPage />} /></Routes></MemoryRouter>)
  expect(screen.getByText('Борис')).toBeInTheDocument()

  currentScreen.game.currentRound!.phase = 'reveal'
  currentScreen.game.currentRound!.result = {
    answer: null, correctPlayerIds: ['b'], winnerPlayerId: 'b',
    song: { title: 'Песня', artist: 'Артист', year: 2001 },
  }
  view.rerender(<MemoryRouter initialEntries={['/screen/K7PM']}><Routes><Route path="/screen/:roomCode" element={<ScreenPage />} /></Routes></MemoryRouter>)
  expect(screen.getByText('Песня')).toBeInTheDocument()
  expect(screen.getByText(/Угадал: Борис/)).toBeInTheDocument()
})

it('shows sorted scoreboard and finished state', async () => {
  currentScreen.status = 'playing'
  currentScreen.game = {
    mode: 'guess_song', status: 'playing', roundNumber: 1, totalRounds: 1,
    scores: [{ targetType: 'player', targetId: 'b', points: 100 }],
    currentRound: { id: 'r1', number: 1, phase: 'scoreboard', prompt: 'Guess', result: null, modeState: null },
  }
  const view = renderScreen()
  await userEvent.click(screen.getByRole('button', { name: 'Готов к игре' }))
  expect(screen.getAllByRole('listitem')[0]).toHaveTextContent('Борис')
  currentScreen.status = 'finished'; currentScreen.game.status = 'finished'
  view.rerender(<MemoryRouter initialEntries={['/screen/K7PM']}><Routes><Route path="/screen/:roomCode" element={<ScreenPage />} /></Routes></MemoryRouter>)
  expect(screen.getByText('Игра окончена')).toBeInTheDocument()
  expect(screen.getByText('Победитель: Борис · 100')).toBeInTheDocument()
})

it('shows fragment ended without changing the active round and handles continue command', async () => {
  currentScreen.status = 'playing'
  currentScreen.game = {
    mode: 'guess_song', status: 'playing', roundNumber: 1, totalRounds: 2, scores: [],
    currentRound: { id: 'r1', number: 1, phase: 'active', prompt: 'Guess', result: null,
      modeState: { currentResponderId: null, excludedPlayerIds: [] } },
  }
  renderScreen()
  await userEvent.click(screen.getByRole('button', { name: 'Готов к игре' }))
  act(() => changeAudioStatus?.('fragment-ended'))
  expect(screen.getByText('Фрагмент закончился')).toBeInTheDocument()
  expect(currentScreen.game.currentRound?.phase).toBe('active')

  onCommand({ type: 'screen.command', roomCode: 'K7PM', command: 'continue_audio', roundId: 'r1' })
  expect(continueSegment).toHaveBeenCalledWith('r1', 'continue_audio')
})

it('shows all tied leaders including a zero-score finish', async () => {
  currentScreen.status = 'finished'
  currentScreen.game.status = 'finished'
  currentScreen.game.scores = []
  renderScreen()
  await userEvent.click(screen.getByRole('button', { name: 'Готов к игре' }))
  expect(screen.getByText('Лидеры: Аня, Борис · 0')).toBeInTheDocument()
})
