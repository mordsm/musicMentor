(() => {
  "use strict";

  const VF = window.Vex?.Flow || window.VexFlow;

  const MODE_LABELS = {
    demo: "הדגמה",
    free_practice: "תרגול חופשי",
    wait_for_note: "לימוד",
    rhythm_practice: "תרגול קצב (מטרונום)",
    independent_test: "מבחן עצמאי",
    retention_check: "מבחן שימור",
    summary: "סיכום",
  };

  const EXTRA_MODES = new Set(["free_practice", "rhythm_practice", "retention_check"]);

  const STAGE_LABELS_HE = {
    exposed: "○ נחשף",
    practicing: "◐ מתרגל",
    mastered: "● שולט",
    retained: "★ שימר",
  };

  const MIDI_HEBREW_NAMES = [
    "דו", "דו דיאז", "רה", "רה דיאז", "מי", "פה",
    "פה דיאז", "סול", "סול דיאז", "לה", "לה דיאז", "סי",
  ];

  const MIDI_ENGLISH_NAMES = [
    "C", "C sharp", "D", "D sharp", "E", "F",
    "F sharp", "G", "G sharp", "A", "A sharp", "B",
  ];

  // ---------------------------------------------------------------------------
  // State (all content derives strictly from PieceV1; profiles isolated in SQLite)
  // ---------------------------------------------------------------------------
  const state = {
    lessonBundle: null,
    piecesMap: {},
    piece: null,
    profilesList: [],
    activeProfileId: window.localStorage.getItem("music_mentor_active_profile") || "learner_1",
    activeProfile: null,
    currentStepId: "step_single_note",
    mode: "wait_for_note",
    lastPlayMode: "wait_for_note",
    selectedPhraseIndex: 0,
    speed: 1.0,
    metronomeEnabled: false,
    theme: window.localStorage.getItem("music_mentor_theme_v2") || "light",
    showHebrewNames: true,
    showFingering: true,
    keyboardHighlightMode: window.localStorage.getItem("music_mentor_kbd_highlight_mode") === "current" ? "current" : "upcoming",
    zoom: 1.0,
    highContrast: false,
    reducedMotion: window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    isPlaying: false,
    activeEventIndex: null,
    activePitch: null,
    activeFinger: null,
    targetPitch: null,
    targetFinger: null,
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
    waitMistakes: [],
    lastWaitMatched: null,
    lastMistakeEventIndices: new Set(),
    waitStreak: 0,
    recordedNotes: [],
    activeHeldPitches: new Map(),
    hintsUsed: 0,
    priorDemoUsedForRetention: false,
    disconnectedMidAttempt: false,
    lastAttemptId: null,
    lastSummary: null,
    lastVisualFlashByPitch: new Map(),
    // Soft daily session timer (10-20 min guidance)
    sessionSeconds: 0,
    sessionTimerPaused: false,
    // Diagnosis modal state
    diagOpen: false,
    diagTaskIndex: 0,
    diagStartPerfS: 0,
    diagCapturedByTask: {},
    // Interactive English Guide Mode & Private Lesson (Emma)
    explainMode: false,
    explainVoiceEnabled: true,
    explainHoveredEl: null,
    coachVoiceEnabled: true,
    preferredVoiceName: window.localStorage.getItem("music_mentor_voice") || "",
    noteConsecutiveWrong: 0,
    privateLessonActive: false,
    privateLessonState: null,
    // Keyboard 3-mode display (guide / feedback / hidden) & 3-color live flash
    keyboardDisplayMode: window.localStorage.getItem("music_mentor_kbd_display_mode") || "guide",
    correctFlashPitch: null,
    // Focused vs Full sheet notation view
    staffViewMode: window.localStorage.getItem("music_mentor_staff_view_mode") || "focused",
    // Learning style persona (playful / songs / structured) & musical room backdrop
    learningStyle: window.localStorage.getItem("music_mentor_learning_style") || "",
    bgRoomPref: window.localStorage.getItem("music_mentor_bg_room") || "auto",
    dailyGoalCelebrated: false,
    // Behavioral intelligence (improvement, transitions, pace, silent hesitation)
    lastScopeAccuracy: {},
    transitionTroubleCounts: {},
    lastMatchedPitch: null,
    lastWaitNotePerfMs: 0,
    manualHesitationNotedForCursor: -1,
  };

  let correctFlashTimer = null;

  let demoCompletionResolver = null;
  let teacherAudio = null;
  let hesitationIntervalId = null;

  const STEP_COACH_INTROS = {
    step_single_note: "Step 1: Single notes.",
    step_short_seq: "Step 2: Short four-note opening motif.",
    step_phrase_1: "Step 3: Phrase 1, measures 1 and 2.",
    step_phrase_2: "Step 4: Phrase 2, measures 3 and 4.",
    step_phrase_3: "Step 5: Phrase 3, measures 5 and 6.",
    step_phrase_4: "Step 6: Phrase 4, measures 7 and 8.",
    step_full_no_tempo: "Step 7: The full melody at your own pace.",
    step_full_with_tempo: "Step 8: The full melody with the metronome.",
  };

  let coachAutoTimer = null;
  let coachSpeakTimer = null;

  const STEP_ENGLISH_EXPLAINS = {
    step_single_note: "Step 1 of 8 — Single Notes: Meet Middle C, D, E, and G in Treble clef one note at a time with zero time pressure.",
    step_short_seq: "Step 2 of 8 — Short 4-Note Motif: Practice the opening four-note pattern E, D, C, D smoothly.",
    step_phrase_1: "Step 3 of 8 — Phrase 1 (Measures 1 to 2): Learn the first phrase of Mary Had a Little Lamb.",
    step_phrase_2: "Step 4 of 8 — Phrase 2 (Measures 3 to 4): Add G4 and master the D to E to G transition.",
    step_phrase_3: "Step 5 of 8 — Phrase 3 (Measures 5 to 6): Repeat the opening motif with four steady E4 quarter notes.",
    step_phrase_4: "Step 6 of 8 — Phrase 4 (Measures 7 to 8): Finish the melody cleanly and hold the final Middle C whole note.",
    step_full_no_tempo: "Step 7 of 8 — Full Melody (No Tempo Pressure): Play all 8 measures end-to-end and pass two clean independent runs.",
    step_full_with_tempo: "Step 8 of 8 — Full Melody with Metronome: Play the complete song in steady rhythm after a 4-beat count-in.",
  };

  let stepNavSeq = 0;
  let attemptEvalSeq = 0;
  let lastStepClickMs = 0;
  let learningModeSticky = true; // Stay in לימוד across steps once active!
  let explainSpeakTimer = null;
  let lastSpokenExplainText = "";

  let audioCtx = null;
  let activeAudioNodes = [];
  let playbackRafId = null;
  let countInTimers = [];
  let playbackSchedule = [];
  let playbackStartCtxTime = 0;
  let playbackEndCtxTime = 0;
  let syncDriftsMs = [];
  let midiEventSource = null;
  let diagCountdownInterval = null;

  const els = {
    // Top bar & drawers
    topbarProfileName: document.getElementById("topbar-profile-name"),
    btnOpenProfile: document.getElementById("btn-open-profile"),
    btnOpenSettings: document.getElementById("btn-open-settings"),
    btnExplainMode: document.getElementById("btn-explain-mode"),
    explainHud: document.getElementById("explain-hud"),
    explainHudTitle: document.getElementById("explain-hud-title"),
    explainHudBody: document.getElementById("explain-hud-body"),
    btnExplainVoice: document.getElementById("btn-explain-voice"),
    btnExplainClose: document.getElementById("btn-explain-close"),
    profileDrawer: document.getElementById("profile-drawer"),
    btnCloseProfile: document.getElementById("btn-close-profile"),
    settingsDrawer: document.getElementById("settings-drawer"),
    btnCloseSettings: document.getElementById("btn-close-settings"),
    settingsMidiStatus: document.getElementById("settings-midi-status"),
    profileRetentionCard: document.getElementById("profile-retention-card"),
    btnOpenDiagnosisProfile: document.getElementById("btn-open-diagnosis-profile"),
    // Lesson strip
    subtitle: document.getElementById("piece-subtitle"),
    pieceCatalogSelect: document.getElementById("piece-catalog-select"),
    stepCounterText: document.getElementById("step-counter-text"),
    activePhraseChip: document.getElementById("active-phrase-chip"),
    statusLive: document.getElementById("status-live"),
    sessionTimerText: document.getElementById("session-timer-text"),
    btnTimerToggle: document.getElementById("btn-timer-toggle"),
    lessonStepsBar: document.getElementById("lesson-steps-bar"),
    // Profile drawer fields
    profileButtons: document.getElementById("profile-buttons"),
    profileRenameInput: document.getElementById("profile-rename-input"),
    btnProfileRename: document.getElementById("btn-profile-rename"),
    btnProfileExport: document.getElementById("btn-profile-export"),
    btnProfileReset: document.getElementById("btn-profile-reset"),
    retentionDueBanner: document.getElementById("retention-due-banner"),
    btnStartRetentionBanner: document.getElementById("btn-start-retention-banner"),
    profDiagnosisStatus: document.getElementById("prof-diagnosis-status"),
    profKnownNotes: document.getElementById("prof-known-notes"),
    profSkillsSummary: document.getElementById("prof-skills-summary"),
    profAttemptsSummary: document.getElementById("prof-attempts-summary"),
    profTeacherNextGoal: document.getElementById("prof-teacher-next-goal"),
    profTeacherErrors: document.getElementById("prof-teacher-errors"),
    profTeacherInterventions: document.getElementById("prof-teacher-interventions"),
    teacherNameInput: document.getElementById("teacher-name-input"),
    btnSaveTeacherName: document.getElementById("btn-save-teacher-name"),
    currentStepGoal: document.getElementById("current-step-goal"),
    // Modes, Popovers & Actions
    btnMoreModes: document.getElementById("btn-more-modes"),
    moreModesPopover: document.getElementById("more-modes-popover"),
    btnOpenDiagnosis: document.getElementById("btn-open-diagnosis"),
    btnMoreOptions: document.getElementById("btn-more-options"),
    moreOptionsPopover: document.getElementById("more-options-popover"),
    btnStepPrev: document.getElementById("btn-step-prev"),
    btnStepNext: document.getElementById("btn-step-next"),
    midiDeviceSelect: document.getElementById("midi-device-select"),
    midiChannelSelect: document.getElementById("midi-channel-select"),
    btnMidiRefresh: document.getElementById("btn-midi-refresh"),
    btnMidiConnect: document.getElementById("btn-midi-connect"),
    btnMidiDisconnect: document.getElementById("btn-midi-disconnect"),
    midiStatusPill: document.getElementById("midi-status-pill"),
    midiLiveLog: document.getElementById("midi-live-log"),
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
    btnCoachVoice: document.getElementById("btn-coach-voice"),
    btnCoachSkip: document.getElementById("btn-coach-skip"),
    // Private Lesson (Emma) UI
    emmaStudioCard: document.getElementById("emma-studio-card"),
    emmaMoodBadge: document.getElementById("emma-mood-badge"),
    emmaStylePicker: document.getElementById("emma-style-picker"),
    emmaProactiveChips: document.getElementById("emma-proactive-chips"),
    emmaProactiveQuestion: document.getElementById("emma-proactive-question"),
    btnProactiveYes: document.getElementById("btn-proactive-yes"),
    btnProactiveNo: document.getElementById("btn-proactive-no"),
    measureProgressPill: document.getElementById("measure-progress-pill"),
    journeyMilestonePill: document.getElementById("journey-milestone-pill"),
    keyboardStage: document.getElementById("keyboard-stage"),
    keyboardViewport: document.getElementById("keyboard-viewport"),
    keyboardHiddenBar: document.getElementById("keyboard-hidden-bar"),
    btnShowKeyboardAgain: document.getElementById("btn-show-keyboard-again"),
    btnPopoverOpenMidi: document.getElementById("btn-popover-open-midi"),
    btnPopoverOpenSettings: document.getElementById("btn-popover-open-settings"),
    confettiLayer: document.getElementById("confetti-layer"),
    btnPauseLabel: document.getElementById("btn-pause-label"),
    btnPrivateLesson: document.getElementById("btn-private-lesson"),
    btnPrivateLessonLabel: document.getElementById("btn-private-lesson-label"),
    privateLessonBar: document.getElementById("private-lesson-bar"),
    plTeacherName: document.getElementById("pl-teacher-name"),
    plTurnPill: document.getElementById("pl-turn-pill"),
    plHintPill: document.getElementById("pl-hint-pill"),
    plCaption: document.getElementById("pl-caption"),
    plReviewActions: document.getElementById("pl-review-actions"),
    btnPlRepeat: document.getElementById("btn-pl-repeat"),
    btnPlSlower: document.getElementById("btn-pl-slower"),
    btnPlExplain: document.getElementById("btn-pl-explain"),
    btnPlFinger: document.getElementById("btn-pl-finger"),
    btnPlChallenge: document.getElementById("btn-pl-challenge"),
    btnPlPulse: document.getElementById("btn-pl-pulse"),
    btnPlVoice: document.getElementById("btn-pl-voice"),
    btnPlPause: document.getElementById("btn-pl-pause"),
    btnPlSkip: document.getElementById("btn-pl-skip"),
    btnPlStop: document.getElementById("btn-pl-stop"),
    btnPlContinueGuided: document.getElementById("btn-pl-continue-guided"),
    btnPlStartIndep: document.getElementById("btn-pl-start-indep"),
    btnPlFinishIndep: document.getElementById("btn-pl-finish-indep"),
    btnPlNextUnit: document.getElementById("btn-pl-next-unit"),
    hintGroup: document.getElementById("hint-group"),
    btnHintPopover: document.getElementById("btn-hint-popover"),
    hintsPopover: document.getElementById("hints-popover"),
    hintCounterBadge: document.getElementById("hint-counter-badge"),
    btnHebrewNames: document.getElementById("btn-hebrew-names"),
    btnFingering: document.getElementById("btn-fingering"),
    themeSelect: document.getElementById("theme-select"),
    learningStyleSelect: document.getElementById("learning-style-select"),
    bgRoomSelect: document.getElementById("bg-room-select"),
    dailyGoalBadge: document.getElementById("daily-goal-badge"),
    voiceSelect: document.getElementById("voice-select"),
    zoomSelect: document.getElementById("zoom-select"),
    btnHighContrast: document.getElementById("btn-high-contrast"),
    btnReducedMotion: document.getElementById("btn-reduced-motion"),
    btnPrevPhrase: document.getElementById("btn-prev-phrase"),
    btnNextPhrase: document.getElementById("btn-next-phrase"),
    phraseButtons: document.getElementById("phrase-buttons"),
    // Center teaching stage
    stagePlayView: document.getElementById("stage-play-view"),
    stageSummaryView: document.getElementById("stage-summary-view"),
    teacherPrompt: document.getElementById("teacher-prompt"),
    teacherPromptMain: document.getElementById("teacher-prompt-main"),
    teacherPromptSub: document.getElementById("teacher-prompt-sub"),
    demoProgressWrap: document.getElementById("demo-progress-wrap"),
    demoProgressFill: document.getElementById("demo-progress-fill"),
    staffMetaChip: document.getElementById("staff-meta-chip"),
    staffPhrasePills: document.getElementById("staff-phrase-pills"),
    staffClickTip: document.getElementById("staff-click-tip"),
    staffViewport: document.getElementById("staff-viewport"),
    staffCanvas: document.getElementById("staff-canvas"),
    virtualKeyboard: document.getElementById("virtual-keyboard"),
    // Inline feedback
    feedbackBanner: document.getElementById("feedback-banner"),
    feedbackHeadline: document.getElementById("feedback-headline"),
    feedbackAction: document.getElementById("feedback-action"),
    feedbackPair: document.getElementById("feedback-pair"),
    feedbackExpected: document.getElementById("feedback-expected"),
    feedbackPlayed: document.getElementById("feedback-played"),
    streakChip: document.getElementById("streak-chip"),
    // Summary view
    summaryScopeLabel: document.getElementById("summary-scope-label"),
    summaryHeadline: document.getElementById("summary-headline"),
    summaryStatusBadge: document.getElementById("summary-status-badge"),
    summaryAccuracy: document.getElementById("summary-accuracy"),
    summaryRhythmBox: document.getElementById("summary-rhythm-box"),
    summaryRhythm: document.getElementById("summary-rhythm"),
    summaryHintsOverlap: document.getElementById("summary-hints-overlap"),
    summaryRecommendation: document.getElementById("summary-recommendation"),
    enjoymentRow: document.getElementById("enjoyment-row"),
    enjoymentSavedMsg: document.getElementById("enjoyment-saved-msg"),
    btnSummaryRepeat: document.getElementById("btn-summary-repeat"),
    btnSummarySlow: document.getElementById("btn-summary-slow"),
    btnSummaryNext: document.getElementById("btn-summary-next"),
    // Bottom metrics & compatibility spans
    metricAccuracy: document.getElementById("metric-accuracy"),
    metricProgress: document.getElementById("metric-progress"),
    effectiveBpmText: document.getElementById("effective-bpm-text"),
    metricRhythmWrap: document.getElementById("metric-rhythm-wrap"),
    metricRhythm: document.getElementById("metric-rhythm"),
    metricBlockWrap: document.getElementById("metric-block-wrap"),
    metricBlockStatus: document.getElementById("metric-block-status"),
    modeIndicatorChip: document.getElementById("mode-indicator-chip"),
    playbackStateText: document.getElementById("playback-state-text"),
    activeNoteText: document.getElementById("active-note-text"),
    activeBarText: document.getElementById("active-bar-text"),
    metricHintsOverlap: document.getElementById("metric-hints-overlap"),
    pieceSource: document.getElementById("piece-source"),
    pieceLicense: document.getElementById("piece-license"),
    syllabusNote: document.getElementById("syllabus-note"),
    syncTelemetry: document.getElementById("sync-telemetry"),
    // Dialogs
    diagnosisDialog: document.getElementById("diagnosis-dialog"),
    diagTimer: document.getElementById("diag-timer"),
    diagMidiStatus: document.getElementById("diag-midi-status"),
    diagTaskTitle: document.getElementById("diag-task-title"),
    diagTaskInstruction: document.getElementById("diag-task-instruction"),
    diagCapturedList: document.getElementById("diag-captured-list"),
    btnDiagClear: document.getElementById("btn-diag-clear"),
    btnDiagNext: document.getElementById("btn-diag-next"),
    btnDiagSkip: document.getElementById("btn-diag-skip"),
    btnDiagClose: document.getElementById("btn-diag-close"),
    resetDialog: document.getElementById("reset-dialog"),
    resetDialogText: document.getElementById("reset-dialog-text"),
    btnResetConfirm: document.getElementById("btn-reset-confirm"),
    btnResetCancel: document.getElementById("btn-reset-cancel"),
  };

  // ---------------------------------------------------------------------------
  // Modern Web Guidance: Dialog Light-Dismiss & Popover Fallbacks
  // ---------------------------------------------------------------------------
  function wireDialogLightDismiss(dialogEl, triggerBtn = null, onAfterClose = null) {
    if (!dialogEl) return;
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      dialogEl.addEventListener("click", (event) => {
        if (event.target !== dialogEl) return;
        const rect = dialogEl.getBoundingClientRect();
        const inside =
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width;
        if (!inside) dialogEl.close();
      });
    }
    dialogEl.addEventListener("close", () => {
      if (triggerBtn) triggerBtn.setAttribute("aria-expanded", "false");
      if (typeof onAfterClose === "function") onAfterClose();
    });
  }

  function openSideDrawer(dialogEl, triggerBtn) {
    if (!dialogEl || dialogEl.open) return;
    if (triggerBtn) triggerBtn.setAttribute("aria-expanded", "true");
    dialogEl.showModal();
  }

  const HAS_NATIVE_POPOVER = Object.hasOwn(HTMLElement.prototype, "popover");

  function closePopover(popEl) {
    if (!popEl) return;
    if (HAS_NATIVE_POPOVER) {
      if (popEl.matches(":popover-open")) popEl.hidePopover();
    } else {
      popEl.classList.remove(":popover-open");
    }
  }

  function wirePopoverFallback(triggerBtn, popEl) {
    if (!triggerBtn || !popEl) return;
    if (HAS_NATIVE_POPOVER) {
      popEl.addEventListener("toggle", (ev) => {
        triggerBtn.setAttribute("aria-expanded", String(ev.newState === "open"));
      });
      return;
    }
    triggerBtn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const willOpen = !popEl.classList.contains(":popover-open");
      document.querySelectorAll(".app-popover").forEach((p) => p.classList.remove(":popover-open"));
      if (willOpen) popEl.classList.add(":popover-open");
      triggerBtn.setAttribute("aria-expanded", String(willOpen));
    });
    document.addEventListener("click", (ev) => {
      if (!popEl.contains(ev.target) && ev.target !== triggerBtn) {
        popEl.classList.remove(":popover-open");
        triggerBtn.setAttribute("aria-expanded", "false");
      }
    });
  }

  function isAnyModalOpen() {
    return (
      state.diagOpen ||
      Boolean(els.diagnosisDialog?.open) ||
      Boolean(els.resetDialog?.open) ||
      Boolean(els.profileDrawer?.open) ||
      Boolean(els.settingsDrawer?.open)
    );
  }

  // ---------------------------------------------------------------------------
  // Interactive English Guide Mode (Hover/Focus -> Visual Card + Natural English TTS)
  // ---------------------------------------------------------------------------
  function pickNaturalEnglishVoice() {
    if (!("speechSynthesis" in window)) return null;
    const voices = window.speechSynthesis.getVoices() || [];
    const enVoices = voices.filter((v) => /^en(-|_)/i.test(v.lang || ""));
    if (!enVoices.length) return null;
    if (state.preferredVoiceName) {
      const chosen = enVoices.find((v) => v.name === state.preferredVoiceName);
      if (chosen) return chosen;
    }
    // Prefer warm, gentle, soft female / neural voices over sharp or robotic defaults
    const preferredPatterns = [
      /Microsoft (Ava|Emma|Jenny|Sonia|Aria).*Natural/i,
      /Google UK English Female/i,
      /Natural.*Female/i,
      /Natural.*English/i,
      /Samantha|Moira|Karen|Tessa/i,
      /Google US English/i,
      /Microsoft Zira/i,
      /Female/i,
      /en-GB/i,
      /en-US/i,
    ];
    for (const rx of preferredPatterns) {
      const hit = enVoices.find((v) => rx.test(`${v.name} ${v.lang}`));
      if (hit) return hit;
    }
    return enVoices[0];
  }

  function populateVoiceSelector() {
    if (!els.voiceSelect || !("speechSynthesis" in window)) return;
    const voices = (window.speechSynthesis.getVoices() || []).filter((v) => /^en(-|_)/i.test(v.lang || ""));
    const currentVal = state.preferredVoiceName || "";
    els.voiceSelect.innerHTML = "";
    const autoOpt = document.createElement("option");
    autoOpt.value = "";
    const autoVoice = pickNaturalEnglishVoice();
    autoOpt.textContent = autoVoice
      ? `אוטומטי (רך: ${autoVoice.name})`
      : "אוטומטי (הקול הרך ביותר הזמין)";
    els.voiceSelect.appendChild(autoOpt);
    for (const v of voices) {
      const opt = document.createElement("option");
      opt.value = v.name;
      opt.textContent = `${v.name} (${v.lang})`;
      els.voiceSelect.appendChild(opt);
    }
    els.voiceSelect.value = currentVal;
  }

  function solfegeTextForEnglishTts(text) {
    if (!text) return "";
    return String(text)
      .replace(/\bmiddle Do\b/g, "middle Doh")
      .replace(/\bhigh Do\b/g, "high Doh")
      .replace(/\bDo sharp\b/g, "Doh sharp")
      .replace(/\bRe sharp\b/g, "Ray sharp")
      .replace(/\bFa sharp\b/g, "Fah sharp")
      .replace(/\bLa sharp\b/g, "Lah sharp")
      .replace(/\bDo\b(?!\s+you\b)/g, "Doh")
      .replace(/\bRe\b/g, "Ray")
      .replace(/\bMi\b/g, "Mee")
      .replace(/\bFa\b/g, "Fah")
      .replace(/\bLa\b/g, "Lah")
      .replace(/\bSi\b/g, "See");
  }

  function createSoftEnglishUtterance(text) {
    const utt = new SpeechSynthesisUtterance(solfegeTextForEnglishTts(text));
    utt.lang = "en-US";
    utt.rate = 0.91;   // Calm, unhurried teacher pace
    utt.pitch = 0.96;  // Slightly warmer, softer timbre
    utt.volume = 0.72; // Gentle volume balanced against organ notes
    const voice = pickNaturalEnglishVoice();
    if (voice) {
      utt.voice = voice;
      if (voice.lang) utt.lang = voice.lang;
    }
    return utt;
  }

  let activeExplainUtterance = null;

  function stopExplainSpeech() {
    if (explainSpeakTimer) {
      window.clearTimeout(explainSpeakTimer);
      explainSpeakTimer = null;
    }
    activeExplainUtterance = null;
    if ("speechSynthesis" in window) {
      try {
        if (window.speechSynthesis.speaking || window.speechSynthesis.pending) {
          window.speechSynthesis.cancel();
        }
      } catch (_err) {
        // Ignore
      }
    }
  }

  function speakExplainEnglish(text) {
    if (!state.explainMode || !state.explainVoiceEnabled || state.isPlaying) return;
    if (!("speechSynthesis" in window) || !text) return;
    stopExplainSpeech();
    explainSpeakTimer = window.setTimeout(() => {
      if (!state.explainMode || !state.explainVoiceEnabled || state.isPlaying) return;
      try {
        const synth = window.speechSynthesis;
        const utt = createSoftEnglishUtterance(text);
        activeExplainUtterance = utt;
        utt.onend = () => { if (activeExplainUtterance === utt) activeExplainUtterance = null; };
        utt.onerror = () => { if (activeExplainUtterance === utt) activeExplainUtterance = null; };
        if (typeof synth.resume === "function") synth.resume();
        synth.speak(utt);
      } catch (_err) {
        // Ignore TTS errors cleanly
      }
    }, 260);
  }

  function clearExplainHighlight() {
    if (state.explainHoveredEl) {
      state.explainHoveredEl.removeAttribute("data-explain-highlight");
      state.explainHoveredEl = null;
    }
  }

  function setExplainMode(enabled) {
    state.explainMode = Boolean(enabled);
    document.body.dataset.explainMode = String(state.explainMode);
    if (els.btnExplainMode) els.btnExplainMode.setAttribute("aria-pressed", String(state.explainMode));
    if (els.explainHud) els.explainHud.hidden = !state.explainMode;
    clearExplainHighlight();
    lastSpokenExplainText = "";

    if (!state.explainMode) {
      stopExplainSpeech();
      announce("מצב הסבר כובה");
      return;
    }

    if (els.explainHudTitle) els.explainHudTitle.textContent = "Guide Mode Active (English)";
    const intro = "Hover over any button, progress bar, musical staff, or keyboard area to hear and read what it does.";
    if (els.explainHudBody) els.explainHudBody.textContent = intro;
    speakExplainEnglish(intro);
    announce("מצב הסבר באנגלית הופעל");
  }

  function inspectExplainTarget(node) {
    if (!state.explainMode || !(node instanceof Element)) return;
    if (els.explainHud && els.explainHud.contains(node)) return;
    const target = node.closest("[data-explain]");
    if (!target) return;
    if (state.explainHoveredEl === target) return;

    clearExplainHighlight();
    state.explainHoveredEl = target;
    target.setAttribute("data-explain-highlight", "true");

    const title = target.dataset.explainTitle || "Control";
    const body = target.dataset.explain || "";
    if (els.explainHudTitle) els.explainHudTitle.textContent = title;
    if (els.explainHudBody) els.explainHudBody.textContent = body;

    const spoken = `${title}. ${body}`;
    if (spoken !== lastSpokenExplainText) {
      lastSpokenExplainText = spoken;
      speakExplainEnglish(spoken);
    }
  }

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

  function cancelCoachTimers() {
    if (coachAutoTimer) {
      window.clearTimeout(coachAutoTimer);
      coachAutoTimer = null;
    }
    if (coachSpeakTimer) {
      window.clearTimeout(coachSpeakTimer);
      coachSpeakTimer = null;
    }
  }

  let activeCoachUtterance = null;
  let lastCoachCancelTs = 0;

  function speakCoachEnglish(text, { delayMs = 0 } = {}) {
    if (!state.coachVoiceEnabled || state.isPlaying || isBlindEvaluationMode() || state.explainMode) return;
    if (!("speechSynthesis" in window) || !text) return;
    if (coachSpeakTimer) {
      window.clearTimeout(coachSpeakTimer);
      coachSpeakTimer = null;
    }
    const run = () => {
      if (!state.coachVoiceEnabled || state.isPlaying || isBlindEvaluationMode() || state.explainMode) return;
      try {
        const synth = window.speechSynthesis;
        const needsCancel = Boolean(synth.speaking || synth.pending);
        if (needsCancel) {
          synth.cancel();
          lastCoachCancelTs = Date.now();
        }
        const recentlyCancelled = (Date.now() - lastCoachCancelTs) < 90;
        const dispatch = () => {
          if (!state.coachVoiceEnabled || state.isPlaying || isBlindEvaluationMode() || state.explainMode) return;
          try {
            const utt = createSoftEnglishUtterance(text);
            activeCoachUtterance = utt;
            utt.onend = () => { if (activeCoachUtterance === utt) activeCoachUtterance = null; };
            utt.onerror = () => { if (activeCoachUtterance === utt) activeCoachUtterance = null; };
            if (typeof synth.resume === "function") synth.resume();
            synth.speak(utt);
          } catch (_err) {
            // Ignore TTS errors cleanly
          }
        };
        if (needsCancel || recentlyCancelled) {
          coachSpeakTimer = window.setTimeout(dispatch, 65);
        } else {
          dispatch();
        }
      } catch (_err) {
        // Ignore TTS errors cleanly
      }
    };
    if (delayMs > 0) coachSpeakTimer = window.setTimeout(run, delayMs);
    else run();
  }

  const MIDI_SOLFEGE_NAMES = [
    "Do", "Do sharp", "Re", "Re sharp", "Mi", "Fa",
    "Fa sharp", "Sol", "Sol sharp", "La", "La sharp", "Si",
  ];

  function solfegeNameForMidi(midi) {
    if (!Number.isInteger(midi) || midi < 0 || midi > 127) return `MIDI ${midi}`;
    if (midi === 60) return "middle Do";
    if (midi === 72) return "high Do";
    return MIDI_SOLFEGE_NAMES[midi % 12];
  }

  function englishNameForMidi(midi) {
    return solfegeNameForMidi(midi);
  }

  function coachAnnounceStepStart() {
    if (state.mode !== "wait_for_note" || !state.piece) return;
    const scopeNotes = getScopeNotes();
    const first = scopeNotes[0];
    if (!first) return;
    const intro = STEP_COACH_INTROS[state.currentStepId] || "Let's practice this phrase.";
    const fingerPart = first.fingering ? `, with finger ${first.fingering}` : "";
    speakCoachEnglish(`${intro} Start by playing ${solfegeNameForMidi(first.pitch)}${fingerPart}.`, { delayMs: 120 });
  }

  function hebrewNameForMidi(midi) {
    if (!Number.isInteger(midi) || midi < 0 || midi > 127) return `MIDI ${midi}`;
    return `${MIDI_HEBREW_NAMES[midi % 12]} ${Math.floor(midi / 12) - 1}`;
  }

  function formatMmSs(totalSeconds) {
    const mins = Math.floor(totalSeconds / 60);
    const secs = totalSeconds % 60;
    return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }

  function ensureAudioContext() {
    if (!audioCtx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      audioCtx = new AudioCtx();
    }
    if (audioCtx.state === "suspended") return audioCtx.resume();
    return Promise.resolve();
  }

  function getScopeOptions() {
    if (!state.piece) return [];
    const options = [
      {
        id: "__full__",
        phrase_id: null,
        title_he: `כל הקטע (${state.piece.bar_count} ${state.piece.bar_count === 1 ? "תיבה" : "תיבות"})`,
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
    if (!button) return;
    button.setAttribute("aria-pressed", String(pressed));
    const dot = button.querySelector(".toggle-dot");
    if (dot) dot.textContent = pressed ? "●" : "○";
  }

  function updateEffectiveBpmDisplay() {
    if (!state.piece) return;
    const eff = Math.round(state.piece.tempo_bpm * state.speed);
    els.effectiveBpmText.textContent = `${eff} BPM`;
  }

  function isBlindEvaluationMode() {
    return state.mode === "independent_test" || state.mode === "retention_check";
  }

  function isFullMelodyActive() {
    if (state.privateLessonActive) {
      const uid = String(state.privateLessonState?.current_unit_id || "");
      return (
        uid === "step_full_no_tempo" ||
        uid === "step_full_rhythm" ||
        uid.endsWith(":full")
      );
    }
    return (
      state.currentStepId === "step_full_no_tempo" ||
      state.currentStepId === "step_full_rhythm" ||
      getCurrentScope()?.id === "__full__"
    );
  }

  function getDesiredStaffMarkerEventIndex() {
    if (state.privateLessonActive) {
      const pl = state.privateLessonState;
      if (!pl || !pl.active) return null;
      const st = pl.state || "READY";
      if (st === "INDEPENDENT_CHECK") return null;
      const expIdx = pl.expected_event_index;
      if (expIdx === null || expIdx === undefined) return null;
      const isErrorStopped = ["correct_pitch", "highlight_target"].includes(pl.decision?.action || "");
      if (state.keyboardHighlightMode !== "current" || isErrorStopped) {
        return expIdx;
      }
      const gp = pl.guided_progress;
      if (gp && !gp.is_targeted && Number(gp.cursor || 0) > 0) {
        const scopeNotes = getScopeNotes();
        const curNote = scopeNotes[Number(gp.cursor) - 1];
        if (curNote) return curNote.event_index;
      }
      return expIdx;
    }

    if (state.mode === "wait_for_note" && state.practiceActive) {
      const scopeNotes = getScopeNotes();
      if (!scopeNotes.length) return null;
      if (state.keyboardHighlightMode !== "current" || state.noteConsecutiveWrong > 0) {
        return scopeNotes[Math.min(state.waitCursor, scopeNotes.length - 1)]?.event_index ?? null;
      }
      const curIdx = state.waitCursor > 0 ? state.waitCursor - 1 : 0;
      return scopeNotes[Math.min(curIdx, scopeNotes.length - 1)]?.event_index ?? null;
    }

    return null;
  }

  function updateProgressMetric() {
    const total = getScopeNotes().length;
    if (isFullMelodyActive() && (state.practiceActive || state.privateLessonActive)) {
      els.metricProgress.textContent = "בנגינה";
      return;
    }
    if (state.mode === "wait_for_note") {
      els.metricProgress.textContent = `${Math.min(state.waitCursor, total)}/${total}`;
    } else if (state.mode === "demo") {
      els.metricProgress.textContent = total ? `${total} תווים` : "—";
    } else {
      els.metricProgress.textContent = `${state.recordedNotes.length}/${total}`;
    }
  }

  function updateStreakUI() {
    if (state.mode === "wait_for_note" && state.waitStreak >= 2 && !isFullMelodyActive()) {
      els.streakChip.hidden = false;
      els.streakChip.textContent = `✓ ${state.waitStreak} תווים נכונים ברצף`;
    } else {
      els.streakChip.hidden = true;
      els.streakChip.textContent = "";
    }
  }

  function updateTeacherPrompt() {
    if (!state.piece) return;
    els.teacherPrompt.dataset.mode = state.mode;
    const handHe = state.piece.hand === "right" ? "יד ימין" : "יד שמאל";
    const scope = getCurrentScope();
    const scopeNotes = getScopeNotes();

    if (state.mode === "demo") {
      els.teacherPromptMain.textContent = state.isPlaying ? "הקשב למנגינה ועקוב אחרי התווים" : "הקשב למנגינה (מצב הדגמה)";
      els.teacherPromptSub.textContent = `${scope?.title_he || ""} · מהירות ${Math.round(state.speed * 100)}%`;
      state.targetPitch = null;
      state.targetFinger = null;
      return;
    }

    if (state.mode === "wait_for_note") {
      const target = scopeNotes[Math.min(state.waitCursor, Math.max(0, scopeNotes.length - 1))];
      if (target && state.practiceActive) {
        els.teacherPromptMain.textContent = `נגן את התו ${target.hebrew_name} (${target.spelling})`;
        const fingerPart = target.fingering ? `אצבע ${target.fingering} · ` : "";
        els.teacherPromptSub.textContent = isFullMelodyActive()
          ? `${fingerPart}${handHe} · נגן את המנגינה ברצף`
          : `${fingerPart}${handHe} · תו ${state.waitCursor + 1} מתוך ${scopeNotes.length} (ללא לחץ זמן)`;
        state.targetPitch = target.pitch;
        state.targetFinger = target.fingering || null;
      } else {
        els.teacherPromptMain.textContent = "מצב לימוד — המתנה לתו נכון";
        els.teacherPromptSub.textContent = `${handHe} · לחץ ״התחל תרגול״ או נגן את התו הראשון`;
        state.targetPitch = scopeNotes[0]?.pitch ?? null;
        state.targetFinger = scopeNotes[0]?.fingering || null;
      }
      highlightKeyboardPitch(state.activePitch, state.hintKeyPitch);
      return;
    }

    state.targetPitch = null;
    state.targetFinger = null;
    if (state.mode === "free_practice") {
      els.teacherPromptMain.textContent = "תרגול חופשי — נגן בחופשיות";
      els.teacherPromptSub.textContent = `${handHe} · ללא ציונים וללא לחץ זמן`;
    } else if (state.mode === "rhythm_practice") {
      els.teacherPromptMain.textContent = state.countInActive
        ? "ספירה מקדימה במטרונום — התכונן!"
        : state.practiceActive
          ? "נגן את המקטע בקצב המטרונום"
          : "תרגול קצב עם מטרונום";
      els.teacherPromptSub.textContent = `4 פעמות ספירה מקדימה · ${Math.round(state.piece.tempo_bpm * state.speed)} BPM · סף 0.25 פעמה`;
    } else if (state.mode === "independent_test") {
      els.teacherPromptMain.textContent = "נגן את המשפט כולו (מבחן עצמאי)";
      els.teacherPromptSub.textContent = "ללא רמזים במהלך הביצוע · המשוב יוצג בסיום · נדרשים 2 ביצועים של 90% ומעלה";
    } else if (state.mode === "retention_check") {
      els.teacherPromptMain.textContent = "מבחן שימור — נגן מהזיכרון והחמשה";
      els.teacherPromptSub.textContent = "ללא רמזים וללא הדגמה מקדימה · סף שימור 80% ומעלה";
    }
    highlightKeyboardPitch(state.activePitch, state.hintKeyPitch);
  }

  function setFeedback({ tone = "neutral", headline, action = "", expected = null, played = null, showEnjoyment = false }) {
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
    els.enjoymentRow.hidden = !(showEnjoyment && state.lastAttemptId);
    if (showEnjoyment) {
      els.enjoymentSavedMsg.textContent = "";
      document.querySelectorAll(".enjoy-btn").forEach((b) => b.setAttribute("aria-pressed", "false"));
    }
    updateStreakUI();
  }

  function updateHintCounterUI() {
    els.hintCounterBadge.textContent = String(state.hintsUsed);
    const overlaps = state.recordedNotes.filter((n) => n.overlapped).length;
    els.metricHintsOverlap.textContent = `${state.hintsUsed} רמזים · ${overlaps} חפיפות`;
  }

  function renderSummaryView() {
    const s = state.lastSummary;
    if (!s) {
      els.summaryScopeLabel.textContent = "סיכום ביצוע";
      els.summaryHeadline.textContent = "טרם הושלם ניסיון במפגש זה";
      els.summaryStatusBadge.dataset.tone = "neutral";
      els.summaryStatusBadge.textContent = "ממתין לביצוע";
      els.summaryAccuracy.textContent = "—";
      els.summaryRhythmBox.hidden = false;
      els.summaryRhythm.textContent = "— (ללא ציון קצב)";
      els.summaryHintsOverlap.textContent = "0 רמזים · 0 חפיפות";
      els.summaryRecommendation.textContent = "נגן ניסיון במצב לימוד, תרגול קצב או מבחן עצמאי כדי לצפות כאן בניתוח המפורט ובדירוג האישי.";
      els.enjoymentRow.hidden = true;
      return;
    }

    els.summaryScopeLabel.textContent = `${s.stepTitle} · ${s.scopeTitle} · ${MODE_LABELS[s.mode] || s.mode}`;
    els.summaryHeadline.textContent = s.headline;
    els.summaryStatusBadge.dataset.tone = s.tone;
    els.summaryStatusBadge.textContent = s.statusLabel;
    els.summaryAccuracy.textContent = s.accuracyText;
    els.summaryRhythmBox.hidden = !s.rhythmRelevant;
    els.summaryRhythm.textContent = s.rhythmText;
    els.summaryHintsOverlap.textContent = s.hintsOverlapText;
    els.summaryRecommendation.textContent = s.recommendation;
    els.enjoymentRow.hidden = !(s.showEnjoyment && state.lastAttemptId);
  }

  // ---------------------------------------------------------------------------
  // Web Audio Synthesizer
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
    for (const id of countInTimers) window.clearTimeout(id);
    countInTimers = [];
    state.countInActive = false;

    if (!audioCtx) return;
    const now = audioCtx.currentTime;
    for (const handle of activeAudioNodes) {
      try {
        handle.gain.gain.cancelScheduledValues(now);
        handle.gain.gain.setTargetAtTime(0.0001, now, 0.008);
        for (const osc of handle.oscs) osc.stop(now + 0.025);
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
  // Virtual Keyboard (C4..C5, strictly LTR)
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
    const allowNames = state.showHebrewNames && !isBlindEvaluationMode();
    for (const key of KEYBOARD_KEYS) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `piano-key ${key.black ? "black" : "white"}${key.middleC ? " is-middle-c" : ""}`;
      btn.dataset.midi = String(key.midi);
      btn.setAttribute("aria-label", `${key.he} (${key.spelling}${key.middleC ? ", דו מרכזי" : ""})`);
      if (key.black && typeof key.leftPct === "number") btn.style.left = `${key.leftPct}%`;

      const fingerBadge = document.createElement("span");
      fingerBadge.className = "key-finger-badge";
      fingerBadge.setAttribute("aria-hidden", "true");

      const activeBadge = document.createElement("span");
      activeBadge.className = "key-active-badge";
      activeBadge.textContent = "★ רמז";

      const heSpan = document.createElement("span");
      heSpan.className = "key-he-label";
      heSpan.textContent = allowNames ? key.he : (key.middleC ? "דו" : "");

      const subSpan = document.createElement("span");
      subSpan.className = "key-sub-label";
      subSpan.textContent = allowNames ? key.spelling : "";

      btn.append(fingerBadge, activeBadge, heSpan, subSpan);
      btn.dataset.explainTitle = `Key ${key.spelling} (${key.he})`;
      btn.dataset.explain = key.middleC
        ? `Middle C (${key.spelling}) — the central anchor key on the keyboard, marked with a blue dot. Press this key or play C4 on your MIDI organ.`
        : `Musical key ${key.spelling}. Press this key directly with your mouse or play ${key.spelling} on your USB MIDI organ.`;

      let keyPressedActive = false;
      const triggerKeyDown = () => {
        if (keyPressedActive) return;
        keyPressedActive = true;
        stopExplainSpeech();
        if (state.mode === "demo") {
          if (state.isPlaying) stopDemo();
          previewSingleNote(key.midi, `${key.he} (${key.spelling}${key.middleC ? " · דו מרכזי" : ""})`, null);
          return;
        }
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
      };
      const triggerKeyUp = () => {
        if (!keyPressedActive) return;
        keyPressedActive = false;
        if (state.mode !== "demo") {
          handleIncomingNoteOff({
            pitch: key.midi,
            host_monotonic_s: performance.now() / 1000.0,
            duration_s: 0.25,
          });
        }
      };

      // Instant single-touch pointerdown avoids dropped clicks when mouse moves 2px on a key!
      btn.addEventListener("pointerdown", (ev) => {
        if (ev.pointerType === "mouse" && ev.button !== 0) return;
        ev.preventDefault();
        triggerKeyDown();
      });
      btn.addEventListener("pointerup", triggerKeyUp);
      btn.addEventListener("pointercancel", triggerKeyUp);
      btn.addEventListener("pointerleave", triggerKeyUp);
      btn.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          triggerKeyDown();
          window.setTimeout(triggerKeyUp, 220);
        }
      });
      els.virtualKeyboard.appendChild(btn);
    }
    highlightKeyboardPitch(state.activePitch, state.hintKeyPitch);
  }

  function flashKeyboardCorrect(pitch, { repeatedNext = false } = {}) {
    if (typeof pitch !== "number") return;
    if (correctFlashTimer) window.clearTimeout(correctFlashTimer);
    state.correctFlashPitch = pitch;
    highlightKeyboardPitch(state.activePitch, state.hintKeyPitch);
    correctFlashTimer = window.setTimeout(() => {
      correctFlashTimer = null;
      state.correctFlashPitch = null;
      highlightKeyboardPitch(state.activePitch, state.hintKeyPitch);
    }, repeatedNext ? 150 : 340);
  }

  function setKeyboardDisplayMode(mode) {
    const clean = mode === "feedback" || mode === "hidden" ? mode : "guide";
    state.keyboardDisplayMode = clean;
    window.localStorage.setItem("music_mentor_kbd_display_mode", clean);
    if (els.keyboardStage) els.keyboardStage.dataset.kbdDisplay = clean;
    if (els.keyboardViewport) els.keyboardViewport.hidden = clean === "hidden";
    if (els.keyboardHiddenBar) els.keyboardHiddenBar.hidden = clean !== "hidden";
    document.querySelectorAll(".kbd-display-btn").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(btn.dataset.kbdDisplay === clean));
    });
    highlightKeyboardPitch(state.activePitch, state.hintKeyPitch);
  }

  function setStaffViewMode(mode) {
    const clean = mode === "full" ? "full" : "focused";
    state.staffViewMode = clean;
    window.localStorage.setItem("music_mentor_staff_view_mode", clean);
    document.querySelectorAll(".staff-view-btn").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(btn.dataset.staffView === clean));
    });
    renderStaff();
  }

  function highlightKeyboardPitch(activePitch, hintPitch = state.hintKeyPitch) {
    const blind = isBlindEvaluationMode();
    const kbdMode = state.keyboardDisplayMode || "guide";
    if (kbdMode === "hidden") return;
    const isUpcomingMode = state.keyboardHighlightMode !== "current";
    const inGuidedPlay = state.mode === "wait_for_note" || state.privateLessonActive;
    // In "guide" mode: next target key glows orange + finger badge; pressed key lights blue; correct hit flashes green!
    // In "feedback" mode: no upcoming orange target hint — only live blue press & green correct hit!
    const showTarget = kbdMode === "guide" && inGuidedPlay && !blind && isUpcomingMode && state.targetPitch !== null;
    const allowFinger = kbdMode === "guide" && state.showFingering && !blind;

    els.virtualKeyboard.querySelectorAll(".piano-key").forEach((el) => {
      const midi = Number(el.dataset.midi);
      const isCor = !blind && state.correctFlashPitch !== null && midi === state.correctFlashPitch;
      const isAct = !isCor && activePitch !== null && midi === activePitch;
      const isHnt = !isCor && !isAct && !blind && hintPitch !== null && midi === hintPitch;
      const isTgt = !isCor && !isAct && !isHnt && showTarget && midi === state.targetPitch;
      el.classList.toggle("is-correct", isCor);
      el.classList.toggle("is-active", isAct);
      el.classList.toggle("is-hint", isHnt);
      el.classList.toggle("is-target", isTgt);

      let fingerNum = null;
      if (allowFinger) {
        if (isTgt && state.targetFinger) fingerNum = state.targetFinger;
        else if ((isAct || isCor) && state.activeFinger) fingerNum = state.activeFinger;
      }
      el.classList.toggle("has-finger", Boolean(fingerNum));
      const fBadge = el.querySelector(".key-finger-badge");
      if (fBadge) fBadge.textContent = fingerNum ? String(fingerNum) : "";

      const badge = el.querySelector(".key-active-badge");
      if (badge) badge.textContent = isHnt ? "★ רמז" : (isCor ? "✓" : "");
    });
  }

  function setKeyboardHighlightMode(nextMode) {
    state.keyboardHighlightMode = nextMode === "current" ? "current" : "upcoming";
    window.localStorage.setItem("music_mentor_kbd_highlight_mode", state.keyboardHighlightMode);
    document.querySelectorAll(".kbd-mode-btn").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(btn.dataset.kbdMode === state.keyboardHighlightMode));
    });
    renderStaff();
    const desired = getDesiredStaffMarkerEventIndex();
    if (desired !== null) updateStaffMarker(desired);
    highlightKeyboardPitch(state.activePitch, state.hintKeyPitch);
  }

  // ---------------------------------------------------------------------------
  // VexFlow Musical Staff Renderer (14px -> 28px line spacing, LTR, clickable bars)
  // ---------------------------------------------------------------------------
  function findPhraseIndexForBar(bar) {
    const options = getScopeOptions();
    for (let i = 1; i < options.length; i += 1) {
      const opt = options[i];
      if (bar.start_beat >= opt.start_beat - 1e-6 && bar.end_beat <= opt.end_beat + 1e-6) {
        return i;
      }
    }
    return 0;
  }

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
    const allBars = piece.bars;
    const isMobile = window.innerWidth <= 760;

    // Show active phrase cleanly when a specific phrase is selected (or on mobile)
    // so staff stays large, legible, and fits 1366x768 without vertical scrolling!
    let visibleBars = allBars.map((bar, barIdx) => ({ bar, barIdx }));
    if (scope && scope.id !== "__full__") {
      const scoped = visibleBars.filter(
        ({ bar }) => bar.start_beat >= scope.start_beat - 1e-6 && bar.end_beat <= scope.end_beat + 1e-6
      );
      if (scoped.length > 0) visibleBars = scoped;
    } else if (state.staffViewMode === "focused" && piece.phrases.length > 2 && visibleBars.length > 4) {
      // "Focused Play Mode": show current musical phrase + next phrase so learner never loses their place!
      const refIdx = getDesiredStaffMarkerEventIndex();
      const refEvent = refIdx !== null ? piece.events.find((e) => e.event_index === refIdx) : null;
      let activePhraseIdx = 0;
      if (refEvent) {
        const foundIdx = piece.phrases.findIndex(
          (p) => refEvent.onset_beats >= p.start_beat - 1e-6 && refEvent.onset_beats < p.end_beat - 1e-6
        );
        if (foundIdx >= 0) activePhraseIdx = foundIdx;
      }
      const startP = piece.phrases[activePhraseIdx];
      const endP = piece.phrases[Math.min(piece.phrases.length - 1, activePhraseIdx + 1)];
      if (startP && endP) {
        const scoped = visibleBars.filter(
          ({ bar }) => bar.start_beat >= startP.start_beat - 1e-6 && bar.end_beat <= endP.end_beat + 1e-6
        );
        if (scoped.length > 0) visibleBars = scoped;
      }
    } else if (isMobile && piece.phrases.length > 0 && visibleBars.length > 2) {
      const p0 = piece.phrases[0];
      const scoped = visibleBars.filter(
        ({ bar }) => bar.start_beat >= p0.start_beat - 1e-6 && bar.end_beat <= p0.end_beat + 1e-6
      );
      if (scoped.length > 0) visibleBars = scoped;
    }

    const barsPerRow = isMobile ? Math.min(2, Math.max(1, visibleBars.length)) : Math.min(4, Math.max(1, visibleBars.length));
    const rowCount = Math.ceil(visibleBars.length / barsPerRow);

    const padX = 28;
    const firstBarLogicalW = visibleBars.length === 1 ? 340 : visibleBars.length === 2 ? 270 : 236;
    const regularBarLogicalW = visibleBars.length === 2 ? 240 : 196;
    const rowLogicalW = firstBarLogicalW + (barsPerRow - 1) * regularBarLogicalW + padX * 2;
    const rowLogicalH = rowCount === 1 ? 142 : 134;
    const totalLogicalH = rowCount * rowLogicalH + 34;

    const BASE_SCALE = 1.6; // Generous, distance-readable staff line spacing
    const viewportW = els.staffViewport ? els.staffViewport.clientWidth : 1280;
    const availW = Math.max(320, (viewportW > 80 ? viewportW : 1280) - 20);
    // Auto-fit 100% zoom cleanly inside the wide notation card so nothing clips or scrolls horizontally!
    const fitBaseScale = Math.min(BASE_SCALE, Math.max(0.92, availW / rowLogicalW));
    const totalScale = fitBaseScale * state.zoom;

    const svgWidth = Math.round(rowLogicalW * totalScale);
    const svgHeight = Math.round(totalLogicalH * totalScale);

    const renderer = new VF.Renderer(els.staffCanvas, VF.Renderer.Backends.SVG);
    renderer.resize(svgWidth, svgHeight);
    const context = renderer.getContext();
    context.scale(totalScale, totalScale);

    const svgEl = els.staffCanvas.querySelector("svg");
    if (svgEl) {
      svgEl.setAttribute("role", "group");
      svgEl.setAttribute("aria-label", `חמשה מוזיקלית ליצירה ${piece.title_he}, משקל ${piece.meter[0]}/${piece.meter[1]}`);
      svgEl.dataset.lineSpacingPx = String(Number((10 * totalScale).toFixed(2)));
    }

    const svgNS = "http://www.w3.org/2000/svg";
    const underlayGroup = document.createElementNS(svgNS, "g");
    underlayGroup.setAttribute("id", "staff-underlay-layer");
    if (svgEl) svgEl.insertBefore(underlayGroup, svgEl.firstChild);

    const overlayGroup = document.createElementNS(svgNS, "g");
    overlayGroup.setAttribute("id", "staff-overlay-layer");

    const showNamesOnStaff = state.showHebrewNames && !isBlindEvaluationMode();
    const showFingeringOnStaff = state.showFingering && !isBlindEvaluationMode();
    const hasMultiplePhrases = piece.phrases.length > 1;
    const isDarkNotation = state.theme === "dark" || state.highContrast;
    const staffLineColor = state.highContrast ? "#ffffff" : isDarkNotation ? "#78695b" : "#8c7b6b";
    const noteInkColor = state.highContrast ? "#ffffff" : isDarkNotation ? "#faf4eb" : "#2c221b";
    const noteDimColor = isDarkNotation ? "#6b5d50" : "#b5a695";
    const annotColor = state.highContrast ? "#facc15" : isDarkNotation ? "#e6d8c5" : "#5c4b3c";
    const activeAccentColor = state.highContrast ? "#ffea00" : isDarkNotation ? "#14b8a6" : "#0f766e";

    context.setFillStyle(noteInkColor);
    context.setStrokeStyle(staffLineColor);

    const isErrorStopped = Boolean(
      (!state.privateLessonActive && state.noteConsecutiveWrong > 0) ||
      (state.privateLessonActive &&
        ["correct_pitch", "highlight_target"].includes(state.privateLessonState?.decision?.action || ""))
    );
    const isCurrentMode = !isErrorStopped && state.keyboardHighlightMode === "current";
    const markerColor = state.highContrast
      ? "#ffea00"
      : (isErrorStopped ? "#ea580c" : (isCurrentMode ? "#15803d" : (isDarkNotation ? "#2dd4bf" : "#0f766e")));
    const markerPillBg = state.highContrast
      ? "#ffea00"
      : (isErrorStopped ? "#ea580c" : (isCurrentMode ? "#15803d" : "#0f766e"));
    const markerPillInk = state.highContrast ? "#000000" : "#ffffff";
    const markerGlowFill = state.highContrast
      ? "rgba(255, 234, 0, 0.28)"
      : (isErrorStopped ? "rgba(234, 88, 12, 0.22)" : (isCurrentMode ? "rgba(21, 128, 61, 0.20)" : "rgba(15, 118, 110, 0.18)"));
    const targetMarkerIdx = state.isPlaying
      ? state.activeEventIndex
      : getDesiredStaffMarkerEventIndex();

    visibleBars.forEach(({ bar, barIdx }, localIdx) => {
      const row = Math.floor(localIdx / barsPerRow);
      const col = localIdx % barsPerRow;
      const x = padX + (col === 0 ? 0 : firstBarLogicalW + (col - 1) * regularBarLogicalW);
      const y = 34 + row * rowLogicalH;
      const width = col === 0 ? firstBarLogicalW : regularBarLogicalW;

      const inScope =
        !scope ||
        (bar.start_beat >= scope.start_beat - 1e-6 && bar.end_beat <= scope.end_beat + 1e-6);

      // Clickable bar surface (NO outer border stroke — prevents confusion with the 5 staff lines!)
      const barHit = document.createElementNS(svgNS, "rect");
      barHit.setAttribute("x", String(x - 2));
      barHit.setAttribute("y", String(y - 6));
      barHit.setAttribute("width", String(width + 4));
      barHit.setAttribute("height", "104");
      barHit.setAttribute("rx", "8");
      const showBox = scope && scope.id !== "__full__" && inScope;
      barHit.setAttribute("fill", showBox ? (isDarkNotation ? "rgba(37, 99, 235, 0.06)" : "rgba(59, 130, 246, 0.06)") : "transparent");
      barHit.setAttribute("stroke", "none");
      if (hasMultiplePhrases) {
        barHit.setAttribute("class", "staff-bar-clickable");
        barHit.setAttribute("role", "button");
        barHit.setAttribute("aria-label", `בחר משפט עבור תיבה ${barIdx + 1}`);
        barHit.addEventListener("click", () => {
          if (isBlindEvaluationMode() && state.practiceActive) return;
          const targetIdx = findPhraseIndexForBar(bar);
          if (targetIdx === state.selectedPhraseIndex) {
            selectPhraseIndex(0);
          } else {
            selectPhraseIndex(targetIdx);
          }
        });
      }
      underlayGroup.appendChild(barHit);

      const stave = new VF.Stave(x, y, width);
      stave.setStyle({ fillStyle: staffLineColor, strokeStyle: staffLineColor });
      if (col === 0) {
        stave.addClef(piece.clef);
        if (localIdx === 0) stave.addTimeSignature(`${piece.meter[0]}/${piece.meter[1]}`);
      }
      if (barIdx === allBars.length - 1) stave.setEndBarType(VF.Barline.type.END);
      context.setFillStyle(noteInkColor);
      context.setStrokeStyle(staffLineColor);
      stave.setContext(context).draw();

      const barNum = document.createElementNS(svgNS, "text");
      barNum.setAttribute("x", String(x + 4));
      barNum.setAttribute("y", String(y + 12));
      barNum.setAttribute("font-size", "9");
      barNum.setAttribute("font-weight", "700");
      barNum.setAttribute("fill", inScope ? annotColor : noteDimColor);
      barNum.setAttribute("stroke", "none");
      barNum.textContent = `תיבה ${barIdx + 1}`;
      overlayGroup.appendChild(barNum);

      // Track already-completed event indices so played notes turn emerald green (clear progress vs stopped position!)
      const completedEventSet = new Set();
      if (!isBlindEvaluationMode() && !state.isPlaying) {
        const scopeNotesAll = getScopeNotes();
        let doneCount = 0;
        if (state.privateLessonActive && state.privateLessonState?.guided_progress) {
          const gp = state.privateLessonState.guided_progress;
          if (!gp.is_targeted) {
            doneCount = Math.max(0, Number(gp.cursor || 0));
          }
        } else if (state.mode === "wait_for_note" && state.practiceActive) {
          doneCount = Math.max(0, Number(state.waitCursor || 0));
        }
        for (let ci = 0; ci < Math.min(doneCount, scopeNotesAll.length); ci += 1) {
          completedEventSet.add(scopeNotesAll[ci].event_index);
        }
      }
      const completedNoteColor = state.highContrast ? "#4ade80" : isDarkNotation ? "#4ade80" : "#15803d";

      const tickables = bar.events.map((ev) => {
        const staveNote = new VF.StaveNote({
          clef: piece.clef,
          keys: [ev.vexflow_key],
          duration: ev.vexflow_duration,
        });
        if (ev.kind === "note" && ev.vexflow_accidental) {
          staveNote.addModifier(new VF.Accidental(ev.vexflow_accidental), 0);
        }
        const isTargetNow = ev.kind === "note" && targetMarkerIdx !== null && targetMarkerIdx !== undefined && ev.event_index === targetMarkerIdx;
        const isDone = ev.kind === "note" && completedEventSet.has(ev.event_index);
        const color = isTargetNow ? markerColor : (isDone ? completedNoteColor : (inScope ? noteInkColor : noteDimColor));
        staveNote.setStyle({ fillStyle: color, strokeStyle: color });

        if (ev.kind === "note" && showFingeringOnStaff && ev.fingering) {
          const fing = new VF.Annotation(String(ev.fingering))
            .setFont("Segoe UI", 10, "bold")
            .setVerticalJustification(VF.Annotation.VerticalJustify.TOP);
          fing.setStyle({ fillStyle: annotColor, strokeStyle: "none" });
          staveNote.addModifier(fing, 0);
        }
        if (ev.kind === "note" && showNamesOnStaff) {
          const label = ev.is_middle_c ? `${ev.hebrew_name} ★` : ev.hebrew_name;
          const ann = new VF.Annotation(label)
            .setFont("Segoe UI", 9.5, "bold")
            .setVerticalJustification(VF.Annotation.VerticalJustify.BOTTOM);
          ann.setStyle({ fillStyle: annotColor, strokeStyle: "none" });
          staveNote.addModifier(ann, 0);
        }
        return { ev, staveNote };
      });

      const voice = new VF.Voice({ num_beats: piece.meter[0], beat_value: piece.meter[1] }).setStrict(true);
      voice.addTickables(tickables.map((t) => t.staveNote));
      new VF.Formatter().joinVoices([voice]).format([voice], Math.max(85, width - (col === 0 ? 74 : 26)));
      voice.draw(context, stave);

      for (const { ev, staveNote } of tickables) {
        const noteX = staveNote.getAbsoluteX();
        const ys = typeof staveNote.getYs === "function" ? staveNote.getYs() : [y + 40];
        const noteY = Array.isArray(ys) && ys.length ? ys[0] : y + 40;

        if (ev.kind === "note") {
          // Crisp, unmistakable horizontal ledger line across Middle Do (C4 / MIDI 60)
          if (ev.is_middle_c || ev.pitch === 60) {
            const isTargetNow = targetMarkerIdx !== null && targetMarkerIdx !== undefined && ev.event_index === targetMarkerIdx;
            const isDone = completedEventSet.has(ev.event_index);
            const ledgerLine = document.createElementNS(svgNS, "line");
            ledgerLine.setAttribute("class", "middle-do-ledger-line");
            ledgerLine.setAttribute("x1", String(noteX - 8));
            ledgerLine.setAttribute("x2", String(noteX + 18));
            ledgerLine.setAttribute("y1", String(noteY));
            ledgerLine.setAttribute("y2", String(noteY));
            ledgerLine.setAttribute("stroke", isTargetNow ? markerColor : (isDone ? completedNoteColor : noteInkColor));
            ledgerLine.setAttribute("stroke-width", "2.4");
            ledgerLine.setAttribute("stroke-linecap", "round");
            ledgerLine.setAttribute("pointer-events", "none");
            overlayGroup.appendChild(ledgerLine);
          }

          const isReviewMistake = state.lastMistakeEventIndices && state.lastMistakeEventIndices.has(ev.event_index);
          if (isReviewMistake && !isBlindEvaluationMode()) {
            const errRing = document.createElementNS(svgNS, "circle");
            errRing.setAttribute("class", "staff-mistake-ring");
            errRing.setAttribute("cx", String(noteX + 5));
            errRing.setAttribute("cy", String(noteY));
            errRing.setAttribute("r", "12");
            errRing.setAttribute("fill", "rgba(234, 88, 12, 0.20)");
            errRing.setAttribute("stroke", "#ea580c");
            errRing.setAttribute("stroke-width", "2.4");
            errRing.setAttribute("pointer-events", "none");
            overlayGroup.appendChild(errRing);
          }

          const hitCircle = document.createElementNS(svgNS, "circle");
          hitCircle.setAttribute("cx", String(noteX + 5));
          hitCircle.setAttribute("cy", String(noteY));
          hitCircle.setAttribute("r", "14");
          hitCircle.setAttribute("fill", "transparent");
          hitCircle.setAttribute("stroke", "none");
          hitCircle.setAttribute("class", "staff-note-interactive");
          hitCircle.addEventListener("click", (event) => {
            event.stopPropagation();
            if (isBlindEvaluationMode() && state.practiceActive) return;
            if (state.mode === "retention_check") state.priorDemoUsedForRetention = true;
            if (state.isPlaying) stopDemo();
            previewSingleNote(ev.pitch, `${ev.hebrew_name_with_octave} (${ev.spelling})`, ev.event_index);
          });
          overlayGroup.appendChild(hitCircle);
        }

        state.noteVisualMap.set(ev.event_index, { x: noteX + 5, y: noteY, barTopY: y, event: ev });
      }
    });

    // Ensure VexFlow clef/time-sig paths inherit bright ink in dark theme
    if (svgEl && isDarkNotation) {
      svgEl.querySelectorAll("path, rect").forEach((node) => {
        if (node.closest("#staff-underlay-layer") || node.closest("#staff-overlay-layer")) return;
        const fill = node.getAttribute("fill");
        const stroke = node.getAttribute("stroke");
        if (fill === "#000000" || fill === "black" || fill === "#000") node.setAttribute("fill", noteInkColor);
        if (stroke === "#000000" || stroke === "black" || stroke === "#000" || stroke === "#999999") {
          node.setAttribute("stroke", staffLineColor);
        }
      });
      svgEl.querySelectorAll("text").forEach((node) => {
        if (node.closest("#staff-overlay-layer")) return;
        node.setAttribute("fill", annotColor);
      });
    }

    // Unmistakable "Continue here / Where we stopped" playhead marker on TOP overlay (NO outer horizontal border lines!)
    const activeCursorNum = state.privateLessonActive
      ? Number(state.privateLessonState?.guided_progress?.cursor || 0)
      : Number(state.waitCursor || 0);
    const badgeLabel = isErrorStopped
      ? "עצרנו כאן"
      : (isCurrentMode ? "נוכחי" : (activeCursorNum > 0 ? "המשך כאן" : "נגן כאן"));

    const activeMarker = document.createElementNS(svgNS, "g");
    activeMarker.setAttribute("id", "active-staff-marker");
    activeMarker.setAttribute("visibility", "hidden");
    activeMarker.setAttribute("pointer-events", "none");

    const colGlow = document.createElementNS(svgNS, "rect");
    colGlow.setAttribute("id", "active-staff-col");
    colGlow.setAttribute("width", "36");
    colGlow.setAttribute("height", "98");
    colGlow.setAttribute("rx", "8");
    colGlow.setAttribute("fill", markerGlowFill);
    colGlow.setAttribute("stroke", markerColor);
    colGlow.setAttribute("stroke-width", "1.6");
    colGlow.setAttribute("stroke-opacity", "0.8");

    const playheadLine = document.createElementNS(svgNS, "line");
    playheadLine.setAttribute("id", "active-staff-line");
    playheadLine.setAttribute("stroke", markerColor);
    playheadLine.setAttribute("stroke-width", "2.5");
    playheadLine.setAttribute("stroke-dasharray", "3 3");
    playheadLine.setAttribute("opacity", "0.95");

    const pointerArrow = document.createElementNS(svgNS, "polygon");
    pointerArrow.setAttribute("id", "active-staff-arrow");
    pointerArrow.setAttribute("fill", markerPillBg);

    const badgeBg = document.createElementNS(svgNS, "rect");
    badgeBg.setAttribute("id", "active-staff-badge-bg");
    badgeBg.setAttribute("width", "66");
    badgeBg.setAttribute("height", "19");
    badgeBg.setAttribute("rx", "9.5");
    badgeBg.setAttribute("fill", markerPillBg);
    badgeBg.setAttribute("stroke", "none");

    const pointerBadge = document.createElementNS(svgNS, "text");
    pointerBadge.setAttribute("id", "active-staff-badge");
    pointerBadge.setAttribute("font-size", "10.5");
    pointerBadge.setAttribute("font-weight", "800");
    pointerBadge.setAttribute("text-anchor", "middle");
    pointerBadge.setAttribute("fill", markerPillInk);
    pointerBadge.setAttribute("stroke", "none");
    pointerBadge.textContent = badgeLabel;

    const halo = document.createElementNS(svgNS, "circle");
    halo.setAttribute("id", "active-staff-halo");
    halo.setAttribute("r", "14");
    halo.setAttribute("fill", markerGlowFill);
    halo.setAttribute("stroke", markerColor);
    halo.setAttribute("stroke-width", "3.2");

    activeMarker.append(colGlow, playheadLine, halo, badgeBg, pointerArrow, pointerBadge);
    overlayGroup.appendChild(activeMarker);
    if (svgEl) svgEl.appendChild(overlayGroup);
    const markerToDraw = state.isPlaying
      ? state.activeEventIndex
      : (targetMarkerIdx ?? state.activeEventIndex);
    if (markerToDraw !== null && markerToDraw !== undefined) updateStaffMarker(markerToDraw);
  }

  function updateStaffMarker(eventIndex) {
    state.activeEventIndex = eventIndex;
    const marker = document.getElementById("active-staff-marker");
    const colGlow = document.getElementById("active-staff-col");
    const playheadLine = document.getElementById("active-staff-line");
    const pointerArrow = document.getElementById("active-staff-arrow");
    const badgeBg = document.getElementById("active-staff-badge-bg");
    const pointerBadge = document.getElementById("active-staff-badge");
    const halo = document.getElementById("active-staff-halo");
    if (!marker || !halo) return;
    const info = state.noteVisualMap.get(eventIndex);
    if (!info) {
      marker.setAttribute("visibility", "hidden");
      return;
    }
    if (colGlow) {
      colGlow.setAttribute("x", String(info.x - 18));
      colGlow.setAttribute("y", String(info.barTopY - 2));
    }
    if (playheadLine) {
      playheadLine.setAttribute("x1", String(info.x));
      playheadLine.setAttribute("x2", String(info.x));
      playheadLine.setAttribute("y1", String(info.barTopY - 2));
      playheadLine.setAttribute("y2", String(info.barTopY + 94));
    }
    if (badgeBg) {
      badgeBg.setAttribute("x", String(Math.max(4, info.x - 33)));
      badgeBg.setAttribute("y", String(Math.max(2, info.barTopY - 29)));
    }
    if (pointerBadge) {
      const bx = Math.max(37, info.x);
      const by = Math.max(15, info.barTopY - 16);
      pointerBadge.setAttribute("x", String(bx));
      pointerBadge.setAttribute("y", String(by));
    }
    if (pointerArrow) {
      const ax = info.x;
      const ay = info.barTopY - 2;
      pointerArrow.setAttribute("points", `${ax - 6},${ay - 8} ${ax + 6},${ay - 8} ${ax},${ay}`);
    }
    halo.setAttribute("cx", String(info.x));
    halo.setAttribute("cy", String(info.y));
    marker.setAttribute("visibility", "visible");
    if (els.measureProgressPill && state.piece && info.event && typeof info.event.bar_index === "number") {
      els.measureProgressPill.textContent = `תיבה ${info.event.bar_index + 1} מתוך ${state.piece.bar_count}`;
    }
  }

  function setActiveVisual(eventIndex, pitch, labelText, barInfoText = null, finger = null) {
    state.activeEventIndex = eventIndex;
    state.activePitch = pitch;
    state.activeFinger = finger;
    updateStaffMarker(eventIndex);
    highlightKeyboardPitch(pitch, state.hintKeyPitch);
    els.activeNoteText.textContent = labelText || "—";
    if (barInfoText !== null) els.activeBarText.textContent = barInfoText;
  }

  function clearActiveVisual() {
    state.activeEventIndex = null;
    state.activePitch = null;
    state.activeFinger = null;
    updateStaffMarker(null);
    highlightKeyboardPitch(null, state.hintKeyPitch);
    els.activeNoteText.textContent = "—";
    els.activeBarText.textContent = "—";
  }

  // ---------------------------------------------------------------------------
  // Profiles & Compact 8-Segment Lesson Progress Bar
  // ---------------------------------------------------------------------------
  function renderProfilesUI() {
    const existingBtns = els.profileButtons.querySelectorAll(".profile-btn");
    const needsRebuild =
      existingBtns.length !== state.profilesList.length ||
      state.profilesList.some((p, i) => existingBtns[i]?.dataset.profileId !== p.profile_id || existingBtns[i]?.textContent !== p.display_name);

    if (needsRebuild) {
      els.profileButtons.innerHTML = "";
      for (const p of state.profilesList) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn-studio btn-surface profile-btn";
        btn.dataset.profileId = p.profile_id;
        btn.textContent = p.display_name;
        btn.addEventListener("click", () => switchProfile(p.profile_id));
        els.profileButtons.appendChild(btn);
      }
    }
    els.profileButtons.querySelectorAll(".profile-btn").forEach((btn) => {
      btn.setAttribute("aria-current", btn.dataset.profileId === state.activeProfileId ? "true" : "false");
    });

    const prof = state.activeProfile;
    if (!prof) return;

    els.topbarProfileName.textContent = prof.display_name || prof.profile_id;
    els.profileRenameInput.placeholder = `שנה את ״${prof.display_name}״`;

    const diagMap = {
      not_started: "טרם בוצע (אופציונלי)",
      completed: prof.extended_range ? "הושלם · טווח מורחב C4–G4" : "הושלם",
      skipped: "דולג לפי בחירתך",
    };
    els.profDiagnosisStatus.textContent = diagMap[prof.diagnosis_status] || prof.diagnosis_status;

    if (prof.known_notes && prof.known_notes.length) {
      els.profKnownNotes.textContent = prof.known_notes
        .map((n) => `${n.spelling} (${n.clef === "treble" ? "סול" : "פה"} · ${STAGE_LABELS_HE[n.stage] || n.stage})`)
        .join(" · ");
    } else {
      els.profKnownNotes.textContent = "טרם נרשמו תווים";
    }

    const skills = Object.values(prof.mastered_skills || {});
    const masteredCount = skills.filter((s) => s === "mastered" || s === "retained").length;
    const retainedCount = skills.filter((s) => s === "retained").length;
    els.profSkillsSummary.textContent = `${skills.length} בתרגול · ${masteredCount} בשליטה · ${retainedCount} שימרו`;
    els.profAttemptsSummary.textContent = `${(prof.attempts || []).length} ניסיונות · ${(prof.retention_results || []).length} שימור`;

    const due = Boolean(prof.retention_due);
    els.retentionDueBanner.hidden = !due;
    if (els.profileRetentionCard) els.profileRetentionCard.hidden = !due;
    renderLessonStepsBar();
  }

  function renderLessonStepsBar() {
    if (!state.lessonBundle) return;
    const steps = state.lessonBundle.steps || [];
    const skills = state.activeProfile?.mastered_skills || {};

    const activeIdx = Math.max(0, steps.findIndex((s) => s.step_id === state.currentStepId));
    const activeStep = steps[activeIdx];
    els.stepCounterText.textContent = activeStep
      ? `שלב ${activeIdx + 1} מתוך ${steps.length}`
      : `שלב 1 מתוך ${steps.length}`;
    els.btnStepPrev.disabled = activeIdx <= 0;
    els.btnStepNext.disabled = activeIdx >= steps.length - 1;

    // Build step buttons ONCE and update attributes in-place so clicking never drops due to DOM rebuild!
    if (els.lessonStepsBar.children.length !== steps.length) {
      els.lessonStepsBar.innerHTML = "";
      steps.forEach((step, idx) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "step-seg-btn";
        btn.dataset.stepId = step.step_id;
        btn.dataset.explainTitle = `Lesson Step ${idx + 1} of ${steps.length}`;
        btn.dataset.explain =
          STEP_ENGLISH_EXPLAINS[step.step_id] ||
          `Click to jump directly to Lesson Step ${idx + 1} of ${steps.length}.`;
        btn.addEventListener("click", () => selectLessonStep(step.step_id, { persist: true }));
        els.lessonStepsBar.appendChild(btn);
      });
    }

    steps.forEach((step, idx) => {
      const btn = els.lessonStepsBar.children[idx];
      if (!btn) return;
      const stage = skills[step.step_id] || "";
      const stageLabel = stage ? (STAGE_LABELS_HE[stage] || stage) : "טרם התחיל";
      const isCurrent = step.step_id === state.currentStepId;
      btn.dataset.stage = stage;
      btn.setAttribute("aria-current", isCurrent ? "true" : "false");
      btn.setAttribute("aria-label", `שלב ${idx + 1}: ${step.title_he} (${stageLabel})`);
      btn.title = `${step.title_he} — ${stageLabel}`;
      btn.textContent = stage === "mastered" || stage === "retained" ? `✓ ${idx + 1}` : String(idx + 1);
    });
    updateJourneyMilestoneUI(activeIdx, skills);
  }

  function updateJourneyMilestoneUI(activeStepIdx = 0, skills = {}) {
    if (!els.journeyMilestonePill) return;
    if (state.selectedCatalogPieceId && state.selectedCatalogPieceId !== "mary_had_a_little_lamb_c_major_rh") {
      els.journeyMilestonePill.textContent = "🎶 שיר חדש במסע שלי";
      return;
    }
    const masteredCount = Object.values(skills || {}).filter((s) => s === "mastered" || s === "retained").length;
    if (masteredCount >= 7 || activeStepIdx >= 7) {
      els.journeyMilestonePill.textContent = "🎶 ניגנתי שיר שלם";
    } else if (activeStepIdx >= 6) {
      els.journeyMilestonePill.textContent = "🌟 מנגן בלי עזרה";
    } else if (activeStepIdx >= 4) {
      els.journeyMilestonePill.textContent = "🎼 לומד לקרוא תווים";
    } else if (activeStepIdx >= 2) {
      els.journeyMilestonePill.textContent = "🎵 המנגינה הראשונה שלי";
    } else {
      els.journeyMilestonePill.textContent = "🎹 מכיר את הקלידים";
    }
  }

  function loadPieceIntoView(pieceObj, preferredPhraseId = null) {
    state.piece = pieceObj;
    state.lastMistakeEventIndices = new Set();
    const options = getScopeOptions();
    let idx = 0;
    if (preferredPhraseId) {
      const found = options.findIndex((o) => o.phrase_id === preferredPhraseId);
      if (found >= 0) idx = found;
    }
    state.selectedPhraseIndex = idx;

    els.subtitle.textContent = pieceObj.title_he;
    const clefHe = pieceObj.clef === "treble" ? "מפתח סול" : "מפתח פה";
    const handHe = pieceObj.hand === "right" ? "יד ימין" : "יד שמאל";
    els.staffMetaChip.textContent = `${pieceObj.meter[0]}/${pieceObj.meter[1]} · ${clefHe} · ${handHe} · ${pieceObj.tempo_bpm} BPM`;
    els.pieceSource.textContent = pieceObj.source;
    els.pieceLicense.textContent = pieceObj.license;
    els.staffClickTip.hidden = pieceObj.phrases.length <= 1;

    updateEffectiveBpmDisplay();
    renderPhraseButtons();
    renderVirtualKeyboard();
    renderStaff();
    updateProgressMetric();
  }

  async function selectLessonStep(stepId, { persist = false, keepMode = false, fromGuidedCoach = false } = {}) {
    if (!state.lessonBundle) return;
    const step = state.lessonBundle.steps.find((s) => s.step_id === stepId) || state.lessonBundle.steps[0];
    if (!step) return;

    // If Private Lesson (Emma) is active and user clicked a step directly, lead Emma to that step cleanly!
    if (state.privateLessonActive && persist) {
      await startPrivateLesson({ startStepId: step.step_id });
      return;
    }

    const myNavSeq = ++stepNavSeq;
    attemptEvalSeq += 1; // Cancel any stale in-flight evaluation from previous step
    cancelCoachTimers();

    stopDemo();
    state.currentStepId = step.step_id;
    els.currentStepGoal.textContent = `${step.title_he}: ${step.goal_he} (זמן מוצע: ${step.recommended_minutes})`;

    const pieceObj = state.piecesMap[step.piece_id];
    if (pieceObj) {
      loadPieceIntoView(pieceObj, step.phrase_id);
    }

    if (!keepMode) {
      // Never force re-clicking לימוד once learner is already in learning mode (especially when moving to next step!)
      const stayInLearning = learningModeSticky || state.mode === "wait_for_note" || fromGuidedCoach;
      const targetMode = stayInLearning ? "wait_for_note" : (step.recommended_mode || "wait_for_note");
      setMode(targetMode, { fromUserClick: fromGuidedCoach });
    } else {
      updateTeacherPrompt();
      updateProgressMetric();
    }

    renderLessonStepsBar();

    if (persist && state.activeProfileId) {
      try {
        const resp = await fetch(`/api/profiles/${encodeURIComponent(state.activeProfileId)}/step`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ step_id: step.step_id }),
        });
        if (myNavSeq !== stepNavSeq) return; // Ignore stale response from earlier click
        const data = await resp.json();
        if (myNavSeq !== stepNavSeq) return;
        if (data.profile) {
          state.activeProfile = data.profile;
          renderProfilesUI();
        }
      } catch (_err) {
        // Ignore transient error
      }
    }
  }

  async function switchProfile(profileId) {
    await exitPrivateLessonSilently();
    stopDemo();
    resetPracticeState({ clearFeedback: true });
    state.activeProfileId = profileId;
    window.localStorage.setItem("music_mentor_active_profile", profileId);

    const [listResp, profResp] = await Promise.all([
      fetch("/api/profiles", { cache: "no-store" }),
      fetch(`/api/profiles/${encodeURIComponent(profileId)}`, { cache: "no-store" }),
    ]);
    const listData = await listResp.json();
    const profData = await profResp.json();
    state.profilesList = listData.profiles || [];
    state.activeProfile = profData.profile || null;
    renderProfilesUI();

    if (state.activeProfile?.current_step_id) {
      await selectLessonStep(state.activeProfile.current_step_id, { persist: false });
    }
    await refreshPrivateLessonPlan(profileId);
    announce(`עברת לפרופיל ${state.activeProfile?.display_name || profileId}`);
  }

  // ---------------------------------------------------------------------------
  // Optional <=3-Minute Diagnosis Modal
  // ---------------------------------------------------------------------------
  function renderDiagnosisTask() {
    const tasks = state.lessonBundle?.diagnosis_spec?.tasks || [];
    const task = tasks[state.diagTaskIndex];
    if (!task) return;
    els.diagTaskTitle.textContent = task.title_he;
    els.diagTaskInstruction.textContent = task.instruction_he;
    const captured = state.diagCapturedByTask[task.task_id] || [];
    els.diagCapturedList.textContent = captured.length
      ? captured.map((p) => hebrewNameForMidi(p)).join(" ← ")
      : "טרם נקלטו תווים";
    els.btnDiagNext.textContent = state.diagTaskIndex >= tasks.length - 1 ? "סיים אבחון וקבל המלצה" : "למשימה הבאה";
  }

  function openDiagnosisDialog() {
    closePopover(els.moreModesPopover);
    if (els.profileDrawer?.open) els.profileDrawer.close();
    stopDemo();
    resetPracticeState({ clearFeedback: false });
    state.diagOpen = true;
    state.diagTaskIndex = 0;
    state.diagStartPerfS = performance.now() / 1000.0;
    state.diagCapturedByTask = {};
    if (els.diagMidiStatus) {
      els.diagMidiStatus.textContent =
        state.midiStatus.mode === "real_hardware"
          ? `● אורגן מחובר: ${state.midiStatus.device_name} — אפשר לנגן ישירות באורגן`
          : "בודק חיבור אורגן… ניתן גם ללחוץ על כפתורי התווים למטה";
    }
    if (state.midiStatus.mode !== "real_hardware") {
      refreshMidiDevices({ autoConnect: true });
    }
    renderDiagnosisTask();

    if (diagCountdownInterval) window.clearInterval(diagCountdownInterval);
    diagCountdownInterval = window.setInterval(() => {
      const elapsed = Math.floor(performance.now() / 1000.0 - state.diagStartPerfS);
      const remaining = Math.max(0, 180 - elapsed);
      els.diagTimer.textContent = `נותר: ${formatMmSs(remaining)}`;
    }, 500);

    els.diagnosisDialog.showModal();
  }

  function closeDiagnosisDialog({ resumeWait = true } = {}) {
    state.diagOpen = false;
    if (diagCountdownInterval) {
      window.clearInterval(diagCountdownInterval);
      diagCountdownInterval = null;
    }
    if (els.diagnosisDialog.open) els.diagnosisDialog.close();
    if (resumeWait && state.mode === "wait_for_note" && state.piece) {
      startPracticeAttempt();
    }
  }

  function recordDiagnosisPitch(pitch) {
    const tasks = state.lessonBundle?.diagnosis_spec?.tasks || [];
    const task = tasks[state.diagTaskIndex];
    if (!task) return;
    if (!state.diagCapturedByTask[task.task_id]) state.diagCapturedByTask[task.task_id] = [];
    state.diagCapturedByTask[task.task_id].push(pitch);
    ensureAudioContext().then(() => {
      scheduleOrganNote(audioCtx, pitch, audioCtx.currentTime + 0.005, 0.25, 0.22);
    });
    renderDiagnosisTask();
  }

  async function submitDiagnosis({ skipped = false } = {}) {
    const durationS = Math.max(0, performance.now() / 1000.0 - state.diagStartPerfS);
    const resp = await fetch("/api/lesson/diagnosis", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        profile_id: state.activeProfileId,
        skipped,
        duration_s: durationS,
        task_pitches: state.diagCapturedByTask,
      }),
    });
    const data = await resp.json();
    closeDiagnosisDialog({ resumeWait: false });

    if (data.profile) {
      state.activeProfile = data.profile;
      renderProfilesUI();
    }
    if (data.diagnosis) {
      await selectLessonStep(data.diagnosis.recommended_step, { persist: false });
      setFeedback({
        tone: data.diagnosis.extended_range ? "success" : "neutral",
        headline: data.diagnosis.summary_he,
        action: "אפשר להתחיל מיד או לעבור לכל שלב אחר.",
      });
      announce(data.diagnosis.summary_he);
    }
  }

  // ---------------------------------------------------------------------------
  // Private Lesson (Emma) Client Bridge — Single Authoritative Backend State
  // ---------------------------------------------------------------------------
  const PL_TURN_LABELS = {
    IDLE: "מוכנה לנגינה",
    GREETING: "אמה מדברת…",
    PLAN: "מתכננת את השיעור…",
    EXPLAIN: "אמה מסבירה…",
    DEMONSTRATE: "אמה מדגימה…",
    READY: "אמה מקשיבה…",
    GUIDED_PLAY: "אמה מקשיבה…",
    TARGETED_PRACTICE: "אמה מקשיבה (חיזוק)",
    REVIEW: "סיכום ביניים",
    INDEPENDENT_CHECK: "מבחן עצמאי",
    SUMMARY: "סיכום השיעור",
    PAUSED: "מושהה",
    DISCONNECTED: "אורגן מנותק",
    END: "השיעור הסתיים",
  };

  const LEARNING_STYLE_COPY = {
    playful: {
      greeting: "בוא ננגן ביחד! מוכן לאתגר הקצר הבא? אני איתך בכל צליל.",
      mistake: (expectedHe) => `כמעט! חיפשנו ${expectedHe}. עוד ניסיון קטן ואתה על זה!`,
      streak: (n) => `וואו! ${n} תווים רצופים בול במקום! ✨`,
      success: "אלוף! הצלחת לנגן את כל המשפט ברצף!",
      quietListen: "אמה מקשיבה…",
    },
    songs: {
      greeting: "בוא ננגן ביחד! היום נגרום למנגינה הזו להישמע חלק וזורם.",
      mistake: (expectedHe) => `קרוב מאוד — חיפשנו ${expectedHe}. נסה שוב בקצב שנוח לך.`,
      streak: (n) => `זרימה נהדרת — ${n} תווים נקיים ברצף!`,
      success: "יפה מאוד! המשפט נשמע כבר כמו שיר אמיתי.",
      quietListen: "אמה מקשיבה…",
    },
    structured: {
      greeting: "בוא ננגן ביחד! נעבור על המשפט צעד אחר צעד, בלי לחץ.",
      mistake: (expectedHe) => `כמעט! חיפשנו ${expectedHe}. נסה שוב, בקצב שלך.`,
      streak: (n) => `יציבות מצוינת — ${n} תווים מדויקים ברצף.`,
      success: "יפה מאוד! הצלחת לנגן את כל המשפט בצורה נקייה ומסודרת.",
      quietListen: "אמה מקשיבה…",
    },
  };

  function getStyleCopy() {
    return LEARNING_STYLE_COPY[state.learningStyle] || LEARNING_STYLE_COPY.structured;
  }

  function setEmmaPresence(level) {
    if (!els.emmaStudioCard) return;
    els.emmaStudioCard.dataset.presence = level === "quiet" ? "quiet" : "prominent";
  }

  function resolveEffectiveBgRoom() {
    if (state.bgRoomPref === "home" || state.bgRoomPref === "studio" || state.bgRoomPref === "hall") {
      return state.bgRoomPref;
    }
    if (state.learningStyle === "playful") return "home";
    if (state.learningStyle === "songs") return "studio";
    return "hall";
  }

  function applyBgRoom(pref = state.bgRoomPref) {
    const clean = pref === "home" || pref === "studio" || pref === "hall" ? pref : "auto";
    state.bgRoomPref = clean;
    window.localStorage.setItem("music_mentor_bg_room", clean);
    document.documentElement.dataset.bgRoom = resolveEffectiveBgRoom();
    if (els.bgRoomSelect) els.bgRoomSelect.value = clean;
  }

  function setLearningStyle(style, { fromUser = true } = {}) {
    const clean = style === "playful" || style === "songs" ? style : "structured";
    state.learningStyle = clean;
    window.localStorage.setItem("music_mentor_learning_style", clean);
    document.documentElement.dataset.learningStyle = clean;
    document.querySelectorAll(".style-choice-btn").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(btn.dataset.learningStyle === clean));
    });
    if (els.learningStyleSelect) els.learningStyleSelect.value = clean;
    applyBgRoom(state.bgRoomPref);
    if (els.emmaStylePicker) els.emmaStylePicker.hidden = true;
    if (fromUser) {
      const copy = getStyleCopy();
      setEmmaPresence("prominent");
      setEmmaMood("happy", "הותאם עבורך ✨");
      if (els.teacherPromptMain) els.teacherPromptMain.textContent = copy.greeting;
      setFeedback({ tone: "success", headline: copy.greeting });
    }
  }

  function setEmmaMood(mood, statusText = null) {
    if (els.emmaStudioCard) {
      els.emmaStudioCard.dataset.mood = mood || "idle";
    }
    if (els.emmaMoodBadge) {
      const icons = {
        listening: "🎧",
        demo: "♪",
        happy: "✨",
        mistake: "💡",
        idle: "♪",
      };
      els.emmaMoodBadge.textContent = icons[mood] || "♪";
    }
    if (statusText && els.plTurnPill) {
      els.plTurnPill.textContent = statusText;
    }
  }

  function showProactiveSlowerOffer(questionText = "ננסה לאט יותר?") {
    if (!els.emmaProactiveChips) return;
    if (els.emmaProactiveQuestion) els.emmaProactiveQuestion.textContent = questionText;
    els.emmaProactiveChips.hidden = false;
  }

  function hideProactiveOffer() {
    if (els.emmaProactiveChips) els.emmaProactiveChips.hidden = true;
  }

  function launchConfettiBurst() {
    if (!els.confettiLayer || state.reducedMotion) return;
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const colors = ["#0F766E", "#EA580C", "#F59E0B", "#15803D", "#14B8A6", "#FB923C"];
    const count = 24;
    for (let i = 0; i < count; i += 1) {
      const piece = document.createElement("span");
      piece.className = "confetti-piece";
      const startX = 20 + Math.random() * 60;
      const startY = 18 + Math.random() * 14;
      const dx = (Math.random() - 0.5) * 260;
      const dy = 140 + Math.random() * 220;
      const rot = (Math.random() - 0.5) * 680;
      piece.style.left = `${startX}vw`;
      piece.style.top = `${startY}vh`;
      piece.style.backgroundColor = colors[i % colors.length];
      piece.style.setProperty("--dx", `${dx.toFixed(0)}px`);
      piece.style.setProperty("--dy", `${dy.toFixed(0)}px`);
      piece.style.setProperty("--rot", `${rot.toFixed(0)}deg`);
      els.confettiLayer.appendChild(piece);
      window.setTimeout(() => piece.remove(), 1600);
    }
  }

  function buildMeasureSummaryHe(mistakeEventIndices = []) {
    const scopeNotes = getScopeNotes();
    if (!scopeNotes.length) return "";
    const barSet = new Set(scopeNotes.map((n) => n.bar_index + 1));
    const totalBars = barSet.size;
    if (totalBars <= 0) return "";
    const errIdxSet = new Set(mistakeEventIndices || []);
    const badBars = new Set();
    for (const n of scopeNotes) {
      if (errIdxSet.has(n.event_index)) badBars.add(n.bar_index + 1);
    }
    const cleanBars = Math.max(0, totalBars - badBars.size);
    if (badBars.size === 0) {
      return `✨ ${totalBars} מתוך ${totalBars} תיבות נקיות לגמרי!`;
    }
    const hardest = [...badBars].sort((a, b) => a - b)[0];
    return `${cleanBars} מתוך ${totalBars} תיבות נקיות · התיבה לחיזוק: תיבה ${hardest}`;
  }

  function buildHebrewEmmaCaption(pl) {
    const st = pl.state || "READY";
    const dec = pl.decision || {};
    const act = dec.action || "";
    const intent = dec.utterance_intent || "";
    const expNote = pl.expected_note;
    const expHe = expNote ? hebrewNameForMidi(expNote.pitch) : "";
    const fingerPart = expNote?.fingering ? ` (אצבע ${expNote.fingering})` : "";

    if (st === "GREETING") return "שלום! אני אמה. נלמד יחד את המנגינה בנחת, משפט אחרי משפט.";
    if (st === "DEMONSTRATE" || act === "explain_then_demonstrate") {
      return intent === "demonstrate_slow"
        ? "הקשב להדגמה האיטית ועקוב אחרי הסמן על התווים."
        : "הקשב קודם להדגמה — ומיד אחר כך תורך לנגן.";
    }
    if (act === "isolate_micro_segment") return "נתמקד לרגע במעבר הקצר הזה לאט יותר עד שירגיש טבעי.";
    if (act === "correct_pitch") return `נעצור רגע כאן — נגן את ${expHe}${fingerPart} והמשך מיד הלאה.`;
    if (act === "highlight_target") return `הדגשתי את הקליד ${expHe}${fingerPart} למטה. רוצה לנסות לאט יותר?`;
    if (act === "advance_after_recovery") return expHe ? `יופי! עכשיו המשך אל ${expHe} והלאה ברצף.` : "יופי! המשך לנגן.";
    if (intent === "hesitation") return "קח את הזמן, אין לחץ. אפשר לשמוע הדגמה נוספת או להמשיך מתי שנוח.";
    if (st === "PAUSED") return "השיעור מושהה. לחץ ״המשך״ או רווח כשתרצה לחזור.";
    if (st === "INDEPENDENT_CHECK") return "מבחן עצמאי ללא רמזים — נגן את כל המקטע בקצב שלך.";
    if (st === "GUIDED_PLAY" || st === "TARGETED_PRACTICE" || st === "READY") {
      return expHe ? `תורך! נגן את ${expHe}${fingerPart} — אמה מקשיבה לך.` : "תורך לנגן — אמה מקשיבה לך.";
    }
    if (st === "REVIEW" && pl.last_guided_metrics) {
      const m = pl.last_guided_metrics;
      const hadErr = Number(m.wrong_attempts_count || 0) > 0;
      const errIdx = (m.mistake_details || []).map((x) => x.event_index);
      const barSummary = buildMeasureSummaryHe(errIdx);
      if (hadErr) {
        return `${barSummary}. נחזור פעם אחת נקייה על המקטע לפני שנמשיך הלאה.`;
      }
      return `${barSummary} כל הכבוד! ממשיכים מיד לשלב הבא.`;
    }
    return "אמה איתך — אפשר להתחיל לנגן.";
  }

  let teacherVoice = null;

  function handleEmmaVoiceTranscript(transcript) {
    const parsed = typeof window.parseEmmaVoiceCommand === "function"
      ? window.parseEmmaVoiceCommand(transcript)
      : null;

    if (parsed) {
      setFeedback({ tone: "neutral", headline: `🎙 אמה שמעה: ״${parsed.labelHe}״` });
      if (parsed.action === "slower") {
        if (state.privateLessonActive) {
          sendPrivateLessonEvent({ event_type: "slower" });
        } else {
          const steps = [0.5, 0.6, 0.75, 0.8, 1, 1.15];
          const curIdx = steps.findIndex((s) => Math.abs(s - state.speed) < 0.03);
          const nextSpeed = curIdx > 0 ? steps[curIdx - 1] : 0.6;
          state.speed = nextSpeed;
          if (els.speedSelect) els.speedSelect.value = String(nextSpeed);
          updateEffectiveBpmDisplay();
          startDemo(nextSpeed);
        }
        return;
      }
      if (parsed.action === "faster") {
        const steps = [0.5, 0.6, 0.75, 0.8, 1, 1.15];
        const curIdx = steps.findIndex((s) => Math.abs(s - state.speed) < 0.03);
        const nextSpeed = curIdx >= 0 && curIdx < steps.length - 1 ? steps[curIdx + 1] : 1;
        state.speed = nextSpeed;
        if (els.speedSelect) els.speedSelect.value = String(nextSpeed);
        updateEffectiveBpmDisplay();
        if (state.isPlaying) startDemo(nextSpeed);
        return;
      }
      if (parsed.action === "repeat") {
        if (els.btnPlRepeat) els.btnPlRepeat.click();
        return;
      }
      if (parsed.action === "pause") {
        if (state.privateLessonActive) {
          sendPrivateLessonEvent({ event_type: "pause" });
        } else if (state.isPlaying) {
          stopDemo(false);
        }
        return;
      }
      if (parsed.action === "start") {
        if (state.privateLessonActive) {
          if (state.privateLessonState?.state === "PAUSED") {
            sendPrivateLessonEvent({ event_type: "resume" });
          } else {
            sendPrivateLessonEvent({ event_type: "repeat" });
          }
        } else {
          startDemo();
        }
        return;
      }
      if (parsed.action === "finger") {
        if (state.privateLessonActive) {
          sendPrivateLessonEvent({ event_type: "ask_finger" });
        } else if (state.targetFinger) {
          setFeedback({ tone: "neutral", headline: `☝ נגן עם אצבע ${state.targetFinger}` });
        }
        return;
      }
      if (parsed.action === "explain") {
        if (state.privateLessonActive) sendPrivateLessonEvent({ event_type: "explain_again" });
        else startDemo(0.6);
        return;
      }
      if (parsed.action === "next") {
        if (state.privateLessonActive) sendPrivateLessonEvent({ event_type: "skip" });
        else selectPhraseIndex(state.selectedPhraseIndex + 1);
        return;
      }
    }

    // Fallback: pass raw transcript to backend Private Lesson voice parser if active
    if (state.privateLessonActive) {
      sendPrivateLessonEvent({
        event_type: "voice_command",
        transcript,
        during_teacher_speech: Boolean(teacherAudio && teacherAudio.isBusy),
      });
    }
  }

  function getTeacherVoice() {
    if (!teacherVoice && typeof window.TeacherVoiceCommandController === "function") {
      teacherVoice = new window.TeacherVoiceCommandController({
        lang: "he-IL",
        isTeacherAudioBusy: () => Boolean(teacherAudio && teacherAudio.isBusy),
        onTranscript: (transcript) => handleEmmaVoiceTranscript(transcript),
        onStatusChange: ({ status, enabled, supported }) => {
          if (!els.btnPlVoice) return;
          els.btnPlVoice.setAttribute("aria-pressed", String(Boolean(enabled)));
          els.btnPlVoice.dataset.voiceStatus = status || "off";
          els.btnPlVoice.textContent = !supported
            ? "🎙 לא זמין"
            : enabled
              ? "🎙 מקשיבה…"
              : "🎙 דברו עם אמה";
          if (!supported) {
            els.btnPlVoice.title = "זיהוי קול אינו נתמך בדפדפן זה — כל הכפתורים פעילים כרגיל.";
          }
        },
      });
      if (els.btnPlVoice && !teacherVoice.isSupported) {
        els.btnPlVoice.textContent = "🎙 לא זמין";
        els.btnPlVoice.title = "זיהוי קול אינו נתמך בדפדפן זה — כל הכפתורים פעילים כרגיל.";
      }
    }
    return teacherVoice;
  }

  function getTeacherAudio() {
    if (!teacherAudio && typeof window.TeacherAudioCoordinator === "function") {
      teacherAudio = new window.TeacherAudioCoordinator({
        createUtterance: createSoftEnglishUtterance,
        isVoiceEnabled: () => state.coachVoiceEnabled && !state.explainMode,
        runDemo: ({ tempoScale, eventIndices }) =>
          startDemo(tempoScale, { isHint: false, eventIndices, fromTeacher: true }),
        stopDemo: () => stopDemo(false),
        onAudioStart: () => {
          if (teacherVoice) teacherVoice.suspendForTeacherAudio();
        },
        onAudioEnd: () => {
          if (teacherVoice) teacherVoice.resumeAfterTeacherAudio();
        },
      });
    }
    return teacherAudio;
  }

  function applyPrivateLessonState(pl) {
    if (!pl) return;
    state.privateLessonState = pl;
    const isActive = Boolean(pl.active);
    state.privateLessonActive = isActive;

    if (els.btnPrivateLesson) {
      els.btnPrivateLesson.setAttribute("aria-pressed", String(isActive));
      els.btnPrivateLessonLabel.textContent = isActive ? "שיעור עם אמה פעיל" : "שיעור עם אמה";
    }
    if (els.privateLessonBar) els.privateLessonBar.hidden = !isActive;
    if (els.teacherPrompt) els.teacherPrompt.hidden = isActive;

    if (!isActive) {
      if (teacherVoice && teacherVoice.isEnabled) teacherVoice.disable();
      setEmmaMood(state.mode === "wait_for_note" ? "listening" : "idle");
      hideProactiveOffer();
      if (els.practiceActionRow) {
        els.practiceActionRow.hidden = state.mode === "demo" || state.mode === "summary";
      }
      if (pl.decision?.directive?.caption_text) {
        setFeedback({ tone: "neutral", headline: pl.decision.directive.caption_text });
      }
      renderStaff();
      renderVirtualKeyboard();
      refreshPrivateLessonPlan(state.activeProfileId);
      if (state.mode === "wait_for_note" && state.piece) {
        startPracticeAttempt({ preserveFeedback: true, announceCoach: false });
      }
      return;
    }

    // Ensure main play stage is visible
    els.stagePlayView.hidden = false;
    els.stageSummaryView.hidden = true;

    const st = pl.state || "READY";
    if (els.plTeacherName) els.plTeacherName.textContent = pl.teacher_name === "Emma" ? "אמה" : (pl.teacher_name || "אמה");
    if (els.plTurnPill) {
      els.plTurnPill.dataset.state = st;
      if (st === "REVIEW" && pl.pending_auto_action === "next_unit") {
        els.plTurnPill.textContent = "ממשיכים הלאה ✨";
      } else if (st === "REVIEW" && pl.pending_auto_action === "continue_guided") {
        els.plTurnPill.textContent = "ניסיון נוסף";
      } else if (st === "REVIEW" && String(pl.pending_auto_action || "").startsWith("next_piece:")) {
        els.plTurnPill.textContent = "ליצירה הבאה ✨";
      } else {
        els.plTurnPill.textContent = PL_TURN_LABELS[st] || st;
      }
    }
    // Live Emma Avatar Expression & Two-Level Presence (Prominent when guiding, Quiet while playing!)
    const decActionNow = pl.decision?.action || "";
    const decIntentNow = pl.decision?.utterance_intent || "";
    const copyStyle = getStyleCopy();
    if (st === "DEMONSTRATE" || st === "GREETING" || st === "EXPLAIN") {
      setEmmaPresence("prominent");
      setEmmaMood("demo");
      hideProactiveOffer();
    } else if (decActionNow === "correct_pitch" || decActionNow === "highlight_target") {
      setEmmaPresence("prominent");
      setEmmaMood("mistake", "נתקן יחד");
      if (decActionNow === "highlight_target") {
        showProactiveSlowerOffer("ננסה לאט יותר?");
      }
    } else if (decIntentNow === "hesitation") {
      setEmmaPresence("prominent");
      setEmmaMood("mistake", "קח את הזמן");
      showProactiveSlowerOffer("רוצה הדגמה איטית?");
    } else if (decActionNow === "advance_after_recovery") {
      setEmmaPresence("quiet");
      setEmmaMood("happy", "כל הכבוד!");
      hideProactiveOffer();
    } else if (st === "REVIEW") {
      setEmmaPresence("prominent");
      const mRev = pl.last_guided_metrics;
      const hadErrRev = mRev && Number(mRev.wrong_attempts_count || 0) > 0;
      setEmmaMood(hadErrRev ? "mistake" : "happy");
      hideProactiveOffer();
      if (mRev && !hadErrRev) {
        launchConfettiBurst();
      }
    } else if (st === "GUIDED_PLAY" || st === "TARGETED_PRACTICE" || st === "INDEPENDENT_CHECK") {
      const cursorNow = Number(pl.guided_progress?.cursor || 0);
      setEmmaPresence(cursorNow > 0 || st === "INDEPENDENT_CHECK" ? "quiet" : "prominent");
      setEmmaMood("listening", copyStyle.quietListen);
      if (decActionNow === "advance_silent") {
        hideProactiveOffer();
        if (pl.expected_note && cursorNow > 0) {
          const prevEv = state.piece?.events?.find((e) => e.event_index === (pl.guided_progress?.last_matched_event_index ?? -1));
          if (prevEv) flashKeyboardCorrect(prevEv.pitch);
        }
      }
    } else if (st === "READY") {
      setEmmaPresence("prominent");
      setEmmaMood("listening");
    } else {
      setEmmaPresence("prominent");
      setEmmaMood("idle");
      hideProactiveOffer();
    }

    if (els.plHintPill) {
      els.plHintPill.textContent = st === "INDEPENDENT_CHECK" ? "ללא רמזים" : `רמת רמזים ${pl.hint_level || "H3"}`;
    }
    if (pl.adaptation?.energy_mode) {
      document.querySelectorAll(".pl-energy-btn").forEach((btn) => {
        btn.setAttribute("aria-pressed", String(btn.dataset.energy === pl.adaptation.energy_mode));
      });
      const mappedDiff = st === "INDEPENDENT_CHECK"
        ? "challenge"
        : (pl.adaptation.energy_mode === "focused" ? "normal" : "guided");
      document.querySelectorAll(".diff-btn").forEach((btn) => {
        btn.setAttribute("aria-pressed", String(btn.dataset.difficulty === mappedDiff));
      });
    }
    if (els.btnPauseLabel) {
      els.btnPauseLabel.textContent = st === "PAUSED" ? "המשך" : "השהה";
    }
    if (els.plCaption) {
      els.plCaption.textContent = buildHebrewEmmaCaption(pl);
    }

    // Sync PieceV1 & phrase strictly from authoritative active_segment
    const seg = pl.active_segment;
    if (seg && state.piecesMap[seg.piece_id]) {
      const pieceObj = state.piecesMap[seg.piece_id];
      const needPieceLoad = !state.piece || state.piece.id !== pieceObj.id;
      if (seg.step_id) state.currentStepId = seg.step_id;
      if (els.pieceCatalogSelect && [...els.pieceCatalogSelect.options].some((o) => o.value === seg.piece_id)) {
        state.selectedCatalogPieceId = seg.piece_id;
        els.pieceCatalogSelect.value = seg.piece_id;
      }
      if (els.lessonStepsBar) {
        els.lessonStepsBar.hidden = seg.piece_id !== "mary_had_a_little_lamb_c_major_rh";
      }
      if (needPieceLoad) {
        loadPieceIntoView(pieceObj, seg.phrase_id);
      } else {
        const targetPhrase = seg.phrase_id ?? null;
        const opts = getScopeOptions();
        const found = opts.findIndex((o) => (o.phrase_id ?? null) === targetPhrase);
        if (found >= 0 && found !== state.selectedPhraseIndex) {
          state.selectedPhraseIndex = found;
          state.lastMistakeEventIndices = new Set();
          renderPhraseButtons();
        }
      }
      renderLessonStepsBar();
    }

    // Apply HintLevel (H3/H2/H1/H0) cleanly to staff & keyboard (§9)
    const hl = st === "INDEPENDENT_CHECK" ? "H0" : (pl.hint_level || "H3");
    state.showHebrewNames = hl === "H3" || hl === "H2";
    state.showFingering = hl === "H3";
    updateToggleVisual(els.btnHebrewNames, state.showHebrewNames);
    updateToggleVisual(els.btnFingering, state.showFingering);

    // Sync target highlight & cursor
    if (st === "INDEPENDENT_CHECK") {
      state.mode = "independent_test";
      state.targetPitch = null;
      state.targetFinger = null;
      state.hintKeyPitch = null;
    } else {
      state.mode = "wait_for_note";
      const exp = pl.expected_note;
      if (exp && (st === "GUIDED_PLAY" || st === "TARGETED_PRACTICE" || st === "READY")) {
        state.targetPitch = (hl === "H3" || hl === "H2" || pl.decision?.highlight_target_key) ? exp.pitch : null;
        state.targetFinger = hl === "H3" ? (exp.fingering || null) : null;
        state.hintKeyPitch = pl.guided_progress?.target_highlighted ? exp.pitch : null;
        state.activeEventIndex = exp.event_index;
      } else {
        state.targetPitch = null;
        state.targetFinger = null;
        state.hintKeyPitch = null;
      }
    }

    renderStaff();
    const allowKbdNames = state.showHebrewNames && !isBlindEvaluationMode();
    if (
      els.virtualKeyboard.children.length !== KEYBOARD_KEYS.length ||
      els.virtualKeyboard.dataset.allowNames !== String(allowKbdNames)
    ) {
      renderVirtualKeyboard();
      els.virtualKeyboard.dataset.allowNames = String(allowKbdNames);
    } else {
      highlightKeyboardPitch(state.activePitch, state.hintKeyPitch);
    }
    const desiredPlMarker = getDesiredStaffMarkerEventIndex();
    if (desiredPlMarker !== null && desiredPlMarker !== undefined) {
      updateStaffMarker(desiredPlMarker);
    }

    // Hide live accuracy percentages during active guided play (§12), show at REVIEW!
    if (st === "GUIDED_PLAY" || st === "TARGETED_PRACTICE" || st === "READY") {
      els.metricAccuracy.textContent = "בלימוד";
      if (isFullMelodyActive()) {
        els.metricProgress.textContent = "בנגינה";
      } else if (pl.guided_progress) {
        els.metricProgress.textContent = `${pl.guided_progress.cursor}/${pl.guided_progress.total}`;
      }
      const decAct = pl.decision?.action || "";
      const expNote = pl.expected_note;
      const expHe = expNote ? hebrewNameForMidi(expNote.pitch) : "";
      if (decAct === "correct_pitch" || decAct === "highlight_target") {
        setFeedback({
          tone: "warning",
          headline: `עצרנו כאן — נגן את ${expHe} והמשך מיד הלאה ברצף.`,
          action: decAct === "highlight_target" ? "הקליד הנכון מודגש בירוק למטה." : "",
        });
      } else if (decAct === "advance_after_recovery") {
        setFeedback({
          tone: "success",
          headline: expHe ? `✓ תוקן! המשך עכשיו אל ${expHe} והלאה ללא הפסקה.` : "✓ תוקן! המשך לנגן.",
        });
      } else if (decAct === "handoff_to_learner") {
        setFeedback({
          tone: "neutral",
          headline: expHe ? `תורך — התחל מ־${expHe} ונגן ברצף.` : "תורך לנגן.",
        });
      } else if (decAct === "advance_silent") {
        setFeedback({
          tone: "neutral",
          headline: isFullMelodyActive()
            ? "מנגן את המנגינה המלאה — המשך ברצף."
            : (expHe ? `המשך אל ${expHe}` : "המשך לנגן."),
        });
      }
    } else if (st === "REVIEW" && pl.decision?.action === "independent_review" && pl.last_independent_result) {
      const al = pl.last_independent_result.alignment;
      const blk = pl.last_independent_result.block;
      els.metricAccuracy.textContent = al ? `${al.accuracy_percent}% (${al.accuracy_ratio})` : "—";
      if (blk) renderBlockStatus(blk);
      setFeedback({
        tone: blk?.block_status === "INDEPENDENT_PASSED" ? "success" : "neutral",
        headline: al ? `מבחן עצמאי (H0): ${al.accuracy_percent}% (${al.accuracy_ratio})` : "מבחן עצמאי הושלם",
        action: pl.decision?.directive?.caption_text || "",
      });
    } else if (st === "REVIEW" && pl.last_guided_metrics) {
      const m = pl.last_guided_metrics;
      els.metricAccuracy.textContent = m.first_pass_percent != null
        ? `פעם 1: ${m.first_pass_percent}% · השלמה: ${m.completion_percent}%`
        : "—";
      const hadMistakes = Number(m.wrong_attempts_count || 0) > 0 || (m.first_pass_percent != null && Number(m.first_pass_percent) < 100);
      const mistakes = Array.isArray(m.mistake_details) ? m.mistake_details : [];
      state.lastMistakeEventIndices = hadMistakes
        ? new Set(mistakes.map((x) => x.event_index).filter((v) => v !== null && v !== undefined))
        : new Set();
      if (state.lastMistakeEventIndices.size > 0) renderStaff();
      const mistakeWhereHe = mistakes.length
        ? mistakes
            .slice(0, 3)
            .map((x) => `תו ${x.note_number} (צריך ${hebrewNameForMidi(x.expected_pitch)}, נוגן ${hebrewNameForMidi(x.played_pitch)})`)
            .join(" · ")
        : "";
      const barSummary = buildMeasureSummaryHe(mistakes.map((x) => x.event_index));
      const autoMsg =
        pl.pending_auto_action === "next_unit"
          ? "אמה מעבירה אותך אוטומטית לשלב הבא…"
          : pl.pending_auto_action === "continue_guided"
            ? (hadMistakes
                ? (mistakeWhereHe
                    ? `הטעות ב־${mistakeWhereHe} (מסומנת בכתום בחמשה) — אמה חוזרת איתך על המקטע עד לביצוע נקי.`
                    : "אמה חוזרת איתך פעם אחת על המקטע עד לביצוע נקי.")
                : "אמה מתחילה מיד סבב חיזוק עם פחות רמזים…")
            : String(pl.pending_auto_action || "").startsWith("next_piece:")
              ? (() => {
                  const npId = String(pl.pending_auto_action).split(":", 2)[1];
                  const npTitle = state.piecesMap[npId]?.title_he || npId;
                  return `כל הכבוד! אמה מעבירה אותך אוטומטית ליצירה הבאה (${npTitle})…`;
                })()
              : "אפשר לבחור ניסיון לבד, חזרה נוספת או מעבר למשפט הבא.";
      setFeedback({
        tone: hadMistakes ? "warning" : "success",
        headline: barSummary || (hadMistakes
          ? `סיימת עם טעות (${m.first_pass_ratio} בפעם ראשונה)`
          : `הושלם נקי (${m.completion_ratio})`),
        action: autoMsg,
      });
    } else if (st === "REVIEW" && pl.last_independent_result) {
      const al = pl.last_independent_result.alignment;
      els.metricAccuracy.textContent = al ? `${al.accuracy_percent}% (${al.accuracy_ratio})` : "—";
    }

    // Contextual review / independent action buttons
    const offers = new Set(pl.decision?.offer_actions || []);
    const showReviewBar = st === "REVIEW" || st === "INDEPENDENT_CHECK";
    if (els.plReviewActions) els.plReviewActions.hidden = !showReviewBar;
    if (els.btnPlContinueGuided) els.btnPlContinueGuided.hidden = !offers.has("continue_guided");
    if (els.btnPlStartIndep) els.btnPlStartIndep.hidden = !offers.has("start_independent");
    if (els.btnPlFinishIndep) els.btnPlFinishIndep.hidden = st !== "INDEPENDENT_CHECK";
    if (els.btnPlNextUnit) els.btnPlNextUnit.hidden = !offers.has("next_unit");
    if (els.btnPlSkip) {
      const canSkipReview = offers.has("skip_review");
      els.btnPlSkip.dataset.skipKind = canSkipReview ? "skip_review" : "skip";
      els.btnPlSkip.textContent = canSkipReview ? "⏭ Skip Review" : "⏭ Skip";
    }

    // Execute authoritative AudioDirective via generation-tokenized coordinator (§7)
    const directive = pl.decision?.directive;
    const coord = getTeacherAudio();
    if (coord && pl.session_id) {
      coord.syncSession(pl.session_id);
    }
    if (coord && directive && directive.action !== "none") {
      coord.executeDirective(directive, {
        onSpeechComplete: (tok) => sendPrivateLessonEvent({ event_type: "speech_complete", generation_token: tok }),
        onDemoComplete: (tok) => sendPrivateLessonEvent({ event_type: "demo_complete", generation_token: tok }),
      });
    } else if (coord && pl.decision?.action === "advance_silent" && coord.isSpeaking && !coord.isDemonstrating) {
      // Learner continued playing fluently right after recovery/handoff — stop trailing speech so flow is uninterrupted!
      coord.cancelAll();
    }
  }

  function renderTeacherMemoryPanel(plan, memory) {
    if (els.profTeacherNextGoal) {
      els.profTeacherNextGoal.textContent = plan?.plan_summary_en || "Ready to begin Lesson 1.";
    }
    if (els.profTeacherErrors) {
      const errs = memory?.error_aggregates || [];
      if (errs.length) {
        els.profTeacherErrors.textContent = errs
          .slice(0, 3)
          .map((e) => `${e.transition_key} (${e.error_count}×)`)
          .join(" · ");
      } else {
        els.profTeacherErrors.textContent = "None recorded yet";
      }
    }
    if (els.profTeacherInterventions) {
      const ints = (memory?.intervention_outcomes || []).filter((o) => o.delta_pp !== null && o.delta_pp !== undefined);
      if (ints.length) {
        const latest = ints[0];
        const sign = Number(latest.delta_pp) >= 0 ? "+" : "";
        els.profTeacherInterventions.textContent =
          `${latest.before_first_pass_percent}% → ${latest.after_first_pass_percent}% (${sign}${latest.delta_pp} pp)`;
      } else {
        els.profTeacherInterventions.textContent = "No comparable baseline yet";
      }
    }
    if (els.teacherNameInput && memory?.preferences?.teacher_name) {
      els.teacherNameInput.placeholder = `שם המורה (${memory.preferences.teacher_name})`;
    }
  }

  const TECHNIQUE_COACH_TIPS_HE = {
    tech_01_finger_independence_rh:
      "טיפ אצבעות: שמור על אצבעות מעוגלות ופרק כף יד רפוי — הפעל כל אצבע בנפרד, במיוחד קמיצה (4) וזרת (5).",
    tech_02_c_major_scale_thumb_under_rh:
      "טיפ מעבר אגודל: נגן דו(1)–רה(2)–מי(3), העבר את האגודל (1) מתחת לכף היד אל פה, ואז סול(2)–לה(3)–סי(4)–דו(5)!",
    tech_03_reaching_la_stretch_shift_rh:
      "טיפ הגעה ל״לה״: הזז את כף היד קליד אחד ימינה כך שאצבע 4 על סול ואצבע 5 על לה — בלי מתח בזרת.",
    tech_04_chords_c_f_g_am_rh:
      "טיפ אקורדים: הרגש את 4 צורות האקורדים (C, Am, F, G) בתוך כף היד — זה הבסיס לליווי שירים באורגן.",
    tech_05_rhythm_durations_rests_rh:
      "טיפ קצב: הפעל מטרונום! בהפסקות שחרר את הקליד לשקט נקי, ובשמיניות נגן שתי פעימות קלות על פעמה אחת.",
    tech_06_intervals_and_f_sharp_rh:
      "טיפ מרווחים ופה#: זהה את המרחק בין התווים בחמשה, וב־פה# לחץ בעדינות על הקליד השחור עם אצבע 3.",
  };

  function populatePieceCatalog() {
    if (!els.pieceCatalogSelect || !state.lessonBundle) return;
    const catalog = state.lessonBundle.catalog || [];
    els.pieceCatalogSelect.innerHTML = "";
    const melodies = catalog.filter((item) => item.category !== "technique");
    const techLessons = catalog.filter((item) => item.category === "technique");

    if (techLessons.length > 0) {
      const grpMel = document.createElement("optgroup");
      grpMel.label = `🎵 מנגינות ושירים (${melodies.length})`;
      for (const item of melodies) {
        const opt = document.createElement("option");
        opt.value = item.id;
        opt.textContent = item.title_he;
        grpMel.appendChild(opt);
      }
      const grpTech = document.createElement("optgroup");
      grpTech.label = `🎹 שיעורי אצבעות, טכניקה ויסודות (${techLessons.length})`;
      for (const item of techLessons) {
        const opt = document.createElement("option");
        opt.value = item.id;
        opt.textContent = item.title_he;
        grpTech.appendChild(opt);
      }
      els.pieceCatalogSelect.append(grpMel, grpTech);
    } else {
      for (const item of catalog) {
        const opt = document.createElement("option");
        opt.value = item.id;
        opt.textContent = item.title_he;
        els.pieceCatalogSelect.appendChild(opt);
      }
    }
    if (!state.selectedCatalogPieceId && catalog.length) {
      state.selectedCatalogPieceId = catalog[0].id;
    }
    if (state.selectedCatalogPieceId) {
      els.pieceCatalogSelect.value = state.selectedCatalogPieceId;
    }
  }

  async function selectCatalogPiece(pieceId, { announceStart = false } = {}) {
    await exitPrivateLessonSilently();
    stopDemo();
    state.selectedCatalogPieceId = pieceId;
    if (els.pieceCatalogSelect && [...els.pieceCatalogSelect.options].some((o) => o.value === pieceId)) {
      els.pieceCatalogSelect.value = pieceId;
    }
    if (pieceId === "mary_had_a_little_lamb_c_major_rh") {
      if (els.lessonStepsBar) els.lessonStepsBar.hidden = false;
      await selectLessonStep(state.activeProfile?.current_step_id || "step_single_note", {
        persist: false,
        fromGuidedCoach: announceStart,
      });
      return;
    }
    const pieceObj = state.piecesMap[pieceId];
    if (!pieceObj) return;
    if (els.lessonStepsBar) els.lessonStepsBar.hidden = true;
    const isTech = String(pieceId).startsWith("tech_");
    els.stepCounterText.textContent = `${isTech ? "שיעור טכניקה ואצבעות" : "יצירה נוספת"} · ${pieceObj.phrases?.length || 1} משפטים`;
    loadPieceIntoView(pieceObj, pieceObj.phrases?.[0]?.id || null);
    setMode("wait_for_note", { fromUserClick: announceStart });
    const tipHe = TECHNIQUE_COACH_TIPS_HE[pieceId];
    if (tipHe) {
      setEmmaPresence("prominent");
      if (els.teacherPromptSub) els.teacherPromptSub.textContent = tipHe;
      setFeedback({ tone: "neutral", headline: pieceObj.title_he, action: tipHe });
    }
    if (els.journeyMilestonePill && isTech) {
      els.journeyMilestonePill.textContent = "🎹 אימון טכניקה ואצבעות";
    }
    announce(`נטען: ${pieceObj.title_he}`);
  }

  async function refreshPrivateLessonPlan(profileId = state.activeProfileId) {
    if (!profileId) return;
    try {
      const resp = await fetch(`/api/teacher/plan?profile_id=${encodeURIComponent(profileId)}`, { cache: "no-store" });
      if (!resp.ok) return;
      const data = await resp.json();
      const plan = data.plan || null;
      state.privateLessonPlan = plan;
      renderTeacherMemoryPanel(plan, data.memory || null);
      const savedVoice = data.memory?.preferences?.preferred_voice;
      if (savedVoice && els.voiceSelect) {
        state.preferredVoiceName = savedVoice;
        if ([...els.voiceSelect.options].some((o) => o.value === savedVoice)) {
          els.voiceSelect.value = savedVoice;
        }
      }
      if (!state.privateLessonActive && els.btnPrivateLessonLabel && plan) {
        const isContinue = Boolean(plan.has_resumable_checkpoint || plan.is_returning);
        els.btnPrivateLessonLabel.textContent = isContinue
          ? "המשך עם אמה"
          : "שיעור עם אמה";
        if (els.btnPrivateLesson && plan.plan_summary_en) {
          els.btnPrivateLesson.title = plan.plan_summary_en;
        }
      }
    } catch (_err) {
      // Ignore transient error
    }
  }

  async function startPrivateLesson({ startStepId = null } = {}) {
    ensureAudioContext().catch(() => {});
    cancelCoachTimers();
    stopExplainSpeech();
    stopDemo(false);
    try {
      const payload = {
        profile_id: state.activeProfileId,
        resume_checkpoint: !startStepId,
      };
      if (startStepId) {
        payload.start_step_id = startStepId;
      } else if (state.selectedCatalogPieceId && state.selectedCatalogPieceId !== "mary_had_a_little_lamb_c_major_rh") {
        payload.piece_id = state.selectedCatalogPieceId;
      }
      const resp = await fetch("/api/teacher/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (resp.ok && data.teacher) {
        applyPrivateLessonState(data.teacher);
      }
    } catch (err) {
      setFeedback({ tone: "error", headline: `שגיאה בהפעלת שיעור פרטי: ${String(err)}` });
    }
  }

  let plEventQueue = Promise.resolve();

  function sendPrivateLessonEvent(eventPayload) {
    if (!state.privateLessonActive && eventPayload.event_type !== "reconnect") return Promise.resolve();
    plEventQueue = plEventQueue
      .then(async () => {
        if (!state.privateLessonActive && eventPayload.event_type !== "reconnect") return;
        const resp = await fetch("/api/teacher/event", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            profile_id: state.activeProfileId,
            ...eventPayload,
          }),
        });
        const data = await resp.json();
        if (resp.ok && data.teacher && data.teacher.reason === "no_active_session") {
          // Server restarted while tab was open — transparently resume Emma from saved checkpoint!
          startPrivateLesson();
          return;
        }
        if (resp.ok && data.teacher && !data.teacher.ignored) {
          applyPrivateLessonState(data.teacher);
        }
      })
      .catch(() => {
        // Ignore transient local error
      });
    return plEventQueue;
  }

  async function exitPrivateLessonSilently() {
    if (!state.privateLessonActive) return;
    if (teacherVoice && teacherVoice.isEnabled) teacherVoice.disable();
    const coord = getTeacherAudio();
    if (coord) coord.cancelAll();
    state.privateLessonActive = false;
    state.privateLessonState = null;
    if (els.btnPrivateLesson) {
      els.btnPrivateLesson.setAttribute("aria-pressed", "false");
      els.btnPrivateLessonLabel.textContent = "שיעור עם אמה";
    }
    setEmmaMood(state.mode === "wait_for_note" ? "listening" : "idle");
    hideProactiveOffer();
    if (els.privateLessonBar) els.privateLessonBar.hidden = true;
    if (els.teacherPrompt) els.teacherPrompt.hidden = false;
    if (els.practiceActionRow) {
      els.practiceActionRow.hidden = state.mode === "demo" || state.mode === "summary";
    }
    try {
      await fetch("/api/teacher/event", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile_id: state.activeProfileId, event_type: "stop" }),
      });
    } catch (_err) {
      // Ignore transient local error
    }
  }

  // ---------------------------------------------------------------------------
  // Demo Playback Orchestration (with live progress bar & completion Promise)
  // ---------------------------------------------------------------------------
  async function startDemo(speedOverride = null, { isHint = false, eventIndices = null, fromTeacher = false } = {}) {
    if (!state.piece) return false;
    stopExplainSpeech();

    if (!fromTeacher && state.mode === "summary") {
      setMode("demo");
    }
    if (state.mode === "retention_check") {
      state.priorDemoUsedForRetention = true;
    }
    if (state.mode === "independent_test" && !isHint && !fromTeacher) {
      await notifyIndependentBlockIntervention();
    }

    stopDemo(false);

    if (typeof speedOverride === "number") {
      state.speed = speedOverride;
      els.speedSelect.value = String(speedOverride);
      updateEffectiveBpmDisplay();
    }

    const scope = getCurrentScope();
    let events = getScopeEvents();
    let startBeat = scope ? scope.start_beat : 0;
    let endBeat = scope ? scope.end_beat : state.piece.total_beats;

    // Support PieceV1 micro-segment demo playback by canonical event_index list!
    if (Array.isArray(eventIndices) && eventIndices.length > 0) {
      const idxSet = new Set(eventIndices);
      const filtered = state.piece.events.filter((ev) => idxSet.has(ev.event_index));
      if (filtered.length > 0) {
        events = filtered;
        startBeat = filtered[0].onset_beats;
        const last = filtered[filtered.length - 1];
        endBeat = last.onset_beats + last.duration_beats;
      }
    }
    if (!events.length) return false;

    const cmdPerfStart = performance.now();
    await ensureAudioContext();

    const secondsPerBeat = 60.0 / (state.piece.tempo_bpm * state.speed);
    const leadInSec = 0.06;
    const baseCtxTime = audioCtx.currentTime + leadInSec;
    const cmdToScheduleMs = performance.now() - cmdPerfStart;

    const totalScopeBeats = Math.max(0.25, endBeat - startBeat);
    playbackStartCtxTime = baseCtxTime;
    playbackEndCtxTime = baseCtxTime + totalScopeBeats * secondsPerBeat;
    playbackSchedule = [];
    syncDriftsMs = [];

    if (state.metronomeEnabled && !fromTeacher) {
      const beatCount = Math.round(totalScopeBeats);
      for (let b = 0; b < beatCount; b += 1) {
        const beatTime = baseCtxTime + b * secondsPerBeat;
        const isDownbeat = (Math.round(startBeat) + b) % state.piece.meter[0] === 0;
        scheduleMetronomeClick(audioCtx, beatTime, isDownbeat);
      }
    }

    for (const ev of events) {
      const relStartSec = (ev.onset_beats - startBeat) * secondsPerBeat;
      const durSec = ev.duration_beats * secondsPerBeat;
      const startCtx = baseCtxTime + relStartSec;
      const endCtx = startCtx + durSec;
      if (ev.kind === "note") scheduleOrganNote(audioCtx, ev.pitch, startCtx, durSec * 0.94);
      playbackSchedule.push({ ev, startCtx, endCtx, loggedSync: false });
    }

    state.isPlaying = true;
    els.btnPlayLabel.textContent = "עצור";
    const playIcon = els.btnPlayToggle.querySelector(".btn-icon");
    if (playIcon) playIcon.textContent = "■";
    els.btnStop.disabled = false;
    els.demoProgressWrap.hidden = false;
    els.demoProgressFill.style.width = "0%";
    els.playbackStateText.textContent = `מנגן הדגמה (${Math.round(state.speed * 100)}%)`;
    setEmmaPresence("prominent");
    setEmmaMood("demo", "אמה מדגימה…");
    updateTeacherPrompt();
    if (scope) announce(`מתחילה הדגמה: ${scope.title_he}`);

    els.syncTelemetry.textContent =
      `זמן תזמון פקודה→AudioContext: ${cmdToScheduleMs.toFixed(1)}ms (טלמטריית דפדפן בלבד; אינו מחליף בדיקת חומרה בשער 0B).`;

    return new Promise((resolve) => {
      demoCompletionResolver = resolve;

      function tick() {
        if (!state.isPlaying || !audioCtx) return;
        const now = audioCtx.currentTime;
        const totalDur = Math.max(0.05, playbackEndCtxTime - playbackStartCtxTime);
        const pct = Math.max(0, Math.min(100, ((now - playbackStartCtxTime) / totalDur) * 100));
        els.demoProgressFill.style.width = `${pct.toFixed(1)}%`;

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
              setActiveVisual(ev.event_index, ev.pitch, `${ev.hebrew_name_with_octave} (${ev.spelling})`, barText, ev.fingering || null);
            } else {
              setActiveVisual(ev.event_index, null, "הפסקה", barText, null);
            }
          }
        }
        playbackRafId = window.requestAnimationFrame(tick);
      }
      playbackRafId = window.requestAnimationFrame(tick);
    });
  }

  function stopDemo(finishedNaturally = false) {
    if (playbackRafId !== null) {
      window.cancelAnimationFrame(playbackRafId);
      playbackRafId = null;
    }
    releaseAllAudioNodes();
    const wasPlaying = state.isPlaying;
    state.isPlaying = false;
    const pendingResolve = demoCompletionResolver;
    demoCompletionResolver = null;

    els.btnPlayLabel.textContent = "נגן";
    const playIcon = els.btnPlayToggle.querySelector(".btn-icon");
    if (playIcon) playIcon.textContent = "▶";
    els.btnStop.disabled = true;
    els.demoProgressWrap.hidden = true;
    els.demoProgressFill.style.width = "0%";

    if (wasPlaying) {
      clearActiveVisual();
      els.playbackStateText.textContent = finishedNaturally ? "ההדגמה הסתיימה" : "ההדגמה נעצרה";
      if (!state.privateLessonActive) {
        setEmmaMood(state.mode === "wait_for_note" ? "listening" : "idle");
      }
      if (syncDriftsMs.length > 0) {
        const sorted = [...syncDriftsMs].sort((a, b) => a - b);
        const median = sorted[Math.floor(sorted.length / 2)];
        const max = sorted[sorted.length - 1];
        els.syncTelemetry.textContent =
          `דגימות סנכרון חזותי (${sorted.length} אירועים, שעון דפדפן בלבד): חציון ${median.toFixed(1)}ms, מקסימום ${max.toFixed(1)}ms.`;
      }
      updateTeacherPrompt();
      const desiredMarker = getDesiredStaffMarkerEventIndex();
      if (desiredMarker !== null) updateStaffMarker(desiredMarker);
      announce(finishedNaturally ? "ההדגמה הסתיימה" : "ההדגמה נעצרה");

      // After a regular demo ends naturally in Learning mode, Emma explicitly hands off to the learner!
      if (finishedNaturally && !state.privateLessonActive && state.mode === "wait_for_note" && state.piece) {
        const scopeNotes = getScopeNotes();
        const targetNote = scopeNotes[state.waitCursor] || scopeNotes[0];
        if (!state.practiceActive) {
          startPracticeAttempt({ preserveFeedback: true, announceCoach: false });
        }
        if (targetNote) {
          const fingerHe = targetNote.fingering ? ` (אצבע ${targetNote.fingering})` : "";
          const fingerEn = targetNote.fingering ? `, with finger ${targetNote.fingering}` : "";
          setEmmaPresence("prominent");
          setEmmaMood("listening", "תורך לנגן!");
          if (els.teacherPromptMain) {
            els.teacherPromptMain.textContent = `תורך עכשיו! התחל מ־${targetNote.hebrew_name_with_octave}${fingerHe}`;
          }
          setFeedback({
            tone: "neutral",
            headline: `תורך לנגן! התחל מהתו ${targetNote.hebrew_name_with_octave}${fingerHe}.`,
            action: "נגן בקצב שלך — אמה מקשיבה לך.",
          });
          speakCoachEnglish(`Now it's your turn! Start by playing ${solfegeNameForMidi(targetNote.pitch)}${fingerEn}.`, { delayMs: 140 });
        }
      }
    }

    if (typeof pendingResolve === "function") {
      pendingResolve(Boolean(finishedNaturally));
    }
  }

  // ---------------------------------------------------------------------------
  // Practice Modes, Retention Check & Server Evaluation
  // ---------------------------------------------------------------------------
  function resetPracticeState({ clearFeedback = false } = {}) {
    cancelCoachTimers();
    releaseAllAudioNodes();
    state.practiceActive = false;
    state.countInActive = false;
    state.waitCursor = 0;
    state.waitWrongCount = 0;
    state.waitMistakes = [];
    state.lastWaitMatched = null;
    state.noteConsecutiveWrong = 0;
    state.waitStreak = 0;
    state.recordedNotes = [];
    state.activeHeldPitches.clear();
    state.hintsUsed = 0;
    state.hintKeyPitch = null;
    state.disconnectedMidAttempt = false;
    state.lastAttemptId = null;
    els.btnPracticeFinish.disabled = true;
    els.enjoymentRow.hidden = true;
    updateHintCounterUI();
    updateStreakUI();
    clearActiveVisual();
    updateProgressMetric();
    if (clearFeedback) {
      els.metricAccuracy.textContent = "—";
      els.metricRhythm.textContent = state.mode === "rhythm_practice" ? "ממתין" : "—";
    }
  }

  async function startPracticeAttempt({ preserveFeedback = false, announceCoach = false } = {}) {
    if (!state.piece) return;
    if (state.mode === "summary") {
      setMode(state.lastPlayMode || "wait_for_note", { fromUserClick: true });
      return;
    }
    stopDemo();
    resetPracticeState({ clearFeedback: !preserveFeedback });

    const scopeNotes = getScopeNotes();
    if (!scopeNotes.length) return;

    state.practiceActive = true;
    state.attemptStartPerfS = performance.now() / 1000.0;
    els.btnPracticeFinish.disabled = state.mode === "free_practice";
    updateProgressMetric();

    if (state.mode === "free_practice") {
      els.playbackStateText.textContent = "תרגול חופשי פעיל";
      updateTeacherPrompt();
      setFeedback({
        tone: "neutral",
        headline: "תרגול חופשי פעיל — ללא ציונים וללא משוב כפוי.",
        action: "נגן בחופשיות באורגן או במקלדת הווירטואלית.",
      });
      return;
    }

    if (state.mode === "wait_for_note") {
      const first = scopeNotes[0];
      const fullMelody = isFullMelodyActive();
      els.playbackStateText.textContent = fullMelody
        ? "מנגינה מלאה — מוכן לנגינה"
        : `המתנה לתו 1 מתוך ${scopeNotes.length}`;
      renderStaff();
      updateStaffMarker(getDesiredStaffMarkerEventIndex() ?? first.event_index);
      updateTeacherPrompt();
      if (!preserveFeedback) {
        setFeedback({
          tone: "neutral",
          headline: `מוכן לנגינה — נגן את ${first.hebrew_name} (${first.spelling}) באורגן או במקלדת.`,
          action: fullMelody
            ? "נגן את המנגינה ברצף — ללא הפרעות תוך כדי הנגינה."
            : "ללא לחץ זמן — לומדים תו אחרי תו. ההשלמה נמדדת בנפרד מהמבחן העצמאי.",
        });
      }
      if (announceCoach) {
        coachAnnounceStepStart();
      }
      return;
    }

    if (state.mode === "rhythm_practice") {
      await ensureAudioContext();
      const spb = 60.0 / (state.piece.tempo_bpm * state.speed);
      const countBeats = state.piece.meter[0];
      const baseCtx = audioCtx.currentTime + 0.06;
      const scope = getCurrentScope();
      const phraseBeats = Math.round(scope.end_beat - scope.start_beat);

      for (let b = 0; b < countBeats + phraseBeats; b += 1) {
        scheduleMetronomeClick(audioCtx, baseCtx + b * spb, b % countBeats === 0);
      }

      state.countInActive = true;
      state.countInEndPerfS = performance.now() / 1000.0 + 0.06 + countBeats * spb;
      els.playbackStateText.textContent = "ספירה מקדימה: 1…";
      updateTeacherPrompt();
      setFeedback({
        tone: "warning",
        headline: "ספירה מקדימה (4 פעמות) — הקשב למטרונום והתחל לנגן לאחר 4!",
        action: "בסיום לחץ ״סיים ובדוק״.",
      });

      for (let b = 0; b < countBeats; b += 1) {
        countInTimers.push(
          window.setTimeout(() => {
            if (!state.practiceActive) return;
            els.playbackStateText.textContent = `ספירה מקדימה: ${b + 1} / ${countBeats}`;
            els.teacherPromptMain.textContent = `ספירה מקדימה: ${b + 1} מתוך ${countBeats}`;
          }, Math.round((0.06 + b * spb) * 1000))
        );
      }
      countInTimers.push(
        window.setTimeout(() => {
          if (!state.practiceActive) return;
          state.countInActive = false;
          els.playbackStateText.textContent = "תרגול קצב פעיל — נגן עכשיו!";
          updateTeacherPrompt();
          setFeedback({
            tone: "neutral",
            headline: "נגן את המקטע בקצב המטרונום!",
            action: "המשוב יוצג בסיכום בסיום המקטע.",
          });
        }, Math.round((0.06 + countBeats * spb) * 1000))
      );
      return;
    }

    if (state.mode === "retention_check") {
      els.playbackStateText.textContent = "מבחן שימור פעיל — ללא רמזים";
      updateTeacherPrompt();
      setFeedback({
        tone: state.priorDemoUsedForRetention ? "warning" : "neutral",
        headline: state.priorDemoUsedForRetention
          ? "מבחן שימור פעיל (הופעלה הדגמה מקדימה ולכן לא ייחשב שימור נקי)."
          : "מבחן שימור פעיל — נגן את המקטע ולחץ ״סיים ובדוק״.",
        action: "סף שימור: 80% ומעלה.",
      });
      return;
    }

    if (state.mode === "independent_test") {
      els.playbackStateText.textContent = "מבחן עצמאי פעיל — ללא רמזים";
      updateTeacherPrompt();
      setFeedback({
        tone: "neutral",
        headline: "מבחן עצמאי פעיל — נגן את המשפט כולו ולחץ ״סיים ובדוק״.",
        action: "אין משוב ביניים במהלך הביצוע.",
      });
    }
  }

  async function requestHint(hintType) {
    closePopover(els.hintsPopover);
    if (!state.piece || !state.practiceActive) {
      setFeedback({
        tone: "warning",
        headline: "התחל ניסיון תרגול לפני בקשת רמז.",
        action: "לחץ ״התחל תרגול״.",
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
        ? " (הופך ניסיון זה למודרך)"
        : state.mode === "retention_check"
          ? " (מבטל שימור נקי)"
          : "";

    if (hintType === "show_note_name" && targetNote) {
      setFeedback({
        tone: "warning",
        headline: `רמז (+1): התו המבוקש הוא ${targetNote.hebrew_name_with_octave} (${targetNote.spelling}).${convertedNote}`,
        expected: targetNote.hebrew_name_with_octave,
        action: "נגן את התו המבוקש.",
      });
    } else if (hintType === "highlight_key_or_note" && targetNote) {
      state.hintKeyPitch = targetNote.pitch;
      updateStaffMarker(targetNote.event_index);
      highlightKeyboardPitch(state.activePitch, targetNote.pitch);
      setFeedback({
        tone: "warning",
        headline: `רמז (+1): הקליד המבוקש מסומן ב־★.${convertedNote}`,
        action: "לחץ על הקליד המסומן.",
      });
    } else if (hintType === "replay_note_or_phrase" && targetNote) {
      const remainingIndices = scopeNotes.slice(state.mode === "wait_for_note" ? state.waitCursor : 0).map((n) => n.event_index);
      setFeedback({
        tone: "warning",
        headline: `רמז (+1): מושמע מהתו הנוכחי (${targetNote.hebrew_name_with_octave}) והתווים שאחריו.${convertedNote}`,
        action: "הקשב ונגן את התו הזה ואת כל התווים הבאים אחריו.",
      });
      await startDemo(0.75, { isHint: true, eventIndices: remainingIndices });
      if (state.mode === "wait_for_note" && state.practiceActive) {
        updateStaffMarker(targetNote.event_index);
      }
    } else if (hintType === "extra_full_demo") {
      setFeedback({
        tone: "warning",
        headline: `רמז (+1): מושמעת הדגמה מלאה של המקטע.${convertedNote}`,
        action: "הקשב והמשך לנגן מיד בסיומה.",
      });
      await startDemo(null, { isHint: true });
    }
  }

  const midiLiveLogLines = [];

  function appendMidiLiveLog(ev, noteHe) {
    if (!els.midiLiveLog) return;
    const chDisplay = typeof ev.channel === "number" ? ev.channel + 1 : 1;
    const velDisplay = typeof ev.velocity === "number" ? ev.velocity : "?";
    const src = ev.simulated ? "virtual" : (ev.source || "midi");
    const ts = new Date().toLocaleTimeString("en-GB", { hour12: false });
    midiLiveLogLines.unshift(`${ts} | ${noteHe} (MIDI ${ev.pitch}) | vel=${velDisplay} | ch=${chDisplay} | ${src}`);
    if (midiLiveLogLines.length > 12) midiLiveLogLines.length = 12;
    els.midiLiveLog.textContent = midiLiveLogLines.join("\n");
  }

  function handleIncomingNoteOn(ev) {
    // Always show real hardware MIDI activity on keyboard + status pill immediately (even during Private Lesson!)
    const noteHe = hebrewNameForMidi(ev.pitch);
    appendMidiLiveLog(ev, noteHe);
    const nowMs = performance.now();
    const lastFlash = state.lastVisualFlashByPitch.get(ev.pitch) || 0;
    if (nowMs - lastFlash > 60) {
      state.lastVisualFlashByPitch.set(ev.pitch, nowMs);
      state.activePitch = ev.pitch;
      highlightKeyboardPitch(ev.pitch, state.hintKeyPitch);
      els.activeNoteText.textContent = `${noteHe} (MIDI ${ev.pitch})`;
    }
    if (!ev.simulated && state.midiStatus.mode === "real_hardware") {
      const chDisplay = typeof ev.channel === "number" ? ev.channel + 1 : 1;
      els.midiStatusPill.dataset.connected = "true";
      els.midiStatusPill.dataset.error = "false";
      els.midiStatusPill.textContent = `● MIDI מחובר · ${noteHe}`;
      if (els.settingsMidiStatus) {
        els.settingsMidiStatus.textContent = `● אורגן מחובר: ${state.midiStatus.device_name} · נקלט ${noteHe} (MIDI ${ev.pitch}, ערוץ ${chDisplay})`;
      }
    }

    if (state.diagOpen) {
      recordDiagnosisPitch(ev.pitch);
      return;
    }
    if (state.isPlaying) return;

    // Route live organ / virtual key presses directly to authoritative Private Lesson engine!
    if (state.privateLessonActive) {
      if (ev.simulated) {
        ensureAudioContext().then(() => {
          scheduleOrganNote(audioCtx, ev.pitch, audioCtx.currentTime + 0.005, 0.28, 0.22);
        });
      }
      const plSt = state.privateLessonState?.state;
      if (plSt === "GREETING" || plSt === "DEMONSTRATE" || plSt === "EXPLAIN") {
        setFeedback({
          tone: "neutral",
          headline: `נקלט ${noteHe} מהאורגן — המתן רגע לסיום ההדגמה של אמה.`,
        });
      } else if (plSt === "REVIEW" && !state.privateLessonState?.pending_auto_action) {
        const offers = state.privateLessonState?.decision?.offer_actions || [];
        const coord = getTeacherAudio();
        if (offers.includes("continue_guided") && (!coord || !coord.isBusy)) {
          sendPrivateLessonEvent({ event_type: "continue_guided" });
          return;
        }
      }
      sendPrivateLessonEvent({
        event_type: "note_on",
        pitch: ev.pitch,
        velocity: ev.velocity ?? null,
        duration_s: ev.duration_s ?? null,
        channel: typeof ev.channel === "number" ? ev.channel : null,
        host_monotonic_s: typeof ev.host_monotonic_s === "number" ? ev.host_monotonic_s : null,
      });
      return;
    }

    // If user starts playing the real organ while viewing Summary, return immediately to play view!
    if (state.mode === "summary" && !ev.simulated) {
      setMode(state.lastPlayMode || "wait_for_note");
    }

    if (ev.simulated) {
      ensureAudioContext().then(() => {
        scheduleOrganNote(audioCtx, ev.pitch, audioCtx.currentTime + 0.005, 0.28, 0.22);
      });
    }

    if (!ev.simulated && state.midiStatus.mode === "real_hardware") {
      if (typeof ev.server_wall_ms === "number") {
        const srvWall = ev.server_wall_ms;
        window.requestAnimationFrame(() => {
          const visualLatencyMs = Math.max(0, Date.now() - srvWall);
          const acInfo = audioCtx
            ? {
                base_latency_ms: typeof audioCtx.baseLatency === "number" ? Number((audioCtx.baseLatency * 1000).toFixed(2)) : null,
                output_latency_ms: typeof audioCtx.outputLatency === "number" ? Number((audioCtx.outputLatency * 1000).toFixed(2)) : null,
                sample_rate: audioCtx.sampleRate,
              }
            : null;
          fetch("/api/midi/gate-0b-visual-latency", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ latency_ms: visualLatencyMs, audio_context_info: acInfo }),
          }).catch(() => {});
        });
      }
    }

    if (!state.practiceActive) {
      if (state.mode === "wait_for_note" && state.piece) {
        // In Learning mode, NEVER block on a missing "התחל תרגול" button — start immediately on organ play!
        if (els.practiceActionRow) els.practiceActionRow.hidden = false;
        startPracticeAttempt({ preserveFeedback: true, announceCoach: false });
      } else {
        if (!ev.simulated && state.mode !== "demo" && state.mode !== "free_practice" && state.mode !== "summary") {
          if (els.practiceActionRow) els.practiceActionRow.hidden = false;
          setFeedback({
            tone: "neutral",
            headline: `נקלט ${noteHe} מהאורגן.`,
            action: "לחץ ״התחל תרגול״ כדי להתחיל את הבדיקה.",
          });
        }
        return;
      }
    }

    if (state.mode === "demo" || state.mode === "free_practice" || state.mode === "summary") return;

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
    updateProgressMetric();

    if (state.mode === "wait_for_note") {
      const scopeNotes = getScopeNotes();
      const expected = scopeNotes[state.waitCursor];
      if (!expected) return;

      // Ignore spurious hardware key-contact bounce or dual-channel layer echo of the just-matched note.
      // Even when the next expected note has the SAME pitch (e.g. quarter E4 -> half E4), filter dual-channel
      // echo (<=50ms) and ultra-short hardware contact bounce (0.5..45ms) so Note #1 never steals Note #2!
      if (state.lastWaitMatched && ev.pitch === state.lastWaitMatched.pitch) {
        const dtPrev = onsetS - state.lastWaitMatched.ts;
        const isDualCh =
          typeof ev.channel === "number" &&
          typeof state.lastWaitMatched.channel === "number" &&
          ev.channel !== state.lastWaitMatched.channel &&
          dtPrev >= 0 &&
          dtPrev <= 0.05;
        const bounceLimitS = ev.pitch !== expected.pitch ? 0.12 : 0.045;
        const isBounce = !ev.simulated && dtPrev >= 0.0005 && dtPrev <= bounceLimitS;
        if (isDualCh || isBounce) {
          state.recordedNotes.pop();
          state.activeHeldPitches.delete(ev.pitch);
          return;
        }
      }

      if (ev.pitch !== expected.pitch) {
        state.waitWrongCount += 1;
        state.noteConsecutiveWrong += 1;
        state.waitStreak = 0;
        const playedHe = hebrewNameForMidi(ev.pitch);
        const playedDetail = !ev.simulated
          ? `${playedHe} (MIDI ${ev.pitch} · ערוץ ${(typeof ev.channel === "number" ? ev.channel + 1 : 1)})`
          : playedHe;
        const playedSolfege = solfegeNameForMidi(ev.pitch);
        const expectedSolfege = solfegeNameForMidi(expected.pitch);
        if (state.noteConsecutiveWrong === 1) {
          state.waitMistakes.push({
            noteNumber: state.waitCursor + 1,
            eventIndex: expected.event_index,
            expectedHe: expected.hebrew_name_with_octave,
            playedHe,
            expectedSolfege,
            playedSolfege,
          });
        }
        const diff = ev.pitch - expected.pitch;
        const dirHe = diff > 0 ? "שמאלה (נמוך יותר)" : "ימינה (גבוה יותר)";
        const dirEn = diff > 0 ? "to the left" : "to the right";
        const fingerEn = expected.fingering ? `, finger ${expected.fingering}` : "";

        // Track recurring transition trouble (e.g. D4 -> E4)
        const transKey = state.lastMatchedPitch !== null ? `${state.lastMatchedPitch}->${expected.pitch}` : null;
        let recurringTransMsg = "";
        if (transKey && state.noteConsecutiveWrong === 1) {
          state.transitionTroubleCounts[transKey] = (state.transitionTroubleCounts[transKey] || 0) + 1;
          if (state.transitionTroubleCounts[transKey] >= 2) {
            const fromHe = hebrewNameForMidi(state.lastMatchedPitch);
            recurringTransMsg = ` שמתי לב שהמעבר מ־${fromHe} ל־${expected.hebrew_name} חוזר קצת — ניקח אותו בנחת.`;
          }
        }
        const styleCopy = getStyleCopy();
        state.lastWaitNotePerfMs = performance.now();
        setEmmaPresence("prominent");

        // Progressive Teacher Feedback (Section 5):
        // 1st wrong -> show note & direction + amber stop marker; 2nd wrong -> highlight target key;
        // 3rd+ wrong -> demonstrate THIS note AND all following notes so learner continues smoothly from here!
        renderStaff();
        updateStaffMarker(expected.event_index);
        if (state.noteConsecutiveWrong === 1) {
          setEmmaMood("mistake", "נתקן יחד");
          setFeedback({
            tone: "error",
            headline: `${styleCopy.mistake(expected.hebrew_name_with_octave)}${recurringTransMsg}`,
            expected: expected.hebrew_name_with_octave,
            played: playedDetail,
            action: `זוז ${dirHe} אל ${expected.hebrew_name_with_octave} והמשך מיד הלאה.`,
          });
          speakCoachEnglish(`That was ${playedSolfege}. Play ${expectedSolfege} ${dirEn}${fingerEn}, then keep going.`);
        } else if (state.noteConsecutiveWrong === 2) {
          state.hintKeyPitch = expected.pitch;
          highlightKeyboardPitch(ev.pitch, expected.pitch);
          setEmmaMood("mistake", "נתקן יחד");
          showProactiveSlowerOffer("ננסה לאט יותר?");
          setFeedback({
            tone: "warning",
            headline: `טעות שנייה ברצף — הקליד הנכון (${expected.hebrew_name_with_octave}) מואר במקלדת.`,
            expected: expected.hebrew_name_with_octave,
            played: playedHe,
            action: `לחץ על הקליד המסומן ב־★ (${expected.hebrew_name}) והמשך לנגן את שאר המקטע.`,
          });
          speakCoachEnglish(`Look at the highlighted key. Play ${expectedSolfege}${fingerEn}, then keep going.`);
        } else {
          state.hintKeyPitch = expected.pitch;
          highlightKeyboardPitch(ev.pitch, expected.pitch);
          hideProactiveOffer();
          setEmmaMood("demo", "אמה מדגימה…");
          const remainingIndices = scopeNotes.slice(state.waitCursor).map((n) => n.event_index);
          setFeedback({
            tone: "warning",
            headline: `מדגימה מהתו שעצרנו בו (${expected.hebrew_name_with_octave}) והתווים שאחריו.`,
            expected: expected.hebrew_name_with_octave,
            played: playedHe,
            action: `הקשב ונגן את ${expected.hebrew_name} ואת כל התווים הבאים אחריו.`,
          });
          startDemo(0.75, { isHint: true, eventIndices: remainingIndices }).then(() => {
            if (state.mode === "wait_for_note" && state.practiceActive) {
              setEmmaMood("listening", "אמה מקשיבה…");
              renderStaff();
              updateStaffMarker(expected.event_index);
            }
          });
        }
        return;
      }

      const recovered = state.noteConsecutiveWrong > 0;
      state.lastWaitMatched = {
        pitch: ev.pitch,
        ts: onsetS,
        channel: typeof ev.channel === "number" ? ev.channel : null,
      };
      state.lastMatchedPitch = expected.pitch;
      state.lastWaitNotePerfMs = performance.now();
      state.manualHesitationNotedForCursor = -1;
      state.noteConsecutiveWrong = 0;
      state.hintKeyPitch = null;
      state.waitCursor += 1;
      state.waitStreak += 1;
      const upcomingAfterMatch = scopeNotes[state.waitCursor] || null;
      const isRepeatedPitchNext = Boolean(upcomingAfterMatch && upcomingAfterMatch.pitch === expected.pitch);
      flashKeyboardCorrect(ev.pitch, { repeatedNext: isRepeatedPitchNext });
      updateProgressMetric();

      if (state.waitCursor >= scopeNotes.length) {
        finishPracticeAttempt();
      } else {
        const nextNote = upcomingAfterMatch;
        const fullMelody = isFullMelodyActive();
        renderStaff();
        const desiredMarker = getDesiredStaffMarkerEventIndex();
        updateStaffMarker(desiredMarker ?? nextNote.event_index);
        els.playbackStateText.textContent = fullMelody
          ? "מנגן את המנגינה המלאה…"
          : `המתנה לתו ${state.waitCursor + 1} מתוך ${scopeNotes.length}`;
        updateTeacherPrompt();
        const nextSolfege = solfegeNameForMidi(nextNote.pitch);
        const nextFingerEn = nextNote.fingering ? `, finger ${nextNote.fingering}` : "";
        const styleCopy = getStyleCopy();
        const repeatNoteCue = isRepeatedPitchNext
          ? (nextNote.duration_beats >= 2 ? " (שוב · תו ארוך)" : " (שוב)")
          : "";
        // Knowing when NOT to intervene: compact Emma to quiet listening while flowing!
        setEmmaPresence("quiet");
        if (recovered) {
          setEmmaMood("happy", "תוקן יפה!");
          hideProactiveOffer();
          setFeedback({
            tone: "success",
            headline: `✓ תוקן! המשך עכשיו אל ${nextNote.hebrew_name_with_octave}${repeatNoteCue} והלאה ללא הפסקה.`,
          });
          speakCoachEnglish(`Good — next is ${nextSolfege}, keep going.`);
        } else if (state.waitStreak > 0 && state.waitStreak % 5 === 0) {
          // Silent warm encouragement on a clean streak — zero audio interruption!
          setEmmaMood("happy", "רצף מעולה ✨");
          setFeedback({
            tone: "success",
            headline: styleCopy.streak(state.waitStreak),
            action: `הבא: ${nextNote.hebrew_name}${repeatNoteCue}`,
          });
        } else if (fullMelody) {
          setEmmaMood("listening", styleCopy.quietListen);
          setFeedback({
            tone: "neutral",
            headline: "מנגן את המנגינה המלאה — אמה מקשיבה לך.",
          });
        } else {
          setEmmaMood("listening", styleCopy.quietListen);
          setFeedback({
            tone: "success",
            headline: `✓ ${expected.hebrew_name_with_octave}`,
            action: `הבא: ${nextNote.hebrew_name}${repeatNoteCue}`,
          });
          const isIntroStep = state.currentStepId === "step_single_note" || state.currentStepId === "step_short_seq";
          if (isIntroStep && state.waitCursor <= 2) {
            speakCoachEnglish(`Good! Next, ${nextSolfege}${nextFingerEn}.`);
          }
        }
      }
      return;
    }

    els.playbackStateText.textContent =
      state.mode === "rhythm_practice"
        ? `תרגול קצב — נקלטו ${state.recordedNotes.length} תווים`
        : state.mode === "retention_check"
          ? `מבחן שימור — נקלטו ${state.recordedNotes.length} תווים`
          : `מבחן עצמאי — נקלטו ${state.recordedNotes.length} תווים`;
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
    if (state.privateLessonActive) {
      const coord = getTeacherAudio();
      if (coord) coord.cancelAll();
      sendPrivateLessonEvent({ event_type: "disconnect", reason });
      return;
    }
    if (!state.practiceActive) return;

    state.disconnectedMidAttempt = true;
    state.practiceActive = false;
    releaseAllAudioNodes();
    els.btnPracticeFinish.disabled = true;
    els.playbackStateText.textContent = "הושהה עקב ניתוק התקן";
    setFeedback({
      tone: "warning",
      headline: "חיבור האורגן נותק באמצע הניסיון.",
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
          profile_id: state.activeProfileId,
          piece_id: state.piece.id,
          phrase_id: scope?.phrase_id ?? null,
        }),
      });
      const data = await resp.json();
      if (data?.block) renderBlockStatus(data.block);
    } catch (_err) {
      // Ignore
    }
  }

  function renderBlockStatus(block) {
    if (!block) {
      els.metricBlockStatus.textContent = "—";
      return;
    }
    const labels = {
      IN_PROGRESS: `${block.independent_passes}/2 הצלחות עצמאיות`,
      ALLOW_THIRD_TRY: `מותר ניסיון 3 (${block.independent_passes}/2)`,
      INDEPENDENT_PASSED: "עבר מבחן עצמאי! (2/2)",
      RETURN_TO_PRACTICE: "חזור לתרגול מודרך",
      RESET_BY_INTERVENTION: "בלוק אופס עקב התערבות",
    };
    els.metricBlockStatus.textContent = labels[block.block_status] || block.block_status;
  }

  async function finishPracticeAttempt() {
    if (!state.piece) return;
    const myEvalSeq = ++attemptEvalSeq;
    const attemptMode = state.mode;
    state.lastPlayMode = attemptMode;
    releaseAllAudioNodes();
    state.practiceActive = false;
    els.btnPracticeFinish.disabled = true;

    const scope = getCurrentScope();
    const stepObj = state.lessonBundle?.steps?.find((s) => s.step_id === state.currentStepId);
    const activeDurS = Math.max(0, performance.now() / 1000.0 - state.attemptStartPerfS);

    // Retention check uses dedicated /api/lesson/retention endpoint
    if (attemptMode === "retention_check") {
      try {
        const resp = await fetch("/api/lesson/retention", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            profile_id: state.activeProfileId,
            piece_id: state.piece.id,
            phrase_id: scope?.phrase_id ?? null,
            step_id: state.currentStepId,
            performed_notes: state.recordedNotes,
            hints_used: state.hintsUsed,
            prior_demo_used: state.priorDemoUsedForRetention,
            disconnected: state.disconnectedMidAttempt,
          }),
        });
        if (myEvalSeq !== attemptEvalSeq) return;
        const data = await resp.json();
        if (myEvalSeq !== attemptEvalSeq) return;
        const ret = data.retention;
        if (data.profile) {
          state.activeProfile = data.profile;
          renderProfilesUI();
        }
        if (ret) {
          const accText = ret.accuracy_ratio ? `${ret.accuracy_percent}% (${ret.accuracy_ratio})` : "—";
          els.metricAccuracy.textContent = accText;
          els.metricRhythm.textContent = "—";
          els.metricBlockStatus.textContent = ret.clean_retention ? "שימור עבר!" : "מדד עזר נפרד";

          state.lastSummary = {
            mode: attemptMode,
            stepTitle: stepObj?.title_he || "",
            scopeTitle: scope?.title_he || "",
            tone: ret.clean_retention ? "success" : "warning",
            statusLabel: ret.clean_retention ? "שימור הושג (80%+)" : "מומלץ חזרה קצרה",
            headline: ret.headline_he,
            accuracyText: accText,
            rhythmRelevant: false,
            rhythmText: "—",
            hintsOverlapText: `${state.hintsUsed} רמזים`,
            recommendation: ret.action_he || "חזור על המקטע בקצב רגוע.",
            showEnjoyment: false,
          };

          setFeedback({
            tone: ret.clean_retention ? "success" : "warning",
            headline: ret.headline_he,
            action: ret.action_he,
          });
          setMode("summary", { preserveSummary: true });
          announce(ret.headline_he);
        }
      } catch (err) {
        setFeedback({ tone: "error", headline: `שגיאה בבדיקת השימור: ${String(err)}` });
      }
      return;
    }

    const payload = {
      profile_id: state.activeProfileId,
      step_id: state.currentStepId,
      active_duration_s: activeDurS,
      piece_id: state.piece.id,
      phrase_id: scope?.phrase_id ?? null,
      mode: attemptMode,
      performed_notes: state.recordedNotes,
      hints_used: state.hintsUsed,
      speed_scale: state.speed,
      count_in_end_s: state.countInEndPerfS,
      tolerance_beats: 0.25,
      latency_offset_s: 0.0,
      disconnected: state.disconnectedMidAttempt,
    };

    const endpoint =
      attemptMode === "independent_test"
        ? "/api/practice/independent-block"
        : "/api/practice/evaluate";
    if (attemptMode === "independent_test") payload.action = "record";

    try {
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (myEvalSeq !== attemptEvalSeq) return;
      const data = await resp.json();
      if (myEvalSeq !== attemptEvalSeq) return;
      const ev = data.evaluation;
      const block = data.block || null;
      state.lastAttemptId = data.attempt_id || null;

      if (data.profile) {
        state.activeProfile = data.profile;
        renderProfilesUI();
      }
      if (!ev) {
        setFeedback({ tone: "error", headline: data.error || "שגיאה בהערכת הניסיון." });
        return;
      }

      const accText = ev.alignment
        ? `${ev.alignment.accuracy_percent}% (${ev.alignment.accuracy_ratio})`
        : "—";
      const rhythmText = ev.rhythm
        ? `${ev.rhythm.rhythm_accuracy_percent}% (סטייה ${ev.rhythm.mean_abs_deviation_beats} פעמות)`
        : "— (ללא ציון קצב)";
      const ovCount = ev.overlap_and_duration?.overlap_count ?? 0;
      const hintsOvText = `${ev.hints_used ?? 0} רמזים · ${ovCount} חפיפות`;

      els.metricAccuracy.textContent = accText;
      els.metricRhythm.textContent = ev.rhythm ? `${ev.rhythm.rhythm_accuracy_percent}%` : "—";
      els.metricHintsOverlap.textContent = hintsOvText;

      let statusLabel = "הניסיון הושלם";
      if (block) {
        renderBlockStatus(block);
        statusLabel = els.metricBlockStatus.textContent;
      } else if (attemptMode === "wait_for_note" || attemptMode === "rhythm_practice") {
        statusLabel = ev.guided_passed ? "✓ עבר תרגול מודרך" : "מומלץ חזרה נוספת";
        els.metricBlockStatus.textContent = statusLabel;
      } else {
        els.metricBlockStatus.textContent = "—";
      }

      const fb = ev.feedback || {};
      let tone = "neutral";
      if (fb.focus_type === "all_good" || fb.focus_type === "all_good_rhythm") tone = "success";
      else if (fb.focus_type === "disconnected" || fb.focus_type === "rhythm_deviation" || ev.converted_to_guided) tone = "warning";
      else if (fb.focus_type === "wrong_note" || fb.focus_type === "missing_note" || fb.focus_type === "extra_note") tone = "error";

      let headline = fb.headline || "הניסיון הושלם.";
      if (ev.converted_to_guided) headline += " (הומר למודרך עקב שימוש ברמז)";

      let recommendation = fb.action || "אפשר לחזור על המקטע או להתקדם לשלב הבא.";
      if (fb.focus_type === "wrong_note" && fb.expected && fb.played) {
        recommendation = `התמקד במעבר אל ${fb.expected} (נוגן ${fb.played}). ${recommendation}`;
      }

      state.lastSummary = {
        mode: attemptMode,
        stepTitle: stepObj?.title_he || "",
        scopeTitle: scope?.title_he || "",
        tone,
        statusLabel,
        headline,
        accuracyText: accText,
        rhythmRelevant: Boolean(ev.rhythm),
        rhythmText,
        hintsOverlapText: hintsOvText,
        recommendation,
        showEnjoyment: Boolean(ev.scored && state.lastAttemptId),
      };

      setFeedback({
        tone,
        headline,
        action: fb.action || "",
        expected: fb.expected ?? null,
        played: fb.played ?? null,
        showEnjoyment: Boolean(ev.scored && state.lastAttemptId),
      });
      els.playbackStateText.textContent = "בדיקת הניסיון הושלמה";

      // §8: Guided wait_for_note NEVER forces a hard 90% restart and NEVER kicks learner out of לימוד!
      // Always give warm spoken + visual praise on clean completion and smoothly advance to next step/phrase/song!
      if (attemptMode === "wait_for_note") {
        const nTotal = getScopeNotes().length;
        const firstPassCorrect = Math.max(0, nTotal - state.waitWrongCount);
        const firstPassPct = nTotal > 0 ? Number(((firstPassCorrect / nTotal) * 100).toFixed(1)) : 100;
        els.metricAccuracy.textContent = `הושלם 100% · פעם 1: ${firstPassPct}%`;
        state.lastSummary.accuracyText = `השלמה 100% (${nTotal}/${nTotal}) · פעם ראשונה ${firstPassPct}% (${firstPassCorrect}/${nTotal})`;
        state.lastSummary.statusLabel = firstPassPct >= 100 ? "✓ הושלם נקי במודרך" : "✓ הושלם במודרך";
        state.lastSummary.tone = "success";

        const steps = state.lessonBundle?.steps || [];
        const curIdx = steps.findIndex((s) => s.step_id === state.currentStepId);
        const hasNextStep = state.selectedCatalogPieceId === "mary_had_a_little_lamb_c_major_rh" && curIdx >= 0 && curIdx + 1 < steps.length;
        const hadMistakes = state.waitWrongCount > 0;
        const scopeKey = `${state.selectedCatalogPieceId}:${state.currentStepId}:${state.selectedPhraseIndex}`;
        const prevAcc = state.lastScopeAccuracy[scopeKey];
        const improvedMsg =
          typeof prevAcc === "number" && firstPassPct > prevAcc + 2
            ? ` · שיפור מהניסיון הקודם (מ־${prevAcc}% ל־${firstPassPct}%)!`
            : "";
        state.lastScopeAccuracy[scopeKey] = firstPassPct;

        // Detect rushing (playing significantly faster than piece tempo with errors)
        let rushingHint = "";
        if (hadMistakes && state.recordedNotes.length >= 4 && state.piece) {
          const spanS = state.recordedNotes[state.recordedNotes.length - 1].onset_s - state.recordedNotes[0].onset_s;
          const expectedSpanS = (60.0 / (state.piece.tempo_bpm * state.speed)) * Math.max(1, nTotal - 1);
          if (spanS > 0.2 && spanS < expectedSpanS * 0.6) {
            rushingHint = " נראה שניגנת קצת מהר מדי — נאט מעט בקצב רגוע.";
          }
        }

        setEmmaPresence("prominent");
        if (hadMistakes) {
          state.lastSummary.statusLabel = "נדרש ביצוע נקי";
          state.lastSummary.tone = "warning";
          const wm = state.waitMistakes || [];
          state.lastMistakeEventIndices = new Set(wm.map((x) => x.eventIndex));
          renderStaff();
          const barSummaryHe = buildMeasureSummaryHe(wm.map((x) => x.eventIndex));
          const whereHe = wm.length
            ? wm.slice(0, 3).map((x) => `תו ${x.noteNumber} (צריך ${x.expectedHe}, נוגן ${x.playedHe})`).join(" · ")
            : "";
          const whereEn = wm.length === 1
            ? `note ${wm[0].noteNumber}, ${wm[0].expectedSolfege} (you played ${wm[0].playedSolfege})`
            : wm.length > 1
              ? wm.slice(0, 3).map((x) => `note ${x.noteNumber} (${x.expectedSolfege})`).join(" and ")
              : "this section";
          setEmmaMood("mistake", "נתקן יחד");
          showProactiveSlowerOffer("ננסה לאט יותר?");
          if (els.teacherPromptMain) {
            els.teacherPromptMain.textContent = barSummaryHe
              ? `${barSummaryHe} — בוא נחזור פעם אחת נקייה.`
              : "כמעט מושלם! בוא נחזור פעם אחת נקייה לפני שנמשיך.";
          }
          setFeedback({
            tone: "warning",
            headline: barSummaryHe
              ? `${barSummaryHe}${improvedMsg}${whereHe ? ` (${whereHe})` : ""}`
              : whereHe
                ? `טעות ב־${whereHe}${improvedMsg} — חוזרים על המקטע עד לביצוע נקי.`
                : `סיימת עם ${state.waitWrongCount} טעויות (${firstPassPct}%)${improvedMsg} — חוזרים על המקטע עד לביצוע נקי.`,
            action: `הטעות מסומנת בכתום בחמשה.${rushingHint} נתחיל שוב מיד לביצוע נקי…`,
          });
          speakCoachEnglish(`Almost clean, with a slip on ${whereEn}. Let's play this section once more cleanly before moving on.`);
          announce("חוזרים על המקטע עד לביצוע נקי");
          coachAutoTimer = window.setTimeout(() => {
            coachAutoTimer = null;
            if (!state.privateLessonActive && state.mode === "wait_for_note") {
              startPracticeAttempt({ preserveFeedback: true, announceCoach: false });
            }
          }, 2200);
          return;
        }
        state.lastMistakeEventIndices = new Set();
        const scopeOpts = getScopeOptions();
        const hasNextPhrase = !hasNextStep && state.selectedPhraseIndex > 0 && state.selectedPhraseIndex + 1 < scopeOpts.length;
        const catalog = state.lessonBundle?.catalog || [];
        const catIdx = catalog.findIndex((c) => c.id === state.selectedCatalogPieceId);
        const nextCatalogPiece = (!hasNextStep && !hasNextPhrase && catIdx >= 0 && catIdx + 1 < catalog.length)
          ? catalog[catIdx + 1]
          : null;
        const cleanBarSummary = buildMeasureSummaryHe([]);
        const styleCopy = getStyleCopy();
        setEmmaMood("happy", "כל הכבוד! ✨");
        hideProactiveOffer();
        launchConfettiBurst();

        let nextActionHe = `${styleCopy.success} אפשר לנגן שוב מיד או לבחור שיר אחר.`;
        let praiseSpeechEn = "Wonderful job! You played that completely cleanly!";
        if (hasNextStep) {
          nextActionHe = "כל הכבוד! עוברים אוטומטית לשלב הבא…";
          praiseSpeechEn = `Wonderful job! That was completely clean. Let's move on to step ${curIdx + 2}!`;
        } else if (hasNextPhrase) {
          nextActionHe = "כל הכבוד! עוברים אוטומטית למשפט הבא…";
          praiseSpeechEn = "Beautifully played! That phrase was completely clean. Let's continue to the next phrase!";
        } else if (nextCatalogPiece) {
          nextActionHe = `מדהים! סיימת את השיר נקי — עוברים ליצירה הבאה: ${nextCatalogPiece.title_he}…`;
          praiseSpeechEn = "Bravo! You played the entire song completely cleanly! Let's move on to the next song!";
        }

        if (els.teacherPromptMain) {
          els.teacherPromptMain.textContent = `${styleCopy.success} ${cleanBarSummary || ""}`.trim();
        }
        setFeedback({
          tone: "success",
          headline: `${cleanBarSummary || styleCopy.success}${improvedMsg}`,
          action: nextActionHe,
        });
        speakCoachEnglish(praiseSpeechEn);
        announce("השלב הושלם בהצלחה");

        if (hasNextStep) {
          const nextStepId = steps[curIdx + 1].step_id;
          coachAutoTimer = window.setTimeout(() => {
            coachAutoTimer = null;
            if (!state.privateLessonActive && state.mode === "wait_for_note") {
              selectLessonStep(nextStepId, { persist: true, fromGuidedCoach: true });
            }
          }, 2600);
        } else if (hasNextPhrase) {
          const nextPhIdx = state.selectedPhraseIndex + 1;
          coachAutoTimer = window.setTimeout(() => {
            coachAutoTimer = null;
            if (!state.privateLessonActive && state.mode === "wait_for_note") {
              selectPhraseIndex(nextPhIdx, { announceCoach: true });
            }
          }, 2600);
        } else if (nextCatalogPiece) {
          const nextPid = nextCatalogPiece.id;
          coachAutoTimer = window.setTimeout(() => {
            coachAutoTimer = null;
            if (!state.privateLessonActive && state.mode === "wait_for_note") {
              selectCatalogPiece(nextPid, { announceStart: true });
            }
          }, 3200);
        } else {
          // Completed the final song cleanly — re-arm so learner can replay immediately!
          coachAutoTimer = window.setTimeout(() => {
            coachAutoTimer = null;
            if (!state.privateLessonActive && state.mode === "wait_for_note") {
              startPracticeAttempt({ preserveFeedback: true, announceCoach: false });
            }
          }, 2600);
        }
        return;
      }

      setMode("summary", { preserveSummary: true });
      announce(headline);
    } catch (err) {
      setFeedback({ tone: "error", headline: `שגיאה בתקשורת לשרת המקומי: ${String(err)}` });
    }
  }

  // ---------------------------------------------------------------------------
  // MIDI Bridge SSE & Simulation
  // ---------------------------------------------------------------------------
  function updateMidiStatusUI(status, { detectedDevicesCount = null, errorMessage = null } = {}) {
    state.midiStatus = status || { mode: "disconnected", device_name: null };
    const isReal = state.midiStatus.mode === "real_hardware";
    const isSim = state.midiStatus.mode === "simulated";
    els.midiStatusPill.dataset.connected = String(isReal);
    els.midiStatusPill.dataset.error = String(Boolean(errorMessage));
    els.btnMidiDisconnect.disabled = !isReal;

    const simDrawer = document.querySelector(".sim-details");
    if (simDrawer) simDrawer.hidden = isReal;

    if (els.diagMidiStatus) {
      els.diagMidiStatus.textContent = isReal
        ? `● אורגן מחובר: ${state.midiStatus.device_name} — אפשר לנגן ישירות באורגן`
        : "אין אורגן מחובר כרגע — ניתן ללחוץ על כפתורי התווים למטה או לחבר אורגן בהגדרות";
    }

    if (errorMessage) {
      els.midiStatusPill.textContent = "✕ שגיאת MIDI";
      if (els.settingsMidiStatus) els.settingsMidiStatus.textContent = `שגיאת חיבור MIDI: ${errorMessage}`;
      return;
    }

    if (isReal) {
      els.midiStatusPill.textContent = `● MIDI מחובר (${state.midiStatus.device_name})`;
      if (els.settingsMidiStatus) {
        els.settingsMidiStatus.textContent = `● אורגן מחובר: ${state.midiStatus.device_name} (${state.midiStatus.backend || "winmm"}) — נגן קליד לבדיקה`;
      }
    } else if (isSim) {
      els.midiStatusPill.textContent = "◐ סימולציית MIDI";
      if (els.settingsMidiStatus) els.settingsMidiStatus.textContent = "קלט מדומה (סימולציית MIDI — אינו אימות חומרה)";
    } else if (detectedDevicesCount && detectedDevicesCount > 0) {
      const firstOpt = els.midiDeviceSelect.value || "התקן MIDI";
      els.midiStatusPill.textContent = `○ זוהה ${firstOpt} (לחץ לחיבור)`;
      if (els.settingsMidiStatus) els.settingsMidiStatus.textContent = `זוהה אורגן (${firstOpt}) — לחץ ״חבר התקן״ כדי להתחבר`;
    } else {
      els.midiStatusPill.textContent = "○ אין אורגן מחובר";
      if (els.settingsMidiStatus) els.settingsMidiStatus.textContent = "אין אורגן מחובר כרגע (ניתן להשתמש במקלדת הווירטואלית)";
    }
  }

  async function connectMidiDevice(deviceName, channelValue = "") {
    if (!deviceName) return false;
    els.btnMidiConnect.disabled = true;
    els.midiStatusPill.dataset.error = "false";
    els.midiStatusPill.textContent = `מתחבר אל ${deviceName}…`;
    try {
      const resp = await fetch("/api/midi/connect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          device_name: deviceName,
          channel: channelValue === "" ? null : Number(channelValue),
        }),
      });
      const data = await resp.json();
      if (resp.ok && data.status) {
        updateMidiStatusUI(data.status);
        if (state.privateLessonState?.state === "DISCONNECTED") {
          sendPrivateLessonEvent({ event_type: "reconnect" });
        }
        announce(`חובר להתקן ${data.status.device_name}`);
        return true;
      }
      const errMsg = data.error || "חיבור MIDI נכשל.";
      updateMidiStatusUI(state.midiStatus, { errorMessage: errMsg });
      setFeedback({ tone: "error", headline: `שגיאת חיבור MIDI: ${errMsg}` });
      return false;
    } catch (err) {
      updateMidiStatusUI(state.midiStatus, { errorMessage: String(err) });
      return false;
    } finally {
      els.btnMidiConnect.disabled = !els.midiDeviceSelect.value;
    }
  }

  async function refreshMidiDevices({ autoConnect = false } = {}) {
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
      updateMidiStatusUI(data.status, { detectedDevicesCount: devices.length });

      if (autoConnect && devices.length > 0) {
        // Always cleanly re-open hardware MIDI handle on fresh page load to recover from Windows sleep / USB suspend!
        const targetDev =
          (data.status?.mode === "real_hardware" && data.status?.device_name && devices.some((d) => d.name === data.status.device_name))
            ? data.status.device_name
            : devices[0].name;
        await connectMidiDevice(targetDev, els.midiChannelSelect.value);
      }
    } catch (_err) {
      els.btnMidiConnect.disabled = true;
    }
  }

  let sseReconnectTimer = null;

  function connectMidiSse() {
    if (sseReconnectTimer) {
      window.clearTimeout(sseReconnectTimer);
      sseReconnectTimer = null;
    }
    if (midiEventSource) {
      try {
        midiEventSource.close();
      } catch (_err) {
        // Ignore
      }
    }
    midiEventSource = new EventSource("/api/midi/stream");
    midiEventSource.onmessage = (msg) => {
      try {
        const data = JSON.parse(msg.data);
        if (data.type === "midi_status") updateMidiStatusUI(data.status);
        else if (data.type === "midi_event" && data.event) {
          if (data.event.kind === "note_on") handleIncomingNoteOn(data.event);
          else if (data.event.kind === "note_off") handleIncomingNoteOff(data.event);
        } else if (data.type === "midi_disconnected") {
          updateMidiStatusUI(data.status);
          handleMidAttemptDisconnect(data.reason || "MIDI disconnect");
        }
      } catch (_err) {
        // Ignore
      }
    };
    midiEventSource.onerror = () => {
      if (document.visibilityState === "hidden") {
        if (midiEventSource) {
          try { midiEventSource.close(); } catch (_err) {}
          midiEventSource = null;
        }
        return;
      }
      if (midiEventSource && midiEventSource.readyState === EventSource.CLOSED) {
        sseReconnectTimer = window.setTimeout(() => {
          sseReconnectTimer = null;
          if (document.visibilityState !== "hidden") {
            connectMidiSse();
            refreshMidiDevices({ autoConnect: true });
          }
        }, 1800);
      }
    };
  }

  async function runSimulationScenario(scenario) {
    if (els.settingsDrawer?.open) els.settingsDrawer.close();
    if (!state.piece) return;
    const scopeNotes = getScopeNotes();
    if (!scopeNotes.length) return;

    if (state.mode === "demo" || state.mode === "free_practice" || state.mode === "summary") {
      setMode(scenario === "late_rhythm" ? "rhythm_practice" : "independent_test");
    }
    if (!state.practiceActive) await startPracticeAttempt();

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
    if (scenario === "wrong") pitches[0] = pitches[0] + 2;
    else if (scenario === "missing" && pitches.length > 1) pitches = pitches.slice(0, pitches.length - 1);
    else if (scenario === "extra") pitches = [...pitches, 67];

    const spb = 60.0 / (state.piece.tempo_bpm * state.speed);
    const scope = getCurrentScope();
    const baseS = state.mode === "rhythm_practice" ? state.countInEndPerfS : performance.now() / 1000.0;

    for (let i = 0; i < pitches.length; i += 1) {
      const refNote = scopeNotes[Math.min(i, scopeNotes.length - 1)];
      const beatRel = refNote.onset_beats - scope.start_beat;
      const offsetLate = scenario === "late_rhythm" ? 0.55 * spb : 0.0;
      const tOn = baseS + beatRel * spb + offsetLate;

      await fetch("/api/midi/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "note_on", pitch: pitches[i], velocity: 96, host_monotonic_s: tOn }),
      });
      await fetch("/api/midi/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "note_off", pitch: pitches[i], host_monotonic_s: tOn + 0.25 }),
      });
    }

    window.setTimeout(() => {
      if (state.practiceActive && state.mode !== "wait_for_note") finishPracticeAttempt();
    }, 120);
  }

  // ---------------------------------------------------------------------------
  // Mode & Phrase Selection
  // ---------------------------------------------------------------------------
  function setMode(nextMode, { preserveSummary = false, fromUserClick = false } = {}) {
    if (!MODE_LABELS[nextMode]) return;
    closePopover(els.moreModesPopover);
    cancelCoachTimers();
    stopDemo();
    state.mode = nextMode;
    if (nextMode !== "summary") {
      state.lastPlayMode = nextMode;
    }
    if (nextMode === "retention_check") {
      state.priorDemoUsedForRetention = false;
    }
    if (!preserveSummary) {
      resetPracticeState({ clearFeedback: nextMode !== "summary" });
    }

    document.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.setAttribute("aria-current", btn.dataset.mode === nextMode ? "true" : "false");
    });
    if (els.btnMoreModes) {
      const isExtra = EXTRA_MODES.has(nextMode);
      els.btnMoreModes.dataset.activeExtra = String(isExtra);
      els.btnMoreModes.textContent = isExtra ? `${MODE_LABELS[nextMode]} ▾` : "עוד ▾";
    }

    els.modeIndicatorChip.textContent = `מצב: ${MODE_LABELS[nextMode]}`;

    const isSummary = nextMode === "summary";
    els.stagePlayView.hidden = isSummary;
    els.stageSummaryView.hidden = !isSummary;

    const showDemoControls = nextMode === "demo" || nextMode === "wait_for_note" || nextMode === "free_practice" || nextMode === "rhythm_practice";
    els.btnPlayToggle.hidden = !showDemoControls;
    els.btnPlaySlow.hidden = !showDemoControls;
    els.btnStop.hidden = !showDemoControls;
    els.practiceActionRow.hidden = nextMode === "demo" || isSummary;
    if (els.btnCoachVoice) els.btnCoachVoice.hidden = nextMode !== "wait_for_note";
    if (els.btnCoachSkip) els.btnCoachSkip.hidden = nextMode !== "wait_for_note";
    els.hintGroup.hidden = nextMode === "free_practice" || nextMode === "demo" || nextMode === "retention_check" || isSummary;

    els.metricRhythmWrap.hidden = nextMode !== "rhythm_practice";
    els.metricBlockWrap.hidden = !(nextMode === "independent_test" || nextMode === "retention_check");

    if (isSummary) {
      renderSummaryView();
      announce("תצוגת סיכום ביצוע");
      return;
    }

    if (nextMode === "demo") {
      els.playbackStateText.textContent = "מוכן להדגמה";
      updateTeacherPrompt();
      setFeedback({
        tone: "neutral",
        headline: "מצב הדגמה — האזן למנגינה או לחץ על תו בחמשה.",
        action: "לחץ ״נגן הדגמה״ או ״איטי (60%)״.",
      });
    } else if (nextMode === "free_practice") {
      els.playbackStateText.textContent = "מוכן לתרגול חופשי";
      updateTeacherPrompt();
      setFeedback({
        tone: "neutral",
        headline: "תרגול חופשי — נגן באורגן או במקלדת הווירטואלית ללא ציון.",
      });
    } else if (nextMode === "wait_for_note") {
      renderStaff();
      renderVirtualKeyboard();
      startPracticeAttempt({ announceCoach: fromUserClick });
      announce(`עברת למצב: ${MODE_LABELS[nextMode]}`);
      return;
    } else if (nextMode === "rhythm_practice") {
      els.playbackStateText.textContent = "מוכן לתרגול קצב";
      updateTeacherPrompt();
      setFeedback({
        tone: "neutral",
        headline: "תרגול קצב — לחץ ״התחל תרגול״ ונגן לאחר 4 פעמות ספירה מקדימה.",
      });
    } else if (nextMode === "independent_test") {
      els.playbackStateText.textContent = "מוכן למבחן עצמאי";
      updateTeacherPrompt();
      setFeedback({
        tone: "neutral",
        headline: "מבחן עצמאי — 2 ביצועים מלאים של 90% ומעלה ללא רמזים.",
        action: "לחץ ״התחל תרגול״ כדי להתחיל.",
      });
    } else if (nextMode === "retention_check") {
      els.playbackStateText.textContent = "מוכן למבחן שימור";
      updateTeacherPrompt();
      setFeedback({
        tone: "neutral",
        headline: "מבחן שימור (שיעור הבא) — 80% ומעלה ללא רמזים והדגמה מקדימה.",
        action: "לחץ ״התחל תרגול״ ונגן מהזיכרון והחמשה.",
      });
    }

    renderStaff();
    const allowKbdNames = state.showHebrewNames && !isBlindEvaluationMode();
    if (
      els.virtualKeyboard.children.length !== KEYBOARD_KEYS.length ||
      els.virtualKeyboard.dataset.allowNames !== String(allowKbdNames)
    ) {
      renderVirtualKeyboard();
      els.virtualKeyboard.dataset.allowNames = String(allowKbdNames);
    } else {
      highlightKeyboardPitch(state.activePitch, state.hintKeyPitch);
    }
    updateProgressMetric();
    announce(`עברת למצב: ${MODE_LABELS[nextMode]}`);
  }

  function renderPhraseButtons() {
    const options = getScopeOptions();
    const current = getCurrentScope();
    if (els.activePhraseChip && current) {
      els.activePhraseChip.textContent = current.title_he;
    }

    els.phraseButtons.innerHTML = "";
    options.forEach((opt, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn-studio btn-surface phrase-btn";
      btn.textContent = opt.title_he;
      btn.setAttribute("aria-current", idx === state.selectedPhraseIndex ? "true" : "false");
      btn.addEventListener("click", () => {
        closePopover(els.moreOptionsPopover);
        selectPhraseIndex(idx);
      });
      els.phraseButtons.appendChild(btn);
    });

    // Quick phrase pills directly in staff bar when piece has multiple phrases
    els.staffPhrasePills.innerHTML = "";
    if (options.length > 2) {
      options.forEach((opt, idx) => {
        const pill = document.createElement("button");
        pill.type = "button";
        pill.className = "staff-phrase-pill";
        pill.textContent = idx === 0 ? "הכול" : `משפט ${idx}`;
        pill.title = opt.title_he;
        pill.dataset.explainTitle = idx === 0 ? "Full Piece View" : `Phrase ${idx} Selector`;
        pill.dataset.explain = idx === 0
          ? "Shows the entire piece on the staff so you can play all measures from start to finish."
          : `Isolates Phrase ${idx} on the staff so you can focus on these measures without distraction.`;
        pill.setAttribute("aria-current", idx === state.selectedPhraseIndex ? "true" : "false");
        pill.addEventListener("click", () => selectPhraseIndex(idx));
        els.staffPhrasePills.appendChild(pill);
      });
    }
  }

  function selectPhraseIndex(nextIndex, { announceCoach = false } = {}) {
    if (isBlindEvaluationMode() && state.practiceActive) return;
    const options = getScopeOptions();
    if (!options.length) return;
    const clamped = Math.max(0, Math.min(options.length - 1, nextIndex));
    if (clamped === state.selectedPhraseIndex) return;
    stopDemo();
    resetPracticeState({ clearFeedback: false });
    state.selectedPhraseIndex = clamped;
    renderPhraseButtons();
    renderStaff();
    updateProgressMetric();
    if (state.mode === "wait_for_note") {
      startPracticeAttempt({ announceCoach });
    } else {
      updateTeacherPrompt();
    }
    announce(`נבחר מקטע: ${options[clamped].title_he}`);
  }

  // ---------------------------------------------------------------------------
  // Event Binding
  // ---------------------------------------------------------------------------
  function bindEvents() {
    // Drawers & Dialogs (Modern Web Guidance light-dismiss + focus management)
    wireDialogLightDismiss(els.profileDrawer, els.btnOpenProfile);
    wireDialogLightDismiss(els.settingsDrawer, els.btnOpenSettings);
    wireDialogLightDismiss(els.diagnosisDialog, null, () => {
      if (state.diagOpen) closeDiagnosisDialog({ resumeWait: true });
    });
    wireDialogLightDismiss(els.resetDialog);

    wirePopoverFallback(els.btnMoreModes, els.moreModesPopover);
    wirePopoverFallback(els.btnMoreOptions, els.moreOptionsPopover);
    wirePopoverFallback(els.btnHintPopover, els.hintsPopover);

    els.btnOpenProfile.addEventListener("click", () => openSideDrawer(els.profileDrawer, els.btnOpenProfile));
    els.btnCloseProfile.addEventListener("click", () => els.profileDrawer.close());
    els.btnOpenSettings.addEventListener("click", () => openSideDrawer(els.settingsDrawer, els.btnOpenSettings));
    els.btnCloseSettings.addEventListener("click", () => els.settingsDrawer.close());
    els.midiStatusPill.addEventListener("click", () => openSideDrawer(els.settingsDrawer, els.btnOpenSettings));

    // Interactive English Guide Mode toggle, voice mute, and hover/focus delegation
    if (els.btnExplainMode) {
      els.btnExplainMode.addEventListener("click", () => setExplainMode(!state.explainMode));
    }
    if (els.btnExplainClose) {
      els.btnExplainClose.addEventListener("click", () => setExplainMode(false));
    }
    if (els.btnExplainVoice) {
      els.btnExplainVoice.addEventListener("click", () => {
        state.explainVoiceEnabled = !state.explainVoiceEnabled;
        els.btnExplainVoice.setAttribute("aria-pressed", String(state.explainVoiceEnabled));
        els.btnExplainVoice.textContent = state.explainVoiceEnabled ? "🔊 Voice On" : "🔇 Muted";
        if (!state.explainVoiceEnabled) stopExplainSpeech();
      });
    }
    document.addEventListener("mouseover", (ev) => inspectExplainTarget(ev.target));
    document.addEventListener("focusin", (ev) => inspectExplainTarget(ev.target));
    if ("speechSynthesis" in window) {
      populateVoiceSelector();
      window.speechSynthesis.addEventListener("voiceschanged", populateVoiceSelector);
    }
    if (els.voiceSelect) {
      els.voiceSelect.addEventListener("change", () => {
        state.preferredVoiceName = els.voiceSelect.value || "";
        window.localStorage.setItem("music_mentor_voice", state.preferredVoiceName);
        if (state.activeProfileId) {
          fetch(`/api/profiles/${encodeURIComponent(state.activeProfileId)}/preferences`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ preferred_voice: state.preferredVoiceName }),
          }).catch(() => {});
        }
        if ("speechSynthesis" in window) {
          window.speechSynthesis.cancel();
          window.speechSynthesis.speak(
            createSoftEnglishUtterance("Hello, I am your Music Mentor teacher. Let's take it nice and slow.")
          );
        }
      });
    }

    // Daily practice timer with gentle 5-minute daily habit milestone
    const todayKey = `music_mentor_daily_sec_${new Date().toISOString().slice(0, 10)}`;
    const savedTodaySec = Number(window.localStorage.getItem(todayKey) || "0");
    if (Number.isFinite(savedTodaySec) && savedTodaySec > 0) {
      state.sessionSeconds = savedTodaySec;
      els.sessionTimerText.textContent = formatMmSs(state.sessionSeconds);
      if (savedTodaySec >= 300) {
        state.dailyGoalCelebrated = true;
        if (els.dailyGoalBadge) {
          els.dailyGoalBadge.textContent = "✓ 5 דק׳";
          els.dailyGoalBadge.dataset.reached = "true";
        }
      }
    }
    window.setInterval(() => {
      if (!state.sessionTimerPaused) {
        state.sessionSeconds += 1;
        els.sessionTimerText.textContent = formatMmSs(state.sessionSeconds);
        if (state.sessionSeconds % 5 === 0) {
          window.localStorage.setItem(todayKey, String(state.sessionSeconds));
        }
        if (state.sessionSeconds >= 300 && !state.dailyGoalCelebrated) {
          state.dailyGoalCelebrated = true;
          if (els.dailyGoalBadge) {
            els.dailyGoalBadge.textContent = "✓ 5 דק׳";
            els.dailyGoalBadge.dataset.reached = "true";
          }
          setEmmaMood("happy", "יעד יומי הושג ✨");
          launchConfettiBurst();
          setFeedback({
            tone: "success",
            headline: "🎉 כל הכבוד! השלמת 5 דקות אימון יומי — הרגל מוזיקלי נהדר!",
          });
        }
      }
    }, 1000);

    if (els.learningStyleSelect) {
      els.learningStyleSelect.addEventListener("change", () => {
        setLearningStyle(els.learningStyleSelect.value, { fromUser: true });
      });
    }
    if (els.bgRoomSelect) {
      els.bgRoomSelect.addEventListener("change", () => {
        applyBgRoom(els.bgRoomSelect.value);
      });
    }

    els.btnTimerToggle.addEventListener("click", () => {
      state.sessionTimerPaused = !state.sessionTimerPaused;
      els.btnTimerToggle.title = state.sessionTimerPaused
        ? "שעון מושהה — לחץ להמשך"
        : "לחץ להשהייה או המשך (מומלץ 10–20 דקות)";
      announce(state.sessionTimerPaused ? "שעון האימון הושהה" : "שעון האימון ממשיך");
    });

    // Profile actions
    els.btnProfileRename.addEventListener("click", async () => {
      const name = els.profileRenameInput.value.trim();
      if (!name) return;
      const resp = await fetch(`/api/profiles/${encodeURIComponent(state.activeProfileId)}/rename`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ display_name: name }),
      });
      if (resp.ok) {
        els.profileRenameInput.value = "";
        await switchProfile(state.activeProfileId);
      }
    });

    els.btnProfileExport.addEventListener("click", () => {
      window.location.href = `/api/profiles/${encodeURIComponent(state.activeProfileId)}/export`;
    });

    els.btnProfileReset.addEventListener("click", () => {
      if (els.profileDrawer?.open) els.profileDrawer.close();
      const name = state.activeProfile?.display_name || state.activeProfileId;
      els.resetDialogText.textContent = `האם לאפס את כל ההתקדמות של ״${name}״ בלבד? הפרופיל השני לא יושפע.`;
      els.resetDialog.showModal();
    });

    els.btnResetCancel.addEventListener("click", () => els.resetDialog.close());
    els.btnResetConfirm.addEventListener("click", async () => {
      const resp = await fetch(`/api/profiles/${encodeURIComponent(state.activeProfileId)}/reset`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      els.resetDialog.close();
      if (resp.ok) {
        await switchProfile(state.activeProfileId);
        setFeedback({ tone: "neutral", headline: "הפרופיל אופס בהצלחה (הפרופיל השני נותר ללא שינוי)." });
      }
    });

    const startRetentionHandler = () => {
      if (els.profileDrawer?.open) els.profileDrawer.close();
      setMode("retention_check");
      startPracticeAttempt();
    };
    els.retentionDueBanner.addEventListener("click", startRetentionHandler);
    els.btnStartRetentionBanner.addEventListener("click", startRetentionHandler);

    // Lesson stepper + Diagnosis
    els.btnOpenDiagnosis.addEventListener("click", () => openDiagnosisDialog());
    els.btnOpenDiagnosisProfile.addEventListener("click", () => openDiagnosisDialog());

    const goPrevStep = () => {
      const now = performance.now();
      if (now - lastStepClickMs < 180) return;
      lastStepClickMs = now;
      const steps = state.lessonBundle?.steps || [];
      const idx = steps.findIndex((s) => s.step_id === state.currentStepId);
      if (idx > 0) selectLessonStep(steps[idx - 1].step_id, { persist: true });
    };
    const goNextStep = () => {
      const now = performance.now();
      if (now - lastStepClickMs < 180) return;
      lastStepClickMs = now;
      const steps = state.lessonBundle?.steps || [];
      const idx = steps.findIndex((s) => s.step_id === state.currentStepId);
      if (idx >= 0 && idx + 1 < steps.length) selectLessonStep(steps[idx + 1].step_id, { persist: true });
    };

    els.btnStepPrev.addEventListener("click", goPrevStep);
    els.btnStepNext.addEventListener("click", goNextStep);

    // Summary view actions
    els.btnSummaryRepeat.addEventListener("click", () => {
      const targetMode = state.lastPlayMode === "summary" ? "wait_for_note" : state.lastPlayMode;
      setMode(targetMode);
      if (targetMode !== "wait_for_note" && targetMode !== "demo") startPracticeAttempt();
    });
    els.btnSummarySlow.addEventListener("click", () => {
      setMode("demo");
      startDemo(0.6);
    });
    els.btnSummaryNext.addEventListener("click", () => goNextStep());

    // Diagnosis modal buttons
    document.querySelectorAll(".diag-key-btn").forEach((btn) => {
      btn.addEventListener("click", () => recordDiagnosisPitch(Number(btn.dataset.pitch)));
    });
    els.btnDiagClear.addEventListener("click", () => {
      const tasks = state.lessonBundle?.diagnosis_spec?.tasks || [];
      const task = tasks[state.diagTaskIndex];
      if (task) state.diagCapturedByTask[task.task_id] = [];
      renderDiagnosisTask();
    });
    els.btnDiagNext.addEventListener("click", () => {
      const tasks = state.lessonBundle?.diagnosis_spec?.tasks || [];
      if (state.diagTaskIndex + 1 < tasks.length) {
        state.diagTaskIndex += 1;
        renderDiagnosisTask();
      } else {
        submitDiagnosis({ skipped: false });
      }
    });
    els.btnDiagSkip.addEventListener("click", () => submitDiagnosis({ skipped: true }));
    els.btnDiagClose.addEventListener("click", () => closeDiagnosisDialog());
    els.diagnosisDialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      closeDiagnosisDialog();
    });

    // Optional post-attempt enjoyment rating (1-5)
    document.querySelectorAll(".enjoy-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!state.lastAttemptId) return;
        const rating = Number(btn.dataset.rating);
        const resp = await fetch(`/api/profiles/${encodeURIComponent(state.activeProfileId)}/enjoyment`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ attempt_id: state.lastAttemptId, rating }),
        });
        if (resp.ok) {
          const data = await resp.json();
          if (data.profile) {
            state.activeProfile = data.profile;
            renderProfilesUI();
          }
          document.querySelectorAll(".enjoy-btn").forEach((b) =>
            b.setAttribute("aria-pressed", String(Number(b.dataset.rating) === rating))
          );
          els.enjoymentSavedMsg.textContent = `נשמר (${rating}/5)`;
        }
      });
    });

    // Mode, MIDI & Practice wiring
    if (els.btnPrivateLesson) {
      els.btnPrivateLesson.addEventListener("click", () => {
        if (state.privateLessonActive) {
          sendPrivateLessonEvent({ event_type: "stop" });
        } else {
          startPrivateLesson();
        }
      });
    }
    if (els.btnPlRepeat) {
      els.btnPlRepeat.addEventListener("click", () => {
        hideProactiveOffer();
        if (state.privateLessonActive) {
          sendPrivateLessonEvent({ event_type: "repeat_demo" });
        } else if (state.mode === "wait_for_note") {
          startPracticeAttempt({ preserveFeedback: false, announceCoach: false });
        } else {
          startDemo();
        }
      });
    }
    if (els.btnPlSlower) {
      els.btnPlSlower.addEventListener("click", () => {
        closePopover(els.moreOptionsPopover);
        hideProactiveOffer();
        if (state.privateLessonActive) sendPrivateLessonEvent({ event_type: "slower_demo" });
        else startDemo(0.6);
      });
    }
    if (els.btnProactiveYes) {
      els.btnProactiveYes.addEventListener("click", () => {
        hideProactiveOffer();
        if (state.privateLessonActive) sendPrivateLessonEvent({ event_type: "slower_demo" });
        else startDemo(0.6);
      });
    }
    if (els.btnProactiveNo) {
      els.btnProactiveNo.addEventListener("click", () => {
        hideProactiveOffer();
      });
    }
    document.querySelectorAll(".diff-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const level = btn.dataset.difficulty || "guided";
        document.querySelectorAll(".diff-btn").forEach((b) => {
          b.setAttribute("aria-pressed", String(b.dataset.difficulty === level));
        });
        if (level === "guided") {
          state.showHebrewNames = true;
          state.showFingering = true;
          updateToggleVisual(els.btnHebrewNames, true);
          updateToggleVisual(els.btnFingering, true);
          if (state.privateLessonActive) {
            sendPrivateLessonEvent({ event_type: "set_energy_mode", energy_mode: "calm" });
          } else {
            setMode("wait_for_note", { fromUserClick: false });
          }
        } else if (level === "normal") {
          state.showHebrewNames = true;
          state.showFingering = false;
          updateToggleVisual(els.btnHebrewNames, true);
          updateToggleVisual(els.btnFingering, false);
          if (state.privateLessonActive) {
            sendPrivateLessonEvent({ event_type: "set_energy_mode", energy_mode: "focused" });
          } else {
            setMode("wait_for_note", { fromUserClick: false });
          }
        } else if (level === "challenge") {
          if (state.privateLessonActive) {
            sendPrivateLessonEvent({ event_type: "increase_challenge" });
          } else {
            setMode("independent_test", { fromUserClick: true });
          }
        }
        renderStaff();
        renderVirtualKeyboard();
      });
    });
    if (els.btnPlExplain) els.btnPlExplain.addEventListener("click", () => sendPrivateLessonEvent({ event_type: "explain_again" }));
    if (els.btnPlFinger) els.btnPlFinger.addEventListener("click", () => sendPrivateLessonEvent({ event_type: "ask_finger" }));
    if (els.btnPlChallenge) els.btnPlChallenge.addEventListener("click", () => sendPrivateLessonEvent({ event_type: "increase_challenge" }));
    if (els.btnPlPulse) els.btnPlPulse.addEventListener("click", () => sendPrivateLessonEvent({ event_type: "start_rhythm_pulse" }));
    document.querySelectorAll(".pl-energy-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.dataset.energy || "calm";
        if (state.privateLessonActive) {
          sendPrivateLessonEvent({ event_type: "set_energy_mode", energy_mode: mode });
        } else if (state.activeProfileId) {
          fetch(`/api/profiles/${encodeURIComponent(state.activeProfileId)}/preferences`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ energy_mode: mode }),
          }).then(() => refreshPrivateLessonPlan(state.activeProfileId)).catch(() => {});
        }
      });
    });
    if (els.pieceCatalogSelect) {
      els.pieceCatalogSelect.addEventListener("change", () => selectCatalogPiece(els.pieceCatalogSelect.value));
    }
    if (els.btnSaveTeacherName) {
      els.btnSaveTeacherName.addEventListener("click", async () => {
        const name = (els.teacherNameInput?.value || "").trim();
        if (!name || !state.activeProfileId) return;
        const resp = await fetch(`/api/profiles/${encodeURIComponent(state.activeProfileId)}/preferences`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ teacher_name: name }),
        });
        if (resp.ok) {
          els.teacherNameInput.value = "";
          await refreshPrivateLessonPlan(state.activeProfileId);
          setFeedback({ tone: "success", headline: `שם המורה עודכן ל-${name}.` });
        }
      });
    }
    if (els.btnPlVoice) {
      els.btnPlVoice.addEventListener("click", () => {
        const vc = getTeacherVoice();
        if (!vc) return;
        if (vc.isEnabled) vc.disable();
        else vc.enable();
      });
    }
    if (els.btnPlPause) {
      els.btnPlPause.addEventListener("click", () => {
        if (state.privateLessonActive) {
          const isPaused = state.privateLessonState?.state === "PAUSED";
          sendPrivateLessonEvent({ event_type: isPaused ? "resume" : "pause" });
        } else if (state.isPlaying) {
          stopDemo(false);
        } else {
          state.sessionTimerPaused = !state.sessionTimerPaused;
          if (els.btnPauseLabel) els.btnPauseLabel.textContent = state.sessionTimerPaused ? "המשך" : "השהה";
          setEmmaMood(state.sessionTimerPaused ? "idle" : "listening", state.sessionTimerPaused ? "מושהה" : "אמה מקשיבה…");
        }
      });
    }
    if (els.btnPlSkip) {
      els.btnPlSkip.addEventListener("click", () => {
        const kind = els.btnPlSkip.dataset.skipKind === "skip_review" ? "skip_review" : "skip";
        sendPrivateLessonEvent({ event_type: kind });
      });
    }
    if (els.btnPlStop) els.btnPlStop.addEventListener("click", () => sendPrivateLessonEvent({ event_type: "stop" }));
    if (els.btnPlContinueGuided) {
      els.btnPlContinueGuided.addEventListener("click", () => sendPrivateLessonEvent({ event_type: "continue_guided" }));
    }
    if (els.btnPlStartIndep) {
      els.btnPlStartIndep.addEventListener("click", () => sendPrivateLessonEvent({ event_type: "start_independent" }));
    }
    if (els.btnPlFinishIndep) {
      els.btnPlFinishIndep.addEventListener("click", () => sendPrivateLessonEvent({ event_type: "finish_independent" }));
    }
    if (els.btnPlNextUnit) {
      els.btnPlNextUnit.addEventListener("click", () => sendPrivateLessonEvent({ event_type: "next_unit" }));
    }

    // Hesitation check (1s poll; fires for Private Lesson AND gently for manual wait_for_note!)
    if (hesitationIntervalId) window.clearInterval(hesitationIntervalId);
    hesitationIntervalId = window.setInterval(() => {
      if (state.privateLessonActive && state.privateLessonState) {
        const st = state.privateLessonState.state;
        const coord = getTeacherAudio();
        if (coord && coord.isBusy) return;
        if (st === "READY" || st === "GUIDED_PLAY" || st === "TARGETED_PRACTICE") {
          sendPrivateLessonEvent({ event_type: "hesitation_tick" });
        }
        return;
      }
      // Gentle non-intrusive hesitation check in manual wait_for_note (>7.5s pause mid-phrase)
      if (
        state.mode === "wait_for_note" &&
        state.practiceActive &&
        !state.isPlaying &&
        state.waitCursor > 0 &&
        state.lastWaitNotePerfMs > 0 &&
        state.manualHesitationNotedForCursor !== state.waitCursor &&
        performance.now() - state.lastWaitNotePerfMs > 7500
      ) {
        const expected = getScopeNotes()[state.waitCursor];
        if (expected) {
          state.manualHesitationNotedForCursor = state.waitCursor;
          setEmmaPresence("prominent");
          setEmmaMood("mistake", "קח את הזמן");
          showProactiveSlowerOffer("רוצה לשמוע הדגמה איטית?");
          setFeedback({
            tone: "neutral",
            headline: `קח את הזמן — התו הבא הוא ${expected.hebrew_name_with_octave}.`,
            action: "אפשר להמשיך מתי שנוח, או לבקש מאמה הדגמה איטית.",
          });
        }
      }
    }, 1000);

    // Keyboard 3-Mode Display (הדרכה / משוב / ללא מקלדת)
    document.querySelectorAll(".kbd-display-btn").forEach((btn) => {
      btn.addEventListener("click", () => setKeyboardDisplayMode(btn.dataset.kbdDisplay));
    });
    if (els.btnShowKeyboardAgain) {
      els.btnShowKeyboardAgain.addEventListener("click", () => setKeyboardDisplayMode("guide"));
    }

    // Focused vs Full Staff View Toggle
    document.querySelectorAll(".staff-view-btn").forEach((btn) => {
      btn.addEventListener("click", () => setStaffViewMode(btn.dataset.staffView));
    });

    // Learning Style Choice Buttons (Emma first-meet card + More menu)
    document.querySelectorAll(".style-choice-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        closePopover(els.moreOptionsPopover);
        setLearningStyle(btn.dataset.learningStyle, { fromUser: true });
      });
    });

    // 4-Group Popover shortcuts to MIDI / Settings Drawer
    if (els.btnPopoverOpenMidi) {
      els.btnPopoverOpenMidi.addEventListener("click", () => {
        closePopover(els.moreOptionsPopover);
        openDrawer(els.settingsDrawer, els.btnOpenSettings, els.midiDeviceSelect);
      });
    }
    if (els.btnPopoverOpenSettings) {
      els.btnPopoverOpenSettings.addEventListener("click", () => {
        closePopover(els.moreOptionsPopover);
        openDrawer(els.settingsDrawer, els.btnOpenSettings, els.btnCloseSettings);
      });
    }

    document.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        learningModeSticky = btn.dataset.mode === "wait_for_note";
        exitPrivateLessonSilently();
        setMode(btn.dataset.mode, { preserveSummary: btn.dataset.mode === "summary", fromUserClick: true });
      });
    });

    els.btnMidiRefresh.addEventListener("click", () => refreshMidiDevices({ autoConnect: false }));
    els.btnMidiConnect.addEventListener("click", async () => {
      const ok = await connectMidiDevice(els.midiDeviceSelect.value, els.midiChannelSelect.value);
      if (ok && state.midiStatus.device_name) {
        setFeedback({
          tone: "success",
          headline: `האורגן ${state.midiStatus.device_name} מחובר ומוכן לנגינה!`,
          action: state.mode === "wait_for_note"
            ? "נגן את התו המסומן בחמשה."
            : "לחץ ״התחל תרגול״ כדי להתחיל.",
        });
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

    els.btnPracticeStart.addEventListener("click", () =>
      startPracticeAttempt({ announceCoach: state.mode === "wait_for_note" })
    );
    els.btnPracticeFinish.addEventListener("click", () => finishPracticeAttempt());
    els.btnPracticeReset.addEventListener("click", () => {
      if (state.mode === "wait_for_note") startPracticeAttempt({ announceCoach: true });
      else resetPracticeState({ clearFeedback: true });
    });
    if (els.btnCoachVoice) {
      els.btnCoachVoice.addEventListener("click", () => {
        state.coachVoiceEnabled = !state.coachVoiceEnabled;
        updateToggleVisual(els.btnCoachVoice, state.coachVoiceEnabled);
        if (!state.coachVoiceEnabled) {
          cancelCoachTimers();
          stopExplainSpeech();
        } else if (state.mode === "wait_for_note") {
          coachAnnounceStepStart();
        }
      });
    }
    if (els.btnCoachSkip) {
      els.btnCoachSkip.addEventListener("click", () => {
        cancelCoachTimers();
        const steps = state.lessonBundle?.steps || [];
        const idx = steps.findIndex((s) => s.step_id === state.currentStepId);
        if (idx >= 0 && idx + 1 < steps.length) {
          speakCoachEnglish(`Skipping to Step ${idx + 2}.`);
          selectLessonStep(steps[idx + 1].step_id, { persist: true, fromGuidedCoach: true });
        } else {
          setFeedback({ tone: "neutral", headline: "אתה כבר בשלב האחרון של השיעור." });
        }
      });
    }
    document.querySelectorAll(".hint-btn").forEach((btn) => {
      btn.addEventListener("click", () => requestHint(btn.dataset.hint));
    });

    els.btnPlayToggle.addEventListener("click", () => {
      if (state.isPlaying) {
        stopDemo();
      } else if (state.privateLessonActive) {
        const isPaused = state.privateLessonState?.state === "PAUSED";
        sendPrivateLessonEvent({ event_type: isPaused ? "resume" : "repeat" });
      } else {
        startDemo();
      }
    });
    els.btnPlaySlow.addEventListener("click", () => {
      if (state.privateLessonActive) {
        sendPrivateLessonEvent({ event_type: "slower" });
      } else {
        startDemo(0.6);
      }
    });
    els.btnStop.addEventListener("click", () => stopDemo());

    els.speedSelect.addEventListener("change", () => {
      state.speed = Number(els.speedSelect.value) || 1.0;
      updateEffectiveBpmDisplay();
      updateTeacherPrompt();
      if (state.isPlaying) startDemo();
    });

    els.btnMetronome.addEventListener("click", () => {
      state.metronomeEnabled = !state.metronomeEnabled;
      updateToggleVisual(els.btnMetronome, state.metronomeEnabled);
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
      highlightKeyboardPitch(state.activePitch, state.hintKeyPitch);
    });
    document.querySelectorAll(".kbd-mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => setKeyboardHighlightMode(btn.dataset.kbdMode));
    });
    els.zoomSelect.addEventListener("change", () => {
      state.zoom = Number(els.zoomSelect.value) || 1.0;
      renderStaff();
    });
      if (els.themeSelect) {
        els.themeSelect.addEventListener("change", () => {
          state.theme = els.themeSelect.value === "dark" ? "dark" : "light";
          window.localStorage.setItem("music_mentor_theme_v2", state.theme);
          document.documentElement.dataset.theme = state.theme;
          const metaCs = document.querySelector('meta[name="color-scheme"]');
          if (metaCs) metaCs.content = state.theme === "dark" ? "dark" : "light";
          renderStaff();
        });
      }
      els.btnHighContrast.addEventListener("click", () => {
        state.highContrast = !state.highContrast;
        document.documentElement.dataset.highContrast = String(state.highContrast);
        updateToggleVisual(els.btnHighContrast, state.highContrast);
        renderStaff();
      });
    els.btnReducedMotion.addEventListener("click", () => {
      state.reducedMotion = !state.reducedMotion;
      document.documentElement.dataset.reducedMotion = String(state.reducedMotion);
      updateToggleVisual(els.btnReducedMotion, state.reducedMotion);
    });

    els.btnPrevPhrase.addEventListener("click", () => {
      closePopover(els.moreOptionsPopover);
      selectPhraseIndex(state.selectedPhraseIndex - 1);
    });
    els.btnNextPhrase.addEventListener("click", () => {
      closePopover(els.moreOptionsPopover);
      selectPhraseIndex(state.selectedPhraseIndex + 1);
    });

    let resizeTimer = null;
    window.addEventListener("resize", () => {
      if (resizeTimer) window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(() => {
        if (state.piece && state.mode !== "summary") renderStaff();
      }, 150);
    });

    // Keyboard shortcuts per V1.3 (guarded inside inputs/dialogs/drawers/active blind evaluation)
    document.addEventListener("keydown", (event) => {
      if (isAnyModalOpen()) return;
      const target = event.target;
      const tag = target && target.tagName ? target.tagName.toUpperCase() : "";
      const isEditable =
        tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || Boolean(target && target.isContentEditable);

      if (event.key === "Escape") {
        if (state.isPlaying) {
          event.preventDefault();
          stopDemo();
          return;
        }
        if (state.explainMode) {
          event.preventDefault();
          setExplainMode(false);
        }
        return;
      }

      if (isEditable) return;
      if (isBlindEvaluationMode() && state.practiceActive) return;

      if (event.code === "Space" || event.key === " ") {
        if (tag === "BUTTON" || tag === "A" || tag === "SUMMARY") return;
        event.preventDefault();
        if (state.privateLessonActive) {
          const isPaused = state.privateLessonState?.state === "PAUSED";
          sendPrivateLessonEvent({ event_type: isPaused ? "resume" : "pause" });
        } else if (state.isPlaying) {
          stopDemo();
        } else {
          startDemo();
        }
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

    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") {
        // Release SSE socket immediately when tab goes to background so Chrome never exhausts its 6-socket pool!
        if (sseReconnectTimer) {
          window.clearTimeout(sseReconnectTimer);
          sseReconnectTimer = null;
        }
        if (midiEventSource) {
          try { midiEventSource.close(); } catch (_err) {}
          midiEventSource = null;
        }
      } else if (document.visibilityState === "visible") {
        if (!midiEventSource || midiEventSource.readyState !== EventSource.OPEN) {
          connectMidiSse();
        }
      }
    });

    const cleanupOnLeave = () => {
      stopDemo();
      stopExplainSpeech();
      if (midiEventSource) {
        midiEventSource.close();
        midiEventSource = null;
      }
    };
    window.addEventListener("beforeunload", cleanupOnLeave);
    window.addEventListener("pagehide", cleanupOnLeave);
  }

  async function init() {
    document.documentElement.dataset.theme = state.theme;
    const metaCs = document.querySelector('meta[name="color-scheme"]');
    if (metaCs) metaCs.content = state.theme === "dark" ? "dark" : "light";
    if (els.themeSelect) els.themeSelect.value = state.theme;
    document.documentElement.dataset.reducedMotion = String(state.reducedMotion);
    setEmmaPresence("prominent");
    setEmmaMood("idle");
    setKeyboardDisplayMode(state.keyboardDisplayMode);
    setStaffViewMode(state.staffViewMode);
    if (state.learningStyle) {
      setLearningStyle(state.learningStyle, { fromUser: false });
    } else {
      applyBgRoom(state.bgRoomPref);
      if (els.emmaStylePicker) els.emmaStylePicker.hidden = false;
    }
    updateToggleVisual(els.btnHebrewNames, state.showHebrewNames);
    updateToggleVisual(els.btnFingering, state.showFingering);
    updateToggleVisual(els.btnReducedMotion, state.reducedMotion);
    setKeyboardHighlightMode(state.keyboardHighlightMode);
    bindEvents();

    try {
      const lessonResp = await fetch("/api/lesson/first", { cache: "no-store" });
      const lessonData = await lessonResp.json();
      state.lessonBundle = lessonData.lesson;
      state.piecesMap = state.lessonBundle.pieces || {};
      populatePieceCatalog();

      if (state.lessonBundle.syllabus_professional_review) {
        els.syllabusNote.textContent = `${state.lessonBundle.syllabus_professional_review}. כל נתוני הפרופילים נשמרים מקומית בלבד וללא שמירת זרם MIDI גולמי.`;
      }

      await switchProfile(state.activeProfileId);
    } catch (err) {
      els.teacherPromptMain.textContent = `שגיאה בטעינת השיעור הראשון: ${String(err)}`;
    }

    // Open MIDI SSE stream AFTER initial lesson & profile load so it never competes for startup sockets!
    if (document.visibilityState !== "hidden") {
      connectMidiSse();
    }
    refreshMidiDevices({ autoConnect: true });
  }

  init();
})();
