import { beforeEach, describe, expect, it, vi, type Mock } from 'vitest'

import { GuessSongAudioController, type AudioStatus } from './audioController'

describe('GuessSongAudioController', () => {
  let audio: HTMLAudioElement
  let controller: GuessSongAudioController
  let statusChanged: Mock<(status: AudioStatus) => void>

  it('plays reveal once and guards chorus controls across round changes', async () => {
    const reveal = {
      roundId: 'round-1', chorus: true, responderPending: false,
      playback: { mediaUrl: '/api/media/songs/fixture', previewStart: 24.5, previewDuration: 6 },
    }
    await controller.sync(reveal)
    expect(audio.currentTime).toBe(24.5)
    expect(audio.play).toHaveBeenCalledTimes(1)
    audio.currentTime = 27
    await controller.command('round-1', 'pause_chorus')
    await controller.sync({ ...reveal })
    expect(statusChanged).toHaveBeenLastCalledWith('paused')
    expect(audio.currentTime).toBe(27)
    await controller.command('old-round', 'replay_chorus')
    expect(audio.play).toHaveBeenCalledTimes(1)
    await controller.command('round-1', 'resume_chorus')
    expect(audio.currentTime).toBe(27)
    audio.currentTime = 30.5
    audio.dispatchEvent(new Event('timeupdate'))
    expect(statusChanged).toHaveBeenLastCalledWith('chorus-ended')
    await controller.command('round-1', 'replay_chorus')
    expect(audio.currentTime).toBe(24.5)
    audio.dispatchEvent(new Event('ended'))
    expect(statusChanged).toHaveBeenLastCalledWith('chorus-ended')
    await controller.sync({ ...reveal, playback: null, chorus: false })
    await controller.sync({ roundId: null, playback: null, responderPending: false })
    await controller.command('round-1', 'resume_chorus')
    expect(audio.play).toHaveBeenCalledTimes(3)
    await controller.sync({ ...reveal, roundId: 'new-round' })
    expect(audio.play).toHaveBeenCalledTimes(4)
  })

  beforeEach(() => {
    audio = document.createElement('audio')
    vi.spyOn(audio, 'play').mockResolvedValue()
    vi.spyOn(audio, 'pause').mockImplementation(() => {})
    vi.spyOn(audio, 'load').mockImplementation(() => {})
    statusChanged = vi.fn<(status: AudioStatus) => void>()
    controller = new GuessSongAudioController(audio, statusChanged)
    controller.unlock()
  })

  it('seeks to chorus without reloading the same source after preview', async () => {
    const round = { roundId: 'r1', responderPending: false }
    const mediaUrl = '/api/media/songs/fixture'
    await controller.sync({ ...round, playback: { mediaUrl, previewStart: 30, previewDuration: 8 } })
    const loads = vi.mocked(audio.load).mock.calls.length
    const reveal = { ...round, chorus: true, revealMediaUrl: mediaUrl,
      playback: { mediaUrl, previewStart: 60, previewDuration: 30 } }
    await controller.sync(reveal)
    expect(audio.pause).toHaveBeenCalled()
    expect(audio.load).toHaveBeenCalledTimes(loads)
    expect(audio.currentTime).toBe(60)
    await controller.sync({ ...reveal })
    expect(audio.play).toHaveBeenCalledTimes(2)
  })

  it('plays a whole song without chorus, resumes and stops on scoreboard', async () => {
    const round = { roundId: 'r1', playback: null, responderPending: false }
    await controller.sync({ ...round, revealMediaUrl: '/api/media/songs/fixture' })
    await controller.command('stale', 'play_song')
    expect(audio.play).not.toHaveBeenCalled()
    await controller.command('r1', 'play_song')
    expect(audio.currentTime).toBe(0)
    audio.currentTime = 120
    audio.dispatchEvent(new Event('timeupdate'))
    expect(statusChanged).toHaveBeenLastCalledWith('song-playing')
    await controller.command('r1', 'pause_chorus')
    await controller.command('r1', 'resume_chorus')
    expect(audio.currentTime).toBe(120)
    await controller.command('r1', 'stop_music')
    expect(statusChanged).toHaveBeenLastCalledWith('idle')
    await controller.command('r1', 'play_song')
    audio.dispatchEvent(new Event('ended'))
    expect(statusChanged).toHaveBeenLastCalledWith('exhausted')
    await controller.sync(round)
    await controller.command('r1', 'play_song')
    expect(audio.play).toHaveBeenCalledTimes(3)
  })

  it('starts at preview, pauses for buzz, and waits for explicit continue after wrong', async () => {
    const playback = { mediaUrl: '/api/media/songs/song-1', previewStart: 31, previewDuration: 8 }
    await controller.sync({ roundId: 'round-1', playback, responderPending: false })
    expect(audio.currentTime).toBe(31)
    expect(audio.play).toHaveBeenCalledTimes(1)

    audio.currentTime = 34
    await controller.sync({ roundId: 'round-1', playback, responderPending: true })
    expect(audio.pause).toHaveBeenCalled()
    expect(statusChanged).toHaveBeenLastCalledWith('fragment-ended')
    await controller.sync({ roundId: 'round-1', playback, responderPending: false })
    expect(audio.currentTime).toBe(34)
    expect(audio.play).toHaveBeenCalledTimes(1)
    await controller.continueSegment()
    expect(audio.play).toHaveBeenCalledTimes(2)
  })

  it('stops at duration, reveal, and resets on round change', async () => {
    const playback = { mediaUrl: '/api/media/songs/song-1', previewStart: 10, previewDuration: 5 }
    await controller.sync({ roundId: 'round-1', playback, responderPending: false })
    audio.currentTime = 15
    audio.dispatchEvent(new Event('timeupdate'))
    expect(audio.pause).toHaveBeenCalled()

    await controller.sync({ roundId: 'round-1', playback: null, responderPending: false })
    await controller.sync({
      roundId: 'round-2',
      playback: { ...playback, mediaUrl: '/api/media/songs/song-2', previewStart: 20 },
      responderPending: false,
    })
    expect(audio.currentTime).toBe(20)
  })

  it('continues from the current position for one more preview duration', async () => {
    const playback = { mediaUrl: '/api/media/songs/song-1', previewStart: 31, previewDuration: 8 }
    await controller.sync({ roundId: 'round-1', playback, responderPending: false })
    audio.currentTime = 39
    audio.dispatchEvent(new Event('timeupdate'))
    expect(statusChanged).toHaveBeenLastCalledWith('fragment-ended')

    await controller.continueSegment()
    audio.currentTime = 46
    audio.dispatchEvent(new Event('timeupdate'))
    expect(audio.play).toHaveBeenCalledTimes(2)
    audio.currentTime = 47
    audio.dispatchEvent(new Event('timeupdate'))
    expect(statusChanged).toHaveBeenLastCalledWith('fragment-ended')
  })

  it('reports missing media without exposing a path', async () => {
    Object.defineProperty(audio, 'error', { value: { code: 4 }, configurable: true })
    audio.dispatchEvent(new Event('error'))
    expect(statusChanged).toHaveBeenLastCalledWith('missing')
  })
})
