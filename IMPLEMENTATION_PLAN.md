# MusicMentor Implementation Plan

## Current Milestone

Milestone 0: establish the repository direction before implementation.

This plan was created after reading the supplied MusicMentor architecture and implementation brief, and after inspecting the current repository. The repository initially contained only:

```text
musicMentor/
|-- README.md
`-- IMPLEMENTATION_PLAN.md
```

The next implementation step should create the smallest measurable vertical slice of the recognition system while preserving the full product architecture.

Current implementation status:

```text
MusicMentor repository
|-- architecture and implementation brief copied into the repo
|-- modular Python package skeleton created
|-- canonical Melody and NoteEvent models implemented
|-- fixture melody source with 30 melodies implemented
|-- first MelodyMatch vertical slice implemented
|-- benchmark and smoke tests implemented
|-- harder near-duplicate fixtures added
|-- direct identify-notes workflow added
|-- benchmark Top-1 miss reporting added
|-- pitch score exposed for direct-note ranking diagnostics
|-- ambiguous match classification added
|-- ambiguity surfaced in search and identify-notes responses
|-- Practice Coach readiness decision added
|-- search confirmation telemetry model added
|-- JSON benchmark export added
|-- Performance Analyzer identity-confirmation gate added
|-- first note-level Performance Analyzer alignment added
|-- first Learning Engine observations from performance alignment added
|-- first rule-based Practice Coach recommendations added
|-- first PracticeSession model added
|-- first Progress Model practice completion event added
|-- first Progress Model melody summary added
|-- JSON persistence boundary for benchmark and progress records added
|-- benchmark JSON comparison tool added
|-- benchmark CLI JSON output file option added
|-- persisted progress report CLI added
|-- phrase/location-aware matching signal added for synthetic partial queries
|-- source/adapter melody quality checks added
|-- source quality CLI extended to MIDI/MusicXML file inputs
|-- small self-authored MusicXML sample fixture added
|-- self-authored MIDI sample fixture generator added for optional adapter tests
|-- note-based product loop facade added
|-- note-based product loop demo CLI added
|-- note loop demo JSON output added
|-- lightweight note loop HTTP endpoint added
|-- HTTP API documentation added
|-- lightweight identify-notes HTTP endpoint added
|-- audio-loop HTTP stub added
|-- first monophonic audio transcription strategy selected
|-- first file-based monophonic audio transcriber implemented
|-- synthetic audio transcription benchmark added
|-- directory ingestion for local MIDI/MusicXML corpora added
|-- local melody index abstraction added
|-- normalized source metadata model added
|-- first network melody source selected for legal ingestion review
|-- Mutopia allowlist ingestion CLI added
|-- first live Mutopia ingestion completed
|-- combined fixture + Mutopia benchmark added
|-- Mutopia pilot allowlist expanded to six live-ingested melodies
|-- Mutopia corpus sync manifest added for cache/checksum/index audit
|-- corpus sync manifest check/diff command added
|-- corpus expansion policy and target-size ladder added
|-- reviewed-25 Mutopia batch ingested, manifested, and benchmarked
|-- direct Mutopia-derived query benchmark added for reviewed-25 corpus
|-- Mutopia query-window benchmark added, reducing reviewed-25 latency target
|-- adaptive query-windowing added to note identification for long transcriptions
|-- query-window controls exposed in HTTP/API request contracts
|-- benchmark latency and accuracy gates added for reviewed-25 query-window recognition
|-- pre-expansion command bundle added for tests, manifest, policy, and benchmark gates
|-- reviewed-25 to reviewed-100 expansion gate artifact recorded
|-- reviewed-100 seed batch started with 35 Mutopia entries
|-- seed35 query-window latency optimized with exact-subsequence matching fast path
|-- reviewed-100 seed39 batch added and exact-pitch-window retrieval optimized
```

## Product Hierarchy Decision

MusicMentor is the product and project.

MelodyMatch should not be deleted or treated as a competing project name. MelodyMatch is the internal recognition engine inside MusicMentor:

```text
MusicMentor
|-- MelodyMatch
|   `-- fuzzy melody identification and search
|-- Performance Analyzer
|   `-- how the learner played
|-- Learning Engine
|   `-- what the learner should work on
|-- Practice Coach
|   `-- how the learner should practice
`-- Progress Model
    `-- how the learner is improving
```

This hierarchy keeps the first MVP focused on recognition without letting recognition become the whole product.

## Architectural Assumptions

- Use a modular monolith, not microservices.
- Implement MelodyMatch first as the measurable recognition engine.
- Keep Performance Analyzer, Learning Engine, Practice Coach, and Progress Model as explicit architectural boundaries from the beginning, even if they initially contain only interfaces or placeholder models.
- Use one canonical melody representation across recognition, analysis, learning, practice, and progress.
- Support direct note-based identification before real audio transcription, so search can be tested independently of transcription quality.
- Treat audio transcription as replaceable infrastructure behind a `MelodyTranscriber` interface.
- Keep ranking separate from matching.
- Keep melody sources behind adapters so MIDI, MusicXML, ABC, APIs, or future commercial sources can be added without changing MelodyMatch core logic.

## First Vertical Slice

Build this first:

```text
MIDI or fixture melody dataset
      ->
Canonical Melody representation
      ->
Synthetic imperfect performance generator
      ->
Candidate retrieval
      ->
Fuzzy matching
      ->
Ranking
      ->
Top-5 benchmark result
```

The first slice should work without audio files.

## Initial Repository Tree

Proposed first structure:

```text
musicMentor/
|-- app/
|   |-- api/
|   |-- audio/
|   |-- transcription/
|   |-- melody/
|   |-- recognition/
|   |   |-- retrieval/
|   |   |-- matching/
|   |   |-- ranking/
|   |   `-- orchestration/
|   |-- sources/
|   |-- performance/
|   |-- learning/
|   |-- practice/
|   |-- progress/
|   |-- evaluation/
|   `-- common/
|-- data/
|   |-- raw/
|   |-- normalized/
|   `-- benchmark/
|-- scripts/
|-- tests/
|-- ARCHITECTURE.md
|-- IMPLEMENTATION_BRIEF.md
|-- IMPLEMENTATION_PLAN.md
|-- README.md
`-- pyproject.toml
```

## Dependency Proposal

Start minimal:

- Python 3.12+
- `pydantic` for structured models and API schemas
- `fastapi` for future API endpoints
- standard-library `unittest` for current tests
- `mido` or `pretty_midi` for MIDI ingestion, to be selected after checking install/runtime constraints

Do not introduce ML frameworks, vector databases, commercial APIs, or heavy audio dependencies in the first slice.

## Canonical Data Model

Initial model concepts:

```text
Melody
|-- melody_id
|-- title
|-- composer
|-- source
|-- notes
|-- intervals
|-- normalized_intervals
|-- contour
|-- rhythm
|-- ngrams
`-- metadata

NoteEvent
|-- pitch
|-- start_time
|-- duration
`-- confidence
```

The canonical model should support:

- absolute notes for performance feedback
- intervals for transposition-independent recognition
- contour for coarse fuzzy matching
- relative rhythm for tempo-tolerant matching
- n-grams for fast candidate retrieval

## Interfaces To Define First

- `MelodySourceAdapter`: converts external sources into canonical melodies.
- `MelodyTranscriber`: converts audio into note events and preserves confidence.
- `CandidateRetriever`: returns likely candidates cheaply.
- `MelodyMatcher`: compares query and candidate melodies and returns component scores.
- `RankingEngine`: combines component scores and source metadata into final ranked results.
- `SearchOrchestrator`: coordinates retrieval, matching, ranking, and telemetry.

## Benchmark Design

Initial benchmark:

```text
20 reference melodies
x
5 synthetic variations each
=
100 query cases
```

Synthetic variations:

- transposition
- missing notes
- extra notes
- wrong notes
- partial sequence
- different starting point
- tempo variation

Metrics:

- Top-1 accuracy
- Top-5 accuracy
- mean rank
- search latency

Primary MVP metric:

```text
Top-5 accuracy on imperfect and partial performances
```

## Benchmark Results

First measured baseline:

```text
Date: 2026-08-12
Dataset: 20 fixture melodies
Synthetic queries: 100
Variations per melody: 5
Top-1 accuracy: 0.9600
Top-5 accuracy: 1.0000
Mean rank: 1.0600
Mean latency: 0.6058 ms
```

Interpretation:

- The first note-based MelodyMatch path works end to end without audio.
- The fixture benchmark is intentionally small and deterministic, so these numbers are a smoke baseline, not a proof of real-world accuracy.
- The next benchmark should become harder by adding more melodies, more similar melodies, and stronger corruptions.

Second measured baseline:

```text
Date: 2026-08-12
Dataset: 30 fixture melodies, including 10 near-duplicate variants
Synthetic queries: 150
Variations per melody: 5
Top-1 accuracy: 0.9333
Top-5 accuracy: 0.9933
Mean rank: 1.0738
Mean latency: 0.5372 ms
```

Stress run:

```text
Date: 2026-08-12
Dataset: 30 fixture melodies, including 10 near-duplicate variants
Synthetic queries: 210
Variations per melody: 7
Top-1 accuracy: 0.9143
Top-5 accuracy: 0.9952
Mean rank: 1.0909
Mean latency: 0.3627 ms
```

Interpretation:

- Adding near-duplicate melodies correctly made Top-1 accuracy lower.
- Top-5 remains strong, which matches the MVP success criterion better than Top-1.
- The next failure analysis should inspect the Top-1 misses to learn whether retrieval, matching, or ranking is responsible.

Failure report for 150-query run:

```text
Top-1 misses: 10
Misses by mutation: different_start:3, missing_note:3, partial_sequence:2, wrong_note:2
Misses by type: RANKING_FAILURE:9, RETRIEVAL_OR_MATCHING_FAILURE:1
```

Failure report for 210-query stress run:

```text
Top-1 misses: 18
Misses by mutation: different_start:5, missing_note:5, partial_sequence:6, wrong_note:2
Misses by type: RANKING_FAILURE:17, RETRIEVAL_OR_MATCHING_FAILURE:1
```

Interpretation:

- Most failures are not coverage failures in the current benchmark.
- Most failures are ranking failures: the correct melody usually appears in Top-5 but loses to a near neighbor.
- Ranking and tie-breaking should be the next improvement target before adding audio transcription.

Pitch-score ranking diagnostic:

```text
Date: 2026-08-12
Dataset: 30 fixture melodies, including 10 near-duplicate variants
Synthetic queries: 150
Variations per melody: 5
Top-1 accuracy: 0.9400
Top-5 accuracy: 1.0000
Mean rank: 1.0667
Top-1 misses: 9
Misses by type: AMBIGUOUS_MATCH:8, RANKING_FAILURE:1
```

Ambiguity-aware response diagnostic:

```text
Date: 2026-08-12
Dataset: 30 fixture melodies, including 10 near-duplicate variants
Synthetic queries: 150
Variations per melody: 5
Top-1 accuracy: 0.9400
Top-5 accuracy: 1.0000
Mean rank: 1.0667
Ambiguous queries: 17
Top-1 misses: 9
Misses by type: AMBIGUOUS_MATCH:8, RANKING_FAILURE:1
```

Pitch-score stress diagnostic:

```text
Date: 2026-08-12
Dataset: 30 fixture melodies, including 10 near-duplicate variants
Synthetic queries: 210
Variations per melody: 7
Top-1 accuracy: 0.9286
Top-5 accuracy: 1.0000
Mean rank: 1.0762
Top-1 misses: 15
Misses by type: AMBIGUOUS_MATCH:12, RANKING_FAILURE:3
```

Interpretation:

- Exact pitch clues slightly improved Top-1 and eliminated Top-5 misses in the current benchmark.
- Most remaining misses are ambiguous under the current representation: the expected melody and the top match receive identical scores.
- These cases require either more query context, stronger phrase/location modeling, source metadata, or user confirmation rather than simple ranking weight changes.
- The direct note response now exposes `needs_confirmation` and `ambiguity_group`, so UI/API layers can ask the learner which melody they meant instead of overclaiming certainty.

Practice readiness diagnostic:

```text
Date: 2026-08-12
Behavior:
- Clear identification -> ANALYZE_PERFORMANCE
- Ambiguous identification -> CONFIRM_MELODY
- No candidates -> NO_MATCH
Tests: 18 passing, 2 skipped optional dependency tests
```

Telemetry decision:

- User confirmation of an ambiguous recognition result is stored as recognition/search telemetry.
- It is not Progress Model data yet, because it teaches MelodyMatch which candidate was correct; it does not directly say whether the student improved.

Benchmark JSON export:

```text
Command: python -m app.evaluation.benchmark --json
Fields:
- query_count
- top1_accuracy
- top5_accuracy
- mean_rank
- mean_latency_ms
- ambiguous_query_count
- top1_misses
- failures
```

Performance Analyzer gate:

```text
Clear identification -> READY
Ambiguous identification -> NEEDS_MELODY_CONFIRMATION
No candidates -> NO_MATCH
```

This preserves the product rule that MusicMentor should not produce performance feedback until it has a confirmed reference melody.

Performance alignment prototype:

```text
Input:
- confirmed reference Melody
- performed Melody

Output:
- CORRECT note events
- WRONG note events with pitch_delta and timing_delta
- MISSING reference notes
- EXTRA performed notes
```

Current limitations:

- Monophonic note-level alignment only.
- Uses canonical `Melody` / `NoteEvent`; no separate performance representation.
- Rhythm feedback is limited to note duration deltas on aligned notes.
- Phrase-level analysis and teaching recommendations remain future work.

Learning observation prototype:

```text
Input:
- PerformanceAlignment

Output:
- PITCH_ERROR observations
- MISSING_NOTE observations
- EXTRA_NOTE observations
- TIMING_DEVIATION observations
```

This is a structured bridge from Performance Analyzer to Learning Engine. It is not yet a practice recommendation engine; it produces normalized learning problems that Practice Coach can consume later.

Practice recommendation prototype:

```text
Input:
- LearningObservation

Output:
- SLOW_NOTES recommendation for pitch errors
- PHRASE_CLEANUP recommendation for missing/extra notes
- RHYTHM_ONLY recommendation for timing deviations
```

This is intentionally rule-based and small. It proves the product loop from recognition to learning feedback without introducing automatic lesson generation.

Practice session and progress prototype:

```text
PracticeRecommendation
      ->
PracticeSession
      ->
PracticeCompletionEvent
      ->
Progress Model
```

Current limitations:

- Progress events are stored in memory only.
- Completion currently tracks item/session identity, attempts, and whether the item was completed.
- No long-term skill estimate is computed yet.

Progress summary prototype:

```text
PracticeCompletionEvent[]
      ->
MelodyProgressSummary
```

Current summary fields:

- melody_id
- event_count
- completed_count
- total_attempts
- success_rate

JSON persistence boundary:

```text
BenchmarkResult -> benchmark JSON record
PracticeCompletionEvent[] -> progress events JSON record
MelodyProgressSummary[] -> progress summaries JSON record
```

This is file-based persistence for local experiments and trend tracking. It is intentionally not a database decision.

Benchmark trend comparison:

```text
Command:
python tools/compare_benchmarks.py before.json after.json

Compared metrics:
- top1_accuracy
- top5_accuracy
- mean_rank
- mean_latency_ms
- ambiguous_query_count
- top1_misses
```

JSON reading accepts UTF-8 files with or without BOM for Windows-friendly local workflows.

Benchmark JSON file output:

```text
python -m app.evaluation.benchmark --json --output data/benchmark/run.json
python tools/compare_benchmarks.py data/benchmark/before.json data/benchmark/after.json
```

Persisted progress report:

```text
python tools/progress_report.py data/progress/events.json
python tools/progress_report.py data/progress/events.json --summary-output data/progress/summary.json
```

The report summarizes persisted `PracticeCompletionEvent` records by melody.

Phrase/location-aware matching diagnostic:

```text
Date: 2026-08-12
Dataset: 30 fixture melodies, including 10 near-duplicate variants
Synthetic queries: 150
Variations per melody: 5
Top-1 accuracy: 0.9733
Top-5 accuracy: 1.0000
Mean rank: 1.0267
Ambiguous queries: 6
Top-1 misses: 4
Misses by type: AMBIGUOUS_MATCH:3, RANKING_FAILURE:1
```

Stress diagnostic:

```text
Date: 2026-08-12
Dataset: 30 fixture melodies, including 10 near-duplicate variants
Synthetic queries: 210
Variations per melody: 7
Top-1 accuracy: 0.9619
Top-5 accuracy: 1.0000
Mean rank: 1.0381
Ambiguous queries: 8
Top-1 misses: 8
Misses by type: AMBIGUOUS_MATCH:5, RANKING_FAILURE:3
```

Interpretation:

- Location-aware tie-breaking reduced ambiguity in the synthetic benchmark.
- The current location signal depends on synthetic `source_start_index` metadata and is therefore a proof-of-concept, not a real-world signal yet.
- A real implementation will need phrase/location evidence from alignment, user context, or confirmed search telemetry.

Source quality checks:

```text
Command:
python tools/source_quality_report.py
python tools/source_quality_report.py --source midi --path path/to/file.mid
python tools/source_quality_report.py --source musicxml --path path/to/file.musicxml

Checks:
- duplicate melody ids
- duplicate pitch sequences
- missing title/source
- too few notes
- pitch range 0..127
- missing n-grams
```

Current fixture source result:

```text
No source quality issues found.
```

MIDI/MusicXML checks use optional adapters and therefore require their optional dependencies when validating real files.

Sample source fixtures:

```text
data/raw/musicxml/simple_scale.musicxml
```

The sample is self-authored for repository testing. MusicXML adapter validation runs when `music21` is installed and otherwise skips cleanly.

MIDI sample testing:

```text
tests/fixtures/midi.py
```

The MIDI sample is generated during tests when `mido` is installed. No binary MIDI fixture is checked in.

Note-based product loop facade:

```text
IdentifyNotesRequest
      ->
MelodyMatch identification
      ->
Practice readiness
      ->
Performance gate
      ->
Performance alignment
      ->
Learning observations
      ->
Practice recommendations
      ->
Practice session
```

The facade stops with `NEEDS_CONFIRMATION` before performance analysis when melody identity is ambiguous.

Note loop demo CLI:

```text
python tools/note_loop_demo.py --melody-id fixture_001 --wrong-index 3
python tools/note_loop_demo.py --melody-id fixture_001 --wrong-index 3 --json
```

Example output:

```text
status=ready
top_match=fixture_001 title=Ascending Step Study score=0.7214
observations=1
practice_session=<session-id> items=1
item=item_1 mode=slow_notes target=note_3 priority=0.0625
```

This is a local end-to-end demo of the current product loop:

```text
fixture melody
      ->
direct note identification
      ->
performance analysis
      ->
learning observation
      ->
practice recommendation/session
```

The `--json` output is intended for integration checks and future UI/API experiments. It includes:

```text
status
identify matches and ambiguity group
practice readiness
performance gate
learning observations
practice session and items
```

Lightweight note loop HTTP API:

```text
python tools/note_loop_server.py --host 127.0.0.1 --port 8000
GET /health
POST /identify/notes
POST /practice/note-loop
```

Example request body:

```json
{
  "query_id": "demo-http",
  "notes": [
    {"pitch": 60},
    {"pitch": 62},
    {"pitch": 65}
  ]
}
```

The endpoint uses the same result serializer as the CLI JSON output. It is implemented with the Python standard library for now, so the repository still has no required runtime dependencies.

HTTP API documentation:

```text
docs/HTTP_API.md
```

The documentation includes server startup, `GET /health`, `POST /practice/note-loop`, a complete request body, a representative response, and error behavior.

Identify-notes HTTP endpoint:

```text
POST /identify/notes
```

This endpoint returns MelodyMatch candidate identification only. It intentionally omits performance analysis, learning observations, and practice recommendations.

Audio-loop HTTP stub:

```text
POST /practice/audio-loop
```

Current behavior:

```text
valid audio request shape -> 501 transcription_not_implemented
invalid audio request shape -> 400 error
```

This explicitly reserves the product API shape for future audio input while making it clear that MusicMentor cannot yet transcribe raw audio into notes.

Monophonic audio transcription strategy:

```text
strategy id: monophonic-librosa-pyin
primary library: librosa
pitch tracker: librosa.pyin
scope: one clearly played melodic line from a local audio file
```

Documented in:

```text
docs/TRANSCRIPTION_STRATEGY.md
```

The strategy is intentionally limited to monophonic MVP experiments. It does not cover chords, accompaniment, multiple instruments, or real-time streaming.

File-based monophonic audio transcriber:

```text
app.transcription.librosa_transcriber.LibrosaMonophonicTranscriber
python tools/transcribe_audio.py path/to/performance.wav
```

Behavior:

```text
audio file
      ->
librosa.pyin F0 track
      ->
voiced-frame segmentation
      ->
canonical NoteEvent sequence
      ->
optional /practice/audio-loop routing
```

The implementation keeps `librosa` optional. Without the `audio` extra, the rest of MusicMentor still runs and `/practice/audio-loop` reports `501 transcription_not_implemented`.

Synthetic audio transcription benchmark:

```text
python -m app.evaluation.audio_transcription_benchmark --failures --failure-limit 3
```

Current result:

```text
Date: 2026-08-12
Dataset: 30 fixture melodies rendered as synthetic F0 tracks
Expected notes: 248
Transcribed notes: 248
Pitch accuracy: 1.0000
Note count accuracy: 1.0000
Mean note count delta: 0.0000
Failures: 0
```

Interpretation:

- The current F0-track segmentation layer can recover clean synthetic monophonic note sequences.
- This is not yet a real audio-file benchmark. It validates `pitch track -> NoteEvent`, not `microphone/WAV -> pitch track`.
- The next audio benchmark should render WAV fixtures and run them through `LibrosaMonophonicTranscriber` when the optional `audio` dependencies are installed.

Directory ingestion for local melody corpora:

```text
python tools/ingest_melody_directory.py path/to/scores
python tools/ingest_melody_directory.py path/to/scores --json
```

Supported inputs:

```text
MIDI: .mid, .midi
MusicXML: .musicxml, .xml, .mxl
```

Current behavior:

- Recursively discovers supported score files.
- Routes each file to the MIDI or MusicXML adapter.
- Returns loaded canonical `Melody` records.
- Collects per-file errors so one bad source file does not hide the rest of the corpus result.

Local check:

```text
python tools/ingest_melody_directory.py data/raw/musicxml
```

In the current environment this discovers the self-authored MusicXML sample and reports that `music21` is required for actual MusicXML parsing.

Local melody index:

```text
python tools/build_melody_index.py --source fixture
python tools/build_melody_index.py --source directory --path path/to/scores --output data/normalized/melody_index.json
```

Current fixture index result:

```text
melodies=30
quality_issues=0
sources=fixture:30
ngram_keys=89
```

The index currently stores:

- melody manifest entries
- pitch fingerprints
- n-gram lookup keys
- source quality issues

This is a local JSON-compatible index, not a database or vector store. It gives MusicMentor a stable abstraction for larger local corpora before connecting network sources.

Normalized source metadata:

```text
app.sources.metadata.SourceMetadata
```

Fields:

```text
source_type
source_name
source_path
source_url
collection
license
attribution
composer
work_title
rights_status
```

Rights status currently resolves to:

```text
open
review_required
unknown
```

Directory ingestion attaches normalized metadata to loaded melodies, and the local melody index exposes it as a first-class `source_metadata` object on each entry.

First selected network source:

```text
source_id: mutopia
name: Mutopia Project
rights_status: open
initial format: .mid
status: selected for first network ingestion
```

Documented in:

```text
docs/NETWORK_SOURCES.md
```

Selection rationale:

- Mutopia states that all music may be freely downloaded, copied, distributed, modified, performed, and recorded.
- Mutopia states that all music is available under Creative Commons licenses designating free cultural works.
- Mutopia contribution rules require contributors to identify public-domain source material.
- Mutopia exposes per-piece directories that commonly include generated MIDI files.

Not selected first:

- MuseScore.com/downloader datasets, due to unclear automated ingestion rights.
- KernScores, due to format and provenance/licensing review still needed for this project.

Mutopia allowlist ingestion:

```text
python tools/ingest_mutopia_allowlist.py --list
python tools/ingest_mutopia_allowlist.py --entry-id amazing-mutopia --index-output data/normalized/mutopia_index.json
```

Current allowlist:

```text
entry_id: amazing-mutopia
title: Amazing Grace
composer: Traditional
format: .mid
url: https://www.mutopiaproject.org/ftp/Traditional/amazing-mutopia/amazing-mutopia.mid
rights_status: open
```

The CLI is allowlist-based and does not crawl Mutopia. Tests use a fake remote adapter, so CI does not depend on network access or remote server availability.

First live Mutopia ingestion:

```text
python tools/ingest_mutopia_allowlist.py --entry-id amazing-mutopia --index-output data/normalized/mutopia_index.json --allow-insecure-tls
```

Result:

```text
melodies=1
quality_issues=0
ngram_keys=50
cache_file=data/cache/4d372b7501c7cecbeb867c16ba59f03be8cd8b55.mid
index_file=data/normalized/mutopia_index.json
note_count=115
ngram_count=112
rights_status=open
```

The local environment required `--allow-insecure-tls` because Python could not verify Mutopia's certificate chain. The flag is explicit and should be removed once local CA verification is fixed.

Combined fixture + Mutopia benchmark:

```text
python -m app.evaluation.combined_corpus_benchmark --failures --failure-limit 3 --allow-insecure-tls
```

Result:

```text
queries=150
candidates=31
candidate_sources=fixture:30,mutopia:1
top1_accuracy=0.9733
top5_accuracy=1.0000
mean_rank=1.0267
ambiguous_queries=6
top1_misses=4
```

Interpretation:

- The first live Mutopia melody can be included in the candidate set.
- Fixture query accuracy did not regress after adding Mutopia.
- Remaining misses match the known fixture ambiguity/ranking profile.

Mutopia pilot allowlist expansion:

```text
python tools\ingest_mutopia_allowlist.py --index-output data\normalized\mutopia_pilot_index.json --allow-insecure-tls
```

Result:

```text
melodies=6
quality_issues=0
ngram_keys=616
```

Pilot entries:

```text
amazing-mutopia: notes=115 ngrams=112 rights_status=open
greensleeves-hymntune: notes=235 ngrams=232 rights_status=open
first-noel: notes=264 ngrams=261 rights_status=open
the-holly-and-the-ivy: notes=59 ngrams=56 rights_status=open
soldiers-joy: notes=335 ngrams=332 rights_status=open
terra-beata: notes=223 ngrams=220 rights_status=open
```

Updated combined fixture + Mutopia benchmark:

```text
queries=150
candidates=55
candidate_sources=fixture:30,mutopia:25
top1_accuracy=0.9733
top5_accuracy=1.0000
mean_rank=1.0267
mean_latency_ms=2.5213
ambiguous_queries=6
top1_misses=4
misses_by_type=AMBIGUOUS_MATCH:3,RANKING_FAILURE:1
```

Interpretation:

- MusicMentor can now identify against a mixed local + network-derived candidate set.
- The first network corpus remains allowlist-based and legally conservative.
- The next needed infrastructure step is a persistent sync manifest, so corpus state can be audited independently of the generated search index.

Reviewed-25 Mutopia expansion:

```text
python tools\ingest_mutopia_allowlist.py --index-output data\normalized\mutopia_reviewed25_index.json --manifest-output data\normalized\mutopia_reviewed25_manifest.json --allow-insecure-tls
```

Result:

```text
melodies=25
quality_issues=0
ngram_keys=1914
entry_count=25
indexed_count=25
manifest_status=manifest_ok
```

Updated combined fixture + reviewed-25 Mutopia benchmark:

```text
queries=150
candidates=55
candidate_sources=fixture:30,mutopia:25
top1_accuracy=0.9733
top5_accuracy=1.0000
mean_rank=1.0267
mean_latency_ms=2.5213
ambiguous_queries=6
top1_misses=4
misses_by_type=AMBIGUOUS_MATCH:3,RANKING_FAILURE:1
```

Interpretation:

- The reviewed-25 Mutopia batch is indexed and cache/checksum audited.
- Adding 19 more Mutopia candidates did not change fixture-query accuracy.
- The remaining benchmark gap is coverage: the benchmark still asks fixture-derived queries, so the next step should generate query mutations from Mutopia melodies too.

Reviewed-25 Mutopia query benchmark:

```text
python -m app.evaluation.mutopia_corpus_benchmark --variations-per-melody 2 --failures --failure-limit 5 --allow-insecure-tls
python -m app.evaluation.mutopia_corpus_benchmark --variations-per-melody 2 --json --output data\benchmark\mutopia_reviewed25_benchmark.json --allow-insecure-tls
```

Result:

```text
queries=50
query_sources=mutopia:25
candidates=55
candidate_sources=fixture:30,mutopia:25
top1_accuracy=1.0000
top5_accuracy=1.0000
mean_rank=1.0000
mean_latency_ms=2653.6658
ambiguous_queries=0
top1_misses=0
```

Interpretation:

- Mutopia melodies are now tested as query sources, not only as passive candidates.
- Accuracy is excellent on this synthetic direct benchmark.
- Latency is too high for an interactive learner workflow, so the next engineering target should be candidate pruning or query-window benchmarking before expanding the corpus again.

Mutopia query-window benchmark:

```text
python -m app.evaluation.mutopia_corpus_benchmark --query-window-notes 32 --windows-per-melody 2 --json --output data\benchmark\mutopia_reviewed25_window_benchmark.json --allow-insecure-tls
python -m app.evaluation.mutopia_corpus_benchmark --query-window-notes 24 --windows-per-melody 2 --json --output data\benchmark\mutopia_reviewed25_window24_benchmark.json --allow-insecure-tls
```

Result:

```text
full mutated queries: queries=50 top1=1.0000 top5=1.0000 mean_latency_ms=2653.6658
32-note windows: queries=50 top1=1.0000 top5=1.0000 mean_latency_ms=233.2480
24-note windows: queries=50 top1=1.0000 top5=1.0000 mean_latency_ms=49.0456
```

Interpretation:

- Full-piece Mutopia queries are not a good proxy for interactive learner input.
- A 24-note window preserves synthetic accuracy on reviewed-25 and reduces mean latency by roughly 54x.
- Query-windowing should move from benchmark-only infrastructure into the note/audio identification path for long transcriptions.

Adaptive query-windowing in identify-notes:

```text
short query -> full_query
long query -> 24-note query_window
ambiguous/no-match window -> full_query_fallback
```

Live reviewed-25 check:

```text
reference=mutopia:soldiers-joy:1335f848da2ee6ff30a259003700a9f2ef6818d6.mid
notes=335
strategy=query_window
fallback=False
window=24
top=mutopia:soldiers-joy:1335f848da2ee6ff30a259003700a9f2ef6818d6.mid
latency_ms=51.155
needs_confirmation=False
```

The identify response now exposes `search_strategy`, `fallback_used`, `window_note_count`, and `window_start_index` so UI/API clients can tell whether recognition used the full transcription or a short excerpt.

Query-window controls in HTTP/API:

```json
{
  "query_window": {
    "enabled": true,
    "max_notes": 24,
    "min_trigger_notes": 48
  }
}
```

Diagnostic result:

```text
status=200
strategy=query_window
window=16
top=fixture_001
```

Clients can set `enabled=false` to force full-query matching for diagnostics, or tune `max_notes` / `min_trigger_notes` when a specific instrument/transcription source needs a different window shape.

Benchmark gates:

```text
python tools\check_benchmark_gate.py data\benchmark\mutopia_reviewed25_window24_benchmark.json --min-top5-accuracy 0.99 --max-mean-latency-ms 100 --max-top1-misses 0
```

Passing result:

```text
benchmark_gate_passed=true
```

Intentional failure on the full mutated Mutopia benchmark:

```text
mean_latency_above_maximum: metric=mean_latency_ms actual=2653.6658 threshold=100.0
```

This makes reviewed-25 recognition quality measurable as both accuracy and speed: Top-5 must stay at or above 0.99, Top-1 misses must stay at 0 for the query-window benchmark, and mean latency must stay at or below 100 ms.

Pre-expansion check bundle:

```text
python tools\pre_expansion_check.py
python tools\pre_expansion_check.py --include-combined-benchmark --allow-insecure-tls
```

Default bundle:

```text
unit_tests
compileall
manifest
policy
benchmark_gate
```

Passing result:

```text
pre_expansion_check_passed=true
```

Reviewed-100 gate artifact:

```text
python tools\pre_expansion_check.py --output data\benchmark\reviewed25_to_reviewed100_gate.json
python tools\check_expansion_gate.py data\benchmark\reviewed25_to_reviewed100_gate.json
```

Result:

```text
gate_id=reviewed25_to_reviewed100
passed=True
runs=unit_tests:True,compileall:True,manifest:True,policy:True,benchmark_gate:True
expansion_gate_passed=true
```

Reviewed-100 seed batch:

```text
python tools\check_expansion_gate.py data\benchmark\reviewed25_to_reviewed100_gate.json
python tools\ingest_mutopia_allowlist.py --index-output data\normalized\mutopia_reviewed100_seed35_index.json --manifest-output data\normalized\mutopia_reviewed100_seed35_manifest.json --allow-insecure-tls
```

Result:

```text
entries=35
melodies=35
quality_issues=0
ngram_keys=2304
manifest_ok=true
```

Combined fixture + Mutopia result:

```text
queries=150
candidates=65
candidate_sources=fixture:30,mutopia:35
top1_accuracy=0.9733
top5_accuracy=1.0000
ambiguous_queries=6
top1_misses=4
```

Mutopia 24-note window benchmark:

```text
queries=35
candidates=65
top1_accuracy=1.0000
top5_accuracy=1.0000
mean_latency_ms=136.4475
top1_misses=0
```

Interpretation:

- The reviewed-100 expansion has started as a 35-entry seed batch, not the full 100-entry target.
- Accuracy remains strong.
- Latency crossed the previous 100 ms reviewed-25 gate, so retrieval/scoring optimization should happen before adding many more entries.

Seed35 matching fast path:

```text
before: queries=35 top1=1.0000 top5=1.0000 mean_latency_ms=136.4475
after: queries=35 top1=1.0000 top5=1.0000 mean_latency_ms=66.1745
gate: benchmark_gate_passed=true
```

Combined fixture + Mutopia remains stable:

```text
queries=150
candidates=65
candidate_sources=fixture:30,mutopia:35
top1_accuracy=0.9733
top5_accuracy=1.0000
```

Reviewed-100 seed39 batch:

```text
new_seed: melodies=4 quality_issues=0 ngram_keys=583
full_seed39: melodies=39 quality_issues=0 ngram_keys=2588
manifest_ok=true
```

Initial seed39 query-window result:

```text
queries=39
top1_accuracy=0.9744
top5_accuracy=0.9744
mean_latency_ms=131.1374
top1_misses=1
```

After exact-pitch-window retrieval:

```text
queries=39
candidates=69
top1_accuracy=1.0000
top5_accuracy=1.0000
mean_latency_ms=1.4806
top1_misses=0
benchmark_gate_passed=true
```

Combined fixture + Mutopia remains stable:

```text
queries=150
candidates=69
candidate_sources=fixture:30,mutopia:39
top1_accuracy=0.9733
top5_accuracy=1.0000
```

The reviewed-100 allowlist now also includes five additional reviewed hymns prepared for the next ingestion pass:

```text
melita
nicaea
diadem
diademata
trust-and-obey
```

Mutopia corpus sync manifest:

```text
python tools\ingest_mutopia_allowlist.py --index-output data\normalized\mutopia_pilot_index.json --manifest-output data\normalized\mutopia_pilot_manifest.json --allow-insecure-tls
```

Result:

```text
entry_count=6
indexed_count=6
```

The manifest now records, per allowlisted network source:

```text
entry_id
source_url
cache_path
checksum_sha256
status
indexed_melody_ids
note_count
ngram_count
rights_status
```

This makes the network corpus auditable without opening the full search index and gives future sync jobs a stable comparison artifact.

Corpus sync manifest check/diff:

```text
python tools\check_corpus_manifest.py data\normalized\mutopia_pilot_manifest.json --verify-cache
python tools\check_corpus_manifest.py data\normalized\mutopia_pilot_manifest.json --before data\normalized\mutopia_manifest.json
```

Current result:

```text
manifest_ok=true
entry_added: first-noel
entry_added: greensleeves-hymntune
entry_added: soldiers-joy
entry_added: terra-beata
entry_added: the-holly-and-the-ivy
```

The command now reports missing cache paths/files, missing checksums, unindexed entries, added/removed entries, checksum changes, status changes, source URL changes, cache path changes, and rights-status changes.

Corpus expansion policy:

```text
python tools\corpus_expansion_status.py --policy
python tools\corpus_expansion_status.py data\normalized\mutopia_reviewed25_manifest.json --top5-accuracy 1.0 --verify-cache
```

Current ladder:

```text
pilot_6 -> reviewed_25 -> reviewed_100 -> scaled_500
```

Current result:

```text
source_id=mutopia
entry_count=25
indexed_count=25
current_stage=reviewed_25
ready_for_next_stage=true
next_stage=reviewed_100
```

Expansion rules:

- Grow by reviewed allowlist batches, not full-site crawling.
- Require `rights_status=open` for every entry.
- Require manifest health and cache/checksum coverage.
- Record a combined recognition benchmark after every batch.
- Keep Top-5 accuracy gates at 0.99 for the first reviewed batches, then 0.98/0.97 for larger scale where ambiguity is expected to increase.

## Technical Risks

- Transcription failure: avoid blocking on this by making `/identify/notes` and synthetic-note benchmarks work first.
- Coverage failure: measure separately from matching quality.
- Matcher sensitivity: benchmark corrupted and partial queries from the beginning.
- Premature complexity: avoid large ML models, microservices, and external API integrations until the baseline proves value.
- Product drift: keep MelodyMatch scoped as a component of MusicMentor, not the whole product.

## Open Questions

- Should the initial package name be `music_mentor`, `musicmentor`, or `musicMentor`?
- Should MelodyMatch appear as a Python subpackage named `app.recognition`, `app.melody_match`, or both with one acting as the public domain label?
- Which MIDI parser should be preferred after dependency testing: `mido`, `pretty_midi`, or another lightweight option?
- Should benchmark fixtures begin as handwritten note sequences before adding MIDI ingestion?
- What threshold defines first milestone success for Top-5 accuracy?

## Next Tasks

1. Add `ARCHITECTURE.md` and `IMPLEMENTATION_BRIEF.md` to the repository using the supplied documents. Done.
2. Create the Python project skeleton. Done.
3. Define canonical melody and note-event models. Done.
4. Add minimal source adapter interfaces. Done.
5. Add synthetic melody fixtures. Done.
6. Implement mutation generator. Done.
7. Implement baseline matcher using interval and contour comparison. Done.
8. Implement Top-5 benchmark runner. Done.
9. Record the first benchmark result in this plan. Done.
10. Add harder benchmark fixtures with near-duplicate melodies.
11. Add a CLI command for running benchmark reports. Done.
12. Add direct note-identification API models before adding real audio. Done.
13. Decide whether MIDI ingestion starts with `mido` or handwritten adapter tests.
14. Add failure reporting for benchmark misses. Done.
15. Add more severe synthetic corruptions.
16. Add an actual HTTP API only after the direct note workflow stabilizes.
17. Improve ranking for near-duplicate cases using exact pitch clues when available. Done.
18. Add a benchmark report mode that exports JSON for later trend tracking.
19. Add phrase/location-aware matching to reduce ambiguous partial-sequence collisions.
20. Add a user-confirmation concept for cases where Top-5 contains multiple equally plausible matches. Done.
21. Decide how Practice Coach should use `needs_confirmation` before producing feedback. Done.
22. Track ambiguous confirmations as future search telemetry. Done.
23. Add JSON benchmark export for trend tracking. Done.
24. Add phrase/location-aware matching to reduce true ambiguity.
25. Add Performance Analyzer skeleton that refuses to analyze until melody identity is confirmed. Done.
26. Add first performance alignment model for confirmed melody/reference pairs. Done.
27. Add benchmark trend file or script that compares two JSON runs.
28. Convert alignment output into Learning Engine problem observations. Done.
29. Add phrase-level grouping for repeated local mistakes.
30. Add first Practice Coach recommendation from LearningObservation. Done.
31. Add a practice session model that groups recommendations into a short session. Done.
32. Add Progress Model event for completed practice recommendations. Done.
33. Add a progress summary that aggregates completed practice events by melody. Done.
34. Add persistence boundary for benchmark and progress JSON records. Done.
35. Add trend comparison script for benchmark JSON exports. Done.
36. Add persisted progress loading into a simple progress report command. Done.
37. Add CLI option to save benchmark JSON directly to a file. Done.
38. Add phrase/location-aware matching to reduce true ambiguity. Done.
39. Replace synthetic location hints with real phrase/location evidence.
40. Add source/adapter metadata quality checks for benchmark fixtures. Done.
41. Extend source quality checks to MIDI/MusicXML adapter outputs when fixture files are available. Done.
42. Add small checked-in sample MIDI/MusicXML fixtures if licensing/source permits. Done for MusicXML.
43. Add a self-authored MIDI sample fixture if `mido` write support is available or generate it in tests. Done via generated test fixture.
44. Add a small API facade for the full note-based product loop. Done.
45. Add a CLI demo for the note-based product loop using fixture melodies. Done.
46. Add JSON output to the note loop demo for UI/API integration checks. Done.
47. Add a lightweight HTTP API endpoint for the note-based product loop. Done.
48. Add HTTP documentation with a complete request/response example for the note loop endpoint. Done.
49. Add a separate HTTP endpoint for note identification only, without performance analysis or practice recommendations. Done.
50. Add an audio-loop HTTP stub that accepts the future audio request shape and reports that transcription is not implemented yet. Done.
51. Choose and document the first monophonic audio transcription strategy for MVP experiments. Done.
52. Implement the first file-based monophonic audio transcriber behind the `MelodyTranscriber` interface. Done.
53. Add an audio transcription benchmark using generated monophonic audio fixtures. Done.
54. Add directory ingestion for MusicXML and MIDI files to build larger local melody corpora. Done.
55. Build a local melody index abstraction from ingested corpora for larger candidate sets. Done.
56. Add richer source metadata normalization for local and future network melody sources. Done.
57. Select and document the first legally usable network melody/source corpus to ingest. Done.
58. Add a Mutopia allowlist ingestion CLI for approved `.mid` URLs. Done.
59. Run real Mutopia allowlist ingestion in an environment with network access and MIDI parsing enabled, then record corpus/index metrics. Done.
60. Add combined fixture + Mutopia candidate-set loading and benchmark it for ambiguity/quality changes. Done.
61. Expand the Mutopia allowlist to a small 5-10 melody pilot set and record updated corpus metrics. Done.
62. Add a persistent corpus sync manifest for Mutopia downloads and indexing status. Done.
63. Add a manifest diff/check command for corpus sync changes and missing cache files. Done.
64. Define a controlled corpus expansion policy and target-size ladder for growing the Mutopia corpus beyond the six-piece pilot. Done.
65. Add the reviewed-25 Mutopia batch by selecting, ingesting, manifesting, and benchmarking the next approved entries. Done.
66. Add a direct Mutopia-derived query benchmark so network corpus melodies are tested as both candidates and query sources. Done.
67. Add candidate pruning or query-window benchmarking for long Mutopia melodies to reduce interactive recognition latency. Done.
68. Apply query-windowing to the note/audio identification path for long transcriptions and define fallback behavior for ambiguous short windows. Done.
69. Expose query-window controls in HTTP/API requests so clients can tune window size and disable windowing for diagnostic runs. Done.
70. Add persisted benchmark comparison gates for latency so query-window regressions are caught automatically. Done.
71. Add CI-style local command bundles that run manifest checks, benchmark gates, and core tests before corpus expansion. Done.
72. Use the pre-expansion bundle as the required gate before adding the reviewed-100 Mutopia batch. Done.
73. Add the reviewed-100 Mutopia batch only after checking `reviewed25_to_reviewed100_gate.json`. Started with 35-entry seed batch.
74. Improve retrieval/scoring latency for the 35-entry seed batch before continuing toward the full reviewed-100 target. Done.
75. Continue reviewed-100 expansion in the next reviewed seed batch while keeping the seed35 query-window gate under 100 ms. Done for seed39.
76. Continue reviewed-100 expansion in controlled seed batches, keeping the seed39 query-window gate green while preparing the next 44-entry ingestion pass.
77. Add HTTP upload support for local audio files so the current audio-loop endpoint can accept real user submissions instead of only file URIs.
78. Add guitar-focused transcription checks and fixtures for noisy monophonic input, including silence, pitch drift, and unstable note boundaries.
79. Route low-confidence guitar transcriptions through MelodyMatch search with ambiguity preserved instead of rejecting them early.
80. Expose transcription confidence, fallback use, and ranked alternatives in the upload response so the UI can show best guesses clearly.
81. Add a benchmark for realistic guitar uploads and gate the upload flow on both transcription and search quality.
