(() => {
  "use strict";

  const VF = window.Vex?.Flow || window.VexFlow;

  // ---------------------------------------------------------------------------
  // State (all musical data derives strictly from PieceV1 loaded via /api/pieces)
  // ---------------------------------------------------------------------------
  const state = {
    piece: null,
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
    noteVisualMap: new Map(), // event_index -> { x, y, pitch, event, group }
  };

  // Web Audio scheduling state
  let audioCtx = null;
  let activeAudioNodes = [];
  let playbackRafId = null;
  let playbackSchedule = [];
  let playbackStartCtxTime = 0;
  let playbackEndCtxTime = 0;
  let syncDriftsMs = [];

  // DOM references
  const els = {
    subtitle: document.getElementById("piece-subtitle"),
    statusLive: document.getElementById("status-live"),
    btnPlayToggle: document.getElementById("btn-play-toggle"),
    btnPlayLabel: document.getElementById("btn-play-label"),
    btnPlaySlow: document.getElementById("btn-play-slow"),
    btnStop: document.getElementById("btn-stop"),
    speedSelect: document.getElementById("speed-select"),
    btnMetronome: document.getElementById("btn-metronome"),
    btnHebrewNames: document.getElementById("btn-hebrew-names"),
    btnFingering: document.getElementById("btn-fingering"),
    zoomSelect: document.getElementById("zoom-select"),
    btnHighContrast: document.getElementById("btn-high-contrast"),
    btnReducedMotion: document.getElementById("btn-reduced-motion"),
    btnPrevPhrase: document.getElementById("btn-prev-phrase"),
    btnNextPhrase: document.getElementById("btn-next-phrase"),
    phraseButtons: document.getElementById("phrase-buttons"),
    playbackStateText: document.getElementById("playback-state-text"),
    activeNoteText: document.getElementById("active-note-text"),
    activeBarText: document.getElementById("active-bar-text"),
    effectiveBpmText: document.getElementById("effective-bpm-text"),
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
        title_he: `כל המנגינה (${state.piece.bar_count} תיבות)`,
        start_beat: 0,
        end_beat: state.piece.total_beats,
        start_bar: 1,
        end_bar: state.piece.bar_count,
      },
    ];
    for (const phrase of state.piece.phrases) {
      options.push(phrase);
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

  function updateToggleVisual(button, pressed) {
    button.setAttribute("aria-pressed", String(pressed));
    const dot = button.querySelector(".toggle-dot");
    if (dot) {
      dot.textContent = pressed ? "●" : "○";
    }
  }

  function updateEffectiveBpmDisplay() {
    if (!state.piece) return;
    const eff = Math.round(state.piece.tempo_bpm * state.speed);
    els.effectiveBpmText.textContent = `${eff} BPM (${Math.round(state.speed * 100)}%)`;
  }

  // ---------------------------------------------------------------------------
  // Web Audio Organ/Piano Synthesizer (tempo-scalable, pitch-invariant, clean stop)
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
    gain.gain.linearRampToValueAtTime(isDownbeat ? 0.16 : 0.1, startTime + 0.004);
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
        // Node may already have finished cleanly.
      }
    }
    activeAudioNodes = [];
  }

  async function previewSingleNote(pitch, labelText, eventIndex = null) {
    await ensureAudioContext();
    const now = audioCtx.currentTime + 0.01;
    scheduleOrganNote(audioCtx, pitch, now, 0.45, 0.26);
    setActiveVisual(eventIndex, pitch, labelText);
    window.setTimeout(() => {
      if (!state.isPlaying && state.activePitch === pitch) {
        clearActiveVisual();
      }
    }, 450);
  }

  // ---------------------------------------------------------------------------
  // Virtual Keyboard (C4..C5, strictly LTR, non-color-only active markers)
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
      heSpan.textContent = state.showHebrewNames ? key.he : (key.middleC ? "דו" : "");

      const subSpan = document.createElement("span");
      subSpan.className = "key-sub-label";
      subSpan.textContent = state.showHebrewNames ? key.spelling : "";

      btn.append(activeBadge, heSpan, subSpan);
      btn.addEventListener("click", () => {
        if (state.isPlaying) {
          stopDemo();
        }
        const desc = `${key.he} (${key.spelling}${key.middleC ? " · דו מרכזי" : ""})`;
        previewSingleNote(key.midi, desc, null);
      });
      els.virtualKeyboard.appendChild(btn);
    }
    if (state.activePitch !== null) {
      highlightKeyboardPitch(state.activePitch);
    }
  }

  function highlightKeyboardPitch(pitch) {
    const keys = els.virtualKeyboard.querySelectorAll(".piano-key");
    keys.forEach((el) => {
      const isMatch = Number(el.dataset.midi) === pitch;
      el.classList.toggle("is-active", isMatch);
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

    // VexFlow default staff line spacing is 10 logical units.
    // Multiplying by BASE_SCALE=1.4 yields 14 CSS px at 100% zoom and 28 CSS px at 200% zoom.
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
    // NOTE: VexFlow's context.scale(totalScale, totalScale) sets the SVG viewBox
    // to logical units (width/totalScale x height/totalScale), so overlay & underlay
    // elements MUST be drawn in VexFlow's logical coordinate space with NO extra scale().
    const underlayGroup = document.createElementNS(svgNS, "g");
    underlayGroup.setAttribute("id", "staff-underlay-layer");
    if (svgEl) {
      svgEl.insertBefore(underlayGroup, svgEl.firstChild);
    }

    const overlayGroup = document.createElementNS(svgNS, "g");
    overlayGroup.setAttribute("id", "staff-overlay-layer");

    bars.forEach((bar, barIdx) => {
      const row = Math.floor(barIdx / barsPerRow);
      const col = barIdx % barsPerRow;
      const x = padX + (col === 0 ? 0 : firstBarLogicalW + (col - 1) * regularBarLogicalW);
      const y = 34 + row * rowLogicalH;
      const width = col === 0 ? firstBarLogicalW : regularBarLogicalW;

      const inScope =
        bar.start_beat >= scope.start_beat - 1e-6 &&
        bar.end_beat <= scope.end_beat + 1e-6;

      // Bar highlight frame when viewing a specific phrase (scaled identically to VexFlow)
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

      // Bar number label above bar start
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

        if (ev.kind === "note" && state.showFingering && ev.fingering) {
          const fing = new VF.Annotation(String(ev.fingering))
            .setFont("Segoe UI", 10, "bold")
            .setVerticalJustification(VF.Annotation.VerticalJustify.TOP);
          staveNote.addModifier(fing, 0);
        }

        if (ev.kind === "note" && state.showHebrewNames) {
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

      // Register exact visual coordinates for active-note synchronization & click preview
      for (const { ev, staveNote } of tickables) {
        const noteX = staveNote.getAbsoluteX();
        const ys = typeof staveNote.getYs === "function" ? staveNote.getYs() : [y + 40];
        const noteY = Array.isArray(ys) && ys.length ? ys[0] : y + 40;
        const attrs = staveNote.getAttribute ? staveNote.getAttribute("el") : null;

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
          element: attrs,
        });
      }
    });

    // Active note non-color-only indicator (thick ring + top arrow marker)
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
    highlightKeyboardPitch(pitch);
    els.activeNoteText.textContent = labelText || "—";
    if (barInfoText !== null) {
      els.activeBarText.textContent = barInfoText;
    }
  }

  function clearActiveVisual() {
    state.activeEventIndex = null;
    state.activePitch = null;
    updateStaffMarker(null);
    highlightKeyboardPitch(null);
    els.activeNoteText.textContent = "—";
    els.activeBarText.textContent = "—";
  }

  // ---------------------------------------------------------------------------
  // Demo Playback Orchestration (Single Timeline for Audio + Staff + Keyboard)
  // ---------------------------------------------------------------------------
  async function startDemo(speedOverride = null) {
    if (!state.piece) return;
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

    playbackStartCtxTime = baseCtxTime;
    const totalScopeBeats = scope.end_beat - scope.start_beat;
    playbackEndCtxTime = baseCtxTime + totalScopeBeats * secondsPerBeat;
    playbackSchedule = [];
    syncDriftsMs = [];

    // Schedule optional metronome clicks on the exact same beat clock
    if (state.metronomeEnabled) {
      const beatCount = Math.round(totalScopeBeats);
      for (let b = 0; b < beatCount; b += 1) {
        const beatTime = baseCtxTime + b * secondsPerBeat;
        const isDownbeat = (Math.round(scope.start_beat) + b) % state.piece.meter[0] === 0;
        scheduleMetronomeClick(audioCtx, beatTime, isDownbeat);
      }
    }

    // Schedule notes strictly from PieceV1 beat positions
    for (const ev of events) {
      const relStartSec = (ev.onset_beats - scope.start_beat) * secondsPerBeat;
      const durSec = ev.duration_beats * secondsPerBeat;
      const startCtx = baseCtxTime + relStartSec;
      const endCtx = startCtx + durSec;

      if (ev.kind === "note") {
        scheduleOrganNote(audioCtx, ev.pitch, startCtx, durSec * 0.94);
      }
      playbackSchedule.push({
        ev,
        startCtx,
        endCtx,
        loggedSync: false,
      });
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
  // Phrase Selection & UI Wiring
  // ---------------------------------------------------------------------------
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
    const options = getScopeOptions();
    if (!options.length) return;
    const clamped = Math.max(0, Math.min(options.length - 1, nextIndex));
    if (clamped === state.selectedPhraseIndex) return;
    stopDemo();
    state.selectedPhraseIndex = clamped;
    renderPhraseButtons();
    renderStaff();
    announce(`נבחר מקטע: ${options[clamped].title_he}`);
  }

  function bindEvents() {
    els.btnPlayToggle.addEventListener("click", () => {
      if (state.isPlaying) {
        stopDemo();
      } else {
        startDemo();
      }
    });

    els.btnPlaySlow.addEventListener("click", () => {
      startDemo(0.6);
    });

    els.btnStop.addEventListener("click", () => stopDemo());

    els.speedSelect.addEventListener("change", () => {
      state.speed = Number(els.speedSelect.value) || 1.0;
      updateEffectiveBpmDisplay();
      if (state.isPlaying) {
        startDemo();
      }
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
      announce(state.showHebrewNames ? "שמות תווים בעברית מוצגים" : "שמות תווים בעברית מוסתרים");
    });

    els.btnFingering.addEventListener("click", () => {
      state.showFingering = !state.showFingering;
      updateToggleVisual(els.btnFingering, state.showFingering);
      renderStaff();
      announce(state.showFingering ? "מספרי אצבוע מוצגים" : "מספרי אצבוע מוסתרים");
    });

    els.zoomSelect.addEventListener("change", () => {
      state.zoom = Number(els.zoomSelect.value) || 1.0;
      renderStaff();
      announce(`הגדלת חמשה שונתה ל־${Math.round(state.zoom * 100)} אחוז`);
    });

    els.btnHighContrast.addEventListener("click", () => {
      state.highContrast = !state.highContrast;
      document.documentElement.dataset.highContrast = String(state.highContrast);
      updateToggleVisual(els.btnHighContrast, state.highContrast);
      announce(state.highContrast ? "מצב ניגודיות גבוהה הופעל" : "מצב ניגודיות רגילה");
    });

    els.btnReducedMotion.addEventListener("click", () => {
      state.reducedMotion = !state.reducedMotion;
      document.documentElement.dataset.reducedMotion = String(state.reducedMotion);
      updateToggleVisual(els.btnReducedMotion, state.reducedMotion);
      announce(state.reducedMotion ? "אנימציות הופחתו" : "אנימציות רגילות");
    });

    els.btnPrevPhrase.addEventListener("click", () => selectPhraseIndex(state.selectedPhraseIndex - 1));
    els.btnNextPhrase.addEventListener("click", () => selectPhraseIndex(state.selectedPhraseIndex + 1));

    // Keyboard shortcuts per V1.3:
    // Space: play/stop demo (unless inside text input/select/other button)
    // ArrowRight / PageDown: next phrase (independent of RTL!)
    // ArrowLeft / PageUp: previous phrase (independent of RTL!)
    // Escape: stop demo immediately
    document.addEventListener("keydown", (event) => {
      const target = event.target;
      const tag = target && target.tagName ? target.tagName.toUpperCase() : "";
      const isEditable =
        tag === "INPUT" ||
        tag === "TEXTAREA" ||
        tag === "SELECT" ||
        Boolean(target && target.isContentEditable);

      if (event.key === "Escape") {
        if (state.isPlaying) {
          event.preventDefault();
          stopDemo();
        }
        return;
      }

      if (isEditable) return;

      if (event.code === "Space" || event.key === " ") {
        // Let focused native buttons/links handle Space naturally without double-triggering
        if (tag === "BUTTON" || tag === "A") return;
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

    window.addEventListener("beforeunload", () => stopDemo());
  }

  // ---------------------------------------------------------------------------
  // Bootstrap
  // ---------------------------------------------------------------------------
  async function init() {
    document.documentElement.dataset.reducedMotion = String(state.reducedMotion);
    updateToggleVisual(els.btnReducedMotion, state.reducedMotion);
    bindEvents();

    try {
      const listResp = await fetch("/api/pieces", { cache: "no-store" });
      const listData = await listResp.json();
      const firstPieceSummary = listData?.pieces?.[0];
      if (!firstPieceSummary) {
        els.subtitle.textContent = "לא נמצאו יצירות תקינות בספריית התוכן.";
        return;
      }

      const detailResp = await fetch(`/api/pieces/${encodeURIComponent(firstPieceSummary.id)}`, {
        cache: "no-store",
      });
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
