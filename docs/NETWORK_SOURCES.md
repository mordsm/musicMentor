# Network Melody Sources

This document records reviewed network melody/source corpora for MusicMentor.

## First Selected Source

```text
source_id: mutopia
name: Mutopia Project
homepage: https://www.mutopiaproject.org/
status: selected for first network ingestion
rights_status: open
```

## Why Mutopia First

Mutopia is the safest first network corpus for MusicMentor because:

- Mutopia states that all music on the site may be freely downloaded, copied, distributed, modified, performed, and recorded.
- Mutopia states that all music is available under Creative Commons licenses that designate free cultural works.
- Mutopia contributions require contributors to identify the public-domain source used for transcription.
- Mutopia exposes per-piece download directories that commonly include generated `.mid` files and LilyPond `.ly` source files.
- MusicMentor already has a MIDI adapter, so `.mid` ingestion is the lowest-friction first path.

## Initial Ingestion Plan

Start with a small allowlist of Mutopia `.mid` URLs, not a full-site crawl.

Planned flow:

```text
Mutopia .mid URL
  -> RemoteMelodyAdapter cache
  -> MidiSourceAdapter
  -> canonical Melody
  -> normalized source_metadata
  -> local melody index
```

Every imported melody must retain:

```text
source_type=network
source_name=Mutopia Project
source_url=<original Mutopia file URL>
collection=<Mutopia collection/path when known>
license=<per-piece license if extracted, otherwise Mutopia CC/free-cultural-work summary>
attribution=<Mutopia + piece title/composer when known>
rights_status=open
```

## First Test URL Candidate

Mutopia exposes directory listings such as:

```text
https://www.mutopiaproject.org/ftp/Traditional/amazing-mutopia/
```

That directory includes:

```text
amazing-mutopia.mid
amazing-mutopia.ly
amazing-mutopia.rdf
```

This is a good first network-ingestion candidate because it is small and has a generated MIDI file.

## Current Allowlist CLI

List approved Mutopia entries:

```powershell
python tools\ingest_mutopia_allowlist.py --list
```

Ingest allowlisted entries and build an index:

```powershell
python tools\ingest_mutopia_allowlist.py --index-output data\normalized\mutopia_index.json
python tools\ingest_mutopia_allowlist.py --index-output data\normalized\mutopia_pilot_index.json --manifest-output data\normalized\mutopia_pilot_manifest.json
python tools\ingest_mutopia_allowlist.py --entry-id amazing-mutopia --json
```

The CLI does not crawl Mutopia. It only ingests entries present in the allowlist maintained in:

```text
app.sources.mutopia.MUTOPIA_ALLOWLIST
```

The reviewed allowlist currently contains 25 entries. The first six-entry pilot was:

```text
amazing-mutopia: Amazing Grace
greensleeves-hymntune: Greensleeves (hymntune)
first-noel: The First Noel (hymntune)
the-holly-and-the-ivy: The Holly and the Ivy
soldiers-joy: Soldier's Joy
terra-beata: Terra Beata (hymntune)
```

The reviewed-25 expansion added:

```text
st-agnes: St. Agnes (hymntune)
irby: Irby (hymntune)
italian-hymn: Italian Hymn (hymntune)
azmon: Azmon (hymntune)
lauda-anima: Lauda Anima (hymntune)
gloria-patri-greatorex: Gloria Patri (Greatorex) (hymntune)
old-113th: Old 113th (hymntune)
stille-nacht: Stille Nacht (hymntune)
antioch: Antioch (hymntune)
lyons: Lyons (hymntune)
cranham: Cranham (hymntune)
fillmore: Fillmore (hymntune)
galilee-jude: Galilee (hymntune)
blessed-assurance: Blessed Assurance (hymntune)
dix: Dix (hymntune)
franconia: Franconia (hymntune)
hanson-place: Hanson Place (hymntune)
ein-feste-burg: Ein' Feste Burg (hymntune)
angels-story: Angel's Story (hymntune)
```

## First Live Ingestion Result

Local command:

```powershell
python tools\ingest_mutopia_allowlist.py --entry-id amazing-mutopia --index-output data\normalized\mutopia_index.json --allow-insecure-tls
```

Result:

```text
melodies=1
quality_issues=0
ngram_keys=50
```

Generated files:

```text
data/cache/4d372b7501c7cecbeb867c16ba59f03be8cd8b55.mid
data/normalized/mutopia_index.json
```

Index metrics:

```text
melody_id=mutopia:amazing-mutopia:4d372b7501c7cecbeb867c16ba59f03be8cd8b55.mid
note_count=115
ngram_count=112
rights_status=open
```

The local environment required `--allow-insecure-tls` because Python could not verify Mutopia's certificate chain. This is an explicit CLI opt-in and should be removed when the local certificate store is fixed.

## Combined Corpus Benchmark

Command:

```powershell
python -m app.evaluation.combined_corpus_benchmark --failures --failure-limit 3 --allow-insecure-tls
```

Result:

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

- Expanding to the reviewed-25 Mutopia set did not change fixture-query accuracy.
- Existing ambiguous fixture cases remain the known failure mode.
- This is a small but important proof that multiple network corpus entries can join the candidate set without breaking the current recognizer.

## Pilot Live Ingestion Result

Local command:

```powershell
python tools\ingest_mutopia_allowlist.py --index-output data\normalized\mutopia_pilot_index.json --allow-insecure-tls
```

Result:

```text
melodies=6
quality_issues=0
ngram_keys=616
```

Per-entry index metrics:

```text
amazing-mutopia: notes=115 ngrams=112 rights_status=open
greensleeves-hymntune: notes=235 ngrams=232 rights_status=open
first-noel: notes=264 ngrams=261 rights_status=open
the-holly-and-the-ivy: notes=59 ngrams=56 rights_status=open
soldiers-joy: notes=335 ngrams=332 rights_status=open
terra-beata: notes=223 ngrams=220 rights_status=open
```

## Reviewed-25 Live Ingestion Result

Local command:

```powershell
python tools\ingest_mutopia_allowlist.py --index-output data\normalized\mutopia_reviewed25_index.json --manifest-output data\normalized\mutopia_reviewed25_manifest.json --allow-insecure-tls
```

Result:

```text
melodies=25
quality_issues=0
ngram_keys=1914
```

Manifest result:

```text
entry_count=25
indexed_count=25
statuses=indexed
```

## Reviewed-25 Mutopia Query Benchmark

This benchmark creates synthetic query variations from Mutopia melodies themselves and searches against the combined fixture + Mutopia candidate set.

Local command:

```powershell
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

- The reviewed-25 Mutopia corpus is identifiable when Mutopia melodies are used as query sources.
- The current benchmark has no accuracy failures, but it exposes a performance issue: long Mutopia melodies make the current matcher too slow for interactive search at this corpus size.
- The next engineering step should focus on candidate pruning or shortened query-window benchmarking before growing to reviewed-100.

## Mutopia Query Window Benchmark

Long full-piece Mutopia queries are much slower than realistic short played excerpts. The query-window benchmark keeps the same reviewed-25 corpus but searches with fixed-size excerpts from each Mutopia melody.

Local commands:

```powershell
python -m app.evaluation.mutopia_corpus_benchmark --query-window-notes 32 --windows-per-melody 2 --json --output data\benchmark\mutopia_reviewed25_window_benchmark.json --allow-insecure-tls
python -m app.evaluation.mutopia_corpus_benchmark --query-window-notes 24 --windows-per-melody 2 --json --output data\benchmark\mutopia_reviewed25_window24_benchmark.json --allow-insecure-tls
```

Results:

```text
full mutated queries: queries=50 top1=1.0000 top5=1.0000 mean_latency_ms=2653.6658
32-note windows: queries=50 top1=1.0000 top5=1.0000 mean_latency_ms=233.2480
24-note windows: queries=50 top1=1.0000 top5=1.0000 mean_latency_ms=49.0456
```

Interpretation:

- A 24-note query window is a much better approximation for interactive recognition than a full-piece query.
- On reviewed-25, 24-note windows preserve the current synthetic benchmark accuracy while reducing mean latency by roughly 54x versus full mutated Mutopia queries.
- The next implementation step should make query-windowing part of the audio/note identification path for long transcriptions, with a clear fallback when short windows are ambiguous.

## Adaptive Query Windowing In Identification

Long note-identification requests now use adaptive query-windowing in the actual `identify_notes` path:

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

The identify response now reports:

```text
search_strategy
fallback_used
window_note_count
window_start_index
```

## Query Window Controls In HTTP/API

Clients can now tune query-windowing per request:

```json
{
  "query_window": {
    "enabled": true,
    "max_notes": 24,
    "min_trigger_notes": 48
  }
}
```

Diagnostic check:

```text
status=200
strategy=query_window
window=16
top=fixture_001
```

Set `enabled=false` to force full-query matching. This is useful for regression checks and for diagnosing cases where a short window is too ambiguous.

## Benchmark Gates

The reviewed-25 window benchmark now has a latency/accuracy gate:

```powershell
python tools\check_benchmark_gate.py data\benchmark\mutopia_reviewed25_window24_benchmark.json --min-top5-accuracy 0.99 --max-mean-latency-ms 100 --max-top1-misses 0
```

Passing result:

```text
benchmark_gate_passed=true
```

The same gate intentionally fails the full mutated Mutopia benchmark because it is too slow:

```text
mean_latency_above_maximum: metric=mean_latency_ms actual=2653.6658 threshold=100.0
```

This gives MusicMentor a simple regression check: reviewed-25 recognition must keep Top-5 accuracy at or above 0.99 and mean query-window latency at or below 100 ms.

## Pre-Expansion Check Bundle

Before expanding from reviewed-25 to reviewed-100, run:

```powershell
python tools\pre_expansion_check.py
```

The default bundle runs:

```text
unit_tests
compileall
manifest
policy
benchmark_gate
```

For a slower full local gate, include the combined benchmark:

```powershell
python tools\pre_expansion_check.py --include-combined-benchmark --allow-insecure-tls
```

Passing result:

```text
pre_expansion_check_passed=true
```

## Reviewed-100 Gate Artifact

The reviewed-25 to reviewed-100 gate has been recorded as:

```text
data/benchmark/reviewed25_to_reviewed100_gate.json
```

Record summary:

```text
gate_id=reviewed25_to_reviewed100
passed=True
runs=unit_tests,compileall,manifest,policy,benchmark_gate
latency_gate=100.0
```

Check the gate before adding reviewed-100 entries:

```powershell
python tools\check_expansion_gate.py data\benchmark\reviewed25_to_reviewed100_gate.json
```

Passing result:

```text
expansion_gate_passed=true
```

## Reviewed-100 Seed Batch

After checking `reviewed25_to_reviewed100_gate.json`, MusicMentor added a 10-entry reviewed-100 seed batch.

New entries:

```text
dundee
ellacombe
new-britain
von-himmel-hoch
bradbury
he-leadeth-me
woodworth
st-anne
jesus-meine-zuversicht
agape
```

Live ingestion:

```powershell
python tools\ingest_mutopia_allowlist.py --index-output data\normalized\mutopia_reviewed100_seed35_index.json --manifest-output data\normalized\mutopia_reviewed100_seed35_manifest.json --allow-insecure-tls
```

Result:

```text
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
query_sources=mutopia:35
candidates=65
candidate_sources=fixture:30,mutopia:35
top1_accuracy=1.0000
top5_accuracy=1.0000
mean_latency_ms=136.4475
top1_misses=0
```

Interpretation:

- The reviewed-100 path has started, but the corpus is currently a seed batch of 35 entries, not the full reviewed-100 target.
- Accuracy remains strong.
- Latency crossed the previous 100 ms reviewed-25 gate, so the next step should improve retrieval/scoring before adding many more entries.

## Seed35 Matching Fast Path

The matcher now uses an exact-subsequence fast path before falling back to expensive fuzzy sliding-window scoring. This targets realistic query windows, where the played/query excerpt is often an exact or near-exact slice of a longer melody.

Result:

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

## Reviewed-100 Seed39 Batch

The next reviewed-100 seed batch added four W. H. Doane hymns:

```text
near-the-cross
to-god-be-the-glory
i-am-thine
more-love-to-thee
```

Live ingestion:

```text
new_seed: melodies=4 quality_issues=0 ngram_keys=583
full_seed39: melodies=39 quality_issues=0 ngram_keys=2588
manifest_ok=true
```

Initial seed39 query-window result exposed one retrieval/ranking failure:

```text
queries=39
top1_accuracy=0.9744
top5_accuracy=0.9744
mean_latency_ms=131.1374
top1_misses=1
```

The retriever now has an exact-pitch-window path for played excerpts that are direct slices of longer melodies.

Corrected result:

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

## Pilot Sync Manifest

Local command:

```powershell
python tools\ingest_mutopia_allowlist.py --index-output data\normalized\mutopia_pilot_index.json --manifest-output data\normalized\mutopia_pilot_manifest.json --allow-insecure-tls
```

Result:

```text
entry_count=6
indexed_count=6
```

The manifest records, for each allowlisted piece:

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

Current status:

```text
amazing-mutopia: indexed
greensleeves-hymntune: indexed
first-noel: indexed
the-holly-and-the-ivy: indexed
soldiers-joy: indexed
terra-beata: indexed
```

## Manifest Check And Diff

Check the current manifest and verify cached files exist:

```powershell
python tools\check_corpus_manifest.py data\normalized\mutopia_pilot_manifest.json --verify-cache
```

Result:

```text
manifest_ok=true
```

Compare a previous manifest with the current pilot manifest:

```powershell
python tools\check_corpus_manifest.py data\normalized\mutopia_pilot_manifest.json --before data\normalized\mutopia_manifest.json
```

Result:

```text
manifest_ok=true
entry_added: entry_id=first-noel before=None after=indexed
entry_added: entry_id=greensleeves-hymntune before=None after=indexed
entry_added: entry_id=soldiers-joy before=None after=indexed
entry_added: entry_id=terra-beata before=None after=indexed
entry_added: entry_id=the-holly-and-the-ivy before=None after=indexed
```

The check command reports:

```text
entry_not_indexed
missing_cache_path
missing_cache_file
missing_checksum
entry_added
entry_removed
source_url_changed
cache_path_changed
checksum_changed
status_changed
rights_status_changed
```

## Corpus Expansion Policy

MusicMentor grows the Mutopia corpus in reviewed allowlist batches, not by crawling the full site.

Show the policy ladder:

```powershell
python tools\corpus_expansion_status.py --policy
```

Current ladder:

```text
pilot_6: target=6 max=10 required_top5_accuracy=0.99
reviewed_25: target=25 max=35 required_top5_accuracy=0.99
reviewed_100: target=100 max=125 required_top5_accuracy=0.98
scaled_500: target=500 max=600 required_top5_accuracy=0.97
```

Required controls before expanding to the next batch:

```text
allowlisted source URLs only
rights_status=open for every entry
manifest check passes
cache file and checksum recorded for every entry
combined recognition benchmark recorded after each batch
```

Check the current corpus expansion status:

```powershell
python tools\corpus_expansion_status.py data\normalized\mutopia_pilot_manifest.json --top5-accuracy 1.0 --verify-cache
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

## Not Selected First

### MuseScore.com / Downloader Projects

Not selected for first ingestion.

Reason:

- MuseScore software is open source, but that does not make all scores on MuseScore.com freely ingestible.
- Downloader projects and scraped score datasets have complicated rights/access questions.
- MusicMentor should avoid sources whose automated ingestion rights are unclear.

### KernScores

Not selected for first ingestion.

Reason:

- KernScores is musically valuable and large.
- Its native format is Humdrum `**kern`, which MusicMentor does not yet parse.
- License and per-file provenance need a separate review before automated ingestion.

## Sources Checked

- Mutopia license page: https://www.mutopiaproject.org/legal.html
- Mutopia contribution page: https://www.mutopiaproject.org/contribute.html
- Mutopia browse page: https://www.mutopiaproject.org/browse.html
- Mutopia example FTP directory: https://www.mutopiaproject.org/ftp/Traditional/amazing-mutopia/
- KernScores homepage: https://kern.humdrum.org/
- MuseScore repository/software license page: https://github.com/musescore/MuseScore

## Next Engineering Step

Continue reviewed-100 expansion in controlled seed batches, keeping the seed39 query-window gate green while preparing the next 44-entry ingestion pass.
