# MusicMentor — Codex Implementation Brief

## 1. Project Vision

**MusicMentor** is a music understanding, recognition, comparison, and learning platform.

The long-term goal is not merely to identify melodies.

The system should eventually be able to:

1. Understand what melody a user is attempting to play, sing, whistle, or hum.
2. Identify that melody even when the performance is partial or inaccurate.
3. Compare the user's performance with the reference melody.
4. Explain what was played correctly and incorrectly.
5. Generate appropriate practice exercises.
6. Track recurring mistakes and improvement.
7. Adapt future practice to the individual learner.

The fundamental product loop is:

```text
PLAY
 ↓
UNDERSTAND
 ↓
IDENTIFY
 ↓
COMPARE
 ↓
EXPLAIN
 ↓
PRACTICE
 ↓
MEASURE
 ↓
ADAPT
 ↓
PLAY AGAIN
```

The first implementation will address only part of this loop, but the architecture must preserve the complete vision.

---

# 2. Product Architecture

The system should be conceptually divided into five major capabilities:

```text
                     MusicMentor
                          │
       ┌──────────────────┼──────────────────┐
       │                  │                  │
       ▼                  ▼                  ▼
 Melody Recognition   Performance        Learning
      Engine           Analysis           Engine
       │                  │                  │
       └──────────────────┼──────────────────┘
                          │
                          ▼
                    Practice Coach
                          │
                          ▼
                    Progress Model
```

These are logical boundaries.

Do not initially implement them as separate microservices.

Use a modular monolith.

---

# 3. Melody Recognition Engine

The first major capability answers:

> **What is the user trying to play?**

The user may provide:

- guitar melody
- piano melody
- humming
- singing
- whistling
- another melodic instrument

The performance may contain:

- wrong notes
- missing notes
- extra notes
- incorrect rhythm
- different tempo
- different key
- only part of the melody
- a starting point in the middle of the melody

Therefore, the core recognition problem should be treated as:

> **Fuzzy Search for Melodies**

The system must not require exact matching.

---

# 4. Performance Analysis Engine

Once a melody has been identified, a second capability answers:

> **How did the user play it?**

Input:

```text
Reference Melody
       +
User Performance
```

Output should eventually include:

```text
correct notes
wrong notes
missing notes
extra notes
pitch deviations
timing deviations
rhythm deviations
problematic regions
well-performed regions
```

Example:

```text
Reference: E  F# G  A  B  A  G
Played:    E  F# G     C  A  G
                    ↑  ↑
                 Missing Wrong
```

This component must use the same canonical melody representation as the recognition engine.

Do not create a second incompatible representation for learning.

---

# 5. Learning Engine

This is a core architectural component, even though most of it will not be implemented in the first MVP.

It answers:

> **What should the learner work on next?**

The Learning Engine receives structured information from Performance Analysis.

Example:

```json
{
  "melody_id": "abc123",
  "performance_id": "p456",
  "problems": [
    {
      "type": "pitch_error",
      "location": "bars_5_6",
      "severity": 0.72
    },
    {
      "type": "rhythm_instability",
      "location": "bars_8_10",
      "severity": 0.55
    }
  ]
}
```

It should eventually produce recommendations such as:

```text
Practice bars 5–6 slowly.

Repeat the transition between notes E and G.

Practice the rhythm of bars 8–10 at 60 BPM.

Play the difficult region three times correctly before increasing tempo.
```

The Learning Engine should not be tightly coupled to a particular instrument.

Instrument-specific teaching modules may be added later.

---

# 6. Practice Coach

The Practice Coach converts learning recommendations into an interactive practice session.

Future examples:

```text
Listen
   ↓
Play
   ↓
Analyze
   ↓
Feedback
   ↓
Repeat
```

Possible future practice modes:

- note-by-note practice
- phrase practice
- slow-tempo practice
- rhythm-only practice
- difficult-region looping
- call-and-response
- progressive tempo increase
- memory practice

The architecture must allow these modes to be added without modifying the Recognition Engine.

---

# 7. Progress Model

MusicMentor should eventually maintain a learner model.

This is different from merely storing previous recordings.

The system should learn:

```text
What melodies has the user practiced?

Which skills are improving?

Which errors recur?

Which transitions are difficult?

Which tempos are comfortable?

Which practice methods work best?

Which instrument is being used?

How quickly does the learner improve?
```

Conceptually:

```text
Performance
     ↓
Analysis
     ↓
Learning Event
     ↓
Progress Model
     ↓
Future Practice Selection
```

---

# 8. Two Different Learning Loops

Do not confuse two kinds of learning in the system.

## A. System Learning

The search system improves.

Example:

```text
Guitar query
→ Source A usually performs better
→ prioritize Source A
```

or:

```text
Humming
→ contour matching performs well
→ increase its ranking weight
```

---

## B. Student Learning

The musician improves.

Example:

```text
User repeatedly misses rhythm
        ↓
MusicMentor detects pattern
        ↓
Practice Coach emphasizes rhythm
        ↓
Future performances improve
```

These must remain separate architectural concepts.

---

# 9. Shared Musical Representation

All major components must share a canonical musical representation.

```text
Audio
 ↓
Transcription
 ↓
Canonical Melody
 ↓
┌────────────────────────────────────┐
│ Recognition                        │
│ Performance Analysis               │
│ Learning                           │
│ Practice                           │
│ Progress                           │
└────────────────────────────────────┘
```

Example internal model:

```python
Melody {
    melody_id
    title
    composer
    source

    notes
    intervals
    normalized_intervals
    contour
    rhythm

    metadata
}
```

This shared representation is an important architectural requirement.

---

# 10. Melody Representations

At minimum support:

## Absolute Notes

```text
E4 F#4 G4 B4 A4 G4
```

Useful for performance feedback.

## Intervals

```text
+2 +1 +4 -2 -2
```

Important for transposition-independent recognition.

## Melody Contour

```text
UP UP UP DOWN DOWN
```

Useful for coarse fuzzy matching.

## Relative Rhythm

```text
1.0 0.8 1.4 0.8 1.0
```

## N-grams

Example:

```text
[+2,+1,+4]
[+1,+4,-2]
[+4,-2,-2]
```

Useful for fast candidate retrieval.

Future representations may include learned melody embeddings.

---

# 11. Audio Transcription

Create an abstraction such as:

```python
class MelodyTranscriber:
    def transcribe(audio_path) -> TranscriptionResult:
        ...
```

`TranscriptionResult` should contain:

```text
notes
start_times
durations
confidence
```

Do not tightly couple the application to one transcription technology.

Do not silently repair uncertain transcription.

Preserve confidence information.

---

# 12. Melody Sources

MusicMentor must not depend on one melody database.

Create source adapters.

```text
MIDI
MusicXML
ABC
External Melody APIs
Future Commercial APIs
        ↓
Source Adapters
        ↓
Canonical Melody Format
```

Possible future source categories:

```text
Public MIDI datasets
Public score repositories
MusicXML repositories
ABC notation collections
Melody-search services
Commercial music services
```

The Recognition Engine should not know where a melody originated.

---

# 13. Search Orchestrator

Create a separate orchestration layer.

Conceptually:

```text
User Query
     ↓
Search Orchestrator
     │
 ┌───┼──────────────┐
 ▼   ▼              ▼
Local Index     Public API     Future Source
 │   │              │
 └───┼──────────────┘
     ↓
Candidate Aggregator
     ↓
Ranking Engine
```

The user should not need to select a source.

---

# 14. Progressive Results

Future search should support progressive results.

Example:

```text
300 ms
Spanish Romance — 71%

800 ms
Spanish Romance — 84%

1.7 sec
Spanish Romance — 91%
```

Or:

```text
Initial result:
Melody A

Later:
Better match found:
Melody B
```

The user should not necessarily wait for every source.

For the MVP synchronous execution is acceptable, but do not architect the search layer so that progressive search becomes difficult later.

---

# 15. Two-Stage Search

Do not deeply compare the query against every melody.

Use:

```text
Large Melody Collection
        ↓
FAST RETRIEVAL
        ↓
20–100 Candidates
        ↓
DEEP FUZZY MATCHING
        ↓
Top 5
```

Candidate retrieval may use:

```text
interval n-grams
contour
approximate sequence indexing
future vector search
```

---

# 16. Fuzzy Melody Matching

Investigate several similarity methods.

At minimum:

```text
Edit Distance
Sequence Alignment
Dynamic Time Warping
Interval Matching
Partial Sequence Matching
```

The matcher should eventually tolerate:

```text
wrong notes
missing notes
extra notes
tempo differences
transposition
partial melody
middle-of-melody starts
```

Create a clean interface:

```python
score = matcher.compare(query, candidate)
```

Prefer returning component scores:

```json
{
  "overall": 0.82,
  "interval_score": 0.91,
  "contour_score": 0.88,
  "rhythm_score": 0.61,
  "alignment_score": 0.84
}
```

---

# 17. Ranking Engine

Keep ranking separate from matching.

Initial weights should be configurable.

Do not introduce ML ranking initially.

Later, search history can be used to learn better ranking.

---

# 18. Search Learning

Store enough telemetry to later learn:

```text
Which source works best?

Which algorithm works best?

Which representations work best for guitar?

Which work best for humming?

Which work best for short melodies?

Which source is fastest?

Which source has the best coverage?
```

Do not implement sophisticated self-learning yet.

Collect the data required for it.

---

# 19. Repository Structure

Use a modular monolith.

Suggested structure:

```text
music-mentor/
│
├── app/
│
│   ├── api/
│   ├── audio/
│   ├── transcription/
│   ├── melody/
│   │
│   ├── recognition/
│   │   ├── retrieval/
│   │   ├── matching/
│   │   ├── ranking/
│   │   └── orchestration/
│   │
│   ├── sources/
│   │
│   ├── performance/
│   │
│   ├── learning/
│   │
│   ├── practice/
│   │
│   ├── progress/
│   │
│   ├── evaluation/
│   └── common/
│
├── data/
│   ├── raw/
│   ├── normalized/
│   └── benchmark/
│
├── tests/
│
├── scripts/
│
├── ARCHITECTURE.md
├── IMPLEMENTATION_BRIEF.md
├── IMPLEMENTATION_PLAN.md
├── README.md
└── pyproject.toml
```

The `learning`, `practice`, and `progress` modules may initially contain only interfaces/models.

Their presence is intentional.

They establish the architectural boundaries of the future product.

---

# 20. MVP

The first MVP is **not** a complete MusicMentor.

It proves the Recognition Engine.

Input:

```text
5–30 seconds
```

Initially favor monophonic:

```text
guitar melody
piano melody
humming
singing
```

Pipeline:

```text
Audio
 ↓
Pitch / Note Extraction
 ↓
Normalization
 ↓
Intervals + Contour + Rhythm
 ↓
Candidate Retrieval
 ↓
Fuzzy Matching
 ↓
Ranking
 ↓
Top 5
```

---

# 21. First Vertical Slice

Before substantial audio work, implement:

```text
MIDI Dataset
      ↓
Canonical Melody Representation
      ↓
Synthetic Mutation
      ↓
Fuzzy Search
      ↓
Top-5 Results
```

Synthetic mutations should include:

```text
transposition
missing notes
extra notes
wrong notes
partial sequence
tempo variation
different starting position
```

This isolates the fuzzy-search problem from transcription.

---

# 22. Benchmark

Create a benchmark framework from the beginning.

Suggested initial target:

```text
20 melodies
×
5 variations
≈
100 queries
```

Measure:

```text
Top-1 Accuracy
Top-5 Accuracy
Mean Rank
Search Latency
```

Primary metric:

> **Top-5 Accuracy on imperfect and partial performances**

---

# 23. Failure Classification

Every failure should eventually be classifiable as:

```text
TRANSCRIPTION FAILURE
SEARCH FAILURE
COVERAGE FAILURE
RANKING FAILURE
```

Later learning-related failures may include:

```text
ANALYSIS FAILURE
TEACHING FAILURE
```

This separation is important for debugging and product development.

---

# 24. API

Initial:

```http
POST /identify
```

Input:

```text
audio file
```

Output:

```json
{
  "matches": [
    {
      "melody_id": "...",
      "title": "...",
      "score": 0.87
    }
  ]
}
```

Also implement:

```http
POST /identify/notes
```

This allows testing Recognition independently of Audio Transcription.

---

# 25. Future Learning API

Reserve conceptual boundaries for:

```http
POST /performance/analyze
```

and later:

```http
POST /practice/recommend
```

and:

```http
GET /progress
```

Do not implement the complete functionality yet.

Define interfaces/models only when useful.

---

# 26. Persistence and Telemetry

Store:

```text
melodies
source metadata
normalized representations
queries
candidate scores
ranking results
benchmark runs
performance sessions
```

Later add:

```text
learning observations
practice sessions
skill estimates
progress history
```

---

# 27. Implementation Order

Proceed approximately in this order:

```text
1. Repository structure

2. Canonical Melody model

3. MIDI ingestion

4. Melody normalization

5. Synthetic mutation generator

6. Baseline fuzzy matcher

7. Benchmark framework

8. Top-1 / Top-5 measurement

9. Candidate retrieval

10. Ranking

11. Improve fuzzy matching

12. Audio transcription abstraction

13. Real guitar/piano/humming tests

14. Performance alignment prototype

15. Learning Engine prototype

16. Practice Coach

17. Progress Model
```

Do not skip from step 3 directly to a sophisticated AI solution.

---

# 28. Explicit Non-Goals for MVP

Do not initially build:

```text
full polyphonic transcription
chord analysis
finger-position analysis
source separation
large custom neural models
commercial API integrations
microservices
complex learner personalization
automatic lesson generation
```

These may become appropriate later.

---

# 29. Architecture Documentation

The repository should contain separate documentation for separate purposes.

## `ARCHITECTURE.md`

Use the original MusicMentor architecture document as the high-level architectural reference.

It should describe:

```text
product vision
major components
data flow
recognition architecture
fuzzy matching concept
source architecture
learning architecture
practice architecture
progress architecture
future evolution
```

It answers:

> **What are we building and how should the complete system fit together?**

This document should remain relatively stable.

---

## `IMPLEMENTATION_BRIEF.md`

Use this document as Codex's engineering brief.

It answers:

> **What engineering principles and constraints should Codex follow?**

---

## `IMPLEMENTATION_PLAN.md`

Codex should create and maintain this document.

It should contain:

```text
current milestone
tasks
technical decisions
experiments
benchmark results
open questions
next steps
```

It answers:

> **What are we doing now?**

---

# 30. Codex Working Rule

Before implementing substantial functionality:

1. Read `ARCHITECTURE.md`.
2. Read `IMPLEMENTATION_BRIEF.md`.
3. Inspect the existing repository.
4. Update `IMPLEMENTATION_PLAN.md`.
5. State assumptions and unresolved architectural questions.
6. Implement the smallest measurable vertical slice.
7. Run the benchmark.
8. Record results.
9. Only then propose the next increment.

Do not silently change fundamental architectural decisions.

If experimental evidence suggests that an architectural decision is wrong, document the evidence and propose the change.

---

# 31. First Codex Deliverables

Before extensive implementation, produce:

```text
IMPLEMENTATION_PLAN.md
initial repository tree
dependency proposal
canonical data model
interfaces
benchmark design
technical risks
```

Then implement:

```text
MIDI
 ↓
Canonical Melody
 ↓
Synthetic imperfect performance
 ↓
Fuzzy Search
 ↓
Top 5
 ↓
Benchmark Result
```

---

# 32. Definition of First Success

The first milestone succeeds when:

- hundreds or preferably thousands of melodies can be indexed;
- intentionally corrupted versions can be searched;
- the correct melody frequently appears in Top 5;
- results are reproducible;
- search can be tested without audio;
- audio transcription can be replaced independently;
- new melody sources can be added through adapters;
- the architecture already provides a clear path from recognition to performance analysis and ultimately to personalized music learning.

---

# 33. Product Principle

MusicMentor should not ultimately answer only:

> **"What melody is this?"**

It should progress toward answering:

> **"What were you trying to play?"**

then:

> **"How did you play it?"**

then:

> **"What should you practice?"**

and eventually:

> **"What should you learn next?"**

That progression is the central architectural vision of MusicMentor.