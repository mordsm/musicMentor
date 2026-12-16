/**
 * Optional Opt-In English Voice Command Controller for MusicMentor Private Lesson (§11).
 *
 * Strict privacy & reliability guarantees:
 * - OFF by default: never requests mic permission automatically, never records in background, never stores audio.
 * - Graceful degradation when browser SpeechRecognition is unavailable or offline (T15).
 * - Acoustic-feedback prevention: suspends recognition whenever TeacherAudioCoordinator is speaking or
 *   demonstrating, plus a post-speech decay cooldown window so Emma's voice never triggers commands.
 * - All commands have explicit UI button equivalents; Stop/Pause remain always accessible by UI.
 */
(() => {
  "use strict";

  class TeacherVoiceCommandController {
    constructor({
      isTeacherAudioBusy = () => false,
      onTranscript = () => {},
      onStatusChange = () => {},
      cooldownMs = 350,
      nowFn = () => Date.now(),
    } = {}) {
      this._isTeacherAudioBusy = isTeacherAudioBusy;
      this._onTranscript = onTranscript;
      this._onStatusChange = onStatusChange;
      this._cooldownMs = cooldownMs;
      this._nowFn = nowFn;

      this._SpeechRecognition =
        (typeof window !== "undefined" && (window.SpeechRecognition || window.webkitSpeechRecognition)) || null;
      this._recognition = null;
      this._enabled = false;
      this._suspended = false;
      this._lastTeacherAudioEndMs = 0;
      this._resumeTimer = null;
      this._status = this._SpeechRecognition ? "off" : "unsupported";
    }

    get isSupported() {
      return Boolean(this._SpeechRecognition);
    }

    get isEnabled() {
      return this._enabled;
    }

    get status() {
      return this._status;
    }

    _emitStatus(status, label) {
      this._status = status;
      this._onStatusChange({ status, label, enabled: this._enabled, supported: this.isSupported });
    }

    _clearResumeTimer() {
      if (this._resumeTimer !== null) {
        window.clearTimeout(this._resumeTimer);
        this._resumeTimer = null;
      }
    }

    enable() {
      if (!this.isSupported) {
        this._enabled = false;
        this._emitStatus("unsupported", "Voice unavailable (buttons active)");
        return { ok: false, reason: "unsupported" };
      }
      if (this._enabled) return { ok: true, reason: "already_enabled" };
      this._enabled = true;
      if (this._isTeacherAudioBusy()) {
        this._suspended = true;
        this._emitStatus("suspended", "Mic paused (Emma speaking)");
        return { ok: true, reason: "waiting_for_teacher_audio" };
      }
      this._startRecognition();
      return { ok: true, reason: "started" };
    }

    disable() {
      this._enabled = false;
      this._suspended = false;
      this._clearResumeTimer();
      this._stopRecognition();
      this._emitStatus(this.isSupported ? "off" : "unsupported", "Mic Off");
    }

    suspendForTeacherAudio() {
      this._clearResumeTimer();
      if (!this._enabled) return;
      this._suspended = true;
      this._stopRecognition();
      this._emitStatus("suspended", "Mic paused (Emma speaking)");
    }

    resumeAfterTeacherAudio() {
      this._lastTeacherAudioEndMs = this._nowFn();
      if (!this._enabled) return;
      this._clearResumeTimer();
      this._resumeTimer = window.setTimeout(() => {
        this._resumeTimer = null;
        if (!this._enabled || this._isTeacherAudioBusy()) return;
        this._suspended = false;
        this._startRecognition();
      }, this._cooldownMs);
    }

    _inAcousticCooldown() {
      return this._nowFn() - this._lastTeacherAudioEndMs < this._cooldownMs;
    }

    _handleRecognitionResult(transcript) {
      if (!this._enabled || this._suspended) return false;
      if (this._isTeacherAudioBusy() || this._inAcousticCooldown()) {
        return false; // Strictly discard acoustic feedback during/right after Emma's voice
      }
      const cleaned = String(transcript || "").trim();
      if (!cleaned) return false;
      this._onTranscript(cleaned);
      return true;
    }

    _startRecognition() {
      if (!this.isSupported || !this._enabled) return;
      this._stopRecognition();
      try {
        const rec = new this._SpeechRecognition();
        rec.lang = "en-US";
        rec.continuous = false; // Short command bursts; never continuous background recording
        rec.interimResults = false;
        rec.maxAlternatives = 1;

        rec.onstart = () => {
          if (this._enabled && !this._suspended) {
            this._emitStatus("listening", "🎙 Listening (English)");
          }
        };

        rec.onresult = (event) => {
          try {
            const last = event.results?.[event.results.length - 1];
            const transcript = last?.[0]?.transcript || "";
            this._handleRecognitionResult(transcript);
          } catch (_err) {
            // Ignore malformed result
          }
        };

        rec.onerror = (event) => {
          const err = event?.error || "error";
          if (err === "not-allowed" || err === "service-not-allowed") {
            this._enabled = false;
            this._suspended = false;
            this._stopRecognition();
            this._emitStatus("denied", "Mic permission denied (buttons active)");
          }
        };

        rec.onend = () => {
          this._recognition = null;
          if (this._enabled && !this._suspended && !this._isTeacherAudioBusy()) {
            this._clearResumeTimer();
            this._resumeTimer = window.setTimeout(() => {
              this._resumeTimer = null;
              if (this._enabled && !this._suspended && !this._isTeacherAudioBusy()) {
                this._startRecognition();
              }
            }, 250);
          }
        };

        this._recognition = rec;
        rec.start();
      } catch (_err) {
        this._emitStatus("unsupported", "Voice unavailable (buttons active)");
        this._enabled = false;
      }
    }

    _stopRecognition() {
      if (!this._recognition) return;
      const rec = this._recognition;
      this._recognition = null;
      try {
        rec.onend = null;
        rec.onresult = null;
        rec.onerror = null;
        rec.abort ? rec.abort() : rec.stop();
      } catch (_err) {
        // Ignore
      }
    }
  }

  window.TeacherVoiceCommandController = TeacherVoiceCommandController;
})();
