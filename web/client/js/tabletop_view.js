// Rules-free Tabletop Sandbox workspace controller:
// Top bar, draggable manual Initiative Strip, freeform Battlemap + resizable splitter,
// Active Character Desk (HP, Escalation, Conditions, Loadout, 3 Stamina Trackers + Sheet),
// Table Roster & Seats, Manual Dice Tray (individual die faces only), and Shared Debounced Log.

import { api, savePlayerName } from "./api.js";
import { sfx } from "./audio.js";
import { TabletopBoard } from "./tabletop_board.js";
import { TabletopSheetView } from "./tabletop_sheet.js";
import { TabletopTrackerHost } from "./tabletop_trackers.js";

const TEAM_COLORS = ["#38b6ff", "#ef6461", "#5ad47b", "#e5a93c", "#b48ef7", "#38d9c0"];
const QUICK_CONDITIONS = ["Prone", "Skip Rec", "Dying", "Stabilized", "Dead"];

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
  }[c]));
}

function teamColor(team, teams) {
  const idx = Math.max(0, teams.indexOf(team));
  return TEAM_COLORS[idx % TEAM_COLORS.length];
}

function isTypingTarget(el) {
  if (!el) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
}

function formatTime(ts) {
  if (!ts) return "";
  const d = new Date(Number(ts) * 1000);
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const ss = String(d.getSeconds()).padStart(2, "0");
  return `${hh}:${mm}:${ss}`;
}

export class TabletopView {
  constructor(rootEl, opts = {}) {
    this.root = rootEl;
    this.onBackHome = opts.onBackHome || (() => {});
    this.onToast = opts.onToast || (() => {});
    this.getIdentity = opts.getIdentity || (() => ({ id: "p1", name: "Player" }));
    this.onIdentityNameChange = opts.onIdentityNameChange || (() => {});
    this.getCatalog = opts.getCatalog || (() => null);

    this.active = false;
    this.roomId = null;
    this.snapshot = null;
    this.selectedUnitId = null;
    this.gmMode = localStorage.getItem("tt_sandbox_gm") === "1";
    this.paperLight = localStorage.getItem("tt_paper_surface") === "light";
    this.rosterCollapsed = localStorage.getItem("tt_roster_collapsed") === "1";
    this.expandMode = "split"; // split | map | desk
    this.mapPct = Math.max(22, Math.min(72, Number(localStorage.getItem("tt_map_pct")) || 44));

    this.rulerActive = false;
    this.showCover = false;
    this.coverData = null;
    this.coverCache = new Map();
    this._coverSeq = 0;

    // Dice staging pool (list of die sides e.g. [8, 8, 8])
    this.dicePool = [];
    this._lastDiceCount = 0;
    this._lastLogCount = 0;
    this._lastLogText = "";

    // Optimistic local overrides for rapid stepper clicks
    this._optimisticHp = new Map();
    this._optimisticEsc = new Map();

    // Drag-to-reorder initiative tracking
    this._dragInitId = null;

    // Desk subviews (M3 Trackers + M4 Prefilled Sheet)
    this.trackerController = new TabletopTrackerHost((payload) => this.sendAction(payload));
    this.sheetController = new TabletopSheetView((sides, lbl) => this.stageDice(sides, lbl));

    this._mounted = false;
    this.board = null;
    this._keyHandler = (e) => this._onKeyDown(e);
  }

  mount() {
    if (this._mounted) return;
    this._mounted = true;
    this._renderSkeleton();
    this._bindStaticControls();
    this.board = new TabletopBoard(this.els.boardCanvas, this.els.boardTooltip, {
      onSelectUnit: (id) => this.selectUnit(id),
      onMoveUnit: (id, pos) => this.sendAction({ action: "move_unit", combatant_id: id, pos }),
      onBlockedEdit: (id) =>
        this.showToast(`${id} is claimed by another player — release seat or toggle GM Mode`, "error"),
      onPing: (cell) => this.sendAction({ action: "ping", cell }),
      onHoverCoverCell: (cell) => this._fetchCover(cell),
    });
    window.addEventListener("keydown", this._keyHandler);
  }

  open(roomId, snap) {
    this.mount();
    this.active = true;
    this.roomId = roomId;
    this.coverCache.clear();
    this.coverData = null;
    this.rulerActive = false;
    this.showCover = false;
    this._optimisticHp.clear();
    this._optimisticEsc.clear();
    this._lastDiceCount = (snap?.dice_history || []).length;
    this._lastLogCount = (snap?.log || []).length;
    this.board?.clearRuler();
    this.applySnapshot(snap, true);
  }

  close() {
    this.active = false;
    this.roomId = null;
    this.snapshot = null;
    this.selectedUnitId = null;
    this.coverCache.clear();
    this.coverData = null;
    this.board?.clearRuler();
    this._closeModals();
  }

  showToast(msg, kind = "error") {
    const el = this.els?.toast;
    if (!el) {
      this.onToast(msg, kind);
      return;
    }
    el.textContent = msg;
    el.classList.remove("hidden", "info");
    if (kind === "info") el.classList.add("info");
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => el.classList.add("hidden"), 2600);
  }

  async sendAction(payload) {
    if (!this.roomId) return null;
    const id = this.getIdentity();
    try {
      const next = await api.tabletopAction(this.roomId, {
        player_id: id.id,
        gm: this.gmMode,
        ...payload,
      });
      this.applySnapshot(next);
      return next;
    } catch (err) {
      this.showToast(err.message);
      return null;
    }
  }

  stageDice(sidesList, label = "") {
    if (!Array.isArray(sidesList) || !sidesList.length) return;
    this.dicePool = [...this.dicePool, ...sidesList.map(Number)].slice(0, 30);
    if (label && this.els.diceNote && !this.els.diceNote.value.trim()) {
      this.els.diceNote.value = label.slice(0, 60);
    }
    this._renderDicePool();
    this.showToast(`Staged ${sidesList.map((s) => `d${s}`).join("+")} in Dice Tray`, "info");
  }

  selectUnit(unitId) {
    if (!unitId || !this.snapshot) return;
    if (!(this.snapshot.combatants || []).some((u) => u.id === unitId)) return;
    this.selectedUnitId = unitId;
    this._redraw();
  }

  applySnapshot(next, isInitial = false) {
    if (!next) return;
    if (
      !isInitial &&
      this.snapshot &&
      next.room?.revision < this.snapshot.room?.revision
    ) {
      return;
    }
    const prevDiceLen = (this.snapshot?.dice_history || []).length;
    this.snapshot = next;

    // Reconcile optimistic steppers once server catches up
    for (const u of next.combatants || []) {
      if (this._optimisticHp.get(u.id) === u.hp) this._optimisticHp.delete(u.id);
      if (this._optimisticEsc.get(u.id) === u.escalation) this._optimisticEsc.delete(u.id);
    }

    // Play subtle dice rattle on newly arrived rolls
    const curDiceLen = (next.dice_history || []).length;
    if (!isInitial && curDiceLen > prevDiceLen) {
      sfx.diceRoll();
    }

    // Maintain valid selectedUnitId (default to turn_of or first unit)
    const ids = (next.combatants || []).map((u) => u.id);
    if (!this.selectedUnitId || !ids.includes(this.selectedUnitId)) {
      this.selectedUnitId =
        (next.turn_of && ids.includes(next.turn_of) ? next.turn_of : ids[0]) || null;
    }

    this._redraw();
  }

  // --- Skeleton & Static Wiring ------------------------------------------------------

  _renderSkeleton() {
    this.root.innerHTML = `
      <header class="top-bar tt-top-bar">
        <div class="top-left">
          <button id="tt-back-btn" class="btn btn-ghost btn-sm" title="Return to lobby">← Rooms</button>
          <div class="room-ident">
            <span id="tt-room-title" class="room-title"></span>
            <span id="tt-room-badges" class="room-badges"></span>
          </div>
          <div class="tt-round-ctrl" title="Manual Round Counter (no rules enforced)">
            <span class="tt-ctrl-lbl">Round</span>
            <button id="tt-round-dec" class="btn-mini" type="button">−</button>
            <strong id="tt-round-val" class="tt-round-val">1</strong>
            <button id="tt-round-inc" class="btn-mini" type="button">+</button>
          </div>
        </div>
        <div class="top-right">
          <button id="tt-gm-btn" class="btn btn-ghost btn-sm" title="GM Mode lets you edit any unit regardless of seat ownership">GM: Off</button>
          <button id="tt-ruler-btn" class="btn btn-ghost btn-sm" title="Drag on map to measure distance in squares & range bands (M)">Ruler <kbd>M</kbd></button>
          <button id="tt-cover-btn" class="btn btn-ghost btn-sm" title="Inspect terrain/creature cover sightlines from hovered square (C)">Cover <kbd>C</kbd></button>
          <button id="tt-add-unit-btn" class="btn btn-ghost btn-sm" title="Drop another character onto the tabletop">+ Add Unit</button>
          <button id="tt-undo-btn" class="btn btn-ghost btn-sm" title="Undo last tabletop change (Cmd/Ctrl+Z)">Undo</button>
          <button id="tt-invite-btn" class="btn btn-ghost btn-sm" title="Copy multiplayer invite URL">Copy Link</button>
          <button id="tt-export-btn" class="btn btn-ghost btn-sm" title="Download tabletop log JSONL">Export</button>
          <button id="tt-mute-btn" class="btn btn-ghost btn-sm" title="Toggle sound effects">🔊</button>
          <button id="tt-help-btn" class="btn btn-ghost btn-sm" title="Tabletop controls (?)">?</button>
        </div>
      </header>

      <div class="turn-bar tt-init-bar">
        <span class="tt-init-label" title="Drag pills to reorder initiative; click a unit to move the turn pointer; click a number to edit initiative roll">INITIATIVE</span>
        <div id="tt-init-strip" class="initiative-strip tt-init-strip"></div>
        <button id="tt-next-turn-btn" class="btn btn-ghost btn-sm tt-next-turn-btn" title="Advance manual turn pointer to next unit in strip">Next Turn ▶</button>
      </div>

      <div class="tt-workspace">
        <main class="tt-stage" id="tt-stage">
          <div class="tt-map-pane" id="tt-map-pane">
            <canvas id="tt-board-canvas"></canvas>
            <div id="tt-board-tooltip" class="canvas-tooltip hidden"></div>
            <div id="tt-toast" class="toast-banner hidden"></div>
            <div class="tt-map-fab">
              <button id="tt-fit-btn" class="btn btn-ghost btn-xs" title="Fit map to view (R)">Fit <kbd>R</kbd></button>
              <button id="tt-expand-map-btn" class="btn btn-ghost btn-xs" title="Maximize Battlemap">⤢ Map</button>
            </div>
          </div>

          <div class="tt-splitter" id="tt-splitter" title="Drag to resize Battlemap vs. Character Desk">
            <span class="tt-splitter-grip"></span>
          </div>

          <section class="tt-desk-pane" id="tt-desk-pane">
            <div class="tt-desk-header">
              <div class="tt-desk-id-group">
                <select id="tt-unit-select" class="tt-select-compact" title="Active Character Desk"></select>
                <select id="tt-loadout-select" class="tt-select-compact" title="Active Loadout (updates reference tables immediately, no stamina cost)"></select>
                <span id="tt-edit-lock-pill" class="tt-lock-pill hidden" title="Claimed by another player — click GM Mode or release seat to edit">Read-Only</span>
              </div>

              <div class="tt-desk-vitals">
                <div class="tt-vital-box tt-hp-box" title="Manual HP (un-enforced — type any integer including negative values)">
                  <span class="tt-vital-lbl">HP</span>
                  <button id="tt-hp-dec" class="btn-mini" type="button">−</button>
                  <input id="tt-hp-input" type="number" class="tt-hp-input" />
                  <span id="tt-hp-max" class="tt-vital-sub">/ 14</span>
                  <button id="tt-hp-inc" class="btn-mini" type="button">+</button>
                </div>

                <div class="tt-vital-box tt-esc-box" title="Manual Escalation counter (click − / + or ↺ reset)">
                  <span class="tt-vital-lbl">Esc</span>
                  <button id="tt-esc-dec" class="btn-mini" type="button">−</button>
                  <strong id="tt-esc-val" class="tt-esc-val">0</strong>
                  <button id="tt-esc-inc" class="btn-mini" type="button">+</button>
                  <button id="tt-esc-reset" class="btn-mini" type="button" title="Reset Escalation to 0">↺</button>
                </div>
              </div>

              <div class="tt-desk-controls">
                <div class="seg-tabs tt-tracker-tabs" id="tt-tracker-tabs" title="Switch Stamina Tracker style for this character">
                  <button type="button" class="seg-tab" data-tracker="tokens">Tokens</button>
                  <button type="button" class="seg-tab" data-tracker="paperclips">Paperclips</button>
                  <button type="button" class="seg-tab" data-tracker="numbers">Numbers</button>
                </div>
                <button id="tt-surface-btn" class="btn btn-ghost btn-xs" title="Toggle Dark Desk vs. Light Paper surface">Paper</button>
                <button id="tt-expand-desk-btn" class="btn btn-ghost btn-xs" title="Maximize Character Desk">⤢ Desk</button>
              </div>
            </div>

            <div class="tt-cond-bar">
              <span class="tt-cond-lbl">Status</span>
              <div id="tt-cond-chips" class="tt-cond-chips"></div>
              <form id="tt-cond-form" class="tt-cond-form">
                <input id="tt-cond-input" type="text" maxlength="24" placeholder="+ Custom tag..." />
              </form>
            </div>

            <div class="tt-desk-body">
              <div class="tt-tracker-col" id="tt-tracker-slot"></div>
              <div class="tt-sheet-col" id="tt-sheet-slot"></div>
            </div>
          </section>
        </main>

        <aside class="tt-sidebar">
          <section class="tt-side-panel tt-roster-panel" id="tt-roster-panel">
            <div class="panel-head tt-panel-head-click" id="tt-roster-head">
              <h3><span id="tt-roster-chevron">▾</span> Table Roster &amp; Seats</h3>
              <span id="tt-players-count" class="muted-pill"></span>
            </div>
            <div id="tt-roster-body" class="tt-roster-body">
              <div class="my-callsign-row">
                <label for="tt-name-input">You</label>
                <input id="tt-name-input" type="text" maxlength="28" placeholder="Your callsign" />
              </div>
              <div id="tt-players-pills" class="players-pills"></div>
              <div id="tt-roster-list" class="tt-roster-list"></div>
            </div>
          </section>

          <section class="tt-side-panel tt-dice-panel">
            <div class="panel-head">
              <h3>Manual Dice Tray</h3>
              <span class="tt-dice-hint" title="Raw individual die values only — no auto-sum">Individual Faces</span>
            </div>
            <div class="tt-dice-buttons" id="tt-dice-buttons">
              <button type="button" class="tt-die-btn" data-die="4" title="Add d4 (Shift+Click to roll 1d4 now)">d4</button>
              <button type="button" class="tt-die-btn" data-die="6" title="Add d6 (Shift+Click to roll 1d6 now)">d6</button>
              <button type="button" class="tt-die-btn" data-die="8" title="Add d8 (Shift+Click to roll 1d8 now)">d8</button>
              <button type="button" class="tt-die-btn" data-die="10" title="Add d10 (Shift+Click to roll 1d10 now)">d10</button>
              <button type="button" class="tt-die-btn" data-die="12" title="Add d12 (Shift+Click to roll 1d12 now)">d12</button>
              <button type="button" class="tt-die-btn" data-die="20" title="Add d20 (Shift+Click to roll 1d20 now)">d20</button>
              <button type="button" class="tt-die-btn tt-die-btn-pair" data-dice="12,12" title="Add 2d12 (Shift+Click to roll 2d12 now)">2d12</button>
            </div>
            <div class="tt-dice-stage-row">
              <div id="tt-dice-pool" class="tt-dice-pool"></div>
              <div class="tt-dice-actions">
                <input id="tt-dice-note" type="text" maxlength="60" placeholder="Note (optional)" class="tt-dice-note" />
                <button type="button" id="tt-dice-roll-btn" class="btn btn-primary btn-xs">Roll</button>
                <button type="button" id="tt-dice-clear-btn" class="btn btn-ghost btn-xs">Clear</button>
              </div>
            </div>
            <div id="tt-dice-latest" class="tt-dice-latest"></div>
            <div id="tt-dice-history" class="tt-dice-history"></div>
          </section>

          <section class="tt-side-panel tt-log-panel">
            <div class="panel-head">
              <h3>Shared Game Log</h3>
              <span class="tt-log-hint" title="Rapid drags & clicks coalesce automatically into clean lines">Debounced</span>
            </div>
            <div id="tt-log-list" class="tt-log-list"></div>
            <form id="tt-note-form" class="tt-note-form">
              <input id="tt-note-input" type="text" maxlength="240" placeholder="Post table note... (Enter)" />
              <button type="submit" class="btn btn-sm">Post</button>
            </form>
          </section>
        </aside>
      </div>

      <!-- ADD UNIT MODAL -->
      <div id="tt-add-unit-modal" class="modal hidden">
        <div class="modal-card modal-card-narrow">
          <div class="card-head">
            <h2>Add Unit to Table</h2>
            <button type="button" id="tt-add-unit-close" class="btn btn-ghost btn-sm">✕</button>
          </div>
          <form id="tt-add-unit-form" class="form-stack">
            <div class="field">
              <label for="tt-add-build">Character / Build</label>
              <select id="tt-add-build"></select>
            </div>
            <div class="field-row">
              <div class="field">
                <label for="tt-add-id">Unit ID (blank = build name)</label>
                <input id="tt-add-id" type="text" maxlength="28" placeholder="e.g. goblin_2" />
              </div>
              <div class="field">
                <label for="tt-add-team">Team</label>
                <input id="tt-add-team" type="text" maxlength="20" value="foes" />
              </div>
            </div>
            <div class="form-actions">
              <button type="submit" class="btn btn-primary">Add to Battlemap</button>
            </div>
          </form>
        </div>
      </div>

      <!-- TABLETOP HELP MODAL -->
      <div id="tt-help-modal" class="modal hidden">
        <div class="modal-card">
          <div class="card-head">
            <h2>Tabletop Sandbox Controls</h2>
            <button type="button" id="tt-help-close" class="btn btn-ghost btn-sm">✕</button>
          </div>
          <div class="help-grid">
            <div>
              <h4>Battlemap &amp; Initiative</h4>
              <ul class="key-list">
                <li><kbd>Drag</kbd> miniature — Move freely to any square (shows distance)</li>
                <li><kbd>Click</kbd> miniature — Focus Character Desk</li>
                <li><kbd>Drag</kbd> empty map / <kbd>Wheel</kbd> / <kbd>R</kbd> — Pan / Zoom / Fit</li>
                <li><kbd>M</kbd> — Tape-Measure Ruler (squares + range band hint)</li>
                <li><kbd>C</kbd> — Cover Sightline overlay on hover</li>
                <li><kbd>Alt+Click</kbd> — Drop shared Ping on the map</li>
                <li><kbd>Drag</kbd> initiative pill — Reorder turn order manually</li>
              </ul>
            </div>
            <div>
              <h4>Trackers, Dice &amp; Log</h4>
              <ul class="key-list">
                <li><strong>Tokens:</strong> Drag on empty paper (even inside boxes) to marquee-select multiple tokens; double-click a box header to select all tokens inside it; <kbd>Backspace</kbd> deletes selected tokens.</li>
                <li><strong>Paperclips:</strong> Drag along the number line, or click a clip &amp; use <kbd>←</kbd>/<kbd>→</kbd> arrows or click any tick to jump.</li>
                <li><strong>Dice:</strong> Click dice to stage a pool, or <kbd>Shift+Click</kbd> to roll immediately. Shows raw individual faces only.</li>
                <li><kbd>Cmd/Ctrl+Z</kbd> — Undo last tabletop change</li>
              </ul>
            </div>
          </div>
          <div class="help-note">
            <strong>Zero Rules Enforcement:</strong> Nothing is auto-clamped or auto-subtracted. Rapid nudges and drags coalesce automatically in the Shared Game Log.
          </div>
        </div>
      </div>
    `;

    const q = (id) => this.root.querySelector(`#${id}`);
    this.els = {
      backBtn: q("tt-back-btn"),
      roomTitle: q("tt-room-title"),
      roomBadges: q("tt-room-badges"),
      roundDec: q("tt-round-dec"),
      roundVal: q("tt-round-val"),
      roundInc: q("tt-round-inc"),
      gmBtn: q("tt-gm-btn"),
      rulerBtn: q("tt-ruler-btn"),
      coverBtn: q("tt-cover-btn"),
      addUnitBtn: q("tt-add-unit-btn"),
      undoBtn: q("tt-undo-btn"),
      inviteBtn: q("tt-invite-btn"),
      exportBtn: q("tt-export-btn"),
      muteBtn: q("tt-mute-btn"),
      helpBtn: q("tt-help-btn"),

      initStrip: q("tt-init-strip"),
      nextTurnBtn: q("tt-next-turn-btn"),

      stage: q("tt-stage"),
      mapPane: q("tt-map-pane"),
      boardCanvas: q("tt-board-canvas"),
      boardTooltip: q("tt-board-tooltip"),
      toast: q("tt-toast"),
      fitBtn: q("tt-fit-btn"),
      expandMapBtn: q("tt-expand-map-btn"),
      splitter: q("tt-splitter"),
      deskPane: q("tt-desk-pane"),

      unitSelect: q("tt-unit-select"),
      loadoutSelect: q("tt-loadout-select"),
      editLockPill: q("tt-edit-lock-pill"),
      hpDec: q("tt-hp-dec"),
      hpInput: q("tt-hp-input"),
      hpMax: q("tt-hp-max"),
      hpInc: q("tt-hp-inc"),
      escDec: q("tt-esc-dec"),
      escVal: q("tt-esc-val"),
      escInc: q("tt-esc-inc"),
      escReset: q("tt-esc-reset"),
      trackerTabs: q("tt-tracker-tabs"),
      surfaceBtn: q("tt-surface-btn"),
      expandDeskBtn: q("tt-expand-desk-btn"),
      condChips: q("tt-cond-chips"),
      condForm: q("tt-cond-form"),
      condInput: q("tt-cond-input"),
      trackerSlot: q("tt-tracker-slot"),
      sheetSlot: q("tt-sheet-slot"),

      rosterPanel: q("tt-roster-panel"),
      rosterHead: q("tt-roster-head"),
      rosterChevron: q("tt-roster-chevron"),
      rosterBody: q("tt-roster-body"),
      playersCount: q("tt-players-count"),
      nameInput: q("tt-name-input"),
      playersPills: q("tt-players-pills"),
      rosterList: q("tt-roster-list"),

      diceButtons: q("tt-dice-buttons"),
      dicePool: q("tt-dice-pool"),
      diceNote: q("tt-dice-note"),
      diceRollBtn: q("tt-dice-roll-btn"),
      diceClearBtn: q("tt-dice-clear-btn"),
      diceLatest: q("tt-dice-latest"),
      diceHistory: q("tt-dice-history"),

      logList: q("tt-log-list"),
      noteForm: q("tt-note-form"),
      noteInput: q("tt-note-input"),

      addUnitModal: q("tt-add-unit-modal"),
      addUnitClose: q("tt-add-unit-close"),
      addUnitForm: q("tt-add-unit-form"),
      addBuild: q("tt-add-build"),
      addId: q("tt-add-id"),
      addTeam: q("tt-add-team"),

      helpModal: q("tt-help-modal"),
      helpClose: q("tt-help-close"),
    };
  }

  _bindStaticControls() {
    const e = this.els;

    e.backBtn.addEventListener("click", () => this.onBackHome());
    e.roundDec.addEventListener("click", () => {
      if (!this.snapshot) return;
      this.sendAction({ action: "set_round", round: Math.max(1, (this.snapshot.round || 1) - 1) });
    });
    e.roundInc.addEventListener("click", () => {
      if (!this.snapshot) return;
      this.sendAction({ action: "set_round", round: (this.snapshot.round || 1) + 1 });
    });
    e.gmBtn.addEventListener("click", () => {
      this.gmMode = !this.gmMode;
      localStorage.setItem("tt_sandbox_gm", this.gmMode ? "1" : "0");
      this._redraw();
      this.showToast(
        this.gmMode
          ? "GM Mode On: you can edit all units on the table"
          : "GM Mode Off: editing follows seat claims",
        "info"
      );
    });
    e.rulerBtn.addEventListener("click", () => this.toggleRuler());
    e.coverBtn.addEventListener("click", () => this.toggleCover());
    e.fitBtn.addEventListener("click", () => this.board?.fitToView());
    e.undoBtn.addEventListener("click", () => this.sendAction({ action: "undo" }));
    e.inviteBtn.addEventListener("click", async () => {
      const url = `${window.location.origin}${window.location.pathname}`;
      try {
        await navigator.clipboard.writeText(url);
        this.showToast("Tabletop invite link copied!", "info");
      } catch {
        this.showToast(`Share URL: ${url}`, "info");
      }
    });
    e.exportBtn.addEventListener("click", () => {
      if (!this.roomId) return;
      const a = document.createElement("a");
      a.href = `/api/rooms/${encodeURIComponent(this.roomId)}/result?format=session`;
      a.click();
    });
    e.muteBtn.textContent = sfx.muted ? "🔇" : "🔊";
    e.muteBtn.addEventListener("click", () => {
      const m = sfx.toggleMute();
      e.muteBtn.textContent = m ? "🔇" : "🔊";
    });
    e.helpBtn.addEventListener("click", () => e.helpModal.classList.remove("hidden"));
    e.helpClose.addEventListener("click", () => e.helpModal.classList.add("hidden"));
    e.helpModal.addEventListener("click", (ev) => {
      if (ev.target === e.helpModal) e.helpModal.classList.add("hidden");
    });

    // Next Turn manual pointer
    e.nextTurnBtn.addEventListener("click", () => {
      const init = this.snapshot?.initiative || [];
      if (!init.length) return;
      const curIdx = init.findIndex((x) => x.id === this.snapshot.turn_of);
      const nextIdx = (curIdx + 1) % init.length;
      const nextId = init[nextIdx].id;
      this.selectedUnitId = nextId;
      this.sendAction({ action: "set_turn", combatant_id: nextId });
    });

    // Splitter drag
    this._bindSplitter();
    e.expandMapBtn.addEventListener("click", () => {
      this.expandMode = this.expandMode === "map" ? "split" : "map";
      this._applySplitLayout();
    });
    e.expandDeskBtn.addEventListener("click", () => {
      this.expandMode = this.expandMode === "desk" ? "split" : "desk";
      this._applySplitLayout();
    });
    e.surfaceBtn.addEventListener("click", () => {
      this.paperLight = !this.paperLight;
      localStorage.setItem("tt_paper_surface", this.paperLight ? "light" : "dark");
      this._applySurfaceTheme();
    });

    // Desk Header controls
    e.unitSelect.addEventListener("change", () => this.selectUnit(e.unitSelect.value));
    e.loadoutSelect.addEventListener("change", () => {
      const u = this._selectedUnit();
      if (!u) return;
      this.sendAction({
        action: "set_loadout",
        combatant_id: u.id,
        loadout: e.loadoutSelect.value,
      });
    });

    const nudgeHp = (delta) => {
      const u = this._selectedUnit();
      if (!u) return;
      const cur = this._optimisticHp.has(u.id) ? this._optimisticHp.get(u.id) : u.hp;
      const next = cur + delta;
      this._optimisticHp.set(u.id, next);
      e.hpInput.value = String(next);
      this.sendAction({ action: "set_hp", combatant_id: u.id, hp: next });
    };
    e.hpDec.addEventListener("click", (ev) => nudgeHp(ev.shiftKey ? -5 : -1));
    e.hpInc.addEventListener("click", (ev) => nudgeHp(ev.shiftKey ? 5 : 1));
    e.hpInput.addEventListener("change", () => {
      const u = this._selectedUnit();
      if (!u) return;
      const parsed = Number.parseInt(e.hpInput.value, 10);
      if (Number.isNaN(parsed)) {
        e.hpInput.value = String(u.hp);
        return;
      }
      this._optimisticHp.set(u.id, parsed);
      this.sendAction({ action: "set_hp", combatant_id: u.id, hp: parsed });
    });

    const setEsc = (val) => {
      const u = this._selectedUnit();
      if (!u) return;
      const next = Math.max(0, val);
      this._optimisticEsc.set(u.id, next);
      e.escVal.textContent = String(next);
      this.sendAction({ action: "set_escalation", combatant_id: u.id, escalation: next });
    };
    e.escDec.addEventListener("click", () => {
      const u = this._selectedUnit();
      if (!u) return;
      const cur = this._optimisticEsc.has(u.id) ? this._optimisticEsc.get(u.id) : (u.escalation || 0);
      setEsc(cur - 1);
    });
    e.escInc.addEventListener("click", () => {
      const u = this._selectedUnit();
      if (!u) return;
      const cur = this._optimisticEsc.has(u.id) ? this._optimisticEsc.get(u.id) : (u.escalation || 0);
      setEsc(cur + 1);
    });
    e.escReset.addEventListener("click", () => setEsc(0));

    e.trackerTabs.querySelectorAll("[data-tracker]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const u = this._selectedUnit();
        if (!u) return;
        this.sendAction({
          action: "set_tracker_mode",
          combatant_id: u.id,
          mode: btn.dataset.tracker,
        });
      });
    });

    // Custom condition tag form
    e.condForm.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const u = this._selectedUnit();
      const val = e.condInput.value.trim();
      if (!u || !val) return;
      e.condInput.value = "";
      this.sendAction({ action: "toggle_condition", combatant_id: u.id, condition: val });
    });

    // Roster collapse & callsign
    e.rosterHead.addEventListener("click", () => {
      this.rosterCollapsed = !this.rosterCollapsed;
      localStorage.setItem("tt_roster_collapsed", this.rosterCollapsed ? "1" : "0");
      this._applyRosterCollapse();
    });
    e.nameInput.addEventListener("change", async () => {
      const clean = savePlayerName(e.nameInput.value);
      e.nameInput.value = clean;
      this.onIdentityNameChange(clean);
      if (this.roomId) {
        const id = this.getIdentity();
        try {
          const snap = await api.joinRoom(this.roomId, id.id, clean);
          this.applySnapshot(snap);
          this.showToast(`Callsign updated to ${clean}`, "info");
        } catch (err) {
          this.showToast(err.message);
        }
      }
    });

    // Manual Dice Tray
    e.diceButtons.querySelectorAll("[data-die], [data-dice]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        const list = btn.dataset.dice
          ? btn.dataset.dice.split(",").map(Number)
          : [Number(btn.dataset.die)];
        if (ev.shiftKey) {
          this._rollDiceNow(list);
          return;
        }
        this.dicePool = [...this.dicePool, ...list].slice(0, 30);
        this._renderDicePool();
      });
    });
    e.diceRollBtn.addEventListener("click", () => {
      if (!this.dicePool.length) {
        this.showToast("Click a die button (d4–d20) to stage dice first", "info");
        return;
      }
      const toRoll = [...this.dicePool];
      this.dicePool = [];
      this._renderDicePool();
      this._rollDiceNow(toRoll);
    });
    e.diceClearBtn.addEventListener("click", () => {
      this.dicePool = [];
      e.diceNote.value = "";
      this._renderDicePool();
    });

    // Shared Game Log manual note input
    e.noteForm.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const text = e.noteInput.value.trim();
      if (!text) return;
      e.noteInput.value = "";
      this.sendAction({
        action: "post_note",
        text,
        actor: this.selectedUnitId || undefined,
      });
    });

    // Add Unit modal
    e.addUnitBtn.addEventListener("click", () => this._openAddUnitModal());
    e.addUnitClose.addEventListener("click", () => e.addUnitModal.classList.add("hidden"));
    e.addUnitModal.addEventListener("click", (ev) => {
      if (ev.target === e.addUnitModal) e.addUnitModal.classList.add("hidden");
    });
    e.addUnitForm.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const build = e.addBuild.value;
      const id = e.addId.value.trim();
      const team = e.addTeam.value.trim() || "foes";
      if (!build) return;
      const snap = await this.sendAction({ action: "add_unit", build, id: id || undefined, team });
      if (snap) {
        e.addUnitModal.classList.add("hidden");
        e.addId.value = "";
        this.showToast("Added unit to the tabletop", "info");
      }
    });

    this._applySplitLayout();
    this._applySurfaceTheme();
    this._applyRosterCollapse();
  }

  _bindSplitter() {
    const splitter = this.els.splitter;
    let dragging = false;
    splitter.addEventListener("pointerdown", (ev) => {
      ev.preventDefault();
      dragging = true;
      this.expandMode = "split";
      splitter.setPointerCapture?.(ev.pointerId);
      splitter.classList.add("dragging");
    });
    splitter.addEventListener("pointermove", (ev) => {
      if (!dragging) return;
      const rect = this.els.stage.getBoundingClientRect();
      if (rect.height < 120) return;
      const pct = ((ev.clientY - rect.top) / rect.height) * 100;
      this.mapPct = Math.max(20, Math.min(75, Math.round(pct)));
      localStorage.setItem("tt_map_pct", String(this.mapPct));
      this._applySplitLayout();
    });
    const endDrag = () => {
      if (!dragging) return;
      dragging = false;
      splitter.classList.remove("dragging");
    };
    splitter.addEventListener("pointerup", endDrag);
    splitter.addEventListener("pointercancel", endDrag);
  }

  _applySplitLayout() {
    if (!this.els) return;
    const { mapPane, deskPane, expandMapBtn, expandDeskBtn, splitter } = this.els;
    if (this.expandMode === "map") {
      mapPane.style.flex = "1 1 auto";
      mapPane.classList.remove("hidden");
      deskPane.classList.add("hidden");
      splitter.classList.add("hidden");
      expandMapBtn.textContent = "⤡ Split";
      expandDeskBtn.textContent = "⤢ Desk";
    } else if (this.expandMode === "desk") {
      mapPane.classList.add("hidden");
      deskPane.style.flex = "1 1 auto";
      deskPane.classList.remove("hidden");
      splitter.classList.add("hidden");
      expandMapBtn.textContent = "⤢ Map";
      expandDeskBtn.textContent = "⤡ Split";
    } else {
      mapPane.classList.remove("hidden");
      deskPane.classList.remove("hidden");
      splitter.classList.remove("hidden");
      mapPane.style.flex = `0 0 ${this.mapPct}%`;
      deskPane.style.flex = "1 1 0%";
      expandMapBtn.textContent = "⤢ Map";
      expandDeskBtn.textContent = "⤢ Desk";
    }
  }

  _applySurfaceTheme() {
    if (!this.els) return;
    this.els.deskPane.classList.toggle("tt-paper-light", this.paperLight);
    this.els.surfaceBtn.textContent = this.paperLight ? "Dark Desk" : "Light Paper";
    this.trackerController?.setTheme?.(this.paperLight ? "light" : "dark");
  }

  _applyRosterCollapse() {
    if (!this.els) return;
    this.els.rosterBody.classList.toggle("hidden", this.rosterCollapsed);
    this.els.rosterChevron.textContent = this.rosterCollapsed ? "▸" : "▾";
    this.els.rosterPanel.classList.toggle("is-collapsed", this.rosterCollapsed);
  }

  _closeModals() {
    if (!this.els) return;
    this.els.addUnitModal.classList.add("hidden");
    this.els.helpModal.classList.add("hidden");
  }

  _openAddUnitModal() {
    const cat = this.getCatalog();
    const customChars = cat?.custom_characters || [];
    const builds = cat?.builds || ["l1_sample"];
    const opts = [
      ...(customChars.length
        ? [
            `<optgroup label="Custom Characters (${customChars.length})">${customChars
              .map((c) => `<option value="${esc(c.ref)}">${esc(c.name)} (L${c.level})</option>`)
              .join("")}</optgroup>`,
          ]
        : []),
      `<optgroup label="Built-in Builds">${builds
        .map((b) => `<option value="${esc(b)}">${esc(b)}</option>`)
        .join("")}</optgroup>`,
    ].join("");
    this.els.addBuild.innerHTML = opts;
    this.els.addUnitModal.classList.remove("hidden");
  }

  async _rollDiceNow(sidesList) {
    const note = this.els.diceNote.value.trim();
    this.els.diceNote.value = "";
    sfx.diceRoll();
    await this.sendAction({
      action: "roll_dice",
      dice: sidesList,
      actor: this.selectedUnitId || undefined,
      note: note || undefined,
    });
  }

  toggleRuler() {
    this.rulerActive = !this.rulerActive;
    if (!this.rulerActive) this.board?.clearRuler();
    this._syncBoard();
    this.els.rulerBtn.classList.toggle("btn-active", this.rulerActive);
    if (this.rulerActive) {
      this.showToast("Ruler active: drag between any two squares to measure", "info");
    }
  }

  toggleCover() {
    this.showCover = !this.showCover;
    if (!this.showCover) this.coverData = null;
    this.els.coverBtn.classList.toggle("btn-active", this.showCover);
    this._syncBoard();
    if (this.showCover) {
      this.showToast("Cover sightlines on: hover any walkable square on the map", "info");
    }
  }

  async _fetchCover(cell) {
    if (!this.showCover || !this.roomId || !cell || !this.snapshot?.map) return;
    const rev = this.snapshot.room.revision;
    const key = `${this.roomId}:${rev}:${cell[0]},${cell[1]}`;
    if (this.coverCache.has(key)) {
      this.coverData = this.coverCache.get(key);
      this._syncBoard();
      return;
    }
    const seq = ++this._coverSeq;
    try {
      const data = await api.getCover(this.roomId, cell[0], cell[1]);
      this.coverCache.set(key, data);
      if (seq === this._coverSeq && this.showCover) {
        this.coverData = data;
        this._syncBoard();
      }
    } catch {
      // Non-walkable square (wall/pillar) — silently ignore
    }
  }

  _onKeyDown(ev) {
    if (!this.active) return;
    if (isTypingTarget(ev.target)) return;
    const key = ev.key;
    const low = key.toLowerCase();

    if ((ev.metaKey || ev.ctrlKey) && low === "z") {
      ev.preventDefault();
      this.sendAction({ action: "undo" });
      return;
    }
    if (ev.metaKey || ev.ctrlKey) return;

    if (key === "?") {
      ev.preventDefault();
      this.els.helpModal.classList.toggle("hidden");
      return;
    }
    if (key === "Escape") {
      if (!this.els.addUnitModal.classList.contains("hidden") || !this.els.helpModal.classList.contains("hidden")) {
        this._closeModals();
        return;
      }
      if (this.rulerActive) {
        this.toggleRuler();
        return;
      }
      this.trackerController?.handleKey?.(ev);
      return;
    }
    if (low === "m") {
      ev.preventDefault();
      this.toggleRuler();
      return;
    }
    if (low === "c") {
      ev.preventDefault();
      this.toggleCover();
      return;
    }
    if (low === "r") {
      ev.preventDefault();
      this.board?.fitToView();
      return;
    }
    // Delegate tracker-specific hotkeys (Backspace/Delete for selected tokens, arrows for paperclip)
    this.trackerController?.handleKey?.(ev);
  }

  // --- Rendering ---------------------------------------------------------------------

  _selectedUnit() {
    if (!this.snapshot) return null;
    return (this.snapshot.combatants || []).find((u) => u.id === this.selectedUnitId) || null;
  }

  _syncBoard() {
    if (!this.board || !this.snapshot) return;
    this.board.setState(this.snapshot, {
      selectedUnitId: this.selectedUnitId,
      rulerActive: this.rulerActive,
      showCover: this.showCover,
      coverData: this.coverData,
      playerId: this.getIdentity().id,
      gmMode: this.gmMode,
    });
  }

  _redraw() {
    if (!this.snapshot || !this.els) return;
    this._syncBoard();
    this._renderTopBar();
    this._renderInitiative();
    this._renderDeskHeader();
    this._renderDeskBody();
    this._renderRoster();
    this._renderDicePool();
    this._renderDiceResults();
    this._renderLog();
  }

  _renderTopBar() {
    const r = this.snapshot.room;
    const e = this.els;
    e.roomTitle.textContent = r.title;
    e.roomBadges.innerHTML = [
      `<span class="badge badge-tabletop">TABLETOP</span>`,
      `<span class="badge">${esc(r.ruleset)}</span>`,
      `<span class="badge">#${esc(r.room_id)}</span>`,
    ].join("");
    e.roundVal.textContent = String(this.snapshot.round || 1);
    e.gmBtn.textContent = this.gmMode ? "GM: On" : "GM: Off";
    e.gmBtn.classList.toggle("btn-active", this.gmMode);
    e.rulerBtn.classList.toggle("btn-active", this.rulerActive);
    e.coverBtn.classList.toggle("btn-active", this.showCover);
    e.undoBtn.disabled = !r.can_undo;
    e.muteBtn.textContent = sfx.muted ? "🔇" : "🔊";
  }

  _renderInitiative() {
    const snap = this.snapshot;
    const unitsById = new Map((snap.combatants || []).map((u) => [u.id, u]));
    const teams = [...new Set((snap.combatants || []).map((u) => u.team))];
    const initList = snap.initiative || [];

    this.els.initStrip.innerHTML = initList
      .map((item) => {
        const u = unitsById.get(item.id);
        if (!u) return "";
        const col = teamColor(u.team, teams);
        const isTurn = snap.turn_of === u.id;
        const isSel = this.selectedUnitId === u.id;
        const rollLabel = item.roll !== null && item.roll !== undefined ? String(item.roll) : "–";
        const cls = [
          "init-pill",
          "tt-init-pill",
          isTurn ? "is-turn" : "",
          isSel ? "is-selected" : "",
        ]
          .filter(Boolean)
          .join(" ");
        return `<div class="${cls}" draggable="true" data-init-id="${esc(u.id)}" title="Click to set turn pointer · Drag to reorder">
          ${isTurn ? `<span class="init-flag init-flag-turn">▶</span>` : ""}
          <span class="init-dot" style="background:${col}"></span>
          <span class="tt-init-name">${esc(u.id)}</span>
          <button type="button" class="tt-init-roll-btn" data-edit-roll="${esc(u.id)}" title="Click to set initiative roll">${esc(rollLabel)}</button>
        </div>`;
      })
      .join("");

    // Bind click, roll edit, and drag-to-reorder
    this.els.initStrip.querySelectorAll(".tt-init-pill").forEach((pill) => {
      const uid = pill.dataset.initId;
      pill.addEventListener("click", (ev) => {
        if (ev.target.closest("[data-edit-roll]")) return;
        this.selectedUnitId = uid;
        this.sendAction({ action: "set_turn", combatant_id: uid });
      });
      pill.addEventListener("dragstart", (ev) => {
        this._dragInitId = uid;
        pill.classList.add("is-dragging");
        ev.dataTransfer?.setData("text/plain", uid);
      });
      pill.addEventListener("dragend", () => {
        this._dragInitId = null;
        pill.classList.remove("is-dragging");
        this.els.initStrip.querySelectorAll(".drag-over").forEach((x) => x.classList.remove("drag-over"));
      });
      pill.addEventListener("dragover", (ev) => {
        ev.preventDefault();
        if (this._dragInitId && this._dragInitId !== uid) {
          pill.classList.add("drag-over");
        }
      });
      pill.addEventListener("dragleave", () => pill.classList.remove("drag-over"));
      pill.addEventListener("drop", (ev) => {
        ev.preventDefault();
        pill.classList.remove("drag-over");
        const fromId = this._dragInitId || ev.dataTransfer?.getData("text/plain");
        if (!fromId || fromId === uid) return;
        const nextOrder = [...(this.snapshot?.initiative || [])];
        const fromIdx = nextOrder.findIndex((x) => x.id === fromId);
        const toIdx = nextOrder.findIndex((x) => x.id === uid);
        if (fromIdx < 0 || toIdx < 0) return;
        const [moved] = nextOrder.splice(fromIdx, 1);
        nextOrder.splice(toIdx, 0, moved);
        this.sendAction({ action: "set_initiative", initiative: nextOrder });
      });
    });

    this.els.initStrip.querySelectorAll("[data-edit-roll]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const uid = btn.dataset.editRoll;
        const cur = (this.snapshot?.initiative || []).find((x) => x.id === uid);
        const raw = window.prompt(`Initiative roll for ${uid} (blank to clear):`, cur?.roll ?? "");
        if (raw === null) return;
        const trimmed = raw.trim();
        const parsed = trimmed === "" ? null : Number.parseInt(trimmed, 10);
        if (trimmed !== "" && Number.isNaN(parsed)) return;
        const nextOrder = (this.snapshot?.initiative || []).map((x) =>
          x.id === uid ? { ...x, roll: parsed } : x
        );
        this.sendAction({ action: "set_initiative", initiative: nextOrder });
      });
    });
  }

  _renderDeskHeader() {
    const e = this.els;
    const units = this.snapshot.combatants || [];
    const u = this._selectedUnit();

    // Unit selector
    e.unitSelect.innerHTML = units
      .map(
        (c) =>
          `<option value="${esc(c.id)}" ${c.id === u?.id ? "selected" : ""}>${esc(c.id)} (${esc(c.team)})</option>`
      )
      .join("");

    if (!u) {
      e.loadoutSelect.innerHTML = "";
      e.hpInput.value = "";
      e.hpMax.textContent = "";
      e.escVal.textContent = "0";
      e.condChips.innerHTML = "";
      return;
    }

    const canEdit = Boolean(u.can_edit || this.gmMode);
    e.editLockPill.classList.toggle("hidden", canEdit);

    // Loadouts
    const loNames = u.sheet?.loadout_names || Object.keys(u.sheet?.loadouts || {});
    e.loadoutSelect.innerHTML = loNames
      .map(
        (ln) =>
          `<option value="${esc(ln)}" ${ln === u.active_loadout ? "selected" : ""}>Loadout: ${esc(ln)}</option>`
      )
      .join("");
    e.loadoutSelect.disabled = !canEdit;

    // HP (preserve focus if user is actively typing!)
    const displayHp = this._optimisticHp.has(u.id) ? this._optimisticHp.get(u.id) : u.hp;
    if (document.activeElement !== e.hpInput) {
      e.hpInput.value = String(displayHp);
    }
    e.hpInput.disabled = !canEdit;
    e.hpDec.disabled = !canEdit;
    e.hpInc.disabled = !canEdit;
    e.hpMax.textContent = u.hp_death != null ? `/ ${u.hp_max} (✕${u.hp_death})` : `/ ${u.hp_max}`;
    e.hpInput.classList.toggle("is-negative", displayHp <= 0);

    // Escalation counter
    const displayEsc = this._optimisticEsc.has(u.id)
      ? this._optimisticEsc.get(u.id)
      : (u.escalation || 0);
    e.escVal.textContent = String(displayEsc);
    e.escVal.classList.toggle("is-hot", displayEsc > 0);
    e.escDec.disabled = !canEdit || displayEsc <= 0;
    e.escInc.disabled = !canEdit;
    e.escReset.disabled = !canEdit || displayEsc === 0;

    // Tracker mode tabs
    e.trackerTabs.querySelectorAll("[data-tracker]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tracker === (u.tracker_mode || "tokens"));
      btn.disabled = !canEdit;
    });

    // Conditions bar
    const activeConds = new Set(u.conditions || []);
    const extraConds = (u.conditions || []).filter((c) => !QUICK_CONDITIONS.includes(c));
    const allConds = [...QUICK_CONDITIONS, ...extraConds];
    e.condChips.innerHTML = allConds
      .map((c) => {
        const on = activeConds.has(c);
        return `<button type="button" class="tt-cond-chip ${on ? "active" : ""}" data-cond="${esc(c)}" ${!canEdit ? "disabled" : ""}>${esc(c)}</button>`;
      })
      .join("");
    e.condChips.querySelectorAll("[data-cond]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.sendAction({
          action: "toggle_condition",
          combatant_id: u.id,
          condition: btn.dataset.cond,
        });
      });
    });
    e.condInput.disabled = !canEdit;
  }

  _renderDeskBody() {
    const u = this._selectedUnit();
    if (!u) {
      this.els.trackerSlot.innerHTML = `<div class="empty-state">No units on the table. Click <strong>+ Add Unit</strong> above.</div>`;
      this.els.sheetSlot.innerHTML = "";
      return;
    }
    const canEdit = Boolean(u.can_edit || this.gmMode);
    if (this.trackerController) {
      this.trackerController.render(this.els.trackerSlot, u, {
        canEdit,
        theme: this.paperLight ? "light" : "dark",
      });
    } else {
      this.els.trackerSlot.innerHTML = `<div class="tt-placeholder">
        <strong>Stamina Tracker (${esc(u.tracker_mode || "tokens")})</strong>
        <p>Physical Token Paper Mat, Paperclips on a Number Line, and Manual Numeric Sheet mount here.</p>
      </div>`;
    }

    if (this.sheetController) {
      this.sheetController.render(this.els.sheetSlot, u);
    } else {
      const lo = u.sheet?.loadouts?.[u.active_loadout];
      this.els.sheetSlot.innerHTML = `<div class="tt-placeholder">
        <strong>Prefilled Sheet · ${esc(u.id)} (${esc(u.active_loadout)})</strong>
        <p>MD ${lo?.melee_defense ?? "—"} · RD ${lo?.ranged_defense ?? "—"} · Armor DR ${lo?.armor_dr ?? "—"} · Max Stam ${u.sheet?.stamina_max_full ?? "—"}</p>
      </div>`;
    }
  }

  _renderRoster() {
    const snap = this.snapshot;
    const e = this.els;
    const myId = this.getIdentity().id;
    const players = snap.room?.players || {};
    const seats = snap.room?.seats || {};
    const playerIds = Object.keys(players);
    e.playersCount.textContent = `${playerIds.length} player${playerIds.length === 1 ? "" : "s"}`;

    if (document.activeElement !== e.nameInput) {
      e.nameInput.value = this.getIdentity().name;
    }

    e.playersPills.innerHTML = playerIds
      .map((pid) => {
        const isMe = pid === myId;
        return `<span class="player-pill ${isMe ? "is-me" : ""}">${esc(players[pid])}${isMe ? " (you)" : ""}</span>`;
      })
      .join("");

    const units = snap.combatants || [];
    const teams = [...new Set(units.map((u) => u.team))];

    e.rosterList.innerHTML = units
      .map((u) => {
        const col = teamColor(u.team, teams);
        const seat = seats[u.id] || { player_id: null };
        const isSel = u.id === this.selectedUnitId;
        const isTurn = snap.turn_of === u.id;
        const seatVal = seat.player_id ? `player:${seat.player_id}` : "shared";
        const seatOpts = [
          `<option value="shared" ${seatVal === "shared" ? "selected" : ""}>Shared (Anyone)</option>`,
          ...playerIds.map((pid) => {
            const lbl = pid === myId ? `${players[pid]} (You)` : players[pid];
            return `<option value="player:${esc(pid)}" ${seatVal === `player:${pid}` ? "selected" : ""}>${esc(lbl)}</option>`;
          }),
        ].join("");
        const escBadge = u.escalation > 0 ? `<span class="tt-esc-mini">E${u.escalation}</span>` : "";
        const condTxt = (u.conditions || []).length
          ? `<span class="tt-cond-mini">${esc(u.conditions.slice(0, 2).join(" · "))}</span>`
          : "";
        return `<div class="tt-roster-card ${isSel ? "is-selected" : ""} ${isTurn ? "is-turn" : ""}" data-roster-unit="${esc(u.id)}">
          <div class="tt-roster-top">
            <span class="tt-roster-name">
              <span class="init-dot" style="background:${col}"></span>
              <strong>${esc(u.id)}</strong>
              <span class="tt-roster-team">${esc(u.team)}</span>
              ${escBadge}
            </span>
            <span class="tt-roster-hp ${u.hp <= 0 ? "is-low" : ""}">HP ${u.hp}/${u.hp_max}</span>
          </div>
          <div class="tt-roster-sub">
            <span>${esc(u.active_loadout)} · ${esc(u.tracker_mode || "tokens")}</span>
            ${condTxt}
          </div>
          <div class="tt-roster-actions">
            <select class="tt-seat-select" data-seat-unit="${esc(u.id)}" title="Assign who can edit this character">${seatOpts}</select>
            <button type="button" class="btn-icon" data-del-unit="${esc(u.id)}" title="Remove unit from table">✕</button>
          </div>
        </div>`;
      })
      .join("");

    e.rosterList.querySelectorAll("[data-roster-unit]").forEach((card) => {
      card.addEventListener("click", (ev) => {
        if (ev.target.closest("select, button")) return;
        this.selectUnit(card.dataset.rosterUnit);
      });
    });

    e.rosterList.querySelectorAll("[data-seat-unit]").forEach((sel) => {
      sel.addEventListener("change", async () => {
        const cid = sel.dataset.seatUnit;
        const val = sel.value;
        const payload = { combatant_id: cid, player_id: myId, controller: "human" };
        if (val === "shared") {
          payload.release = true;
        } else if (val.startsWith("player:")) {
          const target = val.slice(7);
          if (target === myId) payload.claim = true;
          else payload.assign_player_id = target;
        }
        try {
          const next = await api.updateSeat(this.roomId, payload);
          this.applySnapshot(next);
        } catch (err) {
          this.showToast(err.message);
        }
      });
    });

    e.rosterList.querySelectorAll("[data-del-unit]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const cid = btn.dataset.delUnit;
        if (!window.confirm(`Remove ${cid} from the tabletop?`)) return;
        this.sendAction({ action: "remove_unit", combatant_id: cid });
      });
    });
  }

  _renderDicePool() {
    if (!this.els) return;
    if (!this.dicePool.length) {
      this.els.dicePool.innerHTML = `<span class="tt-pool-empty">Click dice above to stage a pool (Shift+Click to roll 1 immediately)</span>`;
      this.els.diceRollBtn.disabled = true;
      return;
    }
    this.els.diceRollBtn.disabled = false;
    this.els.dicePool.innerHTML = this.dicePool
      .map(
        (s, idx) =>
          `<button type="button" class="tt-staged-die tt-die-d${s}" data-pool-idx="${idx}" title="Click to remove">d${s} ×</button>`
      )
      .join("");
    this.els.dicePool.querySelectorAll("[data-pool-idx]").forEach((b) => {
      b.addEventListener("click", () => {
        const idx = Number(b.dataset.poolIdx);
        this.dicePool.splice(idx, 1);
        this._renderDicePool();
      });
    });
  }

  _renderDiceResults() {
    const hist = this.snapshot?.dice_history || [];
    if (!hist.length) {
      this.els.diceLatest.innerHTML = `<div class="tt-dice-empty">No rolls yet.</div>`;
      this.els.diceHistory.innerHTML = "";
      return;
    }
    const latest = hist[hist.length - 1];
    const renderFaces = (dice) =>
      (dice || [])
        .map(
          (d) =>
            `<span class="tt-face-chip tt-die-d${d.sides}" title="d${d.sides}">
              <span class="tt-face-val">${d.value}</span>
              <span class="tt-face-sz">d${d.sides}</span>
            </span>`
        )
        .join("");

    const who = latest.actor ? `${latest.by} (${latest.actor})` : latest.by;
    this.els.diceLatest.innerHTML = `
      <div class="tt-latest-meta">
        <span><strong>${esc(who)}</strong> · ${esc(latest.expr)}${latest.note ? ` · <em>${esc(latest.note)}</em>` : ""}</span>
      </div>
      <div class="tt-face-row">${renderFaces(latest.dice)}</div>
    `;

    const prev = hist.slice(-6, -1).reverse();
    this.els.diceHistory.innerHTML = prev
      .map((r) => {
        const faces = (r.dice || []).map((d) => `[${d.value}]`).join(" ");
        return `<div class="tt-hist-row">
          <span class="tt-hist-who">${esc(r.by)}${r.actor ? ` (${esc(r.actor)})` : ""}</span>
          <span class="tt-hist-expr">${esc(r.expr)}</span>
          <span class="tt-hist-faces">${esc(faces)}</span>
        </div>`;
      })
      .join("");
  }

  _renderLog() {
    const el = this.els.logList;
    const entries = this.snapshot?.log || [];
    const lastEntry = entries[entries.length - 1];
    const sig = `${entries.length}:${lastEntry?.id || 0}:${lastEntry?.summary || ""}`;
    if (sig === this._lastLogText) return;
    this._lastLogText = sig;

    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 44;
    el.innerHTML = entries
      .map(
        (entry) =>
          `<div class="tt-log-line tt-log-${esc(entry.kind || "system")}">
            <span class="tt-log-time">${esc(formatTime(entry.ts))}</span>
            <span class="tt-log-text">${esc(entry.summary)}</span>
          </div>`
      )
      .join("");
    if (nearBottom) {
      el.scrollTop = el.scrollHeight;
    }
  }
}
