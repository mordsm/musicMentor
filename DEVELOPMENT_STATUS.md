# Development status

Updated: 2026-12-06

## Current state

An experimental Hebrew voice lesson now supports confirmed intake, local speech recognition, OneCore Hebrew synthesis, demonstrations, timed segment feedback and opt-in immediate live mismatch feedback. It has completed generated-data voice/correction simulations, not a physical organ lesson. Speech is listened for between attempts; Ctrl+C stops active capture. Default segment mode and immediate-mode opt-in reflect the absence of real-device calibration. User participation for physical testing has been requested and is pending.

## Baseline and implemented foundation

- Existing project: clean `master` at start. Python 3.12.12 in existing `.venv`; installed `.[audio,sources]` and pytest 9.2.0 using `uv --system-certs pip install --python .venv\Scripts\python.exe -e '.[audio,sources]' pytest` (workspace-local uv cache). System Python 3.14 lacks pytest.
- Baseline: `.venv\Scripts\python.exe -m pytest -q` -> 144 passed, 2 skipped; pytest cache access warning. Demo `python tools/note_loop_demo.py --melody-id fixture_001 --wrong-index 3` -> ready, fixture_001, one observation and practice item.
- Added optional source, session, velocity and channel fields to NoteEvent; existing positional fields remain unchanged. Added a start/stop/events interface, capability description, recorded-audio and simulated MIDI adapters. Events use seconds relative to the source session; recorded audio delegates to the existing transcriber. Adapters preserve overlapping events and do not invent audio velocity or channel.
- Post-change `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` -> 146 passed, 2 skipped. The new contract test uses a fake transcriber; it is not a microphone test.
- Synthetic audio benchmark: `.venv\Scripts\python.exe -m app.evaluation.audio_transcription_benchmark --failures` -> 30 melodies, 248 expected/transcribed notes, pitch accuracy 1.0, note count accuracy 1.0, zero failures. This is synthetic and does not establish real-world accuracy or latency.
- Synthetic recognition benchmark: `.venv\Scripts\python.exe -m app.evaluation.benchmark` -> 150 queries, top-1 0.9667, top-5 1.0, mean latency 3.3007 ms, 4 ambiguous. Other evaluation runners and physical performance measurements not run.

## Outstanding requirements at the baseline (historical; see current state and later updates)

- Live microphone capture, device/permission/error handling, streaming note-on/off and updates, clock validation, disconnect recovery and source settings are not implemented. MIDI is simulated only; real MIDI is deferred until hardware arrives.
- Full Hebrew voice tutor, speech recognition and synthesis, demonstration playback, metronome, state machine, echo control, segment/real-time feedback, confidence gating, privacy and real-audio validation are not implemented or verified.
- Selected-exercise analysis without identification, onset/tempo alignment, curriculum/diagnosis, persistent lesson decisions and source-aware progress remain outstanding. Current `timing_delta` compares durations, not onsets.
- HTTP/upload, existing progress and other subsystems have existing automated coverage but have not received a separate end-to-end audit in this session. Real audio F1, false positives, onset accuracy, p50/p95 detection and voice feedback latency are unknown. No physical tests have been performed.
- No commits made. Physical testing requires user participation and must not be marked passed without it.

## Next action

After user participation is confirmed, validate the complete lesson with actual microphone, speaker/headphones and organ; measure transcription errors, false positives, latency and echo. Continue to restrict immediate mode until reliability is established.

## Selected-exercise increment (2026-12-06)

Added `app.api.exercise.evaluate_exercise`: a known reference bypasses melody identification and uses the existing alignment, learning observations and practice coach. Empty or low-confidence transcriptions request a retry without assigning mistakes; the confidence threshold is configurable and uncalibrated. This is a Python boundary, not yet connected to HTTP, microphone capture or the voice lesson. It does not address onset/tempo alignment. Focused verification: .venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests\test_exercise.py passed (5 tests). Full suite not rerun for this increment.

## Lesson orchestration increment (2026-12-06)

Added explicit lesson phase transitions and a selected-exercise orchestration boundary. Practice starts only after the demonstration phase; capture is stopped before analysis, and pausing during capture discards the partial attempt. A capture failure returns the state to feedback and propagates the error. Playback, speech, live microphone, acoustic isolation and recovery UI are not implemented; phase transitions do not prove actual output or echo suppression. Focused tests: tests/test_lesson_state.py and tests/test_lesson.py passed (4 tests); after correcting a test assertion, tests/test_lesson.py passed (3 tests). Full suite not rerun.

## Microphone capture increment (2026-12-06)

Added an optional sounddevice microphone adapter with bounded in-memory mono capture, device selection, source/session metadata, and post-attempt pYIN transcription. Overflow or duration limit fails the attempt; audio buffers are cleared on stop. The adapter is not real-time and has not been tested on physical hardware; signal-quality checks and automatic segment completion are not implemented. Install the `microphone` extra before use. The sounddevice dependency and device behavior are unverified in this environment. Focused tests: tests/test_microphone_input.py and tests/test_transcription.py passed (9 tests). An earlier run had 8 passes and one setup error because the system pytest temporary directory was inaccessible; the test was adjusted to avoid that directory. Full suite not rerun.

## Microphone signal-quality increment (2026-12-06)

Added basic signal level, clipping and invalid-sample checks before transcription. Poor signal raises an input error rather than creating pupil mistakes. Buffers are cleared even if stopping the device fails. Thresholds are preliminary, not calibrated on real recordings, and do not detect all noise or distinguish music from speech. Focused verification: `tests/test_microphone_input.py` passed (6 tests); full suite not run.

## Lesson input failure handling (2026-12-06)

A new attempt clears prior feedback. Capture and cleanup failures end the attempt in feedback, preserve the original capture error if cleanup also fails, and stopping a lesson reaches STOPPED even if device cleanup fails. Partial captures remain discarded. Focused verification: `tests/test_lesson.py` passed (6 tests); full suite not run.

## Tempo-adjusted onset analysis (2026-12-06)

Alignment now exposes an additive `onset_delta` relative to a robust global tempo and start offset estimated from at least three correctly matched notes. Missing/extra notes and insufficient matched timing produce unknown onset deltas. Existing `timing_delta` remains the duration difference for compatibility. Onset values are diagnostic only and are not yet turned into coaching decisions; this method does not handle tempo changes or establish transcription accuracy. Focused tests: `tests/test_onset_alignment.py` and `tests/test_performance_analysis.py` passed (7 tests); full suite not run.

## Local exercise workflow (2026-12-06)

Added `tools/exercise_lesson.py`: a selected fixture, target-note display, simulated or explicit microphone input, analysis, and text feedback. Microphone capture is consented through the prompt, limited to memory, and analyzed after Enter. Simulated mode is deterministic; physical microphone, playback, voice, automatic segment completion and persistent progress remain unverified or absent. Focused verification: `tests/test_exercise_lesson_cli.py` passed (2 tests); simulated CLI run with `--wrong-index 3` reported 7 correct, 1 wrong and the expected correction. Full suite not run.

## Local attempt history (2026-12-06)

Added opt-in SQLite storage for completed exercise attempts through `--history`; records counts, exercise, source and mean detection confidence, not audio. History separates simulated and microphone input. Retry/error attempts are not recorded and results are not equated with practice-goal completion. Concurrent writers and long-term skill tracking have not been evaluated. Focused verification: `tests/test_attempt_history.py` passed (2 tests), including two CLI runs and reopening the SQLite database. Full suite not run.

## Demonstration playback (2026-12-06)

Added bounded in-memory synthesized note playback and CLI `--demonstrate`, with optional output device and tempo scale. Playback blocks before capture starts; this timing alone does not prove echo suppression. Physical playback remains unverified. Focused tests: `tests/test_demonstration.py` and `tests/test_exercise_lesson_cli.py` passed (5 tests). The first run found a one-sample rounding error; fixed and retested. Full suite not run.

## Interactive Hebrew text lesson (2026-12-06)

Added a manually controlled Hebrew lesson with practice, demonstration, slower playback, explanation and stop commands. Feedback derives from the selected-exercise alignment. Default input is simulated; microphone and audio output remain physically unverified. Commands are typed and feedback is text, not speech recognition or synthesized voice. Focused tests: `tests/test_lesson_commands.py`, `tests/test_lesson_feedback_he.py`, and `tests/test_interactive_lesson.py` passed (4 tests), including a subprocess lesson. Full suite not run.

## Interactive lesson history (2026-12-06)

Interactive Hebrew lessons now support opt-in SQLite history and a history command with latest/previous counts for the same exercise and input type. Simulation is explicitly labeled. Local SQLite files are ignored by Git. No audio is stored; the comparison does not claim improved playing or calibrated transcription. Focused tests: `tests/test_attempt_summary.py`, `tests/test_lesson_commands.py`, and `tests/test_interactive_lesson.py` passed (5 tests). The first run exposed Hebrew encoding corruption; corrected and retested. Full suite not run.

## Focused sections (2026-12-06)

Added section selection and reset commands to interactive lessons. Selected notes preserve their relative timing and receive a distinct exercise ID, so history does not mix sections with whole exercises. Simulated practice and playback use the selected section. Physical microphone testing remains outstanding. Focused tests: `tests/test_lesson_sections.py`, `tests/test_lesson_commands.py`, and `tests/test_interactive_lesson.py` passed (10 tests), including an interactive section practice and reset. Full suite not run.

## Focused correction loop (2026-12-06)

A wrong/missing reference note now yields a bounded neighboring-section suggestion. The learner chooses `מיקוד` to select it and can demonstrate or practice it. `--demo-wrong-index` injects one simulated error for the first attempt and permits a clean simulated retry. Suggestions do not cover extra notes without a reference location or untrusted input. Focused verification pending; physical audio remains unverified.

## Optional local spoken feedback (2026-12-06)

Interactive lesson `--speak` uses Windows System.Speech and an installed Hebrew voice for feedback. It passes text as encoded input, blocks until speech completes and falls back to text if unavailable. Other prompts and speech recognition are not implemented. No voice or physical audio output has been verified. Focused tests: `tests/test_hebrew_speech.py`, `tests/test_lesson_delivery.py`, and `tests/test_lesson_feedback_he.py` passed (8 tests); full suite not run. Local System.Speech voice enumeration raised a NullReferenceException in this environment, so actual speech and Hebrew voice availability remain unverified.

## Next-step guidance (2026-12-06)

Added a rule-based `מה הבא` command using the last three stored attempts for the selected exercise and source. Simulated results cannot advance a learner. Three matching microphone attempts only suggest considering another exercise; this is pitch-only and is not mastery, timing or technique assessment. Physical input accuracy remains unverified. Focused tests: `tests/test_next_step.py`, `tests/test_lesson_commands.py`, and `tests/test_interactive_lesson.py` passed (11 tests), including simulated history. Full suite not run.

## Timed capture (2026-12-06)

Added optional `--seconds` to both lesson CLIs: after explicit start, capture waits against a monotonic deadline and then analyzes the bounded segment. The duration is limited to 28 seconds to leave headroom below the microphone buffer limit; Ctrl+C cancels. Timed capture is fixed-length rather than silence-detected and physical device timing remains unverified. Focused tests: `tests/test_timed_capture.py`, `tests/test_timed_exercise_cli.py`, and `tests/test_timed_interactive_cli.py` passed (8 tests), using simulated input. Full suite not run.

## Audio device selection (2026-12-06)

Both lesson CLIs can list available sounddevice devices without opening a stream. Interactive demonstration now accepts an output-device index or name; microphone input already accepts an input device. Listing does not validate recording permissions, device health or echo. Physical-device behavior remains unverified. Focused tests: `tests/test_audio_devices.py`, `tests/test_exercise_devices_cli.py`, and `tests/test_interactive_devices_cli.py` passed (5 tests). Installed sounddevice 0.5.6 in the project venv; real `--list-devices` listed default input 1 and default output 3. No recording or playback was performed. Full suite not run.

## Repeated-note segmentation (2026-12-06)

Added librosa attack detection to optionally split same-pitch voiced runs, with minimum-duration safeguards. It is disabled by default and can be enabled in LibrosaTranscriptionConfig. False splits and missed attacks remain possible; real organ/noise accuracy and latency are unknown. Focused tests passed (10 tests). An actual synthetic two-note audio check returned five notes with onset splitting enabled; therefore the feature remains disabled by default. Real recordings and latency not tested; full suite not run.

## Repeated-note waveform calibration (2026-12-06)

Added generated-waveform comparison for baseline versus experimental onset splitting, including one-to-one pitch/onset matching, precision, recall, F1 and offline processing time. This is synthetic and includes only two simple cases; real organ recordings, noise, p95 latency and real-time performance remain untested. Focused tests passed (4 tests). Actual synthetic waveform run: sustained baseline 1/1 notes, F1 1.00; split 3/1, F1 0.50. Repeated-gap baseline 1/2, F1 0.667; split 5/2, F1 0.571. Offline elapsed times 2.25-8.03 seconds include initialization and are not real-time latency. Splitting remains disabled by default. Full suite not run; real organ audio not tested.

## Onset guard experiment (2026-12-06)

Experimental repeated-note splitting now consolidates nearby onset peaks and guards voiced-run edges. The guard may miss fast repeats, and the feature remains off by default. Calibration adds a short sustained tone to check for false splits. Focused tests passed (8 tests). On three generated waveforms, both modes detected one note for each sustained case; baseline detected one of two repeated notes (F1 0.667), guarded experimental mode detected two (F1 1.0). Offline elapsed times 1.94-9.62 seconds include initialization and are not real-time latency. This is not real-organ validation; feature remains disabled by default. Full suite not run.

## Annotated recording evaluation (2026-12-06)

Added local CLI scoring of a user-supplied recording against independently annotated MIDI pitch/onset JSON; baseline and experimental split are selectable. Audio is read locally, with no audio copy or upload. Single-file output is not a real-device benchmark or p95 latency. Focused verification pending; no personal recordings accessed.

## Onset matching and error reporting (2026-12-06)

Replaced greedy note pairing with maximum-cardinality, minimum-total-onset-error matching by pitch. Reports false-positive/negative counts and p50/p95 absolute onset error for matched notes only. Percentiles omit unmatched notes and are not live detection latency. Focused tests passed (8 tests). A generated one-note WAV produced one match, zero unmatched notes and 74.5 ms absolute onset error. This is synthetic, not real-time latency. Full suite not run.

## Voice and live input work in progress (2026-12-06)

Added an optional local faster-whisper Hebrew input boundary requiring an existing local model, an experimental short-window pitch estimator, stable finalized-note tracking and a live coach with confidence/cooldown gating. An experimental microphone stream processes bounded audio blocks without disk storage. Integration, voice lesson, reliability calibration and physical verification are in progress. No live accuracy or latency target has been verified.

## Experimental integrated voice lesson (2026-12-06)

Added a separate local-model Hebrew voice lesson with intake, typed fallback, demonstration, practice and speech/text feedback. Live pitch capture uses a confidence-gated simple estimator; a detected mismatch stops the audio stream before speaking. Commands are listened for between music attempts, and Ctrl+C interrupts capture. This is experimental: voice recognition requires an existing local model, local Hebrew speech previously failed voice enumeration, and actual microphone/organ accuracy, latency, overlap, echo and physical operation remain unverified. No real-time acceptance target is claimed. Focused verification pending.

## Voice safety and local setup (2026-12-06)

Installed faster-whisper 1.2.1 into the project venv and found an existing local base-model snapshot. Low-confidence finalized live notes stop the attempt and request retry; no correction is issued for them. Added a no-microphone model smoke check. The live estimator and confidence remain uncalibrated, sequential matching can still misattribute omissions, and speech output/hardware are unverified. Focused verification pending.

## Live timing and history (2026-12-06)

Experimental voice lessons report finalized-note callback delays based on capture-relative timing, separately from speech latency. Optional history saves only complete, sufficiently confident live attempts under `microphone_live`; interrupted/uncertain attempts are excluded. Estimates are not physical latency or confidence validation. Focused verification pending.

## Voice correction flow (2026-12-06)

Experimental voice lesson now accepts punctuation on commands, names the detected and expected notes in Hebrew with MIDI numbers, and focuses subsequent demonstration and practice around a mismatch. `תרגיל מלא` returns to the full exercise; focused attempts use their own history ID. Detected pitch is not asserted as proof of a student's mistake. Focused verification pending; real hardware and spoken Hebrew remain unverified.

## Voice feedback modes (2026-12-06)

The experimental voice lesson offers immediate mismatch intervention or post-segment evaluation. Live windows are 1024 samples at 16 kHz, requiring two stable pitch frames and one unvoiced release frame; short silences can separate repeated pitches in simulated tracks. Segment feedback uses the same conservative confidence threshold. No real microphone or speech latency validation has occurred. Focused verification pending.

## Synthetic streaming diagnostic (2026-12-06)

Added generated scale and repeated-note waveforms processed by the actual streaming estimator and stable-note tracker. Nominal frame-time delays omit hardware and scheduling. Results and focused verification pending; real audio remains required for calibration.

## Voice lesson safety and correction (2026-12-06)

Voice lessons default to end-of-segment feedback; experimental immediate mode requires `--feedback-mode immediate --allow-unverified-live` until real-device calibration. A detected mismatch ends capture, names detected/expected notes, and automatically demonstrates the focused phrase. `חזור` repeats the last feedback, unknown recognized commands allow typed correction, and speech input cleanup stops the device after errors. The machine has an Asaf Hebrew OneCore registry token, but in-memory synthesis failed (HRESULT 0x80045040) and WinRT enumeration reported an internal speech error; audible Hebrew remains unverified. Focused verification pending.

## Windows OneCore Hebrew voice (2026-12-06)

Added a local WinRT OneCore Hebrew speech path that synthesizes in memory and plays through the selected sounddevice output; no audio file or network service is used. A Hebrew Asaf voice was enumerated outside the restricted environment. Actual synthesis/playback and focused verification pending; no microphone or speaker test performed.

## Local generated-speech roundtrip (2026-12-06)

The interactive text lesson's `--speak` also uses the OneCore Hebrew voice. Added a no-microphone/no-speaker local Hebrew TTS-to-STT command check and a few exact command variants. OneCore synthesis generated 94,126 bytes in memory outside the restricted sandbox; audible playback remains untested. Focused verification and actual roundtrip pending.

## Generated-data voice lesson simulation (2026-12-06)

Added a local generated-data integration command using Hebrew OneCore synthesis, faster-whisper recognition, live pitch processing and focused correction without microphone or speaker use. Focused tests and actual roundtrip pending. Real human speech, physical audio, streaming reliability and speech latency remain unverified.

## Voice startup and command recovery (2026-12-06)

The voice lesson now discovers an existing local base model without network access, supports typed control and explicit command correction, retries unrecognized voice commands without requiring keyboard input, and accepts stop during intake. The real local model and generated Hebrew voice completed a generated-data correction/retry/stop simulation. Physical testing is awaiting user participation. Focused verification pending.

## Segment correction and pause (2026-12-06)

Voice lessons now support pause/resume between attempts and automatically demonstrate a focused phrase after a sufficiently confident segment mismatch, matching immediate mode. Uncertain segments request a retry without a correction. Ctrl+C remains the manual stop during active capture; voice interruption during capture is not implemented. Focused verification pending.

## Streaming robustness diagnostic (2026-12-06)

Streaming pitch estimation rejects clipping before DC removal. Synthetic evaluation now includes a harmonic/noise case and per-window processing p50/p95; these are not hardware or end-to-speech latencies. Focused tests and measurements pending.

## Voice interruption and intake simulation (2026-12-06)

Added output cleanup on interrupted speech or musical playback and expanded generated-data simulation to cover synthesized intake and demonstration, correction and retry. Focused tests and full generated-data run pending. Physical speaker, microphone, actual human speech and device latency remain unverified.

## Intake confirmation (2026-12-06)

The voice lesson now repeats each recognized intake answer and requires an affirmative confirmation; two unsuccessful attempts leave it unverified. Generated Hebrew speech had misrecognized the goal and available time, motivating this safeguard. Focused verification and the updated generated-data run are pending; recognition against a real speaker remains unverified.

## Intake correction and text pause (2026-12-06)

Intake supports explicit keyboard correction when the user says `תקן`; unconfirmed answers remain unverified. The older text lesson handles pause/resume instead of accidentally starting practice. Generated voice simulation confirmed the need: the base model recognized `תווים` as `טובים` and `עשר דקות` as `אסל דקות`; both were safely left unverified after negative confirmations. Focused verification pending.

## Latest verification (2026-12-06)

Focused intake, command and text pause tests: 36 passed. An initial run had three pytest temporary-directory permission errors; rerun with a workspace basetemp passed. The expanded generated-data lesson completed, but local base speech recognition misheard the generated goal and available time and misheard `??` as `???`; confirmation left those answers unverified. A Hebrew OneCore voice synthesized in memory outside the restricted sandbox, and the local base model recognized a generated stop command. No human speech, organ, microphone, physical playback, echo or end-to-speech latency was tested. Full suite was not rerun at the user?s request.

## Experimental voice stop during music (2026-12-06)

Added opt-in bounded local speech monitoring during live music capture; a recognized stop ends the capture and lesson without scoring or saving the partial attempt. Speech and pitch processing are separate consumers of the same input, not validated speech/music separation. Model errors or slow processing can miss/false-trigger a stop; Ctrl+C remains the fallback. Focused verification pending; no physical microphone or human speech test performed.

## Generated voice-stop diagnostic (2026-12-06)

Added a local no-device diagnostic for one generated Hebrew stop and one generated music sample through the actual bounded stop monitor and model. This does not assess human speech, real music false triggers or stop latency. Focused verification and real-model run pending.
