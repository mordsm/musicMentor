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
