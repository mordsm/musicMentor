(() => {
  "use strict";

  const VF = window.Vex?.Flow || window.VexFlow;

  const MODE_LABELS = {
    demo: "הדגמה",
    free_practice: "תרגול חופשי",
    wait_for_note: "לימוד: המתנה לתו נכון",
    rhythm_practice: "תרגול קצב (מטרונום)",
    independent_test: "מבחן עצמאי (ללא רמזים)",
  };

  const MIDI_HEBREW_NAMES = [
    "דו", "דו דיאז", "רה", "רה דיאז", "מי", "פה",
    "פה דיאז", "סול", "סול דיאז", "לה", "לה דיאז", "סי",
  ];

  // ---------------------------------------------------------------------------
  // State (all musical data derives strictly from PieceV1 loaded via /api/pieces)
  // ---------------------------------------------------------------------------
  const state = {
    piece: null,
    mode: "demo",
    selectedPhraseIndex: 0, // 0 = full piece; 1..N = piece.phrases[i-1]
    speed: 1.0,
    metronomeEnabled: false,
    showHebrewNames: false,
    showFingering: false,
    zoom: 1.0,
    highContrast: false,
    reducedMotion: window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    isPlaying: false,
    activeEventIndex: null,
    activePitch: null,
    hintKeyPitch: null,
    noteVisualMap: new Map(),
    midiStatus: { mode: "disconnected", device_name: null },
    // Practice attempt state
    practiceActive: false,
    countInActive: false,
    countInEndPerfS: 0,
    attemptStartPerfS: 0,
    waitCursor: 0,
    waitWrongCount: 0,
    recordedNotes: [], // Raw Note On records for Python /api/practice/evaluate
    activeHeldPitches: new Map(), // pitch -> { index, onsetS }
    hintsUsed: 0,
    disconnectedMidAttempt: false,
    lastVisualFlashByPitch: new Map(), // <=80ms visual coalescing ONLY (never alters recordedNotes)
  };

  // Web Audio scheduling state
  let audioCtx = null;
  let activeAudioNodes = [];
  let playbackRafId = null;
  let countInTimers = [];
  let playbackSchedule = [];
  let playbackEndCtxTime = 0;
  let syncDriftsMs = [];
  let midiEventSource = null;

  const els = {
    subtitle: document.getElementById("piece-subtitle"),
    statusLive: document.getElementById("status-live"),
    hardwareGateBadge: document.getElementById("hardware-gate-badge"),
    midiDeviceSelect: document.getElementById("midi-device-select"),
    midiChannelSelect: document.getElementById("midi-channel-select"),
    btnMidiRefresh: document.getElementById("btn-midi-refresh"),
    btnMidiConnect: document.getElementById("btn-midi-connect"),
    btnMidiDisconnect: document.getElementById("btn-midi-disconnect"),
    midiStatusPill: document.getElementById("midi-status-pill"),
    btnPlayToggle: document.getElementById("btn-play-toggle"),
    btnPlayLabel: document.getElementById("btn-play-label"),
    btnPlaySlow: document.getElementById("btn-play-slow"),
    btnStop: document.getElementById("btn-stop"),
    speedSelect: document.getElementById("speed-select"),
    btnMetronome: document.getElementById("btn-metronome"),
    practiceActionRow: document.getElementById("practice-action-row"),
    btnPracticeStart: document.getElementById("btn-practice-start"),
    btnPracticeFinish: document.getElementById("btn-practice-finish"),
    btnPracticeReset: document.getElementById("btn-practice-reset"),
    hintGroup: document.getElementById("hint-group"),
    hintCounterBadge: document.getElementById("hint-counter-badge"),
    btnHebrewNames: document.getElementById("btn-hebrew-names"),
    btnFingering: document.getElementById("btn-fingering"),
    zoomSelect: document.getElementById("zoom-select"),
    btnHighContrast: document.getElementById("btn-high-contrast"),
    btnReducedMotion: document.getElementById("btn-reduced-motion"),
    btnPrevPhrase: document.getElementById("btn-prev-phrase"),
    btnNextPhrase: document.getElementById("btn-next-phrase"),
    phraseButtons: document.getElementById("phrase-buttons"),
    modeIndicatorChip: document.getElementById("mode-indicator-chip"),
    feedbackBanner: document.getElementById("feedback-banner"),
    feedbackHeadline: document.getElementById("feedback-headline"),
    feedbackAction: document.getElementById("feedback-action"),
    feedbackPair: document.getElementById("feedback-pair"),
    feedbackExpected: document.getElementById("feedback-expected"),
    feedbackPlayed: document.getElementById("feedback-played"),
    playbackStateText: document.getElementById("playback-state-text"),
    activeNoteText: document.getElementById("active-note-text"),
    activeBarText: document.getElementById("active-bar-text"),
    effectiveBpmText: document.getElementById("effective-bpm-text"),
    metricAccuracy: document.getElementById("metric-accuracy"),
    metricRhythm: document.getElementById("metric-rhythm"),
    metricHintsOverlap: document.getElementById("metric-hints-overlap"),
    metricBlockStatus: document.getElementById("metric-block-status"),
    staffMetaChip: document.getElementById("staff-meta-chip"),
    staffViewport: document.getElementById("staff-viewport"),
    staffCanvas: document.getElementById("staff-canvas"),
    virtualKeyboard: document.getElementById("virtual-keyboard"),
    pieceSource: document.getElementById("piece-source"),
    pieceLicense: document.getElementById("piece-license"),
    syncTelemetry: document.getElementById("sync-telemetry"),
  };

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------
  function announce(message) {
    els.statusLive.textContent = "";
    window.setTimeout(() => {
      els.statusLive.textContent = message;
    }, 20);
  }

  function midiToFreq(midi) {
    return 440.0 * Math.pow(2, (midi - 69) / 12);
  }

  function hebrewNameForMidi(midi) {
    if (!Number.isInteger(midi) || midi < 0 || midi > 127) return `MIDI ${midi}`;
    return `${MIDI_HEBREW_NAMES[midi % 12]} ${Math.floor(midi / 12) - 1}`;
  }

  function ensureAudioContext() {
    if (!audioCtx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      audioCtx = new AudioCtx();
    }
    if (audioCtx.state === "suspended") {
      return audioCtx.resume();
    }
    return Promise.resolve();
  }

  function getScopeOptions() {
    if (!state.piece) return [];
    const options = [
      {
        id: "__full__",
        phrase_id: null,
        title_he: `כל המנגינה (${state.piece.bar_count} תיבות)`,
        start_beat: 0,
        end_beat: state.piece.total_beats,
        start_bar: 1,
        end_bar: state.piece.bar_count,
      },
    ];
    for (const phrase of state.piece.phrases) {
      options.push({ ...phrase, phrase_id: phrase.id });
    }
    return options;
  }

  function getCurrentScope() {
    const options = getScopeOptions();
    return options[state.selectedPhraseIndex] || options[0] || null;
  }

  function getScopeEvents() {
    if (!state.piece) return [];
    const scope = getCurrentScope();
    if (!scope) return [];
    return state.piece.events.filter(
      (ev) =>
        ev.onset_beats >= scope.start_beat - 1e-6 &&
        ev.onset_beats + ev.duration_beats <= scope.end_beat + 1e-6
    );
  }

  function getScopeNotes() {
    return getScopeEvents().filter((ev) => ev.kind === "note");
  }

  function updateToggleVisual(button, pressed) {
    button.setAttribute("aria-pressed", String(pressed));
    const dot = button.querySelector(".toggle-dot");
    if (dot) dot.textContent = pressed ? "●" : "○";
  }

  function updateEffectiveBpmDisplay() {
    if (!state.piece) return;
    const eff = Math.round(state.piece.tempo_bpm * state.speed);
    els.effectiveBpmText.textContent = `${eff} BPM (${Math.round(state.speed * 100)}%)`;
  }

  function setFeedback({ tone = "neutral", headline, action = "", expected = null, played = null }) {
    els.feedbackBanner.dataset.tone = tone;
    els.feedbackHeadline.textContent = headline;
    els.feedbackAction.textContent = action;
    if (expected !== null || played !== null) {
      els.feedbackPair.hidden = false;
      els.feedbackExpected.textContent = expected ?? "—";
      els.feedbackPlayed.textContent = played ?? "—";
    } else {
      els.feedbackPair.hidden = true;
    }
  }

  function updateHintCounterUI() {
    els.hintCounterBadge.textContent = `רמזים בניסיון: ${state.hintsUsed}`;
    const overlaps = state.recordedNotes.filter((n) => n.overlapped).length;
    els.metricHintsOverlap.textContent = `${state.hintsUsed} רמזים · ${overlaps} חפיפות`;
  }

  // ---------------------------------------------------------------------------
  // Web Audio Organ/Piano Synthesizer
  // ---------------------------------------------------------------------------
  function scheduleOrganNote(ctx, pitch, startTime, durationSec, gainLevel = 0.28) {
    const freq = midiToFreq(pitch);
    const osc1 = ctx.createOscillator();
    const osc2 = ctx.createOscillator();
    const filter = ctx.createBiquadFilter();
    const gain = ctx.createGain();

    osc1.type = "triangle";
    osc1.frequency.setValueAtTime(freq, startTime);
    osc2.type = "sine";
    osc2.frequency.setValueAtTime(freq * 2, startTime);

    const osc2Gain = ctx.createGain();
    osc2Gain.gain.setValueAtTime(0.22, startTime);

    filter.type = "lowpass";
    filter.frequency.setValueAtTime(2400, startTime);

    const safeDur = Math.max(0.08, durationSec);
    const attack = Math.min(0.02, safeDur * 0.15);
    const release = Math.min(0.06, safeDur * 0.25);
    const noteEnd = startTime + safeDur;

    gain.gain.setValueAtTime(0.0001, startTime);
    gain.gain.linearRampToValueAtTime(gainLevel, startTime + attack);
    gain.gain.setValueAtTime(gainLevel * 0.85, Math.max(startTime + attack, noteEnd - release));
    gain.gain.linearRampToValueAtTime(0.0001, noteEnd);

    osc1.connect(filter);
    osc2.connect(osc2Gain);
    osc2Gain.connect(filter);
    filter.connect(gain);
    gain.connect(ctx.destination);

    osc1.start(startTime);
    osc2.start(startTime);
    osc1.stop(noteEnd + 0.02);
    osc2.stop(noteEnd + 0.02);

    const handle = { oscs: [osc1, osc2], gain };
    activeAudioNodes.push(handle);
    osc1.onended = () => {
      activeAudioNodes = activeAudioNodes.filter((n) => n !== handle);
    };
  }

  function scheduleMetronomeClick(ctx, startTime, isDownbeat) {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(isDownbeat ? 1040 : 760, startTime);

    gain.gain.setValueAtTime(0.0001, startTime);
    gain.gain.linearRampToValueAtTime(isDownbeat ? 0.18 : 0.11, startTime + 0.004);
    gain.gain.exponentialRampToValueAtTime(0.0001, startTime + 0.045);

    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(startTime);
    osc.stop(startTime + 0.05);

    const handle = { oscs: [osc], gain };
    activeAudioNodes.push(handle);
    osc.onended = () => {
      activeAudioNodes = activeAudioNodes.filter((n) => n !== handle);
    };
  }

  function releaseAllAudioNodes() {
    for (const id of countInTimers) {
      window.clearTimeout(id);
    }
    countInTimers = [];
    state.countInActive = false;

    if (!audioCtx) return;
    const now = audioCtx.currentTime;
    for (const handle of activeAudioNodes) {
      try {
        handle.gain.gain.cancelScheduledValues(now);
        handle.gain.gain.setTargetAtTime(0.0001, now, 0.008);
        for (const osc of handle.oscs) {
          osc.stop(now + 0.025);
        }
      } catch (_err) {
        // Already ended
      }
    }
    activeAudioNodes = [];
  }

  async function previewSingleNote(pitch, labelText, eventIndex = null) {
    await ensureAudioContext();
    const now = audioCtx.currentTime + 0.01;
    scheduleOrganNote(audioCtx, pitch, now, 0.4, 0.25);
    setActiveVisual(eventIndex, pitch, labelText);
    window.setTimeout(() => {
      if (!state.isPlaying && !state.practiceActive && state.activePitch === pitch) {
        clearActiveVisual();
      }
    }, 400);
  }

  // ---------------------------------------------------------------------------
  // Virtual Keyboard (C4..C5, strictly LTR, non-color-only active + hint markers)
  // ---------------------------------------------------------------------------
  const KEYBOARD_KEYS = [
    { midi: 60, spelling: "C4", he: "דו", black: false, middleC: true },
    { midi: 61, spelling: "C#4", he: "דו#", black: true, leftPct: 12.5 },
    { midi: 62, spelling: "D4", he: "רה", black: false },
    { midi: 63, spelling: "D#4", he: "רה#", black: true, leftPct: 25.0 },
    { midi: 64, spelling: "E4", he: "מי", black: false },
    { midi: 65, spelling: "F4", he: "פה", black: false },
    { midi: 66, spelling: "F#4", he: "פה#", black: true, leftPct: 50.0 },
    { midi: 67, spelling: "G4", he: "סול", black: false },
    { midi: 68, spelling: "G#4", he: "סול#", black: true, leftPct: 62.5 },
    { midi: 69, spelling: "A4", he: "לה", black: false },
    { midi: 70, spelling: "A#4", he: "לה#", black: true, leftPct: 75.0 },
    { midi: 71, spelling: "B4", he: "סי", black: false },
    { midi: 72, spelling: "C5", he: "דו 5", black: false },
  ];

  function renderVirtualKeyboard() {
    els.virtualKeyboard.innerHTML = "";
    const allowNames = state.showHebrewNames && state.mode !== "independent_test";
    for (const key of KEYBOARD_KEYS) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `piano-key ${key.black ? "black" : "white"}${key.middleC ? " is-middle-c" : ""}`;
      btn.dataset.midi = String(key.midi);
      btn.setAttribute("aria-label", `${key.he} (${key.spelling}${key.middleC ? ", דו מרכזי" : ""})`);
      if (key.black && typeof key.leftPct === "number") {
        btn.style.left = `${key.leftPct}%`;
      }

      const activeBadge = document.createElement("span");
      activeBadge.className = "key-active-badge";
      activeBadge.textContent = "▲ פעיל";

      const heSpan = document.createElement("span");
      heSpan.className = "key-he-label";
      heSpan.textContent = allowNames ? key.he : (key.middleC ? "דו" : "");

      const subSpan = document.createElement("span");
      subSpan.className = "key-sub-label";
      subSpan.textContent = allowNames ? key.spelling : "";

      btn.append(activeBadge, heSpan, subSpan);
      btn.addEventListener("click", () => {
        if (state.mode === "demo") {
          if (state.isPlaying) stopDemo();
          const desc = `${key.he} (${key.spelling}${key.middleC ? " · דו מרכזי" : ""})`;
          previewSingleNote(key.midi, desc, null);
          return;
        }
        // In practice / test / free modes, virtual key acts as simulated MIDI input
        const nowS = performance.now() / 1000.0;
        handleIncomingNoteOn({
          pitch: key.midi,
          velocity: 96,
          channel: 0,
          host_monotonic_s: nowS,
          overlapped: false,
          source: "virtual_keyboard",
          simulated: true,
        });
        window.setTimeout(() => {
          handleIncomingNoteOff({
            pitch: key.midi,
            host_monotonic_s: performance.now() / 1000.0,
            duration_s: 0.25,
          });
        }, 250);
      });
      els.virtualKeyboard.appendChild(btn);
    }
    highlightKeyboardPitch(state.activePitch, state.hintKeyPitch);
  }

  function highlightKeyboardPitch(activePitch, hintPitch = state.hintKeyPitch) {
    const keys = els.virtualKeyboard.querySelectorAll(".piano-key");
    keys.forEach((el) => {
      const midi = Number(el.dataset.midi);
      const isAct = activePitch !== null && midi === activePitch;
      const isHnt = !isAct && hintPitch !== null && midi === hintPitch;
      el.classList.toggle("is-active", isAct);
      el.classList.toggle("is-hint", isHnt);
      const badge = el.querySelector(".key-active-badge");
      if (badge) {
        badge.textContent = isAct ? "▲ פעיל" : (isHnt ? "★ רמז" : "");
      }
    });
  }

  // ---------------------------------------------------------------------------
  // VexFlow Musical Staff Renderer (Base scale 1.4 => 14px line spacing >= 12px)
  // ---------------------------------------------------------------------------
  function renderStaff() {
    if (!state.piece) return;
    if (!VF) {
      els.staffCanvas.textContent = "שגיאה: ספריית VexFlow לא נטענה.";
      return;
    }

    els.staffCanvas.innerHTML = "";
    state.noteVisualMap.clear();

    const piece = state.piece;
    const scope = getCurrentScope();
    const bars = piece.bars;
    const barsPerRow = 4;
    const rowCount = Math.ceil(bars.length / barsPerRow);

    const BASE_SCALE = 1.4;
    const totalScale = BASE_SCALE * state.zoom;

    const padX = 24;
    const firstBarLogicalW = 240;
    const regularBarLogicalW = 200;
    const rowLogicalW = firstBarLogicalW + (barsPerRow - 1) * regularBarLogicalW + padX * 2;
    const rowLogicalH = 165;
    const totalLogicalH = rowCount * rowLogicalH + 28;

    const svgWidth = Math.round(rowLogicalW * totalScale);
    const svgHeight = Math.round(totalLogicalH * totalScale);

    const renderer = new VF.Renderer(els.staffCanvas, VF.Renderer.Backends.SVG);
    renderer.resize(svgWidth, svgHeight);
    const context = renderer.getContext();
    context.scale(totalScale, totalScale);

    const svgEl = els.staffCanvas.querySelector("svg");
    if (svgEl) {
      svgEl.setAttribute("role", "img");
      svgEl.setAttribute("aria-label", `חמשה מוזיקלית ליצירה ${piece.title_he}, משקל ${piece.meter[0]}/${piece.meter[1]}`);
      svgEl.dataset.lineSpacingPx = String(Number((10 * totalScale).toFixed(2)));
    }

    const svgNS = "http://www.w3.org/2000/svg";
    const underlayGroup = document.createElementNS(svgNS, "g");
    underlayGroup.setAttribute("id", "staff-underlay-layer");
    if (svgEl) {
      svgEl.insertBefore(underlayGroup, svgEl.firstChild);
    }
    const overlayGroup = document.createElementNS(svgNS, "g");
    overlayGroup.setAttribute("id", "staff-overlay-layer");

    const showNamesOnStaff = state.showHebrewNames && state.mode !== "independent_test";
    const showFingeringOnStaff = state.showFingering && state.mode !== "independent_test";

    bars.forEach((bar, barIdx) => {
      const row = Math.floor(barIdx / barsPerRow);
      const col = barIdx % barsPerRow;
      const x = padX + (col === 0 ? 0 : firstBarLogicalW + (col - 1) * regularBarLogicalW);
      const y = 34 + row * rowLogicalH;
      const width = col === 0 ? firstBarLogicalW : regularBarLogicalW;

      const inScope =
        bar.start_beat >= scope.start_beat - 1e-6 &&
        bar.end_beat <= scope.end_beat + 1e-6;

      if (scope.id !== "__full__" && inScope) {
        const rect = document.createElementNS(svgNS, "rect");
        rect.setAttribute("x", String(x - 2));
        rect.setAttribute("y", String(y - 12));
        rect.setAttribute("width", String(width + 4));
        rect.setAttribute("height", "126");
        rect.setAttribute("rx", "6");
        rect.setAttribute("fill", "#eef5ff");
        rect.setAttribute("stroke", "#0b57d0");
        rect.setAttribute("stroke-width", "1.5");
        underlayGroup.appendChild(rect);
      }

      const stave = new VF.Stave(x, y, width);
      if (col === 0) {
        stave.addClef(piece.clef);
        if (barIdx === 0) {
          stave.addTimeSignature(`${piece.meter[0]}/${piece.meter[1]}`);
        }
      }
      if (barIdx === bars.length - 1) {
        stave.setEndBarType(VF.Barline.type.END);
      }
      stave.setContext(context).draw();

      const barNum = document.createElementNS(svgNS, "text");
      barNum.setAttribute("x", String(x + 4));
      barNum.setAttribute("y", String(y + 18));
      barNum.setAttribute("font-size", "10");
      barNum.setAttribute("font-weight", "700");
      barNum.setAttribute("fill", inScope ? "#1e293b" : "#94a3b8");
      barNum.setAttribute("stroke", "none");
      barNum.textContent = `תיבה ${barIdx + 1}`;
      overlayGroup.appendChild(barNum);

      const tickables = bar.events.map((ev) => {
        const staveNote = new VF.StaveNote({
          clef: piece.clef,
          keys: [ev.vexflow_key],
          duration: ev.vexflow_duration,
        });

        if (ev.kind === "note" && ev.vexflow_accidental) {
          staveNote.addModifier(new VF.Accidental(ev.vexflow_accidental), 0);
        }

        const color = inScope ? "#111827" : "#94a3b8";
        staveNote.setStyle({ fillStyle: color, strokeStyle: color });

        if (ev.kind === "note" && showFingeringOnStaff && ev.fingering) {
          const fing = new VF.Annotation(String(ev.fingering))
            .setFont("Segoe UI", 10, "bold")
            .setVerticalJustification(VF.Annotation.VerticalJustify.TOP);
          staveNote.addModifier(fing, 0);
        }

        if (ev.kind === "note" && showNamesOnStaff) {
          const label = ev.is_middle_c ? `${ev.hebrew_name} ★` : ev.hebrew_name;
          const ann = new VF.Annotation(label)
            .setFont("Segoe UI", 10, "bold")
            .setVerticalJustification(VF.Annotation.VerticalJustify.BOTTOM);
          staveNote.addModifier(ann, 0);
        }

        return { ev, staveNote };
      });

      const voice = new VF.Voice({
        num_beats: piece.meter[0],
        beat_value: piece.meter[1],
      }).setStrict(true);
      voice.addTickables(tickables.map((t) => t.staveNote));

      new VF.Formatter()
        .joinVoices([voice])
        .format([voice], Math.max(90, width - (col === 0 ? 78 : 28)));
      voice.draw(context, stave);

      for (const { ev, staveNote } of tickables) {
        const noteX = staveNote.getAbsoluteX();
        const ys = typeof staveNote.getYs === "function" ? staveNote.getYs() : [y + 40];
        const noteY = Array.isArray(ys) && ys.length ? ys[0] : y + 40;

        if (ev.kind === "note") {
          const hitCircle = document.createElementNS(svgNS, "circle");
          hitCircle.setAttribute("cx", String(noteX + 5));
          hitCircle.setAttribute("cy", String(noteY));
          hitCircle.setAttribute("r", "14");
          hitCircle.setAttribute("fill", "transparent");
          hitCircle.setAttribute("stroke", "none");
          hitCircle.setAttribute("class", "staff-note-interactive");
          hitCircle.setAttribute("data-event-index", String(ev.event_index));
          hitCircle.addEventListener("click", () => {
            if (state.mode === "independent_test" && state.practiceActive) return;
            if (state.isPlaying) stopDemo();
            const label = `${ev.hebrew_name_with_octave} (${ev.spelling}${ev.is_middle_c ? " · דו מרכזי" : ""})`;
            previewSingleNote(ev.pitch, label, ev.event_index);
          });
          overlayGroup.appendChild(hitCircle);
        }

        state.noteVisualMap.set(ev.event_index, {
          x: noteX + 5,
          y: noteY,
          barTopY: y,
          event: ev,
        });
      }
    });

    const activeMarker = document.createElementNS(svgNS, "g");
    activeMarker.setAttribute("id", "active-staff-marker");
    activeMarker.setAttribute("visibility", "hidden");

    const halo = document.createElementNS(svgNS, "circle");
    halo.setAttribute("id", "active-staff-halo");
    halo.setAttribute("r", "12");
    halo.setAttribute("fill", "rgba(217, 72, 15, 0.22)");
    halo.setAttribute("stroke", "#bf360c");
    halo.setAttribute("stroke-width", "3");

    const arrow = document.createElementNS(svgNS, "text");
    arrow.setAttribute("id", "active-staff-arrow");
    arrow.setAttribute("text-anchor", "middle");
    arrow.setAttribute("font-size", "14");
    arrow.setAttribute("font-weight", "900");
    arrow.setAttribute("fill", "#bf360c");
    arrow.setAttribute("stroke", "none");
    arrow.textContent = "▼";

    activeMarker.append(halo, arrow);
    overlayGroup.appendChild(activeMarker);

    if (svgEl) {
      svgEl.appendChild(overlayGroup);
    }

    if (state.activeEventIndex !== null) {
      updateStaffMarker(state.activeEventIndex);
    }
  }

  function updateStaffMarker(eventIndex) {
    const marker = document.getElementById("active-staff-marker");
    const halo = document.getElementById("active-staff-halo");
    const arrow = document.getElementById("active-staff-arrow");
    if (!marker || !halo || !arrow) return;

    const info = state.noteVisualMap.get(eventIndex);
    if (!info) {
      marker.setAttribute("visibility", "hidden");
      return;
    }
    halo.setAttribute("cx", String(info.x));
    halo.setAttribute("cy", String(info.y));
    arrow.setAttribute("x", String(info.x));
    arrow.setAttribute("y", String(info.barTopY + 14));
    marker.setAttribute("visibility", "visible");
  }

  function setActiveVisual(eventIndex, pitch, labelText, barInfoText = null) {
    state.activeEventIndex = eventIndex;
    state.activePitch = pitch;
    updateStaffMarker(eventIndex);
    highlightKeyboardPitch(pitch, state.hintKeyPitch);
    els.activeNoteText.textContent = labelText || "—";
    if (barInfoText !== null) {
      els.activeBarText.textContent = barInfoText;
    }
  }

  function clearActiveVisual() {
    state.activeEventIndex = null;
    state.activePitch = null;
    updateStaffMarker(null);
    highlightKeyboardPitch(null, state.hintKeyPitch);
    els.activeNoteText.textContent = "—";
    els.activeBarText.textContent = "—";
  }

  // ---------------------------------------------------------------------------
  // Demo Playback Orchestration (Isolated from student MIDI capture)
  // ---------------------------------------------------------------------------
  async function startDemo(speedOverride = null, { isHint = false } = {}) {
    if (!state.piece) return;

    // Per V1.3: Demo between tries inside an independent block resets the block!
    if (state.mode === "independent_test" && !isHint) {
      await notifyIndependentBlockIntervention();
    }

    stopDemo();

    if (typeof speedOverride === "number") {
      state.speed = speedOverride;
      els.speedSelect.value = String(speedOverride);
      updateEffectiveBpmDisplay();
    }

    const scope = getCurrentScope();
    const events = getScopeEvents();
    if (!scope || !events.length) return;

    const cmdPerfStart = performance.now();
    await ensureAudioContext();

    const secondsPerBeat = 60.0 / (state.piece.tempo_bpm * state.speed);
    const leadInSec = 0.06;
    const baseCtxTime = audioCtx.currentTime + leadInSec;
    const cmdToScheduleMs = performance.now() - cmdPerfStart;

    const totalScopeBeats = scope.end_beat - scope.start_beat;
    playbackEndCtxTime = baseCtxTime + totalScopeBeats * secondsPerBeat;
    playbackSchedule = [];
    syncDriftsMs = [];

    if (state.metronomeEnabled) {
      const beatCount = Math.round(totalScopeBeats);
      for (let b = 0; b < beatCount; b += 1) {
        const beatTime = baseCtxTime + b * secondsPerBeat;
        const isDownbeat = (Math.round(scope.start_beat) + b) % state.piece.meter[0] === 0;
        scheduleMetronomeClick(audioCtx, beatTime, isDownbeat);
      }
    }

    for (const ev of events) {
      const relStartSec = (ev.onset_beats - scope.start_beat) * secondsPerBeat;
      const durSec = ev.duration_beats * secondsPerBeat;
      const startCtx = baseCtxTime + relStartSec;
      const endCtx = startCtx + durSec;
      if (ev.kind === "note") {
        scheduleOrganNote(audioCtx, ev.pitch, startCtx, durSec * 0.94);
      }
      playbackSchedule.push({ ev, startCtx, endCtx, loggedSync: false });
    }

    state.isPlaying = true;
    els.btnPlayLabel.textContent = "עצור הדגמה";
    const playIcon = els.btnPlayToggle.querySelector(".btn-icon");
    if (playIcon) playIcon.textContent = "■";
    els.btnStop.disabled = false;
    els.playbackStateText.textContent = `מנגן הדגמה (${Math.round(state.speed * 100)}%)`;
    announce(`מתחילה הדגמה: ${scope.title_he}`);

    els.syncTelemetry.textContent =
      `זמן תזמון פקודה→AudioContext: ${cmdToScheduleMs.toFixed(1)}ms (טלמטריית דפדפן בלבד; אינו מחליף מדידת רמקול/חומרה בשער 0B).`;

    function tick() {
      if (!state.isPlaying || !audioCtx) return;
      const now = audioCtx.currentTime;
      if (now >= playbackEndCtxTime + 0.04) {
        stopDemo(true);
        return;
      }

      let currentItem = null;
      for (const item of playbackSchedule) {
        if (now >= item.startCtx && now < item.endCtx) {
          currentItem = item;
          break;
        }
      }

      if (currentItem) {
        if (!currentItem.loggedSync) {
          currentItem.loggedSync = true;
          syncDriftsMs.push(Math.max(0, (now - currentItem.startCtx) * 1000));
        }
        const ev = currentItem.ev;
        if (state.activeEventIndex !== ev.event_index) {
          const beatInBar = (ev.onset_beats % state.piece.meter[0]) + 1;
          const barText = `תיבה ${ev.bar_index + 1}, פעמה ${beatInBar}`;
          if (ev.kind === "note") {
            const label = `${ev.hebrew_name_with_octave} (${ev.spelling}${ev.is_middle_c ? " · דו מרכזי" : ""})`;
            setActiveVisual(ev.event_index, ev.pitch, label, barText);
          } else {
            setActiveVisual(ev.event_index, null, "הפסקה", barText);
          }
        }
      }
      playbackRafId = window.requestAnimationFrame(tick);
    }
    playbackRafId = window.requestAnimationFrame(tick);
  }

  function stopDemo(finishedNaturally = false) {
    if (playbackRafId !== null) {
      window.cancelAnimationFrame(playbackRafId);
      playbackRafId = null;
    }
    releaseAllAudioNodes();
    const wasPlaying = state.isPlaying;
    state.isPlaying = false;
    els.btnPlayLabel.textContent = "נגן הדגמה";
    const playIcon = els.btnPlayToggle.querySelector(".btn-icon");
    if (playIcon) playIcon.textContent = "▶";
    els.btnStop.disabled = true;
    clearActiveVisual();

    if (wasPlaying) {
      els.playbackStateText.textContent = finishedNaturally ? "ההדגמה הסתיימה" : "ההדגמה נעצרה";
      if (syncDriftsMs.length > 0) {
        const sorted = [...syncDriftsMs].sort((a, b) => a - b);
        const median = sorted[Math.floor(sorted.length / 2)];
        const max = sorted[sorted.length - 1];
        els.syncTelemetry.textContent =
          `דגימות סנכרון חזותי (${sorted.length} אירועים, שעון דפדפן בלבד — לא בדיקת חומרה): חציון ${median.toFixed(1)}ms, מקסימום ${max.toFixed(1)}ms.`;
      }
      announce(finishedNaturally ? "ההדגמה הסתיימה" : "ההדגמה נעצרה");
    }
  }

  // ---------------------------------------------------------------------------
  // Practice Modes, Hint Accounting & Server-Side V1.3 Evaluation
  // ---------------------------------------------------------------------------
  function resetPracticeState({ clearFeedback = false } = {}) {
    releaseAllAudioNodes();
    state.practiceActive = false;
    state.countInActive = false;
    state.waitCursor = 0;
    state.waitWrongCount = 0;
    state.recordedNotes = [];
    state.activeHeldPitches.clear();
    state.hintsUsed = 0;
    state.hintKeyPitch = null;
    state.disconnectedMidAttempt = false;
    els.btnPracticeFinish.disabled = true;
    updateHintCounterUI();
    clearActiveVisual();
    if (clearFeedback) {
      els.metricAccuracy.textContent = "—";
      els.metricRhythm.textContent = state.mode === "rhythm_practice" ? "ממתין לביצוע" : "— (ללא ציון קצב)";
    }
  }

  async function startPracticeAttempt() {
    if (!state.piece) return;
    stopDemo();
    resetPracticeState({ clearFeedback: true });

    const scopeNotes = getScopeNotes();
    if (!scopeNotes.length) return;

    state.practiceActive = true;
    state.attemptStartPerfS = performance.now() / 1000.0;
    els.btnPracticeFinish.disabled = state.mode === "free_practice";

    if (state.mode === "free_practice") {
      els.playbackStateText.textContent = "תרגול חופשי פעיל";
      setFeedback({
        tone: "neutral",
        headline: "תרגול חופשי פעיל — ללא ציונים וללא משוב כפוי.",
        action: "נגן בחופשיות באורגן או במקלדת הווירטואלית, או הפעל הדגמה בכל רגע.",
      });
      return;
    }

    if (state.mode === "wait_for_note") {
      const first = scopeNotes[0];
      els.playbackStateText.textContent = `המתנה לתו 1 מתוך ${scopeNotes.length} (ללא לחץ זמן)`;
      updateStaffMarker(first.event_index);
      setFeedback({
        tone: "neutral",
        headline: `מצב המתנה לתו נכון — נגן את התו המסומן בחמשה (תו 1 מתוך ${scopeNotes.length}).`,
        action: "אין לחץ זמן ואין ציון קצב. אם תרצה עזרה, השתמש בכפתורי הרמז.",
      });
      return;
    }

    if (state.mode === "rhythm_practice") {
      await ensureAudioContext();
      const spb = 60.0 / (state.piece.tempo_bpm * state.speed);
      const countBeats = state.piece.meter[0]; // 4-beat count-in
      const baseCtx = audioCtx.currentTime + 0.06;
      const scope = getCurrentScope();
      const phraseBeats = Math.round(scope.end_beat - scope.start_beat);

      // Schedule 4-beat count-in + phrase metronome beats
      for (let b = 0; b < countBeats + phraseBeats; b += 1) {
        scheduleMetronomeClick(audioCtx, baseCtx + b * spb, b % countBeats === 0);
      }

      state.countInActive = true;
      state.countInEndPerfS = performance.now() / 1000.0 + 0.06 + countBeats * spb;
      els.playbackStateText.textContent = "ספירה מקדימה: 1…";
      setFeedback({
        tone: "warning",
        headline: "ספירה מקדימה (4 פעמות) — הקשב למטרונום והתחל לנגן לאחר 4!",
        action: "בסיום המקטע לחץ על ״סיים ניסיון ובדוק״.",
      });

      for (let b = 0; b < countBeats; b += 1) {
        const tid = window.setTimeout(() => {
          if (!state.practiceActive) return;
          els.playbackStateText.textContent = `ספירה מקדימה: ${b + 1} / ${countBeats}`;
        }, Math.round((0.06 + b * spb) * 1000));
        countInTimers.push(tid);
      }
      const goTid = window.setTimeout(() => {
        if (!state.practiceActive) return;
        state.countInActive = false;
        els.playbackStateText.textContent = "תרגול קצב פעיל — נגן עכשיו!";
        setFeedback({
          tone: "neutral",
          headline: "נגן את המקטע בקצב המטרונום!",
          action: "המשוב יוצג במרוכז בסיום המקטע כדי לא לקטוע את הנגינה.",
        });
      }, Math.round((0.06 + countBeats * spb) * 1000));
      countInTimers.push(goTid);
      return;
    }

    if (state.mode === "independent_test") {
      els.playbackStateText.textContent = "מבחן עצמאי פעיל — ללא רמזים";
      setFeedback({
        tone: "neutral",
        headline: "מבחן עצמאי התחיל — נגן את כל המקטע ולחץ ״סיים ניסיון ובדוק״.",
        action: "אין הדגשה מנחה או משוב ביניים. בקשת רמז תהפוך את הניסיון למודרך.",
      });
    }
  }

  async function requestHint(hintType) {
    if (!state.piece || !state.practiceActive) {
      setFeedback({
        tone: "warning",
        headline: "התחל ניסיון תרגול לפני בקשת רמז.",
        action: "לחץ על ״התחל ניסיון״.",
      });
      return;
    }

    state.hintsUsed += 1;
    updateHintCounterUI();

    const scopeNotes = getScopeNotes();
    const targetNote =
      state.mode === "wait_for_note"
        ? scopeNotes[Math.min(state.waitCursor, scopeNotes.length - 1)]
        : scopeNotes[0];

    const convertedNote =
      state.mode === "independent_test"
        ? " (שימו לב: בקשת רמז הופכת את הניסיון הזה למודרך ואינה נספרת כהצלחה עצמאית.)"
        : "";

    if (hintType === "show_note_name" && targetNote) {
      setFeedback({
        tone: "warning",
        headline: `רמז (+1): התו המבוקש הוא ${targetNote.hebrew_name_with_octave} (${targetNote.spelling}).${convertedNote}`,
        expected: targetNote.hebrew_name_with_octave,
        played: null,
        action: "נסה למצוא את הקליד ולנגן אותו.",
      });
    } else if (hintType === "highlight_key_or_note" && targetNote) {
      state.hintKeyPitch = targetNote.pitch;
      updateStaffMarker(targetNote.event_index);
      highlightKeyboardPitch(state.activePitch, targetNote.pitch);
      setFeedback({
        tone: "warning",
        headline: `רמז (+1): הקליד והתו המבוקשים מסומנים כעת ב־★.${convertedNote}`,
        action: "לחץ על הקליד המסומן במקלדת.",
      });
    } else if (hintType === "replay_note_or_phrase" && targetNote) {
      await ensureAudioContext();
      scheduleOrganNote(audioCtx, targetNote.pitch, audioCtx.currentTime + 0.02, 0.55, 0.28);
      setFeedback({
        tone: "warning",
        headline: `רמז (+1): הושמע התו המבוקש.${convertedNote}`,
        action: "הקשב לגובה הצליל ונסה לנגן אותו.",
      });
    } else if (hintType === "extra_full_demo") {
      setFeedback({
        tone: "warning",
        headline: `רמז (+1): מושמעת הדגמה מלאה של המקטע.${convertedNote}`,
        action: "הקשב להדגמה והמשך לנגן מיד בסיומה.",
      });
      await startDemo(null, { isHint: true });
    }
  }

  function handleIncomingNoteOn(ev) {
    // Separate student input from demo audio playback!
    if (state.isPlaying) return;

    // Gentle audible echo for virtual keyboard or simulated MIDI without hardware organ
    if (ev.simulated) {
      ensureAudioContext().then(() => {
        scheduleOrganNote(audioCtx, ev.pitch, audioCtx.currentTime + 0.005, 0.28, 0.22);
      });
    }

    // <=80ms visual coalescing ONLY (never alters recorded evaluation notes!)
    const nowMs = performance.now();
    const lastFlash = state.lastVisualFlashByPitch.get(ev.pitch) || 0;
    if (nowMs - lastFlash > 80) {
      state.lastVisualFlashByPitch.set(ev.pitch, nowMs);
      highlightKeyboardPitch(ev.pitch, state.hintKeyPitch);
      els.activeNoteText.textContent = hebrewNameForMidi(ev.pitch);
    }

    if (!state.practiceActive || state.mode === "demo" || state.mode === "free_practice") {
      return;
    }

    const onsetS = typeof ev.host_monotonic_s === "number" ? ev.host_monotonic_s : performance.now() / 1000.0;
    const overlapped = Boolean(ev.overlapped) || state.activeHeldPitches.size > 0;
    const noteRecord = {
      pitch: ev.pitch,
      onset_s: onsetS,
      duration_s: null,
      velocity: ev.velocity ?? 96,
      channel: ev.channel ?? 0,
      overlapped,
    };

    const idx = state.recordedNotes.length;
    state.recordedNotes.push(noteRecord);
    state.activeHeldPitches.set(ev.pitch, { index: idx, onsetS });
    updateHintCounterUI();

    if (state.mode === "wait_for_note") {
      const scopeNotes = getScopeNotes();
      const expected = scopeNotes[state.waitCursor];
      if (!expected) return;

      if (ev.pitch !== expected.pitch) {
        // Log wrong attempt and do NOT advance cursor!
        state.waitWrongCount += 1;
        const playedHe = hebrewNameForMidi(ev.pitch);
        const diff = ev.pitch - expected.pitch;
        const dirHe = diff > 0 ? "שמאלה (נמוך יותר)" : "ימינה (גבוה יותר)";
        setFeedback({
          tone: "error",
          headline: `ניגנת ${playedHe} במקום ${expected.hebrew_name_with_octave}.`,
          expected: expected.hebrew_name_with_octave,
          played: playedHe,
          action: `נסה לזוז ${dirHe} אל ${expected.hebrew_name_with_octave}.`,
        });
        return;
      }

      // Correct note: advance cursor
      state.hintKeyPitch = null;
      state.waitCursor += 1;
      if (state.waitCursor >= scopeNotes.length) {
        finishPracticeAttempt();
      } else {
        const nextNote = scopeNotes[state.waitCursor];
        updateStaffMarker(nextNote.event_index);
        els.playbackStateText.textContent = `המתנה לתו ${state.waitCursor + 1} מתוך ${scopeNotes.length}`;
        setFeedback({
          tone: "success",
          headline: `מצוין! ניגנת ${expected.hebrew_name_with_octave}.`,
          expected: expected.hebrew_name_with_octave,
          played: expected.hebrew_name_with_octave,
          action: `המשך לתו ${state.waitCursor + 1} מתוך ${scopeNotes.length}.`,
        });
      }
      return;
    }

    // In rhythm_practice and independent_test: silent collection until Finish (no mid-phrase interruption)
    els.playbackStateText.textContent =
      state.mode === "rhythm_practice"
        ? `תרגול קצב — נקלטו ${state.recordedNotes.length} תווים`
        : `מבחן עצמאי — נקלטו ${state.recordedNotes.length} תווים (ללא רמזים)`;
  }

  function handleIncomingNoteOff(ev) {
    const held = state.activeHeldPitches.get(ev.pitch);
    if (held) {
      const dur =
        typeof ev.duration_s === "number"
          ? ev.duration_s
          : Math.max(0, (ev.host_monotonic_s || performance.now() / 1000.0) - held.onsetS);
      if (state.recordedNotes[held.index]) {
        state.recordedNotes[held.index].duration_s = Number(dur.toFixed(4));
      }
      state.activeHeldPitches.delete(ev.pitch);
    }
    if (!state.isPlaying && state.activeHeldPitches.size === 0) {
      highlightKeyboardPitch(null, state.hintKeyPitch);
    }
  }

  function handleMidAttemptDisconnect(reason) {
    state.activeHeldPitches.clear();
    highlightKeyboardPitch(null, null);
    if (!state.practiceActive) return;

    state.disconnectedMidAttempt = true;
    state.practiceActive = false;
    releaseAllAudioNodes();
    els.btnPracticeFinish.disabled = true;
    els.playbackStateText.textContent = "הושהה עקב ניתוק התקן";
    setFeedback({
      tone: "warning",
      headline: "חיבור התקן ה־MIDI נותק באמצע הניסיון.",
      action: `הניסיון הושהה ואינו נספר כציון (${reason}). חבר מחדש והתחל שוב.`,
    });
    announce("חיבור ההתקן נותק באמצע הניסיון; הניסיון לא נספר.");
  }

  async function notifyIndependentBlockIntervention() {
    if (!state.piece) return;
    const scope = getCurrentScope();
    try {
      const resp = await fetch("/api/practice/independent-block", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "intervene",
          piece_id: state.piece.id,
          phrase_id: scope?.phrase_id ?? null,
        }),
      });
      const data = await resp.json();
      if (data?.block) {
        renderBlockStatus(data.block);
      }
    } catch (_err) {
      // Ignore network hiccup
    }
  }

  function renderBlockStatus(block) {
    if (!block) {
      els.metricBlockStatus.textContent = "—";
      return;
    }
    const labels = {
      IN_PROGRESS: `בתהליך (${block.independent_passes}/2 הצלחות עצמאיות, ניסיון ${block.valid_tries})`,
      ALLOW_THIRD_TRY: `מותר ניסיון שלישי (${block.independent_passes}/2 הצלחות עצמאיות)`,
      INDEPENDENT_PASSED: "הצלחה עצמאית מלאה! (2 ביצועים של 90% ומעלה ללא רמזים)",
      RETURN_TO_PRACTICE: "חזור לתרגול מודרך ונסה שוב בלוק חדש",
      RESET_BY_INTERVENTION: "הבלוק אופס עקב הדגמה/תיקון בין ניסיונות",
    };
    els.metricBlockStatus.textContent = labels[block.block_status] || block.block_status;
  }

  async function finishPracticeAttempt() {
    if (!state.piece) return;
    releaseAllAudioNodes();
    state.practiceActive = false;
    els.btnPracticeFinish.disabled = true;

    const scope = getCurrentScope();
    const payload = {
      piece_id: state.piece.id,
      phrase_id: scope?.phrase_id ?? null,
      mode: state.mode,
      performed_notes: state.recordedNotes,
      hints_used: state.hintsUsed,
      speed_scale: state.speed,
      count_in_end_s: state.countInEndPerfS,
      tolerance_beats: 0.25,
      latency_offset_s: 0.0,
      disconnected: state.disconnectedMidAttempt,
    };

    const endpoint =
      state.mode === "independent_test"
        ? "/api/practice/independent-block"
        : "/api/practice/evaluate";

    if (state.mode === "independent_test") {
      payload.action = "record";
    }

    try {
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      const ev = data.evaluation;
      const block = data.block || null;

      if (!ev) {
        setFeedback({ tone: "error", headline: data.error || "שגיאה בהערכת הניסיון." });
        return;
      }

      if (ev.alignment) {
        els.metricAccuracy.textContent = `${ev.alignment.accuracy_percent}% (${ev.alignment.accuracy_ratio})`;
      } else {
        els.metricAccuracy.textContent = "—";
      }

      if (ev.rhythm) {
        els.metricRhythm.textContent = `${ev.rhythm.rhythm_accuracy_percent}% (סטייה ממוצעת ${ev.rhythm.mean_abs_deviation_beats} פעמות)`;
      } else {
        els.metricRhythm.textContent = "— (ללא ציון קצב)";
      }

      const ovCount = ev.overlap_and_duration?.overlap_count ?? 0;
      els.metricHintsOverlap.textContent = `${ev.hints_used ?? 0} רמזים · ${ovCount} חפיפות`;

      if (block) {
        renderBlockStatus(block);
      } else if (state.mode === "wait_for_note" || state.mode === "rhythm_practice") {
        els.metricBlockStatus.textContent = ev.guided_passed
          ? "עבר מודרך (90% ומעלה ועד 3 רמזים)"
          : "המשך לתרגל את המקטע";
      } else {
        els.metricBlockStatus.textContent = "—";
      }

      const fb = ev.feedback || {};
      let tone = "neutral";
      if (fb.focus_type === "all_good" || fb.focus_type === "all_good_rhythm") tone = "success";
      else if (fb.focus_type === "disconnected" || fb.focus_type === "rhythm_deviation" || ev.converted_to_guided) tone = "warning";
      else if (fb.focus_type === "wrong_note" || fb.focus_type === "missing_note" || fb.focus_type === "extra_note") tone = "error";

      let headline = fb.headline || "הניסיון הושלם.";
      if (ev.converted_to_guided) {
        headline += " (הומר למודרך עקב שימוש ברמז)";
      }

      setFeedback({
        tone,
        headline,
        action: fb.action || "",
        expected: fb.expected ?? null,
        played: fb.played ?? null,
      });
      els.playbackStateText.textContent = "בדיקת הניסיון הושלמה";
      announce(headline);
    } catch (err) {
      setFeedback({ tone: "error", headline: `שגיאה בתקשורת לשרת המקומי: ${String(err)}` });
    }
  }

  // ---------------------------------------------------------------------------
  // MIDI Bridge SSE & Device Discovery
  // ---------------------------------------------------------------------------
  function updateMidiStatusUI(status) {
    state.midiStatus = status || { mode: "disconnected", device_name: null };
    const isReal = state.midiStatus.mode === "real_hardware";
    const isSim = state.midiStatus.mode === "simulated";

    els.midiStatusPill.dataset.connected = String(isReal);
    els.btnMidiDisconnect.disabled = !isReal;

    if (isReal) {
      els.midiStatusPill.textContent = `אורגן מחובר: ${state.midiStatus.device_name}`;
    } else if (isSim) {
      els.midiStatusPill.textContent = "קלט מדומה (סימולציית MIDI — אינו אימות חומרה)";
    } else {
      els.midiStatusPill.textContent = "קלט: מקלדת וירטואלית / סימולציה (אין אורגן מחובר)";
    }
  }

  async function refreshMidiDevices() {
    try {
      const resp = await fetch("/api/midi/devices", { cache: "no-store" });
      const data = await resp.json();
      const devices = data.devices || [];

      els.midiDeviceSelect.innerHTML = "";
      if (!devices.length) {
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = `לא נמצאו התקני MIDI פיזיים (${data.backend || "winmm"})`;
        els.midiDeviceSelect.appendChild(opt);
        els.btnMidiConnect.disabled = true;
      } else {
        for (const dev of devices) {
          const opt = document.createElement("option");
          opt.value = dev.name;
          opt.textContent = `${dev.name} (${dev.interface})`;
          els.midiDeviceSelect.appendChild(opt);
        }
        els.btnMidiConnect.disabled = false;
      }
      updateMidiStatusUI(data.status);
    } catch (_err) {
      els.btnMidiConnect.disabled = true;
    }
  }

  function connectMidiSse() {
    if (midiEventSource) {
      midiEventSource.close();
    }
    midiEventSource = new EventSource("/api/midi/stream");
    midiEventSource.onmessage = (msg) => {
      try {
        const data = JSON.parse(msg.data);
        if (data.type === "midi_status") {
          updateMidiStatusUI(data.status);
        } else if (data.type === "midi_event" && data.event) {
          if (data.event.kind === "note_on") {
            handleIncomingNoteOn(data.event);
          } else if (data.event.kind === "note_off") {
            handleIncomingNoteOff(data.event);
          }
        } else if (data.type === "midi_disconnected") {
          updateMidiStatusUI(data.status);
          handleMidAttemptDisconnect(data.reason || "MIDI disconnect");
        }
      } catch (_err) {
        // Ignore malformed SSE frame
      }
    };
  }

  async function runSimulationScenario(scenario) {
    if (!state.piece) return;
    const scopeNotes = getScopeNotes();
    if (!scopeNotes.length) return;

    // Ensure an active practice attempt is open (default to independent_test if currently on demo)
    if (state.mode === "demo" || state.mode === "free_practice") {
      setMode(scenario === "late_rhythm" ? "rhythm_practice" : "independent_test");
    }
    if (!state.practiceActive) {
      await startPracticeAttempt();
    }

    if (scenario === "disconnect") {
      await fetch("/api/midi/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "note_on", pitch: scopeNotes[0].pitch, velocity: 96 }),
      });
      await fetch("/api/midi/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "disconnect", reason: "ניתוק USB מדומה באמצע ניסיון" }),
      });
      return;
    }

    let pitches = scopeNotes.map((n) => n.pitch);
    if (scenario === "wrong") {
      pitches[0] = pitches[0] + 2;
    } else if (scenario === "missing" && pitches.length > 1) {
      pitches = pitches.slice(0, pitches.length - 1);
    } else if (scenario === "extra") {
      pitches = [...pitches, 67];
    }

    const spb = 60.0 / (state.piece.tempo_bpm * state.speed);
    const scope = getCurrentScope();
    const baseS = state.mode === "rhythm_practice" ? state.countInEndPerfS : performance.now() / 1000.0;

    // Inject deterministic packets through backend /api/midi/simulate (explicitly simulated=true)
    for (let i = 0; i < pitches.length; i += 1) {
      const refNote = scopeNotes[Math.min(i, scopeNotes.length - 1)];
      const beatRel = refNote.onset_beats - scope.start_beat;
      const offsetLate = scenario === "late_rhythm" ? 0.55 * spb : 0.0;
      const tOn = baseS + beatRel * spb + offsetLate;

      await fetch("/api/midi/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "note_on",
          pitch: pitches[i],
          velocity: 96,
          host_monotonic_s: tOn,
        }),
      });
      await fetch("/api/midi/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "note_off",
          pitch: pitches[i],
          host_monotonic_s: tOn + 0.25,
        }),
      });
    }

    // Small settle window for SSE frames then evaluate via Python engine
    window.setTimeout(() => {
      if (state.practiceActive && state.mode !== "wait_for_note") {
        finishPracticeAttempt();
      }
    }, 120);
  }

  // ---------------------------------------------------------------------------
  // Mode & Phrase Selection
  // ---------------------------------------------------------------------------
  function setMode(nextMode) {
    if (!MODE_LABELS[nextMode]) return;
    stopDemo();
    state.mode = nextMode;
    resetPracticeState({ clearFeedback: true });

    document.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.setAttribute("aria-current", btn.dataset.mode === nextMode ? "true" : "false");
    });

    els.modeIndicatorChip.textContent = `מצב: ${MODE_LABELS[nextMode]}`;
    els.practiceActionRow.hidden = nextMode === "demo";
    els.hintGroup.hidden = nextMode === "free_practice" || nextMode === "demo";
    els.metricBlockStatus.textContent = "—";

    if (nextMode === "demo") {
      els.playbackStateText.textContent = "מוכן להדגמה";
      setFeedback({
        tone: "neutral",
        headline: "מצב הדגמה — האזן למנגינה המלאה או למקטע, בקצב רגיל או איטי.",
        action: "לחץ על ״נגן הדגמה״ או על תו בחמשה.",
      });
    } else if (nextMode === "free_practice") {
      els.playbackStateText.textContent = "מוכן לתרגול חופשי";
      setFeedback({
        tone: "neutral",
        headline: "תרגול חופשי — ללא ציון וללא משוב כפוי.",
        action: "לחץ ״התחל ניסיון״ או נגן חופשי במקלדת/אורגן.",
      });
    } else if (nextMode === "wait_for_note") {
      els.playbackStateText.textContent = "מוכן למצב המתנה לתו נכון";
      setFeedback({
        tone: "neutral",
        headline: "לימוד בהמתנה לתו נכון — ללא לחץ זמן וללא ציון קצב.",
        action: "לחץ ״התחל ניסיון״. תו שגוי יירשם ויציג הכוונה בלי לקדם.",
      });
    } else if (nextMode === "rhythm_practice") {
      els.playbackStateText.textContent = "מוכן לתרגול קצב";
      setFeedback({
        tone: "neutral",
        headline: "תרגול קצב — 4 פעמות ספירה מקדימה במטרונום וסף 0.25 פעמה.",
        action: "לחץ ״התחל ניסיון״ ונגן לאחר הספירה המקדימה.",
      });
    } else if (nextMode === "independent_test") {
      els.playbackStateText.textContent = "מוכן למבחן עצמאי";
      setFeedback({
        tone: "neutral",
        headline: "מבחן עצמאי — 2 ביצועים מלאים של 90% ומעלה ללא רמזים באותו בלוק.",
        action: "שמות תווים ואצבוע מוסתרים אוטומטית. לחץ ״התחל ניסיון״.",
      });
    }

    renderStaff();
    renderVirtualKeyboard();
    announce(`עברת למצב: ${MODE_LABELS[nextMode]}`);
  }

  function renderPhraseButtons() {
    const options = getScopeOptions();
    els.phraseButtons.innerHTML = "";
    options.forEach((opt, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn phrase-btn";
      btn.textContent = opt.title_he;
      btn.setAttribute("aria-current", idx === state.selectedPhraseIndex ? "true" : "false");
      btn.addEventListener("click", () => selectPhraseIndex(idx));
      els.phraseButtons.appendChild(btn);
    });
  }

  function selectPhraseIndex(nextIndex) {
    if (state.mode === "independent_test" && state.practiceActive) return;
    const options = getScopeOptions();
    if (!options.length) return;
    const clamped = Math.max(0, Math.min(options.length - 1, nextIndex));
    if (clamped === state.selectedPhraseIndex) return;
    stopDemo();
    resetPracticeState({ clearFeedback: false });
    state.selectedPhraseIndex = clamped;
    renderPhraseButtons();
    renderStaff();
    announce(`נבחר מקטע: ${options[clamped].title_he}`);
  }

  function bindEvents() {
    document.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => setMode(btn.dataset.mode));
    });

    els.btnMidiRefresh.addEventListener("click", () => refreshMidiDevices());
    els.btnMidiConnect.addEventListener("click", async () => {
      const name = els.midiDeviceSelect.value;
      if (!name) return;
      const channel = els.midiChannelSelect.value;
      const resp = await fetch("/api/midi/connect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ device_name: name, channel: channel === "" ? null : Number(channel) }),
      });
      const data = await resp.json();
      if (resp.ok && data.status) {
        updateMidiStatusUI(data.status);
        announce(`חובר להתקן ${data.status.device_name}`);
      } else {
        setFeedback({ tone: "error", headline: data.error || "חיבור MIDI נכשל." });
      }
    });

    els.btnMidiDisconnect.addEventListener("click", async () => {
      const resp = await fetch("/api/midi/disconnect", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      const data = await resp.json();
      if (data.status) updateMidiStatusUI(data.status);
    });

    document.querySelectorAll(".sim-btn").forEach((btn) => {
      btn.addEventListener("click", () => runSimulationScenario(btn.dataset.sim));
    });

    els.btnPracticeStart.addEventListener("click", () => startPracticeAttempt());
    els.btnPracticeFinish.addEventListener("click", () => finishPracticeAttempt());
    els.btnPracticeReset.addEventListener("click", () => resetPracticeState({ clearFeedback: true }));

    document.querySelectorAll(".hint-btn").forEach((btn) => {
      btn.addEventListener("click", () => requestHint(btn.dataset.hint));
    });

    els.btnPlayToggle.addEventListener("click", () => {
      if (state.isPlaying) stopDemo();
      else startDemo();
    });
    els.btnPlaySlow.addEventListener("click", () => startDemo(0.6));
    els.btnStop.addEventListener("click", () => stopDemo());

    els.speedSelect.addEventListener("change", () => {
      state.speed = Number(els.speedSelect.value) || 1.0;
      updateEffectiveBpmDisplay();
      if (state.isPlaying) startDemo();
    });

    els.btnMetronome.addEventListener("click", () => {
      state.metronomeEnabled = !state.metronomeEnabled;
      updateToggleVisual(els.btnMetronome, state.metronomeEnabled);
      announce(state.metronomeEnabled ? "מטרונום מופעל" : "מטרונום כבוי");
    });

    els.btnHebrewNames.addEventListener("click", () => {
      state.showHebrewNames = !state.showHebrewNames;
      updateToggleVisual(els.btnHebrewNames, state.showHebrewNames);
      renderStaff();
      renderVirtualKeyboard();
    });

    els.btnFingering.addEventListener("click", () => {
      state.showFingering = !state.showFingering;
      updateToggleVisual(els.btnFingering, state.showFingering);
      renderStaff();
    });

    els.zoomSelect.addEventListener("change", () => {
      state.zoom = Number(els.zoomSelect.value) || 1.0;
      renderStaff();
    });

    els.btnHighContrast.addEventListener("click", () => {
      state.highContrast = !state.highContrast;
      document.documentElement.dataset.highContrast = String(state.highContrast);
      updateToggleVisual(els.btnHighContrast, state.highContrast);
    });

    els.btnReducedMotion.addEventListener("click", () => {
      state.reducedMotion = !state.reducedMotion;
      document.documentElement.dataset.reducedMotion = String(state.reducedMotion);
      updateToggleVisual(els.btnReducedMotion, state.reducedMotion);
    });

    els.btnPrevPhrase.addEventListener("click", () => selectPhraseIndex(state.selectedPhraseIndex - 1));
    els.btnNextPhrase.addEventListener("click", () => selectPhraseIndex(state.selectedPhraseIndex + 1));

    // Keyboard shortcuts per V1.3 (guarded inside inputs AND during active independent test!)
    document.addEventListener("keydown", (event) => {
      const target = event.target;
      const tag = target && target.tagName ? target.tagName.toUpperCase() : "";
      const isEditable =
        tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || Boolean(target && target.isContentEditable);

      if (event.key === "Escape") {
        if (state.isPlaying) {
          event.preventDefault();
          stopDemo();
        }
        return;
      }

      if (isEditable) return;
      // Do not intercept navigation/demo shortcuts while an independent test capture is running
      if (state.mode === "independent_test" && state.practiceActive) return;

      if (event.code === "Space" || event.key === " ") {
        if (tag === "BUTTON" || tag === "A" || tag === "SUMMARY") return;
        event.preventDefault();
        if (state.isPlaying) stopDemo();
        else startDemo();
        return;
      }

      if (event.key === "ArrowRight" || event.key === "PageDown") {
        event.preventDefault();
        selectPhraseIndex(state.selectedPhraseIndex + 1);
        return;
      }

      if (event.key === "ArrowLeft" || event.key === "PageUp") {
        event.preventDefault();
        selectPhraseIndex(state.selectedPhraseIndex - 1);
      }
    });

    window.addEventListener("beforeunload", () => {
      stopDemo();
      if (midiEventSource) midiEventSource.close();
    });
  }

  async function init() {
    document.documentElement.dataset.reducedMotion = String(state.reducedMotion);
    updateToggleVisual(els.btnReducedMotion, state.reducedMotion);
    bindEvents();
    connectMidiSse();
    refreshMidiDevices();

    try {
      const listResp = await fetch("/api/pieces", { cache: "no-store" });
      const listData = await listResp.json();
      const firstPieceSummary = listData?.pieces?.[0];
      if (!firstPieceSummary) {
        els.subtitle.textContent = "לא נמצאו יצירות תקינות בספריית התוכן.";
        return;
      }

      const detailResp = await fetch(`/api/pieces/${encodeURIComponent(firstPieceSummary.id)}`, { cache: "no-store" });
      const detailData = await detailResp.json();
      state.piece = detailData.piece;

      els.subtitle.textContent = `${state.piece.title_he} · גרסה ${state.piece.revision} · ${state.piece.note_count} תווים ב־${state.piece.bar_count} תיבות`;
      const clefHe = state.piece.clef === "treble" ? "מפתח סול" : "מפתח פה";
      const handHe = state.piece.hand === "right" ? "יד ימין" : "יד שמאל";
      els.staffMetaChip.textContent = `${state.piece.meter[0]}/${state.piece.meter[1]} · ${clefHe} · ${handHe} · ${state.piece.tempo_bpm} BPM`;
      els.pieceSource.textContent = state.piece.source;
      els.pieceLicense.textContent = state.piece.license;

      updateEffectiveBpmDisplay();
      renderPhraseButtons();
      renderVirtualKeyboard();
      renderStaff();
    } catch (err) {
      els.subtitle.textContent = `שגיאה בטעינת היצירה: ${String(err)}`;
    }
  }

  init();
})();
