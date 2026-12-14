# Session handoff

## Current State

Experimental Hebrew voice lesson and live-note paths are implemented in `tools/voice_lesson.py`, but are not accepted as complete: real organ/microphone use, human speech recognition, audible output, echo behavior and actual detection/speech latency have not been tested. The default is timed segment feedback; immediate feedback requires explicit `--feedback-mode immediate --allow-unverified-live` because accuracy is uncalibrated. Speech commands are heard between music attempts; Ctrl+C is the manual stop during capture.

The installed local faster-whisper base model and Windows OneCore Hebrew voice worked together on generated speech outside the sandbox, without using microphone or speakers. A generated correction/retry/stop lesson completed, but the recognizer misheard two intake answers; confirmation rejected them as unverified. User availability for coordinated physical testing was requested and has not yet been confirmed. See DEVELOPMENT_STATUS.md for details. Latest focused voice/text tests: 36 passed; full suite not rerun at user request. The voice and microphone extras were installed in the project venv and uv.lock updated.

## Objective and decisions

Build on existing recognition, performance, practice and progress modules. Keep input source independent of teaching logic; MIDI hardware is not required for the first phase. Preserve existing NoteEvent constructor compatibility. Do not treat synthetic audio or simulated adapters as real microphone validation.

## Completed and modified

Added optional NoteEvent provenance and MIDI metadata in app/melody/models.py; added PerformanceInput, capability metadata, RecordedAudioInput and SimulatedMidiInput in app/performance_input/__init__.py; added contract tests in tests/test_performance_input.py. Added DEVELOPMENT_STATUS.md and this handoff. No commit was made.

## Verification and risks

Baseline 144 passed, 2 skipped; after changes 146 passed, 2 skipped. Demo and synthetic benchmarks passed as documented in DEVELOPMENT_STATUS.md. pytest cache permissions produced a warning in baseline, avoided using `-p no:cacheprovider`. Real hardware, streaming latency, voice lesson and most requested features are not verified or implemented. Recorded adapter is offline and its fake-transcriber contract test is not a real audio test. Full list and test commands are in DEVELOPMENT_STATUS.md.

## Next action

Verify the voice lesson with the user and real organ/microphone after user participation is confirmed; measure accuracy, false positives, detection and speech latency, and echo. Until then keep immediate feedback experimental and do not claim physical acceptance. Continue improving speech confirmation and reliable interruption without accessing private recordings.

## Selected-exercise increment

Added `app.api.exercise.evaluate_exercise` for a known reference, with conservative retry on empty or low-confidence input and reuse of existing analyzer and coach. Added `tests/test_exercise.py`. The API is not connected to HTTP or live audio; threshold calibration and onset timing remain outstanding. Focused verification: .venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests\test_exercise.py passed (5 tests). Full suite not rerun for this increment.

## Lesson orchestration increment

Added `app/lesson/state.py` and `app/lesson/__init__.py` to coordinate a selected exercise and separate lesson phases. Pausing a capture discards the partial attempt; capture errors are propagated and the source is stopped. No real demonstration, speech, microphone or echo control is connected. Focused test result pending; continue with real capture and explicit device-error handling.

## Microphone capture increment

Added `app/performance_input/microphone.py`, optional `microphone` extra and in-memory pYIN sample transcription. The adapter captures a bounded mono attempt and transcribes only after capture, with fake-device tests. It is not real-time or validated against hardware. Focused tests: tests/test_microphone_input.py and tests/test_transcription.py passed (9 tests); an earlier run hit an inaccessible pytest temporary directory. Full suite not rerun. Sounddevice installation and physical input, permissions, noise, disconnect and latency remain unverified.

## Microphone signal-quality increment

Added basic pre-transcription RMS, clipping and finite-sample checks; microphone cleanup clears captured buffers even on stop failure. These thresholds are uncalibrated and cannot establish the presence of music or absence of noise. Focused verification pending; real-device testing remains outstanding.

## Lesson input failure handling

Updated lesson lifecycle to clear prior attempt feedback and leave capture on input or cleanup failure; simultaneous capture and cleanup errors preserve the capture error. Explicit stop reaches STOPPED even if cleanup fails. Focused verification: `tests/test_lesson.py` passed (6 tests); full suite not run. Physical device behavior remains unverified.

## Tempo-adjusted onset analysis

Added additive `onset_delta` and note-loop serialization, estimating global tempo and offset from correctly matched pitches. The legacy `timing_delta` still denotes duration difference. Onset feedback and local tempo changes are not implemented. Focused tests: `tests/test_onset_alignment.py` and `tests/test_performance_analysis.py` passed (7 tests); full suite not run.

## Local exercise workflow

Added `tools/exercise_lesson.py` with simulated and experimental microphone inputs, selected fixture, target notes and post-attempt text feedback; see README. No audible demonstration, voice, real-time feedback or progress persistence. Physical capture remains unverified. Focused verification: `tests/test_exercise_lesson_cli.py` passed (2 tests); simulated CLI run with `--wrong-index 3` reported 7 correct, 1 wrong and the expected correction. Full suite not run.

## Local attempt history

Added `app/progress/attempt_history.py` and optional CLI `--history` SQLite storage for analyzed attempts, with counts and detection confidence but no audio. History is grouped by exercise and input type; no user profile or curriculum integration yet. Focused verification: `tests/test_attempt_history.py` passed (2 tests), including two CLI runs and reopening the SQLite database. Full suite not run.

## Demonstration playback

Added `app/playback` synthesized demonstration and `--demonstrate` CLI option with tempo and output-device settings. Playback finishes before capture begins. Physical speaker, echo, and microphone behavior remain unverified. Focused tests: `tests/test_demonstration.py` and `tests/test_exercise_lesson_cli.py` passed (5 tests). The first run found a one-sample rounding error; fixed and retested. Full suite not run.

## Interactive Hebrew text lesson

Added `tools/interactive_lesson.py`, manual Hebrew command parsing and alignment-based Hebrew feedback. Simulated practice, repeat/explain/stop and optional demonstration/microphone paths are available. Speech input/output, physical device testing and progress integration remain outstanding. Focused tests: `tests/test_lesson_commands.py`, `tests/test_lesson_feedback_he.py`, and `tests/test_interactive_lesson.py` passed (4 tests), including a subprocess lesson. Full suite not run.

## Interactive lesson history

Added optional history saving and Hebrew history command to interactive lessons, comparisons limited to the selected exercise and input source, and Git ignore rules for SQLite history. Simulated input is labeled. No audio is stored. Focused verification pending; hardware, speech, curriculum and real-time feedback remain outstanding.

## Focused sections

Added `app/lesson/sections.py` and interactive `קטע` / `תרגיל מלא` commands for selecting a contiguous practice section and restoring the full exercise. Sections preserve relative timing and use distinct history IDs. Focused tests: `tests/test_lesson_sections.py`, `tests/test_lesson_commands.py`, and `tests/test_interactive_lesson.py` passed (10 tests), including an interactive section practice and reset. Full suite not run. Microphone and audio playback remain unverified with real hardware.

## Focused correction loop

Added suggested local section around wrong or missing notes, manual `מיקוד` selection, and a one-error simulated CLI demo. No automatic acceptance or physical audio validation. Focused tests: `tests/test_lesson_suggestions.py`, `tests/test_lesson_commands.py`, and `tests/test_interactive_lesson.py` passed (10 tests), including error, focused section and retry. Corrected corrupted Hebrew prompt and retested. Full suite not run. Speech, persistent curriculum and streaming feedback remain outstanding.

## Optional spoken feedback

Added local Windows Hebrew speech adapter and `--speak` for feedback with text fallback. Speech is blocking, and only explicitly installed Hebrew voices are used. Not verified with a real voice or audio hardware; speech input and full spoken guidance are not implemented. Focused tests: `tests/test_hebrew_speech.py`, `tests/test_lesson_delivery.py`, and `tests/test_lesson_feedback_he.py` passed (8 tests); full suite not run. Local System.Speech voice enumeration raised a NullReferenceException in this environment, so actual speech and Hebrew voice availability remain unverified.

## Next-step guidance

Added `app/learning/next_step.py` and interactive `מה הבא` using comparable stored attempts. Simulation is explicitly excluded from progress claims. The decision is pitch-only, provisional and does not automatically advance a curriculum. Focused verification pending; actual microphone accuracy remains unverified.

## Timed capture

Added monotonic fixed-duration microphone capture to both lesson CLIs via `--seconds` (0 < duration <= 28). Explicit Enter starts capture, Ctrl+C cancels, and no second Enter is needed. This is not automatic silence detection or real-time feedback. Physical microphone timing remains unverified. Focused tests: `tests/test_timed_capture.py`, `tests/test_timed_exercise_cli.py`, and `tests/test_timed_interactive_cli.py` passed (8 tests), using simulated input. Full suite not run.

## Audio device selection

Added sounddevice enumeration (`--list-devices`) to both lesson CLIs and interactive `--output-device` for synthesized demonstrations. Does not start recording. Actual devices, permissions and echo remain unverified. Focused tests: `tests/test_audio_devices.py`, `tests/test_exercise_devices_cli.py`, and `tests/test_interactive_devices_cli.py` passed (5 tests). Installed sounddevice 0.5.6 in the project venv; real `--list-devices` listed default input 1 and default output 3. No recording or playback was performed. Full suite not run.

## Repeated-note segmentation

Added optional librosa onset-frame detection for splitting same-pitch runs and a minimum-duration safeguard. Config `split_repeated_onsets=True` opts in experimentally. Real recording accuracy, noise robustness and latency remain unverified. Focused tests passed (10 tests). An actual synthetic two-note audio check returned five notes with onset splitting enabled; therefore the feature remains disabled by default. Real recordings and latency not tested; full suite not run.

## Repeated-note waveform calibration

Added `tools/calibrate_onsets.py` and `app/evaluation/onset_calibration.py` to compare baseline and experimental onset splitting using generated sustained/repeated tones and one-to-one pitch/onset scoring. Synthetic diagnostic only; real-recording calibration remains outstanding. Focused tests passed (4 tests). Actual synthetic waveform run: sustained baseline 1/1 notes, F1 1.00; split 3/1, F1 0.50. Repeated-gap baseline 1/2, F1 0.667; split 5/2, F1 0.571. Offline elapsed times 2.25-8.03 seconds include initialization and are not real-time latency. Splitting remains disabled by default. Full suite not run; real organ audio not tested.

## Onset guard experiment

Added onset-peak consolidation and a configurable edge guard to experimental repeated-note splitting, plus a short sustained-tone calibration case. The guard trades fast-repeat sensitivity for fewer false splits; feature stays off by default. Focused tests passed (8 tests). On three generated waveforms, both modes detected one note for each sustained case; baseline detected one of two repeated notes (F1 0.667), guarded experimental mode detected two (F1 1.0). Offline elapsed times 1.94-9.62 seconds include initialization and are not real-time latency. This is not real-organ validation; feature remains disabled by default. Full suite not run.

## Annotated recording evaluation

Added `tools/evaluate_recording.py` and annotation validation for local pitch/onset comparison against independent ground truth. The command outputs note-level metrics and offline time, with no audio copy or upload. No real recordings have been tested. Focused tests passed (3 tests). CLI also evaluated a generated one-note WAV: 1/1 matched, F1 1.0 at 150 ms tolerance; synthetic only. No personal recording or physical device was tested. Full suite not run.

## Onset matching and error reporting

Improved recording evaluation with maximum-cardinality one-to-one pitch/onset matching, false-positive and false-negative counts, and matched-note onset error p50/p95. These are not streaming latency; real recordings remain untested. Focused tests passed (8 tests). A generated one-note WAV produced one match, zero unmatched notes and 74.5 ms absolute onset error. This is synthetic, not real-time latency. Full suite not run.

## Experimental integrated voice lesson

Added `tools/voice_lesson.py`, local faster-whisper input boundary, voice lesson controller, experimental streaming pitch estimation/stable-note tracker and confidence-gated live coach. Capture stops before a detected correction is spoken; speech commands are only listened for between attempts, with Ctrl+C as manual stop. Existing local STT model required; Hebrew voice enumeration previously failed. Real device accuracy, latency, echo and speech operation remain unverified. Focused verification pending.

## Voice safety and local setup

Installed faster-whisper 1.2.1 in the project venv; an existing local base-model snapshot was found. Added a generated-silence model smoke check that does not open a microphone. Low-confidence live notes now stop the attempt and request retry. Confidence and sequential matching remain uncalibrated; physical acceptance and Hebrew voice output are unverified. Focused verification pending.

## Live timing and history

Voice lesson reports finalized-note callback delay p50/p95 and optionally saves complete confident attempts under a separate `microphone_live` source. It does not measure time to speech start, and timestamps/quality remain unvalidated on hardware. Focused verification pending.

## Voice correction flow

Voice commands accept punctuation; mismatches produce Hebrew note names and a focused phrase for subsequent demonstration and practice, with `תרגיל מלא` restoring the full exercise. Focused history uses the active reference. Local faster-whisper base model loaded successfully on generated silence without microphone capture. Focused verification pending; no Hebrew voice or real microphone acceptance has been established.

## Voice feedback modes

Added `--feedback-mode immediate|segment` and shortened experimental live pitch windows; unvoiced release can finalize a note in one frame. Segment mode evaluates after the timed capture. The live algorithm remains uncalibrated and real-device/speech latency unverified. Focused verification pending.

## Synthetic streaming diagnostic

Added `tools/benchmark_live_synthetic.py` to evaluate generated scale/repeated notes through actual live pitch and tracking code. Nominal frame delays omit hardware, scheduling and speech. Focused verification and measurements pending; real-device accuracy and latency remain unknown.

## Voice lesson safety and correction

Default voice mode is end-of-segment; immediate mode requires explicit experimental opt-in. A mismatch stops capture and triggers focused spoken/text feedback and demonstration, with `חזור` repeating feedback. Unknown commands permit typed correction. A Hebrew OneCore Asaf token exists, but attempted in-memory synthesis returned HRESULT 0x80045040; WinRT enumeration also failed. Actual Hebrew speech, microphone, organ, echo and performance remain unverified. Focused verification pending.

## Windows OneCore Hebrew voice

Added WinRT OneCore Hebrew speech synthesis in memory and selected-device playback to the experimental voice lesson, with text fallback. Windows Asaf Hebrew voice enumerates outside the restricted sandbox; actual synthesis and physical playback remain unverified. Focused verification pending.

## Local generated-speech roundtrip

Added `tools/check_voice_roundtrip.py` to pass generated Hebrew OneCore speech to the existing local faster-whisper model without a microphone or speaker. Interactive `--speak` now uses OneCore too. OneCore synthesis succeeded outside the restricted sandbox (94,126 bytes in memory); audible playback and human speech remain unverified. Focused verification and actual roundtrip pending.

## Generated-data voice lesson simulation

Added `tools/voice_lesson_simulation.py` and shared generated-sample stream driver to check Hebrew voice commands and correction without physical audio devices. Focused verification and real model run pending. Human speech, organ, real-time accuracy and audible playback remain unverified.

## Voice startup and command recovery

Voice lesson discovers a complete cached faster-whisper base model without downloading, supports `--manual-commands` and typed command correction, retries unrecognized speech hands-free, and stops during intake. Generated TTS/STT correction/retry/stop simulation succeeded; human speech, organ, actual speaker/microphone, echo and live latency are unverified. Focused verification pending.

## Segment correction and pause

Added voice pause/resume between attempts and focused demonstration after sufficiently confident segment mismatches. Uncertain segments do not produce correction. Ctrl+C remains the manual stop during active music capture; voice interruption during capture and real-device validation are outstanding. Focused verification pending.

## Streaming robustness diagnostic

Added raw clipping detection, a synthetic harmonic/noise case and local per-window CPU timing to the streaming diagnostic. Physical organ, microphone, false positives, speech latency and echo are still unverified. Focused tests and measurements pending.

## Voice interruption and intake simulation

Added sounddevice output cleanup on interrupted speech or demonstration; generated-data simulation now includes synthesized intake, in-memory demonstration, correction and retry. Focused tests and model run pending. Physical acceptance is still required and user availability has been requested.

## Intake confirmation

The voice lesson repeats and requests confirmation for level, goal and available time; after two unconfirmed attempts the field is marked unverified. Generated speech recognition previously misheard two of three intake answers; human speech is untested. Focused tests and updated generated simulation pending.

## Intake correction and text pause

Voice intake allows explicit typed correction via `תקן`; the text lesson no longer routes pause to practice. In a generated Hebrew test, level recognized correctly but goal and time were misheard and left unverified. Human speech and physical audio remain untested. Focused verification pending.

## Latest focused verification

Voice intake confirmation and text pause: 36 focused tests passed after using a workspace pytest temporary directory. Generated voice lesson with actual OneCore TTS and local base model completed intake, correction and retry without physical devices; misheard goal/time were rejected as unverified. Synthetic streaming cases achieved F1 1.0 on three limited generated cases; this does not validate real-world accuracy. Full suite not run.

## Experimental voice stop during music

Optional `--voice-stop` runs a bounded local speech monitor during music capture. Only stop commands are acted on; capture closes before the lesson exits and partial attempts are not saved. Shared-stream speech/music separation, false triggers, CPU load and stop latency are unverified. Ctrl+C remains the reliable manual fallback. Focused verification pending.

## Generated voice-stop diagnostic

Added `tools/check_voice_stop.py` to exercise the opt-in voice-stop monitor with generated speech and music without microphone or speaker use. It is not a real-device safety or latency test. Focused verification and real-model run pending.
