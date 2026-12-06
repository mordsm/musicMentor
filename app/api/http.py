"""Lightweight HTTP API for local MusicMentor experiments."""

from __future__ import annotations

import base64
import json
import tempfile
import uuid
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from app.api.identify_notes import identify_notes, identify_notes_response_to_dict
from app.api.models import IdentifyNotesRequest, NoteInput, QueryWindowOptions
from app.api.note_practice_loop import note_practice_loop_result_to_dict, run_note_practice_loop
from app.melody.models import Melody
from app.sources.corpus import load_guitar_famous_corpus, load_mutopia_corpus
from app.sources.fixtures import FixtureMelodySource
from app.transcription.librosa_transcriber import LibrosaMonophonicTranscriber

NOTE_LOOP_PATH = "/practice/note-loop"
"""Run full practice feedback from already-transcribed notes."""

IDENTIFY_NOTES_PATH = "/identify/notes"
"""Run MelodyMatch identification from already-transcribed notes."""

AUDIO_LOOP_PATH = "/practice/audio-loop"
"""Future endpoint for audio-file practice feedback."""

HEALTH_PATH = "/health"
UPLOAD_UI_PATH = "/"
CORPUS_PATH = "/corpus"
CORPUS_PIECE_PATH = "/corpus/piece"

UPLOAD_UI_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>MusicMentor Upload</title>
  <style>
    :root { color-scheme: dark; }
    body { margin: 0; font-family: ui-sans-serif, system-ui, sans-serif; background: #0f1115; color: #eef1f7; }
    main { max-width: 920px; margin: 0 auto; padding: 32px 20px 48px; }
    h1 { margin: 0 0 8px; font-size: 28px; }
    p { margin: 0 0 18px; color: #b4bccb; line-height: 1.5; }
    .dropzone { border: 1px dashed #4f5d75; border-radius: 12px; padding: 28px; background: #141824; min-height: 200px; display: grid; place-items: center; text-align: center; transition: 0.15s ease; cursor: pointer; }
    .dropzone.dragover { border-color: #7aa2ff; background: #172033; }
    .dropzone strong { display: block; font-size: 18px; margin-bottom: 8px; }
    .controls { display: grid; gap: 12px; margin-top: 18px; }
    label { display: grid; gap: 6px; font-size: 14px; color: #d8dfeb; }
    input, button { font: inherit; }
    input[type="text"] { background: #111520; color: #eef1f7; border: 1px solid #334055; border-radius: 10px; padding: 12px 14px; }
    button { border: 0; border-radius: 10px; padding: 12px 16px; background: #7aa2ff; color: #08111f; font-weight: 700; cursor: pointer; }
    button:disabled { opacity: 0.6; cursor: not-allowed; }
    pre { margin-top: 18px; padding: 16px; background: #0b0e14; border: 1px solid #253045; border-radius: 12px; overflow: auto; white-space: pre-wrap; word-break: break-word; }
    .toolbar { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 18px; align-items: end; }
    .toolbar label { min-width: 220px; flex: 1 1 260px; }
    .tabs { display: flex; gap: 8px; margin-top: 18px; flex-wrap: wrap; }
    .tab-button { border: 1px solid #334055; background: #111520; color: #d8dfeb; padding: 10px 14px; border-radius: 999px; cursor: pointer; }
    .tab-button.active { background: #7aa2ff; color: #08111f; border-color: #7aa2ff; }
    .tabpanel { margin-top: 12px; border: 1px solid #253045; border-radius: 12px; background: #0b0e14; padding: 14px; }
    .panel-title { display: flex; gap: 10px; align-items: center; justify-content: space-between; margin-bottom: 10px; }
    .tabpanel h2 { margin: 0; font-size: 16px; }
    .copy-notes-button { border: 1px solid #334055; background: #111520; color: #d8dfeb; border-radius: 8px; padding: 7px 10px; font-size: 12px; font-weight: 700; }
    .note-list { display: grid; gap: 8px; max-height: 320px; overflow: auto; }
    select { background: #111520; color: #eef1f7; border: 1px solid #334055; border-radius: 10px; padding: 12px 14px; }
    .note-row { display: grid; grid-template-columns: 1.2fr 0.8fr 0.8fr 0.8fr; gap: 8px; font-size: 12px; color: #d8dfeb; padding: 8px; border-radius: 8px; background: #111520; user-select: text; }
    .note-row.header { font-weight: 700; color: #9fb1d0; background: transparent; padding-bottom: 0; }
    .note-row.empty { color: #9aa6ba; font-style: italic; }
    .pitch-field { width: 100%; box-sizing: border-box; background: #0b0e14; color: #eef1f7; border: 1px solid #334055; border-radius: 8px; padding: 6px 8px; font: inherit; }
    .compare-row { display: grid; grid-template-columns: 0.45fr 1fr 1fr 0.9fr; gap: 8px; font-size: 12px; color: #d8dfeb; padding: 8px; border-radius: 8px; background: #111520; user-select: text; }
    .compare-row.header { font-weight: 700; color: #9fb1d0; background: transparent; padding-bottom: 0; }
    .compare-row.correct { border-left: 3px solid #65d98a; }
    .compare-row.wrong { border-left: 3px solid #ffcd66; }
    .compare-row.missing, .compare-row.extra { border-left: 3px solid #ff7a7a; }
    .compare-note { display: grid; gap: 2px; }
    .compare-note strong { font-size: 13px; color: #eef1f7; }
    .candidate-row { display: grid; grid-template-columns: 0.4fr 1.2fr 0.8fr 0.8fr 0.8fr 0.8fr; gap: 8px; font-size: 12px; color: #d8dfeb; padding: 8px; border-radius: 8px; background: #111520; user-select: text; }
    .candidate-row.header { font-weight: 700; color: #9fb1d0; background: transparent; padding-bottom: 0; }
    .winner { outline: 1px solid #7aa2ff; }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
    .hint { font-size: 13px; color: #9aa6ba; }
    .meta { font-size: 13px; color: #9fb1d0; margin-top: 8px; }
    @media (max-width: 700px) { .row { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <main>
    <h1>MusicMentor Upload</h1>
    <p>Drop a guitar recording or any monophonic melody here. MusicMentor will transcribe it, search for the closest match, and keep going even when the input is imperfect.</p>
    <div id="dropzone" class="dropzone">
      <div>
        <strong>Drag and drop an audio file</strong>
        <div class="hint">or click to choose a file</div>
        <input id="fileInput" type="file" accept="audio/*" style="display:none">
      </div>
    </div>
    <div class="controls">
      <div class="row">
        <label>Query id
          <input id="queryId" type="text" value="guitar-upload">
        </label>
        <label>Instrument
          <input id="instrument" type="text" value="guitar">
        </label>
      </div>
      <div class="toolbar">
        <label>Corpus piece
          <select id="corpusSelect">
            <option value="">Loading corpus...</option>
          </select>
        </label>
      </div>
      <button id="uploadButton" disabled>Upload and search</button>
    </div>
    <pre id="output">Drop a file to begin.</pre>
    <div class="tabs" id="tabs" hidden>
      <button class="tab-button active" data-tab="played">Played</button>
      <button class="tab-button" data-tab="matched">Matched</button>
      <button class="tab-button" data-tab="corpus">Corpus piece</button>
      <button class="tab-button" data-tab="candidates">Top candidates</button>
    </div>
    <section class="tabpanel" id="playedTab">
      <div class="panel-title"><h2>Played</h2><button class="copy-notes-button" data-copy-notes="played">Copy tabs</button></div>
      <div id="playedNotes" class="note-list"></div>
    </section>
    <section class="tabpanel" id="matchedTab" hidden>
      <div class="panel-title"><h2>Matched</h2><button class="copy-notes-button" data-copy-notes="matched">Copy tabs</button></div>
      <div id="referenceNotes" class="note-list"></div>
    </section>
    <section class="tabpanel" id="corpusTab" hidden>
      <div class="panel-title"><h2>Corpus piece</h2><button class="copy-notes-button" data-copy-notes="corpus">Copy tabs</button></div>
      <div id="corpusNotes" class="note-list"></div>
      <div id="corpusMeta" class="meta"></div>
    </section>
    <section class="tabpanel" id="candidatesTab" hidden>
      <h2>Top candidates</h2>
      <div id="candidateRows" class="note-list"></div>
    </section>
    <div class="notes" id="compareNotes" hidden>
      <section style="grid-column: 1 / -1;">
        <h2>Note-by-note comparison</h2>
        <div id="comparisonRows" class="note-list"></div>
      </section>
    </div>
  </main>
  <script>
    const dropzone = document.getElementById('dropzone');
    const fileInput = document.getElementById('fileInput');
    const uploadButton = document.getElementById('uploadButton');
    const output = document.getElementById('output');
    const tabsBar = document.getElementById('tabs');
    const playedTab = document.getElementById('playedTab');
    const matchedTab = document.getElementById('matchedTab');
    const corpusTab = document.getElementById('corpusTab');
    const playedNotes = document.getElementById('playedNotes');
    const referenceNotes = document.getElementById('referenceNotes');
    const corpusSelect = document.getElementById('corpusSelect');
    const corpusNotes = document.getElementById('corpusNotes');
    const corpusMeta = document.getElementById('corpusMeta');
    const candidatesTab = document.getElementById('candidatesTab');
    const candidateRows = document.getElementById('candidateRows');
    const comparePanel = document.getElementById('compareNotes');
    const comparisonRows = document.getElementById('comparisonRows');
    let selectedFile = null;
    let corpusCatalog = [];
    let selectedCorpusPiece = null;
    let activeTab = 'played';
    const noteSets = { played: [], matched: [], corpus: [] };

    function setOutput(value) { output.textContent = value; }
    function setActiveTab(name) {
      activeTab = name;
      tabsBar.hidden = false;
      playedTab.hidden = name !== 'played';
      matchedTab.hidden = name !== 'matched';
      corpusTab.hidden = name !== 'corpus';
      candidatesTab.hidden = name !== 'candidates';
      document.querySelectorAll('.tab-button').forEach((button) => {
        button.classList.toggle('active', button.dataset.tab === name);
      });
    }
    function midiToName(pitch) {
      const names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
      const value = Number(pitch);
      if (!Number.isFinite(value)) return 'n/a';
      const octave = Math.floor(value / 12) - 1;
      return `${names[((value % 12) + 12) % 12]}${octave}`;
    }
    function guitarTabForPitch(pitch) {
      const value = Number(pitch);
      if (!Number.isFinite(value)) return 'n/a';
      const strings = [
        { name: 'e', pitch: 64 },
        { name: 'B', pitch: 59 },
        { name: 'G', pitch: 55 },
        { name: 'D', pitch: 50 },
        { name: 'A', pitch: 45 },
        { name: 'E', pitch: 40 },
      ];
      const options = strings
        .map((string) => ({ ...string, fret: value - string.pitch }))
        .filter((option) => option.fret >= 0 && option.fret <= 20)
        .sort((left, right) => left.fret - right.fret);
      if (!options.length) return 'out of range';
      const best = options[0];
      return `${best.name}${best.fret}`;
    }
    function renderNotes(container, notes, key) {
      if (key) noteSets[key] = notes || [];
      container.innerHTML = '';
      const header = document.createElement('div');
      header.className = 'note-row header';
      header.innerHTML = '<div>Pitch</div><div>Start</div><div>Tab</div><div>Conf</div>';
      container.appendChild(header);
      if (!notes.length) {
        const row = document.createElement('div');
        row.className = 'note-row empty';
        row.innerHTML = '<div>No notes extracted yet</div><div></div><div></div><div></div>';
        container.appendChild(row);
        return;
      }
      notes.forEach((note, index) => {
        const row = document.createElement('div');
        row.className = 'note-row';
        row.innerHTML = `<div>#${index + 1} <input class="pitch-field" readonly value="${midiToName(note.pitch)} (${note.pitch})"></div><div>${Number(note.start_time ?? 0).toFixed(3)}</div><div>${guitarTabForPitch(note.pitch)}</div><div>${Number(note.confidence ?? 0).toFixed(3)}</div>`;
        container.appendChild(row);
      });
    }
    function notesToPitchColumn(notes) {
      return (notes || []).map((note) => `${midiToName(note.pitch)} (${note.pitch})`).join('\\n');
    }
    async function copyNotesColumn(key) {
      const text = notesToPitchColumn(noteSets[key] || []);
      if (!text) {
        setOutput('No tabs to copy yet.');
        return;
      }
      try {
        await navigator.clipboard.writeText(text);
        setOutput(`Copied ${noteSets[key].length} ${key} tabs.`);
      } catch (error) {
        setOutput(`Could not copy automatically. Select this list manually:\\n${text}`);
      }
    }
    function fixText(event, pitchDelta) {
      if (!event) return '';
      if (event.event_type === 'correct') return 'OK';
      if (event.event_type === 'missing') return 'Add this note';
      if (event.event_type === 'extra') return 'Remove / ignore';
      if (pitchDelta === null) return 'Check note';
      if (pitchDelta > 0) return `${pitchDelta} semitone${pitchDelta === 1 ? '' : 's'} high`;
      if (pitchDelta < 0) return `${Math.abs(pitchDelta)} semitone${pitchDelta === -1 ? '' : 's'} low`;
      return 'Check timing';
    }
    function renderAlignedComparison(alignment) {
      comparisonRows.innerHTML = '';
      const header = document.createElement('div');
      header.className = 'compare-row header';
      header.innerHTML = '<div>#</div><div>Played</div><div>Matched</div><div>Fix</div>';
      comparisonRows.appendChild(header);
      const events = alignment?.events || [];
      if (!events.length) {
        const row = document.createElement('div');
        row.className = 'compare-row';
        row.innerHTML = '<div></div><div>No transcription yet</div><div>No match yet</div><div></div>';
        comparisonRows.appendChild(row);
        comparePanel.hidden = false;
        return;
      }
      events.forEach((event, index) => {
        const a = event.performed_note;
        const b = event.reference_note;
        const row = document.createElement('div');
        row.className = `compare-row ${event.event_type || ''}`;
        const pitchDelta = event.pitch_delta ?? null;
        row.innerHTML = `
          <div>#${index + 1}</div>
          <div class="compare-note">${a ? `<input class="pitch-field" readonly value="${midiToName(a.pitch)} (${a.pitch})"><span>${guitarTabForPitch(a.pitch)} - ${Number(a.start_time ?? 0).toFixed(3)}s</span>` : '<span class="hint">not played</span>'}</div>
          <div class="compare-note">${b ? `<input class="pitch-field" readonly value="${midiToName(b.pitch)} (${b.pitch})"><span>${guitarTabForPitch(b.pitch)} - ${Number(b.start_time ?? 0).toFixed(3)}s</span>` : '<span class="hint">extra note</span>'}</div>
          <div>${fixText(event, pitchDelta)}</div>
        `;
        comparisonRows.appendChild(row);
      });
      comparePanel.hidden = false;
    }
    function renderComparison(played, matched) {
      comparisonRows.innerHTML = '';
      const header = document.createElement('div');
      header.className = 'compare-row header';
      header.innerHTML = '<div>#</div><div>Played</div><div>Matched</div><div>Delta</div>';
      comparisonRows.appendChild(header);
      if (!played.length && !matched.length) {
        const row = document.createElement('div');
        row.className = 'compare-row';
        row.innerHTML = '<div></div><div>No transcription yet</div><div>No match yet</div><div></div>';
        comparisonRows.appendChild(row);
        comparePanel.hidden = false;
        return;
      }
      const limit = Math.max(played.length, matched.length);
      for (let index = 0; index < limit; index += 1) {
        const a = played[index];
        const b = matched[index];
        const row = document.createElement('div');
        row.className = 'compare-row';
        const pitchDelta = a && b && Number.isFinite(Number(a.pitch)) && Number.isFinite(Number(b.pitch)) ? Number(a.pitch) - Number(b.pitch) : null;
        row.innerHTML = `
          <div>#${index + 1}</div>
          <div class="compare-note">${a ? `<input class="pitch-field" readonly value="${midiToName(a.pitch)} (${a.pitch})"><span>${guitarTabForPitch(a.pitch)} - ${Number(a.start_time ?? 0).toFixed(3)}s</span>` : '<span class="hint">missing</span>'}</div>
          <div class="compare-note">${b ? `<input class="pitch-field" readonly value="${midiToName(b.pitch)} (${b.pitch})"><span>${guitarTabForPitch(b.pitch)} - ${Number(b.start_time ?? 0).toFixed(3)}s</span>` : '<span class="hint">missing</span>'}</div>
          <div>${pitchDelta === null ? '—' : `${pitchDelta > 0 ? '+' : ''}${pitchDelta}`}</div>
        `;
        comparisonRows.appendChild(row);
      }
    }
    function renderCandidates(matches) {
      candidateRows.innerHTML = '';
      const header = document.createElement('div');
      header.className = 'candidate-row header';
      header.innerHTML = '<div>#</div><div>Piece</div><div>Score</div><div>Pitch</div><div>Contour</div><div>Rhythm</div>';
      candidateRows.appendChild(header);
      if (!matches.length) {
        const row = document.createElement('div');
        row.className = 'candidate-row';
        row.innerHTML = '<div></div><div>No candidates</div><div></div><div></div><div></div><div></div>';
        candidateRows.appendChild(row);
        return;
      }
      matches.slice(0, 3).forEach((match) => {
        const row = document.createElement('div');
        row.className = `candidate-row${match.rank === 1 ? ' winner' : ''}`;
        row.innerHTML = `<div>#${match.rank}</div><div>${match.title || match.melody_id}</div><div>${Number(match.score ?? 0).toFixed(3)}</div><div>${Number(match.pitch_score ?? 0).toFixed(3)}</div><div>${Number(match.contour_score ?? 0).toFixed(3)}</div><div>${Number(match.rhythm_score ?? 0).toFixed(3)}</div>`;
        candidateRows.appendChild(row);
      });
    }
    async function loadCorpusPiece(melodyId) {
      if (!melodyId) {
        selectedCorpusPiece = null;
        renderCorpusPiece(null);
        return;
      }
      const response = await fetch(`/corpus/piece?melody_id=${encodeURIComponent(melodyId)}`);
      const payload = await response.json();
      selectedCorpusPiece = payload?.piece || null;
      renderCorpusPiece(selectedCorpusPiece);
    }
    function renderCorpusPiece(piece) {
      renderNotes(corpusNotes, piece?.notes || [], 'corpus');
      corpusMeta.textContent = piece ? `${piece.source || 'corpus'} · ${piece.melody_id || ''}` : '';
    }
    function renderCorpusSelection() {
      corpusSelect.innerHTML = '';
      if (!corpusCatalog.length) {
        const option = document.createElement('option');
        option.value = '';
        option.textContent = 'No corpus loaded';
        corpusSelect.appendChild(option);
        renderCorpusPiece(null);
        return;
      }
      corpusCatalog.forEach((piece, index) => {
        const option = document.createElement('option');
        option.value = String(index);
        option.textContent = `${piece.title}${piece.composer ? ` - ${piece.composer}` : ''}`;
        corpusSelect.appendChild(option);
      });
      corpusSelect.value = '0';
      loadCorpusPiece(corpusCatalog[0].melody_id);
    }
    function setFile(file) {
      selectedFile = file;
      uploadButton.disabled = !selectedFile;
      if (selectedFile) setOutput(`Selected: ${selectedFile.name}\\nReady to upload.`);
    }

    dropzone.addEventListener('click', () => fileInput.click());
    dropzone.addEventListener('dragover', (event) => { event.preventDefault(); dropzone.classList.add('dragover'); });
    dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
    dropzone.addEventListener('drop', (event) => {
      event.preventDefault();
      dropzone.classList.remove('dragover');
      if (event.dataTransfer.files.length > 0) setFile(event.dataTransfer.files[0]);
    });
    fileInput.addEventListener('change', () => { if (fileInput.files.length > 0) setFile(fileInput.files[0]); });
    corpusSelect.addEventListener('change', () => {
      const index = Number(corpusSelect.value);
      const piece = corpusCatalog[index];
      loadCorpusPiece(piece?.melody_id);
      setActiveTab('corpus');
    });
    document.querySelectorAll('.tab-button').forEach((button) => {
      button.addEventListener('click', () => setActiveTab(button.dataset.tab));
    });
    document.querySelectorAll('.copy-notes-button').forEach((button) => {
      button.addEventListener('click', () => copyNotesColumn(button.dataset.copyNotes));
    });

    uploadButton.addEventListener('click', async () => {
      if (!selectedFile) return;
      const queryId = document.getElementById('queryId').value || 'guitar-upload';
      const instrument = document.getElementById('instrument').value || 'guitar';
      const audioData = await selectedFile.arrayBuffer();
      const bytes = new Uint8Array(audioData);
      let binary = '';
      for (const byte of bytes) binary += String.fromCharCode(byte);
      setOutput('Uploading and searching...');
      uploadButton.disabled = true;
      try {
        const response = await fetch('/practice/audio-loop', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            query_id: queryId,
            instrument,
            audio: {
              uri: selectedFile.name,
              filename: selectedFile.name,
              content_type: selectedFile.type || 'application/octet-stream',
              data_base64: btoa(binary),
            },
          }),
        });
        const payload = await response.json();
        const transcriptionNotes = payload?.transcription?.notes || [];
        const referenceNotesPayload = payload?.reference?.notes || [];
        const candidatePayload = payload?.practice_loop?.identify?.matches || [];
        const alignmentPayload = payload?.practice_loop?.alignment || null;
        tabsBar.hidden = false;
        renderNotes(playedNotes, transcriptionNotes, 'played');
        renderNotes(referenceNotes, referenceNotesPayload, 'matched');
        if (alignmentPayload) renderAlignedComparison(alignmentPayload);
        else renderComparison(transcriptionNotes, referenceNotesPayload);
        renderCandidates(candidatePayload);
        if (!corpusCatalog.length && payload?.reference) {
          selectedCorpusPiece = payload.reference;
          renderCorpusPiece(selectedCorpusPiece);
        }
        setActiveTab('played');
        setOutput(JSON.stringify({ status: response.status, payload }, null, 2));
      } catch (error) {
        setOutput(String(error));
      } finally {
        uploadButton.disabled = !selectedFile;
      }
    });

    fetch('/corpus')
      .then((response) => response.json())
      .then((payload) => {
        corpusCatalog = payload?.catalog || [];
        renderCorpusSelection();
        setActiveTab('played');
      })
      .catch(() => {
        corpusCatalog = [];
        renderCorpusSelection();
      });
  </script>
</body>
</html>
"""


def handle_note_loop_payload(
    payload: dict[str, Any],
    *,
    melodies: list[Melody] | None = None,
) -> tuple[int, dict[str, object]]:
    try:
        request = identify_notes_request_from_payload(payload)
        result = run_note_practice_loop(request, melodies=melodies or FixtureMelodySource().load())
    except (TypeError, ValueError) as exc:
        return HTTPStatus.BAD_REQUEST, {"error": str(exc)}

    return HTTPStatus.OK, note_practice_loop_result_to_dict(result)


def handle_identify_notes_payload(
    payload: dict[str, Any],
    *,
    melodies: list[Melody] | None = None,
) -> tuple[int, dict[str, object]]:
    try:
        request = identify_notes_request_from_payload(payload)
        response = identify_notes(request, melodies=melodies or FixtureMelodySource().load())
    except (TypeError, ValueError) as exc:
        return HTTPStatus.BAD_REQUEST, {"error": str(exc)}

    return HTTPStatus.OK, identify_notes_response_to_dict(response)


def handle_audio_loop_payload(
    payload: dict[str, Any],
    *,
    melodies: list[Melody] | None = None,
    transcriber: object | None = None,
) -> tuple[int, dict[str, object]]:
    try:
        request = audio_loop_request_from_payload(payload)
        resolved_transcriber = transcriber or LibrosaMonophonicTranscriber()
        transcribed = resolved_transcriber.transcribe_audio_file(str(request["audio"]["path"]))
        note_request = identify_notes_request_from_melody(
            transcribed,
            query_id=request["query_id"],
            query_window=request["query_window"],
        )
        result = run_note_practice_loop(note_request, melodies=melodies or FixtureMelodySource().load())
    except FileNotFoundError as exc:
        return HTTPStatus.BAD_REQUEST, {"error": str(exc)}
    except (TypeError, ValueError) as exc:
        return HTTPStatus.BAD_REQUEST, {"error": str(exc)}
    except (RuntimeError, NotImplementedError) as exc:
        return HTTPStatus.NOT_IMPLEMENTED, {
            "status": "transcription_not_implemented",
            "query_id": request.get("query_id") if "request" in locals() else None,
            "audio": _public_audio_payload(request.get("audio")) if "request" in locals() else None,
            "next_step": str(exc),
        }

    match_quality = _classify_match(result, transcribed)
    return HTTPStatus.OK, {
        "status": "transcribed",
        "match_quality": match_quality,
        "query_id": request["query_id"],
        "audio": _public_audio_payload(request["audio"]),
        "corpus": _corpus_summary(melodies or []),
        "reference": _reference_payload(result, melodies or []),
        "transcription": {
            "strategy": transcribed.metadata.get("strategy", transcribed.source),
            "melody_id": transcribed.melody_id,
            "note_count": len(transcribed.notes),
            "notes": [
                {
                    "pitch": note.pitch,
                    "start_time": note.start_time,
                    "duration": note.duration,
                    "confidence": note.confidence,
                }
                for note in transcribed.notes
            ],
        },
        "practice_loop": note_practice_loop_result_to_dict(result),
    }


def identify_notes_request_from_payload(payload: dict[str, Any]) -> IdentifyNotesRequest:
    notes_payload = payload.get("notes")
    if not isinstance(notes_payload, list) or not notes_payload:
        raise ValueError("payload must include a non-empty notes list")

    notes = tuple(_note_input_from_payload(note_payload) for note_payload in notes_payload)
    query_id = payload.get("query_id")
    if query_id is not None and not isinstance(query_id, str):
        raise ValueError("query_id must be a string when provided")

    metadata = payload.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be an object when provided")

    return IdentifyNotesRequest(
        query_id=query_id,
        notes=notes,
        metadata={str(key): str(value) for key, value in metadata.items()},
        query_window=query_window_options_from_payload(payload.get("query_window", {})),
    )


def query_window_options_from_payload(payload: object) -> QueryWindowOptions:
    if payload is None:
        return QueryWindowOptions()
    if not isinstance(payload, dict):
        raise ValueError("query_window must be an object when provided")

    enabled = payload.get("enabled", True)
    max_notes = payload.get("max_notes", 24)
    min_trigger_notes = payload.get("min_trigger_notes", 48)

    if not isinstance(enabled, bool):
        raise ValueError("query_window.enabled must be a boolean")
    if not isinstance(max_notes, int) or max_notes <= 1:
        raise ValueError("query_window.max_notes must be an integer greater than 1")
    if not isinstance(min_trigger_notes, int) or min_trigger_notes <= 1:
        raise ValueError("query_window.min_trigger_notes must be an integer greater than 1")
    if min_trigger_notes < max_notes:
        raise ValueError("query_window.min_trigger_notes must be greater than or equal to query_window.max_notes")

    return QueryWindowOptions(
        enabled=enabled,
        max_notes=max_notes,
        min_trigger_notes=min_trigger_notes,
    )


def audio_loop_request_from_payload(payload: dict[str, Any]) -> dict[str, object]:
    query_id = payload.get("query_id")
    if query_id is not None and not isinstance(query_id, str):
        raise ValueError("query_id must be a string when provided")

    audio_payload = payload.get("audio")
    if not isinstance(audio_payload, dict):
        raise ValueError("payload must include an audio object")

    uri = audio_payload.get("uri")
    if not isinstance(uri, str) or not uri.strip():
        raise ValueError("audio.uri must be a non-empty string")

    data_base64 = audio_payload.get("data_base64")
    filename = audio_payload.get("filename")
    upload_path: Path | None = None
    if data_base64 is not None:
        if not isinstance(data_base64, str) or not data_base64.strip():
            raise ValueError("audio.data_base64 must be a non-empty string when provided")
        if not isinstance(filename, str) or not filename.strip():
            raise ValueError("audio.filename must be a non-empty string when data_base64 is provided")
        upload_path = _persist_uploaded_audio(filename, data_base64)

    content_type = audio_payload.get("content_type")
    if content_type is not None and not isinstance(content_type, str):
        raise ValueError("audio.content_type must be a string when provided")

    instrument = payload.get("instrument")
    if instrument is not None and not isinstance(instrument, str):
        raise ValueError("instrument must be a string when provided")

    metadata = payload.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be an object when provided")

    return {
        "query_id": query_id,
        "audio": {
            "uri": uri,
            "path": upload_path or audio_uri_to_path(uri),
            "content_type": content_type,
        },
        "instrument": instrument,
        "metadata": {str(key): str(value) for key, value in metadata.items()},
        "query_window": query_window_options_from_payload(payload.get("query_window", {})),
    }


def identify_notes_request_from_melody(
    melody: Melody,
    *,
    query_id: object,
    query_window: object | None = None,
) -> IdentifyNotesRequest:
    return IdentifyNotesRequest(
        query_id=query_id if isinstance(query_id, str) else melody.melody_id,
        notes=tuple(
            NoteInput(
                pitch=note.pitch,
                duration=note.duration,
                start_time=note.start_time,
                confidence=note.confidence,
            )
            for note in melody.notes
        ),
        metadata={"source": melody.source, **{str(key): str(value) for key, value in melody.metadata.items()}},
        query_window=query_window if isinstance(query_window, QueryWindowOptions) else QueryWindowOptions(),
    )


def audio_uri_to_path(uri: str) -> Path:
    parsed = urlparse(uri)
    if parsed.scheme in {"", "file"}:
        path = unquote(parsed.path if parsed.scheme == "file" else uri)
        if parsed.netloc:
            path = f"//{parsed.netloc}{path}"
        return Path(path)
    raise ValueError("audio.uri must be a local path or file:// URI for the current MVP")


def create_note_loop_handler(
    melodies: list[Melody] | None = None,
    transcriber: object | None = None,
) -> type[BaseHTTPRequestHandler]:
    loaded_melodies = melodies or _load_real_tune_corpus()

    class NoteLoopHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == HEALTH_PATH:
                self._write_json(HTTPStatus.OK, {"status": "ok"})
                return
            if self.path == CORPUS_PATH:
                corpus = loaded_melodies
                self._write_json(HTTPStatus.OK, {"catalog": _corpus_catalog_summary_payload(corpus), "summary": _corpus_summary(corpus)})
                return
            if self.path.startswith(f"{CORPUS_PATH}/piece"):
                parsed = urlparse(self.path)
                melody_id = None
                if parsed.query:
                    for part in parsed.query.split("&"):
                        if part.startswith("melody_id="):
                            melody_id = unquote(part.split("=", 1)[1])
                            break
                piece = _find_melody_by_id(loaded_melodies, melody_id or "") if melody_id else None
                self._write_json(HTTPStatus.OK, {"piece": _corpus_piece_payload(piece) if piece else None})
                return
            if self.path == UPLOAD_UI_PATH:
                body = UPLOAD_UI_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self._write_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:
            if self.path not in {NOTE_LOOP_PATH, IDENTIFY_NOTES_PATH, AUDIO_LOOP_PATH}:
                self._write_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return

            try:
                payload = self._read_request_payload()
            except ValueError as exc:
                self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            if self.path == NOTE_LOOP_PATH:
                status, response = handle_note_loop_payload(payload, melodies=loaded_melodies)
            elif self.path == IDENTIFY_NOTES_PATH:
                status, response = handle_identify_notes_payload(payload, melodies=loaded_melodies)
            elif self.path == AUDIO_LOOP_PATH:
                status, response = handle_audio_loop_payload(payload, melodies=loaded_melodies, transcriber=transcriber)
            else:
                status, response = HTTPStatus.NOT_FOUND, {"error": "not found"}
            self._write_json(status, response)

        def log_message(self, format: str, *args: object) -> None:
            return

        def _read_request_payload(self) -> dict[str, Any]:
            content_type = self.headers.get("Content-Type", "")
            if content_type.startswith("multipart/form-data"):
                return self._read_multipart_body()
            return self._read_json_body()

        def _read_json_body(self) -> dict[str, Any]:
            content_length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(content_length)
            try:
                payload = json.loads(raw_body.decode("utf-8"))
            except json.JSONDecodeError as exc:
                raise ValueError("request body must be valid JSON") from exc
            if not isinstance(payload, dict):
                raise ValueError("request body must be a JSON object")
            return payload

        def _read_multipart_body(self) -> dict[str, Any]:
            form = FieldStorage(
                fp=self.rfile,
                headers=self.headers,
                environ={
                    "REQUEST_METHOD": "POST",
                    "CONTENT_TYPE": self.headers.get("Content-Type", ""),
                    "CONTENT_LENGTH": self.headers.get("Content-Length", "0"),
                },
                keep_blank_values=True,
            )
            if "audio" not in form:
                raise ValueError("multipart request must include an audio file")
            audio_field = form["audio"]
            if not getattr(audio_field, "filename", None):
                raise ValueError("audio upload must include a filename")

            query_id = form.getfirst("query_id")
            instrument = form.getfirst("instrument")
            content_type = getattr(audio_field, "type", None)
            metadata = _form_to_metadata(form)
            query_window = {
                "enabled": form.getfirst("query_window_enabled", "true").lower() != "false",
                "max_notes": int(form.getfirst("query_window_max_notes", "24")),
                "min_trigger_notes": int(form.getfirst("query_window_min_trigger_notes", "48")),
            }

            suffix = Path(audio_field.filename).suffix or ".wav"
            temp_dir = Path(tempfile.gettempdir())
            upload_path = temp_dir / f"musicmentor-upload-{uuid.uuid4().hex}{suffix}"
            with upload_path.open("wb") as handle:
                handle.write(audio_field.file.read())

            return {
                "query_id": query_id,
                "instrument": instrument,
                "metadata": metadata,
                "content_type": content_type,
                "audio_uri": str(upload_path),
                "audio_upload_path": upload_path,
                "query_window": query_window,
            }

        def _write_json(self, status: int, payload: dict[str, object]) -> None:
            body = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return NoteLoopHandler


def run_note_loop_server(*, host: str = "127.0.0.1", port: int = 8000) -> None:
    server = ThreadingHTTPServer((host, port), create_note_loop_handler())
    print(f"MusicMentor note loop API listening on http://{host}:{port}")
    print(f"POST {IDENTIFY_NOTES_PATH}")
    print(f"POST {NOTE_LOOP_PATH}")
    print(f"POST {AUDIO_LOOP_PATH}")
    server.serve_forever()


def _note_input_from_payload(payload: object) -> NoteInput:
    if not isinstance(payload, dict):
        raise ValueError("each note must be an object")
    if "pitch" not in payload:
        raise ValueError("each note must include pitch")

    pitch = payload["pitch"]
    duration = payload.get("duration", 1.0)
    start_time = payload.get("start_time")
    confidence = payload.get("confidence", 1.0)

    if not isinstance(pitch, int):
        raise ValueError("note pitch must be an integer")
    if not isinstance(duration, int | float) or duration <= 0:
        raise ValueError("note duration must be a positive number")
    if start_time is not None and (not isinstance(start_time, int | float) or start_time < 0):
        raise ValueError("note start_time must be a non-negative number when provided")
    if not isinstance(confidence, int | float) or confidence < 0 or confidence > 1:
        raise ValueError("note confidence must be a number between 0 and 1")

    return NoteInput(
        pitch=pitch,
        duration=float(duration),
        start_time=float(start_time) if start_time is not None else None,
        confidence=float(confidence),
    )


def _public_audio_payload(audio: object) -> dict[str, object]:
    if not isinstance(audio, dict):
        return {}
    return {
        "uri": audio.get("uri"),
        "content_type": audio.get("content_type"),
    }


def _load_real_tune_corpus() -> list[Melody]:
    return _load_real_tune_corpus_cached()


@lru_cache(maxsize=1)
def _load_real_tune_corpus_cached() -> tuple[Melody, ...]:
    guitar_corpus = load_guitar_famous_corpus()
    mutopia_corpus = load_mutopia_corpus(verify_tls=False)
    corpus = [*guitar_corpus, *mutopia_corpus] if guitar_corpus else mutopia_corpus
    if corpus:
        return tuple(corpus)
    raise RuntimeError("real tune corpus is unavailable")


def _corpus_summary(melodies: list[Melody]) -> dict[str, object]:
    sources = sorted({melody.source for melody in melodies})
    return {
        "source_count": len(sources),
        "sources": sources,
        "melody_count": len(melodies),
        "real_tunes_only": all(source in {"mutopia", "guitar_famous"} for source in sources),
    }


def _corpus_catalog_summary_payload(melodies: list[Melody]) -> list[dict[str, object]]:
    return [
        {
            "melody_id": melody.melody_id,
            "title": melody.title,
            "composer": melody.composer,
            "source": melody.source,
            "note_count": len(melody.notes),
        }
        for melody in melodies
    ]


def _corpus_piece_payload(melody: Melody | None) -> dict[str, object] | None:
    if melody is None:
        return None
    return {
        "melody_id": melody.melody_id,
        "title": melody.title,
        "composer": melody.composer,
        "source": melody.source,
        "note_count": len(melody.notes),
        "notes": [
            {
                "pitch": note.pitch,
                "start_time": note.start_time,
                "duration": note.duration,
                "confidence": note.confidence,
            }
            for note in melody.notes
        ],
    }


def _reference_payload(result: object, melodies: list[Melody]) -> dict[str, object] | None:
    identify = getattr(result, "identify_response", None)
    matches = getattr(identify, "matches", ()) if identify is not None else ()
    if not matches:
        return None
    top_match = matches[0]
    reference = _find_melody_by_id(melodies, getattr(top_match, "melody_id", ""))
    if reference is None:
        return {
            "melody_id": getattr(top_match, "melody_id", None),
            "title": getattr(top_match, "title", None),
            "composer": None,
            "notes": [],
        }
    return {
        "melody_id": reference.melody_id,
        "title": reference.title,
        "composer": reference.composer,
        "notes": [
            {
                "pitch": note.pitch,
                "start_time": note.start_time,
                "duration": note.duration,
                "confidence": note.confidence,
            }
            for note in reference.notes
        ],
    }


def _classify_match(result: object, transcribed: Melody) -> str:
    identify = getattr(result, "identify_response", None)
    matches = getattr(identify, "matches", ()) if identify is not None else ()
    if not matches:
        return "not_found"
    top_match = matches[0]
    score = getattr(top_match, "score", 0.0)
    if score >= 0.8:
        return "matched_confidently"
    if score >= 0.45:
        return "matched_but_weak"
    if len(transcribed.notes) < 5:
        return "not_found_due_to_short_transcription"
    return "not_found_due_to_transcription_noise"


def _find_melody_by_id(melodies: list[Melody], melody_id: str) -> Melody | None:
    for melody in melodies:
        if melody.melody_id == melody_id:
            return melody
    return None


def _persist_uploaded_audio(filename: str, data_base64: str) -> Path:
    suffix = Path(filename).suffix or ".wav"
    temp_dir = Path(tempfile.gettempdir())
    upload_path = temp_dir / f"musicmentor-upload-{uuid.uuid4().hex}{suffix}"
    try:
        payload = base64.b64decode(data_base64.encode("utf-8"), validate=True)
    except Exception as exc:
        raise ValueError("audio.data_base64 must be valid base64") from exc
    upload_path.write_bytes(payload)
    return upload_path


def _form_to_metadata(form: FieldStorage) -> dict[str, str]:
    metadata: dict[str, str] = {}
    for key in ("source", "learner_id", "note"):
        value = form.getfirst(f"metadata_{key}")
        if value:
            metadata[key] = value
    return metadata
