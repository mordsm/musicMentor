/**
 * Generation-tokenized Audio & Speech Coordinator for MusicMentor Private Lesson (§7).
 *
 * Guarantees:
 * - Zero overlapping teacher speech and demonstration playback.
 * - Uses actual SpeechSynthesisUtterance onend/onerror callbacks + bounded watchdogs (T08).
 * - Immediate cancellation of speech, timers, and demo audio on pause/stop/disconnect/skip (T09).
 * - Rejects all stale callbacks via generation tokens (T07).
 * - Graceful caption-only fallback when SpeechSynthesis is unavailable or muted (T15).
 */
(() => {
  "use strict";

  class TeacherAudioCoordinator {
    constructor({
      createUtterance,
      isVoiceEnabled,
      runDemo,
      stopDemo,
      minWatchdogMs = 2800,
      maxWatchdogMs = 14000,
      captionFallbackMs = 850,
      onAudioStart = null,
      onAudioEnd = null,
    }) {
      this._createUtterance = createUtterance;
      this._isVoiceEnabled = isVoiceEnabled;
      this._runDemo = runDemo;
      this._stopDemo = stopDemo;
      this._minWatchdogMs = minWatchdogMs;
      this._maxWatchdogMs = maxWatchdogMs;
      this._captionFallbackMs = captionFallbackMs;
      this._onAudioStart = typeof onAudioStart === "function" ? onAudioStart : null;
      this._onAudioEnd = typeof onAudioEnd === "function" ? onAudioEnd : null;
      this._activeToken = 0;
      this._lastExecutedToken = 0;
      this._sessionId = null;
      this._watchdogTimer = null;
      this._captionTimer = null;
      this._speakStartTimer = null;
      this._lastCancelTs = 0;
      this._currentUtterance = null;
      this._pendingSpeakCancel = null;
      this._isSpeaking = false;
      this._isDemonstrating = false;
    }

    get isBusy() {
      return this._isSpeaking || this._isDemonstrating;
    }

    get isSpeaking() {
      return this._isSpeaking;
    }

    get isDemonstrating() {
      return this._isDemonstrating;
    }

    _clearTimers() {
      if (this._watchdogTimer !== null) {
        window.clearTimeout(this._watchdogTimer);
        this._watchdogTimer = null;
      }
      if (this._captionTimer !== null) {
        window.clearTimeout(this._captionTimer);
        this._captionTimer = null;
      }
      if (this._speakStartTimer !== null) {
        window.clearTimeout(this._speakStartTimer);
        this._speakStartTimer = null;
      }
    }

    syncSession(sessionId) {
      if (!sessionId || sessionId === this._sessionId) return;
      this.cancelAll();
      this._sessionId = sessionId;
      this._activeToken = 0;
      this._lastExecutedToken = 0;
    }

    cancelAll(nextToken = null) {
      if (typeof nextToken === "number" && nextToken > this._activeToken) {
        this._activeToken = nextToken;
      } else {
        this._activeToken += 1;
      }
      this._clearTimers();
      if (typeof this._pendingSpeakCancel === "function") {
        const cancelFn = this._pendingSpeakCancel;
        this._pendingSpeakCancel = null;
        cancelFn();
      }
      this._isSpeaking = false;
      this._isDemonstrating = false;
      if ("speechSynthesis" in window) {
        try {
          window.speechSynthesis.cancel();
          this._lastCancelTs = Date.now();
        } catch (_err) {
          // Ignore
        }
      }
      if (typeof this._stopDemo === "function") {
        this._stopDemo();
      }
      if (this._onAudioEnd) this._onAudioEnd();
    }

    speak(text, token) {
      return new Promise((resolve) => {
        if (!text || token !== this._activeToken) {
          resolve({ completed: false, reason: "stale_or_empty" });
          return;
        }

        const canSpeak = Boolean(
          this._isVoiceEnabled() &&
            "speechSynthesis" in window &&
            typeof window.SpeechSynthesisUtterance === "function"
        );

        let settled = false;
        const finish = (reason) => {
          if (settled) return;
          settled = true;
          this._pendingSpeakCancel = null;
          this._currentUtterance = null;
          this._clearTimers();
          this._isSpeaking = false;
          resolve({ completed: reason !== "cancelled" && token === this._activeToken, reason });
        };
        this._pendingSpeakCancel = () => finish("cancelled");

        if (!canSpeak) {
          // Caption-only fallback: brief readable beat, cleanly cancelable
          this._isSpeaking = true;
          this._captionTimer = window.setTimeout(() => {
            this._captionTimer = null;
            finish("caption_fallback");
          }, this._captionFallbackMs);
          return;
        }

        try {
          const synth = window.speechSynthesis;
          const hadActiveSpeech = Boolean(synth.speaking || synth.pending);
          if (hadActiveSpeech) {
            synth.cancel();
            this._lastCancelTs = Date.now();
          }
          const recentlyCancelled = (Date.now() - this._lastCancelTs) < 90;
          const utt = this._createUtterance(text);
          // Hold strong JS reference so Chromium GC never silently kills utterance mid-speech!
          this._currentUtterance = utt;
          utt.onend = () => finish("onend");
          utt.onerror = () => finish("onerror");
          this._isSpeaking = true;

          // Bounded watchdog in case browser drops onend callback (T08)
          const watchdogMs = Math.min(this._maxWatchdogMs, Math.max(this._minWatchdogMs, text.length * 95 + 1800));
          this._watchdogTimer = window.setTimeout(() => {
            try {
              synth.cancel();
              this._lastCancelTs = Date.now();
            } catch (_err) {
              // Ignore
            }
            finish("watchdog_timeout");
          }, watchdogMs);

          const startSpeaking = () => {
            this._speakStartTimer = null;
            if (settled || token !== this._activeToken) return;
            try {
              if (typeof synth.resume === "function") synth.resume();
              synth.speak(utt);
            } catch (_err) {
              finish("speech_exception");
            }
          };

          // Always defer briefly after ANY cancel() (including cancelAll right before speak!)
          // so Chrome/Edge Windows never silently drops post-recovery speech!
          if (hadActiveSpeech || recentlyCancelled) {
            const deferMs = Math.min(65, Math.max(15, Math.floor(this._minWatchdogMs / 4)));
            this._speakStartTimer = window.setTimeout(startSpeaking, deferMs);
          } else {
            startSpeaking();
          }
        } catch (_err) {
          finish("speech_exception");
        }
      });
    }

    async executeDirective(directive, { onSpeechComplete, onDemoComplete } = {}) {
      if (!directive || !directive.action || directive.action === "none") return;

      const token = Number(directive.generation_token || 0);
      if (token <= 0) return;

      if (directive.action === "cancel_all") {
        if (token < this._lastExecutedToken) return;
        this._lastExecutedToken = token;
        this.cancelAll(token);
        return;
      }

      // Ironclad anti-repeat lock: NEVER execute the same generation_token twice!
      if (token <= this._lastExecutedToken || token < this._activeToken) return;
      this._lastExecutedToken = token;

      // Cancel any prior speech/demo before executing the new authoritative directive
      this.cancelAll(token);
      this._activeToken = token;
      if (this._onAudioStart) this._onAudioStart();

      try {
        if (directive.action === "speak") {
          const res = await this.speak(directive.speech_text, token);
          if (token === this._activeToken && res.completed && typeof onSpeechComplete === "function") {
            onSpeechComplete(token);
          }
          return;
        }

        if (directive.action === "demo") {
          if (token !== this._activeToken) return;
          this._isDemonstrating = true;
          try {
            const finished = await this._runDemo({
              tempoScale: directive.demo_tempo_scale || 1.0,
              eventIndices: directive.demo_event_indices || [],
              token,
            });
            this._isDemonstrating = false;
            if (token === this._activeToken && finished && typeof onDemoComplete === "function") {
              onDemoComplete(token);
            }
          } catch (_err) {
            this._isDemonstrating = false;
          }
          return;
        }

        if (directive.action === "speak_then_demo") {
          // Strict sequential handoff: speak completes BEFORE demo begins!
          const res = await this.speak(directive.speech_text, token);
          if (token !== this._activeToken || !res.completed) return;

          this._isDemonstrating = true;
          try {
            const finished = await this._runDemo({
              tempoScale: directive.demo_tempo_scale || 1.0,
              eventIndices: directive.demo_event_indices || [],
              token,
            });
            this._isDemonstrating = false;
            if (token === this._activeToken && finished && typeof onDemoComplete === "function") {
              onDemoComplete(token);
            }
          } catch (_err) {
            this._isDemonstrating = false;
          }
        }
      } finally {
        if (token === this._activeToken && this._onAudioEnd) {
          this._onAudioEnd();
        }
      }
    }
  }

  window.TeacherAudioCoordinator = TeacherAudioCoordinator;
})();
