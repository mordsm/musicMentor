# MusicMentor

MusicMentor is a melody-recognition and practice-coaching prototype.

Current local flow:

```text
notes
  -> MelodyMatch recognition
  -> Performance Analyzer
  -> Learning Engine observations
  -> Practice Coach session
```

## Local Demo

```powershell
python tools\note_loop_demo.py --melody-id fixture_001 --wrong-index 3
python tools\note_loop_demo.py --melody-id fixture_001 --wrong-index 3 --json
```

Audio transcription experiments require the optional `audio` extra:

```powershell
python -m pip install ".[audio]"
python tools\transcribe_audio.py path\to\performance.wav
```

## Local HTTP API

```powershell
python tools\note_loop_server.py --host 127.0.0.1 --port 8000
```

Current endpoints:

- `GET /health`
- `POST /identify/notes`
- `POST /practice/note-loop`
- `POST /practice/audio-loop`

API documentation:

- [HTTP API](docs/HTTP_API.md)
- [Audio transcription strategy](docs/TRANSCRIPTION_STRATEGY.md)
- [Network melody sources](docs/NETWORK_SOURCES.md)

## Benchmark

```powershell
python -m app.evaluation.benchmark --failures --failure-limit 3
python -m app.evaluation.audio_transcription_benchmark --failures --failure-limit 3
python -m app.evaluation.combined_corpus_benchmark --failures --failure-limit 3 --allow-insecure-tls
```

## Local Melody Corpora

```powershell
python tools\ingest_melody_directory.py path\to\scores
python tools\ingest_melody_directory.py path\to\scores --json
python tools\build_melody_index.py --source fixture
python tools\build_melody_index.py --source directory --path path\to\scores --output data\normalized\melody_index.json
```

Supported file extensions:

- MIDI: `.mid`, `.midi`
- MusicXML: `.musicxml`, `.xml`, `.mxl`

Indexed melodies include normalized source metadata such as source type, path, URL, collection, license, attribution, composer, work title, and rights status.

## Network Melody Sources

```powershell
python tools\ingest_mutopia_allowlist.py --list
python tools\ingest_mutopia_allowlist.py --entry-id amazing-mutopia --index-output data\normalized\mutopia_index.json --allow-insecure-tls
```

Network ingestion is allowlist-based. The first selected source is Mutopia Project.

## Local selected exercise

Run a deterministic simulated attempt (no microphone required):

```powershell
.\.venv\Scripts\python.exe tools\exercise_lesson.py --wrong-index 3
```

To try a microphone, install `.[microphone]` in the project virtual environment, then run `python tools\exercise_lesson.py --input microphone` and follow the prompts. `--device` selects a sounddevice input. Audio is held in memory and transcribed after Enter ends the attempt. This experimental path has not been validated on a physical device; it displays target MIDI notes but does not yet play a demonstration or speak. Use one note at a time.

Add `--history path\to\attempts.sqlite` to opt in to local attempt history. The database stores counts, source, average detection confidence and exercise identifiers; it does not store audio. Attempts from simulated and microphone input are counted separately. Delete the database file to remove this history.

For a synthesized demonstration before practice, install the `microphone` extra and add `--demonstrate`; `--tempo-scale 1.5` plays at two-thirds speed. Optional `--output-device` selects the output. Playback finishes before microphone capture begins; headphones and a quiet room may reduce acoustic feedback. Playback and microphone behavior have not yet been verified on physical hardware.

For an interactive text-guided Hebrew lesson, run `python tools\interactive_lesson.py`. Commands include `תרגל`, `הדגם`, `לאט יותר`, `למה`, and `עצור`. The default uses simulated input. Add `--input microphone` for experimental live capture; `הדגם` requires the microphone extra and an output device. Commands are typed, not recognized from speech, and responses are text only.

The interactive lesson can opt into history with `--history attempts.sqlite`. Use the `היסטוריה` command to compare the latest two recorded attempts for the same exercise and input type. Simulated attempts are explicitly labeled and kept separate from microphone attempts. The database contains no audio; remove it to delete the saved history.

In the interactive lesson, type `קטע` and enter first and last note numbers (for example `2 4`) to practice or demonstrate that section. Type `תרגיל מלא` to restore the complete exercise. A section has its own history, so its scores are not compared with full-exercise attempts.

After a detected wrong or missing note, the interactive lesson suggests a short section; type `מיקוד` to select it, then `הדגם` or `תרגל`. The suggestion is never selected automatically. To exercise this flow without a microphone, run `python tools\interactive_lesson.py --demo-wrong-index 3` and type `תרגל`, `מיקוד`, then `תרגל`. The first error and retry are simulated.

Add `--speak` to the interactive lesson to speak feedback using an installed Windows Hebrew voice. If no usable Hebrew voice or audio output is available, the lesson continues with text. Speech is local and completes before the next command; commands are still typed. Audible output and installed voice availability have not been verified on this computer.

With `--history`, type `מה הבא` for a simple pitch-only suggestion based on the last three attempts for the selected exercise and input source. Simulated attempts never establish playing ability. This is not a mastery assessment: timing, technique and real-device transcription reliability remain unverified.

For a timed microphone attempt, add `--input microphone --seconds 10` to either lesson command. Confirm the start with Enter; capture ends automatically after the requested duration (maximum 28 seconds). Ctrl+C cancels. This records a fixed segment, not automatic silence detection or real-time feedback. Real microphone behavior remains unverified.

After installing `.[microphone]`, run `python tools\interactive_lesson.py --list-devices` to list audio input and output indices without starting a recording. Use `--device INDEX` for microphone input and `--output-device INDEX` for synthesized demonstrations. Device listing does not verify microphone permission, sound quality or echo cancellation; spoken feedback uses the Windows default speech output.

Experimental monophonic transcription can use detected attacks to split repeated notes of the same pitch when both resulting segments meet the minimum duration. This is experimental and can confuse transients or noise with repeated notes; configure `LibrosaTranscriptionConfig(split_repeated_onsets=True)` to enable it experimentally. Accuracy on real organ recordings has not been measured.

Run `python tools\calibrate_onsets.py` to compare baseline and experimental repeated-note detection on two generated waveforms. The report gives note counts, pitch/onset matches, precision, recall, F1 and processing time. It is a synthetic diagnostic, not validation on an organ or a real-time latency measurement.

The synthetic calibration includes short and long sustained tones and a repeated tone with a gap. Experimental attack splitting remains opt-in; its guard can miss fast repeats and must be calibrated against real recordings.

To evaluate a recording you are authorized to use, create a JSON array of independently annotated MIDI pitches and onsets in seconds from the beginning of the file, for example `[{"pitch":69,"start_time":0.15}]`. Run `python tools\evaluate_recording.py recording.wav notes.json`; add `--split` to compare the experimental detector. The command reads locally and prints note-level scores; it does not copy or upload audio. One recording is not enough to establish reliable accuracy or latency.

Recording evaluation matches notes one-to-one by pitch and onset, maximizing the number of matches and minimizing total onset error among those matches. It reports unmatched counts and p50/p95 absolute onset errors for matched notes only. These are annotation-relative errors, not the delay until live feedback; unmatched notes are excluded from the percentiles.

Experimental `tools\voice_lesson.py --model PATH` uses an existing local faster-whisper model for separate Hebrew speech captures, local Windows Hebrew speech when available, and experimental live monophonic pitch feedback. Install the `voice` and `microphone` extras. A detected mismatch stops music capture before feedback is spoken; Ctrl+C stops the lesson. This mode is not calibrated or verified with an organ or real speech. Use headphones; it does not implement echo cancellation or speech-command interruption while music is being captured.

When experimental live detection is uncertain, the lesson ends the attempt and asks for a retry instead of assigning an error. Pitch and confidence are uncalibrated; detected notes can still be wrong, and a mismatch is an observation rather than proof of a playing mistake. `tools\check_voice_model.py PATH` checks local model loading using generated silence without opening a microphone.

The experimental voice lesson prints p50/p95 time from a finalized note's estimated end to its callback; this is not end-to-speech latency or a validated hardware measurement. `--history PATH` saves only completed, sufficiently confident live attempts as `microphone_live`; interruptions and uncertain attempts are not saved. The current live alignment is sequential and can misinterpret missed or extra notes.

The experimental voice lesson accepts punctuation on recognized commands. After a detected mismatch it describes the detected and expected note by name and MIDI number, and the next demonstration and practice use a short focused phrase; say `תרגיל מלא` to return to the full exercise. Audio recognition and confidence are not yet calibrated on the real instrument.

The voice lesson supports `--feedback-mode immediate` (stop the music stream after a detected mismatch) or `--feedback-mode segment` (finish the timed attempt and then evaluate it). Live processing uses short windows and finalized notes, but its accuracy and real-time behavior remain experimental and unvalidated on a real instrument.

`python tools\benchmark_live_synthetic.py` exercises the actual streaming estimator and note tracker on generated scale and repeated-note waveforms. Its calculated event delay uses synthetic frame times and excludes hardware, processing scheduling and speech; it is not a real-device latency result.

Voice lessons default to segment feedback because live microphone accuracy has not been calibrated. To explicitly try immediate experimental feedback, add `--feedback-mode immediate --allow-unverified-live`. After a detected mismatch, capture stops, the teacher explains the detected and expected notes and demonstrates the focused phrase before a retry. Speech commands are captured between attempts; Ctrl+C is the manual stop during capture.

The experimental voice lesson uses an installed Windows OneCore Hebrew voice when available and synthesizes speech in memory. `--output-device` also selects its playback device. If synthesis fails, it falls back to visible text. `python tools\check_hebrew_voice.py` checks synthesis without playing audio.

`python tools\check_voice_roundtrip.py MODEL_PATH` synthesizes a short Hebrew command in memory, feeds it to the local recognizer and reports the recognized command without playing audio or opening a microphone. This is a generated-voice check, not verification of human speech recognition.

`python tools\voice_lesson_simulation.py MODEL_PATH` exercises generated Hebrew commands, in-memory speech synthesis and generated musical tones through the experimental lesson and streaming estimator. It does not use the microphone or speakers and is not a real-device acceptance test.

The voice lesson looks for an existing local faster-whisper base model if `--model` is omitted; it does not download one. Say `תקן פקודה` to type a corrected command, or use `--manual-commands` for typed control. Saying `עצור` during intake ends the lesson; during music capture use Ctrl+C. Real-device speech and pitch reliability remain unverified.

The voice lesson can pause between attempts with `השהה` and resume with `המשך`; Ctrl+C stops during capture. Both immediate and segment feedback demonstrate a focused phrase after a sufficiently confident detected mismatch. This remains experimental until organ and microphone validation.

The generated-stream diagnostic includes a tone with a second harmonic and background noise, and reports local per-window processing p50/p95 separately from nominal frame delays. These measurements do not include microphone hardware, scheduling, speech synthesis or real organ acoustics.

Playback cleanup now stops the active sounddevice output after completion or interruption. The generated-data simulation covers spoken intake, demonstration, an incorrect note, focused correction and retry without opening physical devices.

The voice lesson repeats each intake answer and asks for confirmation. If an answer cannot be confirmed after two attempts, it is marked unverified rather than accepted silently. Speech recognition may still mishear both an answer and a confirmation; human-speech testing remains required.

For an intake answer that was misheard, say `תקן` at the answer or confirmation prompt to enter the correct text. Unknown or unconfirmed answers are not assumed to be correct. `--manual-commands` supports fully typed answers and commands while preserving the lesson's playback and feedback flow.

The optional `--voice-stop` flag experimentally listens for a spoken stop during music capture using the same local speech model. Music may confuse recognition, and the monitor may miss or falsely detect a stop; use Ctrl+C as the reliable manual fallback. Monitoring is bounded in memory and ends before the next speech prompt. It has not been validated with real voice or organ audio.

`python tools\check_voice_stop.py MODEL_PATH` checks one generated spoken stop and one generated music sample without using physical devices. This narrow check cannot establish safe stop recognition during real organ playing; Ctrl+C remains the fallback.
