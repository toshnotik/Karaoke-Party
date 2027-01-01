import { apiBaseUrl } from '../../api/client'
import type { ScreenPlayback } from '../../api/types'

export type PlaybackState = {
  roundId: string | null
  playback: ScreenPlayback | null
  responderPending: boolean
  chorus?: boolean
  revealMediaUrl?: string | null
}

export type AudioStatus = 'idle' | 'playing' | 'song-playing' | 'paused' | 'chorus-ended' | 'fragment-ended' | 'exhausted' | 'missing' | 'error'

export class GuessSongAudioController {
  private unlocked = false
  private roundId: string | null = null
  private playback: ScreenPlayback | null = null
  private endAt = 0
  private started = false
  private chorus = false
  private fullSong = false
  private revealMediaUrl: string | null = null
  private responderPending = false
  private generation = 0

  constructor(
    private readonly audio: HTMLAudioElement,
    private readonly onStatusChange: (status: AudioStatus) => void,
  ) {
    audio.addEventListener('timeupdate', this.stopAtBoundary)
    audio.addEventListener('ended', this.handleMediaEnded)
    audio.addEventListener('error', this.handleError)
  }

  unlock(): void {
    this.unlocked = true
  }

  async sync({ roundId, playback, responderPending, chorus = false, revealMediaUrl = null }: PlaybackState): Promise<void> {
    if (this.roundId !== roundId || this.chorus !== chorus || this.revealMediaUrl !== revealMediaUrl) {
      this.resetRound(roundId, playback?.mediaUrl)
    }
    this.revealMediaUrl = revealMediaUrl
    this.chorus = chorus
    this.responderPending = responderPending
    this.playback = playback
    if (this.fullSong) return
    if (playback === null) {
      this.pause()
      this.onStatusChange('idle')
      return
    }

    const source = `${apiBaseUrl}${playback.mediaUrl}`
    if (this.audio.src !== source) {
      this.audio.src = source
      this.audio.currentTime = playback.previewStart
    }
    if (responderPending) {
      this.pause()
      this.onStatusChange('fragment-ended')
      return
    }
    if (!this.started && this.unlocked) {
      this.started = true
      this.audio.currentTime = playback.previewStart
      this.endAt = playback.previewStart + playback.previewDuration
      await this.playCurrentSegment()
    }
  }

  async continueSegment(): Promise<void> {
    if (!this.playback || !this.started || this.chorus || this.responderPending) return
    const duration = this.audio.duration
    if (Number.isFinite(duration) && this.audio.currentTime >= duration) {
      this.handleMediaEnded()
      return
    }
    this.endAt = this.audio.currentTime + this.playback.previewDuration
    if (Number.isFinite(duration)) {
      this.endAt = Math.min(this.endAt, duration)
    }
    await this.playCurrentSegment()
  }

  async retry(): Promise<void> {
    if ((!this.playback && !this.fullSong) || this.responderPending) return
    await this.playCurrentSegment()
  }

  async command(roundId: string, command: import('../../realtime/events').ScreenCommand): Promise<void> {
    if (roundId !== this.roundId || !this.unlocked) return
    if (command === 'continue_audio') return this.continueSegment()
    if (command === 'play_song' && this.revealMediaUrl) {
      this.pause()
      this.fullSong = true
      this.endAt = Infinity
      const source = `${apiBaseUrl}${this.revealMediaUrl}`
      if (this.audio.src !== source) this.audio.src = source
      this.audio.currentTime = 0
      return this.playCurrentSegment()
    }
    if (command === 'stop_music') {
      this.pause()
      this.onStatusChange('idle')
      return
    }
    if (this.fullSong && command !== 'replay_chorus') {
      if (command === 'pause_chorus') {
        this.pause()
        this.onStatusChange('paused')
      } else if (!this.audio.ended) {
        await this.playCurrentSegment()
      }
      return
    }
    if (!this.chorus || !this.playback) return
    if (command === 'pause_chorus') {
      if (this.audio.currentTime >= this.endAt || this.audio.ended) return
      this.pause()
      this.onStatusChange('paused')
      return
    }
    if (command === 'replay_chorus') {
      this.pause()
      this.fullSong = false
      this.endAt = this.playback.previewStart + this.playback.previewDuration
      this.audio.currentTime = this.playback.previewStart
    }
    if (this.audio.currentTime < this.endAt && (command === 'replay_chorus' || !this.audio.ended)) {
      await this.playCurrentSegment()
    }
  }

  destroy(): void {
    this.pause()
    this.audio.removeEventListener('timeupdate', this.stopAtBoundary)
    this.audio.removeEventListener('ended', this.handleMediaEnded)
    this.audio.removeEventListener('error', this.handleError)
    this.audio.removeAttribute('src')
  }

  private resetRound(roundId: string | null, nextMediaUrl?: string): void {
    this.pause()
    this.roundId = roundId
    this.playback = null
    this.started = false
    this.fullSong = false
    this.endAt = 0
    if (!nextMediaUrl || this.audio.src !== `${apiBaseUrl}${nextMediaUrl}`) {
      this.audio.removeAttribute('src')
      this.audio.load()
    }
    this.onStatusChange('idle')
  }

  private async playCurrentSegment(): Promise<void> {
    if (!this.unlocked) return
    const generation = ++this.generation
    if (Number.isFinite(this.audio.duration) && this.audio.currentTime >= this.audio.duration) {
      this.handleMediaEnded()
      return
    }
    try {
      await this.audio.play()
      if (generation === this.generation) this.onStatusChange(this.fullSong ? 'song-playing' : 'playing')
    } catch {
      if (generation === this.generation) this.onStatusChange(this.audio.error?.code === 4 ? 'missing' : 'error')
    }
  }

  private pause(): void {
    this.generation++
    this.audio.pause()
  }

  private readonly stopAtBoundary = () => {
    if (this.playback && this.endAt > 0 && this.audio.currentTime >= this.endAt) {
      this.pause()
      const duration = this.audio.duration
      this.onStatusChange(
        this.chorus ? 'chorus-ended' : Number.isFinite(duration) && this.audio.currentTime >= duration
          ? 'exhausted'
          : 'fragment-ended',
      )
    }
  }

  private readonly handleMediaEnded = () => {
    if (!this.playback && !this.fullSong) return
    this.pause()
    this.onStatusChange(this.chorus && !this.fullSong ? 'chorus-ended' : 'exhausted')
  }

  private readonly handleError = () => {
    this.pause()
    this.onStatusChange(this.audio.error?.code === 4 ? 'missing' : 'error')
  }
}
