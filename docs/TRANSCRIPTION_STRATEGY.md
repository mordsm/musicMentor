# Audio Transcription Strategy

This document records the first MusicMentor transcription strategy for MVP experiments.

## Decision

Use `librosa` with `librosa.pyin` as the first file-based monophonic pitch tracker.

Internal strategy id:

```text
monophonic-librosa-pyin
```

## Why This Strategy

The current MusicMentor recognition and practice loop already works when the input is a sequence of notes. The missing bridge is:

```text
audio file -> pitch track -> canonical NoteEvent sequence -> MusicMentor note loop
```

`librosa` is a Python package for music and audio analysis, and its `pyin` function estimates fundamental frequency for pitch tracking. That makes it a practical first choice for monophonic MVP experiments without introducing a large ML framework.

## MVP Scope

Supported target:

```text
one local audio file
one clearly played melodic line
one dominant pitch at a time
```

Initial target instruments:

- piano, one note at a time
- flute or recorder
- violin or voice only after separate validation

Output:

```text
Melody
  -> NoteEvent(pitch, start_time, duration, confidence)
```

## Not In Scope Yet

- Chords
- Piano with left-hand accompaniment
- Full band or backing track
- Multiple instruments at once
- Real-time streaming
- User-facing accuracy claims before benchmark evidence

## Planned Pipeline

```text
load audio
  -> estimate F0 with librosa.pyin
  -> split voiced frames into note segments
  -> quantize frequency to MIDI pitch
  -> merge short pitch jitters
  -> produce Melody
  -> route to /practice/note-loop behavior
```

## Optional Dependencies

The base project still has no required runtime dependencies.

Audio experiments use:

```powershell
python -m pip install ".[audio]"
```

The `audio` extra currently contains:

```text
librosa>=0.11,<0.12
soundfile>=0.12
```

`soundfile` is included because audio loading depends on local file decoding support. Some compressed formats may still require additional system codecs such as ffmpeg.

## Acceptance Criteria For Implementation

The first real audio transcriber should:

- Convert a short monophonic WAV file into at least three `NoteEvent` records.
- Preserve approximate note order.
- Attach confidence from voiced-frame evidence.
- Skip or mark unvoiced audio rather than inventing notes.
- Feed its output into `run_note_practice_loop`.
- Be benchmarked separately from MelodyMatch so transcription errors are visible.

## Current Implementation

Implemented class:

```text
app.transcription.librosa_transcriber.LibrosaMonophonicTranscriber
```

Local CLI:

```powershell
python tools\transcribe_audio.py path\to\performance.wav
```

HTTP integration:

```text
POST /practice/audio-loop
```

Current behavior:

- If the `audio` extra is installed and the audio file can be decoded, the endpoint transcribes the file and routes the resulting notes into the note practice loop.
- If the audio dependency is unavailable, the endpoint returns `501 transcription_not_implemented`.
- If the request shape is invalid or a local file cannot be found, the endpoint returns `400`.

The first implementation segments `librosa.pyin` F0 frames into notes by:

- skipping unvoiced and low-confidence frames
- quantizing F0 to MIDI pitch
- splitting note events when the rounded MIDI pitch changes
- filtering very short segments
- using average voiced probability as note confidence

## Synthetic Transcription Benchmark

Command:

```powershell
python -m app.evaluation.audio_transcription_benchmark --failures --failure-limit 3
python -m app.evaluation.audio_transcription_benchmark --json
```

Current synthetic baseline:

```text
melodies=30
expected_notes=248
transcribed_notes=248
pitch_accuracy=1.0000
note_count_accuracy=1.0000
mean_note_count_delta=0.0000
failure_count=0
```

This benchmark uses generated F0 tracks with small pitch jitter and short silences between notes. It validates the `F0 track -> NoteEvent` segmentation layer. It does not prove real microphone/audio-file accuracy yet.

## Sources Checked

- `librosa` documentation describes the package as audio and music analysis tooling and lists the current documentation for version `0.11.0`.
- `librosa.pyin` documentation describes F0 estimation using probabilistic YIN.
- `librosa` installation documentation describes PyPI installation and notes that audio decoding can depend on packages such as `soundfile` and codec support.

## Guitar Upload Build Order

The practical sequence for turning the current monophonic audio path into a usable "upload my played guitar and search it anyway" flow is:

1. Accept uploaded audio in the HTTP API, not only local file URIs, and preserve filename, content type, and duration metadata.
2. Route guitar uploads through the existing audio transcription boundary so the system always produces a canonical `Melody`, even when confidence is low.
3. Add guitar-oriented transcription heuristics for noisy monophonic excerpts, with explicit handling for silence, pitch drift, and unstable onset timing.
4. Feed low-confidence transcriptions into the current query-window search path instead of rejecting them, then return ranked matches plus ambiguity information.
5. Surface confidence and fallback signals in the API response so the UI can show best guesses and ask for confirmation when needed.
6. Add benchmark fixtures from realistic guitar audio, then gate the upload flow on both transcription quality and search quality.

The search half of this loop already exists. The missing work is mostly upload handling and guitar-specific transcription robustness.

Repeated notes can be split at detected onset frames when each segment is long enough. This detection is experimental, disabled by default, and can be enabled with `LibrosaTranscriptionConfig(split_repeated_onsets=True)`; do not treat candidate attacks as validated real-time events.

Synthetic waveform calibration: `python tools/calibrate_onsets.py` compares onset splitting off and on for sustained and repeated tones. Matching requires pitch and onset within 150 ms; false splits reduce precision. This small diagnostic does not establish real-world F1, onset accuracy or real-time latency.

Experimental onset splitting consolidates nearby detected peaks and ignores candidate attacks near the beginning or end of a voiced run. These safeguards can also miss fast repeated notes. It remains disabled by default pending real-recording validation.

User-provided audio can be checked with `tools/evaluate_recording.py`, using independently annotated pitch/onset JSON measured relative to file start. Scores depend on annotation quality and the specified onset tolerance; elapsed processing is offline, not streaming latency. Audio is read locally and not copied or uploaded.

Onset evaluation maximizes one-to-one matches per pitch, with minimum total onset error among maximum-cardinality matches. Reported p50/p95 are absolute onset errors for matched notes only; false positives and negatives are reported separately. They do not measure live detection or speech latency.

The streaming diagnostic `tools/benchmark_live_synthetic.py` feeds generated waveforms through the live estimator and tracker. It reports pitch/onset matching and nominal frame-time delays; it does not measure physical device timing, noise, realtime scheduling or speech onset.

The generated-data voice lesson simulation exercises real local synthesis and recognition with generated tones, without opening physical audio devices. Its results do not establish human speech recognition, real-organ pitch accuracy, echo behavior or end-to-speech latency.

The synthetic streaming suite includes a deterministic harmonic/noise case and measures processing time per window. Neither synthetic accuracy nor CPU processing percentiles establish physical note detection or time to audible speech.

Intake answers must be explicitly confirmed; failed or unclear confirmation is stored as unverified. Model output is not ground truth and can mishear both the answer and the confirmation.

When intake transcription is wrong, the voice lesson requires confirmation and offers explicit typed correction. This limits silent errors but does not validate the speech model for real users.

The voice-stop monitor can be exercised without hardware using `tools/check_voice_stop.py`; generated examples do not establish real speech/music separation or a false-trigger rate.
