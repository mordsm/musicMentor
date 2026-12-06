# MusicMentor HTTP API

This document describes the current local HTTP API for the note-based MusicMentor product loop.

The API is intentionally lightweight and uses the Python standard library. It is meant for local integration checks before choosing a production web framework.

## Run The Server

```powershell
python tools\note_loop_server.py --host 127.0.0.1 --port 8000
```

## Health Check

```http
GET /health
```

Example response:

```json
{
  "status": "ok"
}
```

## Identify Notes

```http
POST /identify/notes
Content-Type: application/json
```

This endpoint runs MelodyMatch identification only. It does not run performance analysis, learning observations, or practice recommendations.

### Request Body

```json
{
  "query_id": "identify-http",
  "query_window": {
    "enabled": true,
    "max_notes": 24,
    "min_trigger_notes": 48
  },
  "metadata": {
    "source": "manual-test"
  },
  "notes": [
    {"pitch": 60},
    {"pitch": 62},
    {"pitch": 64},
    {"pitch": 65},
    {"pitch": 67},
    {"pitch": 69},
    {"pitch": 71},
    {"pitch": 72}
  ]
}
```

### Example Response

```json
{
  "query_id": "identify-http",
  "retrieved_count": 20,
  "latency_ms": 1.5,
  "needs_confirmation": false,
  "search_strategy": "full_query",
  "fallback_used": false,
  "window_note_count": null,
  "window_start_index": null,
  "matches": [
    {
      "melody_id": "fixture_001",
      "title": "Ascending Step Study",
      "score": 1.0,
      "rank": 1,
      "interval_score": 1.0,
      "contour_score": 1.0,
      "rhythm_score": 1.0,
      "alignment_score": 1.0,
      "pitch_score": 1.0,
      "location_score": 0.0
    }
  ],
  "ambiguity_group": [
    {
      "melody_id": "fixture_001",
      "title": "Ascending Step Study",
      "score": 1.0,
      "rank": 1,
      "interval_score": 1.0,
      "contour_score": 1.0,
      "rhythm_score": 1.0,
      "alignment_score": 1.0,
      "pitch_score": 1.0,
      "location_score": 0.0
    }
  ]
}
```

Use this endpoint when the product needs a candidate melody list before deciding whether to ask for confirmation or continue into practice feedback.

### Query Windowing

Long note requests use adaptive query-windowing by default:

```text
short query -> full_query
long query -> query_window
ambiguous/no-match window -> full_query_fallback
```

Request controls:

```json
{
  "query_window": {
    "enabled": true,
    "max_notes": 24,
    "min_trigger_notes": 48
  }
}
```

Set `enabled` to `false` for diagnostic full-query runs. `max_notes` controls the excerpt size, and `min_trigger_notes` controls when windowing starts.

## Note Practice Loop

```http
POST /practice/note-loop
Content-Type: application/json
```

This endpoint runs the current end-to-end note-based product loop:

```text
notes
  -> MelodyMatch identification
  -> Practice Coach readiness
  -> Performance Analyzer gate
  -> note alignment
  -> Learning Engine observations
  -> Practice Coach session
```

### Request Body

```json
{
  "query_id": "demo-http",
  "metadata": {
    "source": "manual-test"
  },
  "notes": [
    {"pitch": 60},
    {"pitch": 62},
    {"pitch": 65},
    {"pitch": 65},
    {"pitch": 67},
    {"pitch": 69},
    {"pitch": 71},
    {"pitch": 72}
  ]
}
```

The example above intentionally shifts the third note of `fixture_001` from `64` to `65`, so the response should include one pitch-error observation and one slow-note practice item.

### Note Fields

```json
{
  "pitch": 60,
  "duration": 1.0,
  "start_time": 0.0,
  "confidence": 1.0
}
```

Fields:

- `pitch`: required MIDI pitch integer.
- `duration`: optional positive number, default `1.0`.
- `start_time`: optional non-negative number. If omitted, notes are placed sequentially.
- `confidence`: optional number from `0.0` to `1.0`, default `1.0`.

### Example Response

```json
{
  "status": "ready",
  "identify": {
    "query_id": "demo-http",
    "retrieved_count": 20,
    "latency_ms": 1.5,
    "needs_confirmation": false,
    "search_strategy": "full_query",
    "fallback_used": false,
    "window_note_count": null,
    "window_start_index": null,
    "matches": [
      {
        "melody_id": "fixture_001",
        "title": "Ascending Step Study",
        "score": 0.7214,
        "rank": 1,
        "interval_score": 0.7143,
        "contour_score": 0.5714,
        "rhythm_score": 1.0,
        "alignment_score": 0.7143,
        "pitch_score": 0.875,
        "location_score": 0.0
      }
    ],
    "ambiguity_group": [
      {
        "melody_id": "fixture_001",
        "title": "Ascending Step Study",
        "score": 0.7214,
        "rank": 1,
        "interval_score": 0.7143,
        "contour_score": 0.5714,
        "rhythm_score": 1.0,
        "alignment_score": 0.7143,
        "pitch_score": 0.875,
        "location_score": 0.0
      }
    ]
  },
  "readiness": {
    "action": "analyze_performance",
    "reason": "A single best melody candidate is available.",
    "selected_match": {
      "melody_id": "fixture_001",
      "title": "Ascending Step Study",
      "score": 0.7214,
      "rank": 1,
      "interval_score": 0.7143,
      "contour_score": 0.5714,
      "rhythm_score": 1.0,
      "alignment_score": 0.7143,
      "pitch_score": 0.875,
      "location_score": 0.0
    },
    "confirmation_options": []
  },
  "performance_gate": {
    "status": "ready",
    "melody_id": "fixture_001",
    "reason": "Melody identity is confirmed enough for performance analysis."
  },
  "observations": [
    {
      "melody_id": "fixture_001",
      "performance_id": "demo-http",
      "problem_type": "pitch_error",
      "location": "note_3",
      "severity": 0.0833,
      "source_event_type": "wrong",
      "details": {
        "reference_pitch": 64,
        "performed_pitch": 65,
        "pitch_delta": 1
      }
    }
  ],
  "practice_session": {
    "session_id": "<generated-session-id>",
    "melody_id": "fixture_001",
    "performance_id": "demo-http",
    "items": [
      {
        "item_id": "item_1",
        "order": 1,
        "success_goal": "Play note_3 correctly three times in a row.",
        "recommendation": {
          "mode": "slow_notes",
          "target": "note_3",
          "priority": 0.0625,
          "instruction": "Practice note_3 slowly and check the target pitch before moving on.",
          "reason": "Pitch was off by 1 semitone(s).",
          "source_problem_type": "pitch_error"
        }
      }
    ]
  }
}
```

The real response can contain up to five matches. `latency_ms` and `session_id` change on each run.

## Audio Practice Loop Stub

```http
POST /practice/audio-loop
Content-Type: application/json
```

This endpoint accepts the future shape for audio-based practice feedback.

If the optional `audio` dependencies are installed and the file can be decoded, MusicMentor transcribes the local audio file and routes the resulting notes into the same practice-loop behavior as `POST /practice/note-loop`.

If audio transcription is unavailable in the current environment, a valid request returns `501 Not Implemented` with a clear `transcription_not_implemented` status.

### Request Body

```json
{
  "query_id": "audio-demo",
  "instrument": "piano",
  "metadata": {
    "source": "manual-test"
  },
  "audio": {
    "uri": "file:///tmp/performance.wav",
    "content_type": "audio/wav"
  }
}
```

Fields:

- `query_id`: optional string.
- `instrument`: optional string, useful for choosing the future transcription strategy.
- `metadata`: optional object.
- `audio.uri`: required non-empty string.
- `audio.content_type`: optional string, for example `audio/wav`, `audio/mp4`, or `audio/mpeg`.

### Successful Response Shape

```json
{
  "status": "transcribed",
  "query_id": "audio-demo",
  "audio": {
    "uri": "file:///tmp/performance.wav",
    "content_type": "audio/wav"
  },
  "transcription": {
    "strategy": "monophonic-librosa-pyin",
    "melody_id": "performance",
    "note_count": 8,
    "notes": [
      {
        "pitch": 60,
        "start_time": 0.0,
        "duration": 0.5,
        "confidence": 0.91
      }
    ]
  },
  "practice_loop": {
    "status": "ready"
  }
}
```

`practice_loop` uses the same full response contract documented in the note practice loop section.

### Transcription Unavailable Response

```json
{
  "status": "transcription_not_implemented",
  "query_id": "audio-demo",
  "audio": {
    "uri": "file:///tmp/performance.wav",
    "content_type": "audio/wav"
  },
  "next_step": "audio transcription requires installing the 'audio' extra"
}
```

## Error Response

Invalid requests return `400`.

Example:

```json
{
  "error": "payload must include a non-empty notes list"
}
```

Unknown paths return `404`.
