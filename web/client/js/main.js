// Main application orchestrator: routing, lobby, SSE live state, board, HUD, hotkeys, audio.

import { api, getPlayerIdentity, savePlayerName } from "./api.js";
import { sfx } from "./audio.js";
import { TacticalBoard } from "./board.js";
import { CharacterCreator } from "./character_creator.js";
import { bindHotkeys } from "./hotkeys.js";
import { renderCombatLog, renderCommandDeck, renderRoster, renderTopBar } from "./hud.js";
import { ScenarioCreator } from "./scenario_creator.js";
import { TabletopView } from "./tabletop_view.js";

const DEFAULT_MATCH_SPEC = {
  name: "custom-chokepoint-clash",
  ruleset: "v0.14.0",
  map: "chokepoint",
  seed: 42,
  combatants: [
    { id: "spear", team: "party", build: "l1_spear_2h", spawn: "S" },
    { id: "sword", team: "foes", build: "l1_sample", spawn: "W" },
  ],
};

const identity = getPlayerIdentity();
let catalog = null;
let currentRoomId = null;
let activeRoomType = null; // "tactical" | "tabletop"
let unsubscribeSSE = null;
let snapshot = null;
let promptStartedAt = performance.now();
let lastPromptKey = null;
let lastAudioEventCount = 0;
let toastTimer = null;
let aiWatchdogTimer = null;
const coverCache = new Map(); // `${roomId}:${rev}:${x},${y}` -> cover payload
let coverFetchSeq = 0;

const ui = {
  playerId: identity.id,
  mode: localStorage.getItem("tt_ui_mode") || "tactical", // tactical | tabletop
  showThreats: false,
  showCover: false,
  coverData: null,
  altHeld: false,
  hoveredRosterUnit: null,
  hoverPreview: null, // { who, stamCost, heldCost, hpLoss }
  _deckHoverPreview: null,
  _boardHoverPreview: null,
  draftPath: [],
  draftSlipTarget: null,
  draftSlipAction: "attack",
  draftFluidSource: null,
  draftFluidTransfers: {},
  dropProneAfterMove: false,
  draftHolds: {},
  draftReachHold: 0,
  draftDashHolds: {},
  draftDashReachHold: 0,
  draftSweepIdx: -1,
  draftSteadyAim: true,
  draftAvoid: [],
  draftOaHeldCap: null,
  draftTearFreeHp: 0,
  draftSpell: null,
  draftDropSustains: [],
  draftUnshaken: null,
  draftBlock: null,
  showManualBlocks: false,
  helpOpen: false,
  compactLog: true,
};

const els = {
  appNav: document.getElementById("app-nav"),
  appNavTabs: document.getElementById("app-nav-tabs"),
  navBrandHome: document.getElementById("nav-brand-home"),
  homeGotoCharacters: document.getElementById("home-goto-characters"),
  homeGotoScenarios: document.getElementById("home-goto-scenarios"),
  homeCloneScenarioBtn: document.getElementById("home-clone-scenario-btn"),
  homeView: document.getElementById("home-view"),
  characterView: document.getElementById("character-view"),
  scenarioView: document.getElementById("scenario-view"),
  arenaView: document.getElementById("arena-view"),
  tabletopView: document.getElementById("tabletop-view"),
  globalToast: document.getElementById("global-toast"),
  playerNameInput: document.getElementById("player-name-input"),
  roomTypePicker: document.getElementById("room-type-picker"),
  seedFieldWrap: document.getElementById("seed-field-wrap"),
  aiPresetFieldWrap: document.getElementById("ai-preset-field-wrap"),
  aiDelayFieldWrap: document.getElementById("ai-delay-field-wrap"),
  createRoomSubmitBtn: document.getElementById("create-room-submit-btn"),
  createModeTabs: document.getElementById("create-mode-tabs"),
  scenarioModeFields: document.getElementById("scenario-mode-fields"),
  specModeFields: document.getElementById("spec-mode-fields"),
  scenarioSelect: document.getElementById("scenario-select"),
  scenarioMeta: document.getElementById("scenario-meta"),
  rulesetSelect: document.getElementById("ruleset-select"),
  seedInput: document.getElementById("seed-input"),
  specJson: document.getElementById("spec-json"),
  roomTitleInput: document.getElementById("room-title-input"),
  aiPresetSelect: document.getElementById("ai-preset-select"),
  aiDelaySelect: document.getElementById("ai-delay-select"),
  createRoomForm: document.getElementById("create-room-form"),
  createError: document.getElementById("create-error"),
  refreshRoomsBtn: document.getElementById("refresh-rooms-btn"),
  roomsList: document.getElementById("rooms-list"),

  backHomeBtn: document.getElementById("back-home-btn"),
  roomTitle: document.getElementById("room-title"),
  roomBadges: document.getElementById("room-badges"),
  initiativeStrip: document.getElementById("initiative-strip"),
  contextBreadcrumb: document.getElementById("context-breadcrumb"),
  modeToggleBtn: document.getElementById("mode-toggle-btn"),
  threatsToggleBtn: document.getElementById("threats-toggle-btn"),
  coverToggleBtn: document.getElementById("cover-toggle-btn"),
  undoBtn: document.getElementById("undo-btn"),
  inviteBtn: document.getElementById("invite-btn"),
  exportBtn: document.getElementById("export-btn"),
  muteBtn: document.getElementById("mute-btn"),
  helpBtn: document.getElementById("help-btn"),

  objectivesPanel: document.getElementById("objectives-panel"),
  playersCount: document.getElementById("players-count"),
  arenaNameInput: document.getElementById("arena-name-input"),
  playersPills: document.getElementById("players-pills"),
  rosterList: document.getElementById("roster-list"),
  canvas: document.getElementById("battle-canvas"),
  canvasTooltip: document.getElementById("canvas-tooltip"),
  toastBanner: document.getElementById("toast-banner"),
  lobbyOverlay: document.getElementById("lobby-overlay"),
  arenaAiDelay: document.getElementById("arena-ai-delay"),
  startBattleBtn: document.getElementById("start-battle-btn"),
  gameoverOverlay: document.getElementById("gameover-overlay"),
  gameoverText: document.getElementById("gameover-text"),
  overUndoBtn: document.getElementById("over-undo-btn"),
  overEditScenarioBtn: document.getElementById("over-edit-scenario-btn"),
  overExportSessionBtn: document.getElementById("over-export-session-btn"),
  overExportJsonBtn: document.getElementById("over-export-json-btn"),
  rematchBtn: document.getElementById("rematch-btn"),
  commandDeck: document.getElementById("command-deck"),
  logCompactToggle: document.getElementById("log-compact-toggle"),
  combatLog: document.getElementById("combat-log"),

  helpModal: document.getElementById("help-modal"),
  closeHelpBtn: document.getElementById("close-help-btn"),
  sheetTooltip: document.getElementById("sheet-tooltip"),
};

function showToast(msg, kind = "error") {
  const target = currentRoomId !== null ? els.toastBanner : els.globalToast || els.toastBanner;
  const other = target === els.toastBanner ? els.globalToast : els.toastBanner;
  if (other) other.classList.add("hidden");
  target.textContent = msg;
  target.classList.remove("hidden", "info");
  if (kind === "info") target.classList.add("info");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => target.classList.add("hidden"), 2800);
}

function decisionSeconds() {
  return Math.max(0, Number(((performance.now() - promptStartedAt) / 1000).toFixed(3)));
}

function getActiveRequest(snap) {
  const p = snap?.pending;
  if (!p) return null;
  if (p.dash_phase) {
    return p.dash_phase.active_request || null;
  }
  return p.can_act ? p.request : null;
}

function resetDraftsForPrompt(snap) {
  const p = snap?.pending;
  const req = getActiveRequest(snap);
  const effReq = p?.consolidated_defense ? p.consolidated_defense.blocks_request : req;
  const dpKey = p?.dash_phase ? `${p.dash_phase.mode}:${p.dash_phase.active_who || ""}` : "";
  const key = req
    ? `${snap.room.answers_count}:${req.who}:${req.kind}:${dpKey}`
    : dpKey
    ? `${snap.room.answers_count}:dash:${dpKey}`
    : null;
  if (key === lastPromptKey) return;
  lastPromptKey = key;
  promptStartedAt = performance.now();
  ui.hoverPreview = null;
  ui._deckHoverPreview = null;
  ui._boardHoverPreview = null;
  ui.draftPath = [];
  ui.draftSlipTarget = null;
  ui.draftSlipAction = "attack";
  ui.draftFluidSource = null;
  ui.draftFluidTransfers = {};
  ui.dropProneAfterMove = false;
  ui.draftHolds = {};
  ui.draftReachHold = 0;
  ui.draftDashHolds = {};
  ui.draftDashReachHold = 0;
  ui.draftSweepIdx = -1;
  ui.draftSteadyAim = true;
  ui.draftAvoid = [];
  ui.draftOaHeldCap = null;
  ui.draftTearFreeHp = 0;
  ui.draftSpell = null;
  ui.draftDropSustains = [];
  ui.draftUnshaken = null;
  ui.showManualBlocks = false;
  ui.draftBlock =
    effReq?.kind === "blocks" ? { perfect: effReq.fields.free_perfect || 0, grazing: 0 } : null;
  if (req) {
    sfx.priorityPing();
  }
}

function syncAiWatchdog(snap) {
  clearTimeout(aiWatchdogTimer);
  if (
    !currentRoomId ||
    !snap ||
    snap.room.phase !== "active" ||
    snap.room.ai_paused ||
    snap.pending?.controller !== "ai"
  ) {
    return;
  }
  const waitMs = Math.max(1800, (snap.room.ai_delay_ms || 0) + 1200);
  const expectedRev = snap.room.revision;
  const roomId = currentRoomId;
  aiWatchdogTimer = setTimeout(async () => {
    if (currentRoomId !== roomId || !snapshot || snapshot.room.revision !== expectedRev) return;
    try {
      const fresh = await api.getRoom(roomId, identity.id);
      if (fresh.room.revision > expectedRev) {
        applySnapshot(fresh);
      } else if (fresh.pending?.controller === "ai" && !fresh.room.ai_paused) {
        // Server still waiting; nudge one step so UI can never hang.
        applySnapshot(await api.stepAi(roomId, identity.id));
      }
    } catch {
      // SSE reconnect will recover
    }
  }, waitMs);
}

function playEventAudio(snap) {
  const events = snap?.events || [];
  if (events.length <= lastAudioEventCount) {
    lastAudioEventCount = events.length;
    return;
  }
  const fresh = events.slice(lastAudioEventCount);
  lastAudioEventCount = events.length;
  for (const e of fresh) {
    if (e.event === "BattleEnded") {
      sfx.victory();
      return;
    }
    if (e.event === "Injured" && e.damage > 0) {
      sfx.hitInjury();
      return;
    }
    if (e.event === "OpportunityProvoked") {
      sfx.oaAlert();
      return;
    }
    if (e.event === "BlocksDeclared" && (e.perfect > 0 || e.grazing > 0)) {
      sfx.blockParry();
      return;
    }
    if (e.event === "SpellDeclared" || e.event === "BarrierCreated") {
      sfx.spellCast();
      return;
    }
    if (e.event === "AttackRolled" || e.event === "MentalRolled") {
      sfx.diceRoll();
      return;
    }
    if (e.event === "Moved") {
      sfx.stepClick();
      return;
    }
  }
}

// --- Tactical Board & Actions --------------------------------------------------------

const actions = {
  async submit(answerObj) {
    const dp = snapshot?.pending?.dash_phase;
    if (dp && dp.active_request) {
      return this.dashAct(dp.active_request.who, answerObj);
    }
    if (!currentRoomId || !snapshot?.pending?.can_act) return;
    const req = snapshot.pending.request;
    try {
      const next = await api.submitAnswer(currentRoomId, {
        player_id: identity.id,
        who: req.who,
        kind: req.kind,
        answer: answerObj,
        seconds: decisionSeconds(),
      });
      applySnapshot(next);
    } catch (err) {
      showToast(err.message);
    }
  },

  async dashPass(who = null) {
    if (!currentRoomId) return;
    try {
      const payload = { player_id: identity.id, action: "pass" };
      if (who) payload.who = who;
      applySnapshot(await api.dashIntent(currentRoomId, payload));
    } catch (err) {
      showToast(err.message);
    }
  },

  async dashClaim(who) {
    if (!currentRoomId || !who) return;
    try {
      applySnapshot(
        await api.dashIntent(currentRoomId, {
          player_id: identity.id,
          action: "claim",
          who,
        })
      );
    } catch (err) {
      showToast(err.message);
    }
  },

  async dashUnclaim() {
    if (!currentRoomId) return;
    try {
      applySnapshot(
        await api.dashIntent(currentRoomId, {
          player_id: identity.id,
          action: "unclaim",
        })
      );
    } catch (err) {
      showToast(err.message);
    }
  },

  async dashAct(who, answerObj) {
    if (!currentRoomId || !who) return;
    try {
      applySnapshot(
        await api.dashIntent(currentRoomId, {
          player_id: identity.id,
          action: "act",
          who,
          answer: answerObj,
          seconds: decisionSeconds(),
        })
      );
    } catch (err) {
      showToast(err.message);
    }
  },

  hoverUnit(id) {
    ui.hoveredRosterUnit = id;
    if (snapshot) board.setState(snapshot, ui);
  },

  async submitBatch(items) {
    if (!currentRoomId || !snapshot?.pending?.can_act) return;
    try {
      const next = await api.submitAnswer(currentRoomId, {
        player_id: identity.id,
        batch: items,
        seconds: decisionSeconds(),
      });
      applySnapshot(next);
    } catch (err) {
      showToast(err.message);
    }
  },

  async undo() {
    if (!currentRoomId || !snapshot?.room?.can_undo) return;
    try {
      const next = await api.undo(currentRoomId, identity.id, "human");
      applySnapshot(next);
      showToast("Rewound to previous human decision", "info");
    } catch (err) {
      showToast(err.message);
    }
  },

  async stepAi() {
    if (!currentRoomId) return;
    try {
      applySnapshot(await api.stepAi(currentRoomId, identity.id));
    } catch (err) {
      showToast(err.message);
    }
  },

  async takeSeat(cid) {
    if (!currentRoomId) return;
    try {
      applySnapshot(
        await api.updateSeat(currentRoomId, {
          combatant_id: cid,
          controller: "human",
          claim: true,
          player_id: identity.id,
        })
      );
      showToast(`You now control ${cid}`, "info");
    } catch (err) {
      showToast(err.message);
    }
  },

  async enableAutoPassAndPass(cid) {
    if (!currentRoomId) return;
    try {
      applySnapshot(
        await api.updateSeat(currentRoomId, {
          combatant_id: cid,
          auto_pass_off_turn: true,
          player_id: identity.id,
        })
      );
      showToast(`Auto-passing off-turn dash phases for ${cid}`, "info");
    } catch (err) {
      showToast(err.message);
    }
  },

  async startBattle() {
    if (!currentRoomId) return;
    try {
      applySnapshot(await api.startRoom(currentRoomId, identity.id));
    } catch (err) {
      showToast(err.message);
    }
  },

  confirmDraftPath() {
    if (!ui.draftPath.length) return;
    const ans = { action: "move", path: ui.draftPath };
    if (ui.dropProneAfterMove) ans.drop_prone = true;
    this.submit(ans);
  },

  clearDraftPath() {
    ui.draftPath = [];
    ui.dropProneAfterMove = false;
    redraw();
  },

  toggleDropProneAfterMove() {
    ui.dropProneAfterMove = !ui.dropProneAfterMove;
    redraw();
  },

  clearHolds() {
    ui.draftHolds = {};
    redraw();
  },

  setHoverPreview(next, source = "deck") {
    const clean =
      next && (next.stamCost || next.heldCost || next.hpLoss)
        ? {
            who: next.who,
            stamCost: Number(next.stamCost || 0),
            heldCost: Number(next.heldCost || 0),
            hpLoss: Number(next.hpLoss || 0),
          }
        : null;
    if (source === "board") {
      ui._boardHoverPreview = clean;
    } else {
      ui._deckHoverPreview = clean;
    }
    const effective = ui._deckHoverPreview || ui._boardHoverPreview || null;
    const prev = ui.hoverPreview;
    const same =
      prev === effective ||
      (prev &&
        effective &&
        prev.who === effective.who &&
        prev.stamCost === effective.stamCost &&
        prev.heldCost === effective.heldCost &&
        prev.hpLoss === effective.hpLoss);
    if (same) return;
    ui.hoverPreview = effective;
    // Update only the Canvas + Roster bars so Command Deck buttons never flicker on hover!
    if (snapshot) {
      board.setState(snapshot, ui);
      redrawRosterOnly();
    }
  },

  adjustHold(tid, delta) {
    const req = snapshot?.pending?.can_act ? snapshot.pending.request : null;
    if (!req || req.kind !== "holds") return;
    if (!(req.fields.targets || []).includes(tid)) return;
    const maxStam = req.fields.stamina || 0;
    const cur = ui.draftHolds[tid] || 0;
    const used = Object.values(ui.draftHolds).reduce((a, b) => a + b, 0);
    if (delta > 0 && used >= maxStam) return;
    const next = Math.max(0, cur + delta);
    if (next === 0) delete ui.draftHolds[tid];
    else ui.draftHolds[tid] = next;
    sfx.stepClick();
    redraw();
  },

  toggleAvoid(eid) {
    const idx = ui.draftAvoid.indexOf(eid);
    if (idx >= 0) ui.draftAvoid.splice(idx, 1);
    else ui.draftAvoid.push(eid);
    redraw();
  },

  toggleManualBlocks() {
    ui.showManualBlocks = !ui.showManualBlocks;
    redraw();
  },

  adjustManualBlock(dp, dg) {
    const req = snapshot?.pending?.can_act ? snapshot.pending.request : null;
    if (!req || req.kind !== "blocks") return;
    const minP = req.fields.free_perfect || 0;
    const cur = ui.draftBlock || { perfect: minP, grazing: 0 };
    ui.draftBlock = {
      perfect: Math.max(minP, cur.perfect + dp),
      grazing: Math.max(0, cur.grazing + dg),
    };
    redraw();
  },

  quickAttack() {
    const req = snapshot?.pending?.can_act ? snapshot.pending.request : null;
    const targets = req?.fields?.targets || [];
    if (targets.length === 1) {
      this.submit({ action: "attack", target: targets[0] });
    } else if (targets.length > 1) {
      showToast(`Multiple melee targets (${targets.join(", ")}) — click one on the board or deck`, "info");
    }
  },

  quickShoot() {
    const req = snapshot?.pending?.can_act ? snapshot.pending.request : null;
    const shots = req?.fields?.shots || [];
    if (shots.length === 1) {
      this.submit({ action: "shoot", target: shots[0] });
    } else if (shots.length > 1) {
      showToast(`Multiple shot targets (${shots.join(", ")}) — click one on the board or deck`, "info");
    }
  },

  pan(dx, dy) {
    board.panBy(dx, dy);
  },

  resetView() {
    board.fitToView();
  },

  toggleThreats() {
    ui.showThreats = !ui.showThreats;
    redraw();
  },

  toggleCover() {
    ui.showCover = !ui.showCover;
    if (!ui.showCover) {
      ui.coverData = null;
      redraw();
      return;
    }
    redraw();
    refreshCoverOverlay(board.hoverCell);
  },

  setAltHeld(v) {
    if (ui.altHeld !== v) {
      ui.altHeld = v;
      redraw();
    }
  },

  toggleHelp(force = null) {
    ui.helpOpen = force !== null ? force : !ui.helpOpen;
    els.helpModal.classList.toggle("hidden", !ui.helpOpen);
  },

  syncBoardOnly() {
    if (snapshot) board.setState(snapshot, ui);
  },

  rerender() {
    redraw();
  },
};

function defaultCoverOrigin(snap) {
  if (!snap?.map) return null;
  const req = getActiveRequest(snap);
  const focusId = req?.who || snap.turn_of || snap.next_turn_of;
  const units = snap.combatants || [];
  const focus =
    units.find((u) => u.id === focusId && u.pos) ||
    units.find((u) => u.status === "active" && u.pos) ||
    units.find((u) => u.pos);
  return focus ? focus.pos : null;
}

function isWalkableCell(snap, cell) {
  if (!snap?.map || !cell) return false;
  const [x, y] = cell;
  if (x < 0 || y < 0 || x >= snap.map.width || y >= snap.map.height) return false;
  const ter = snap.map.terrain?.[y]?.[x];
  return ter === "floor" || ter === "exit";
}

async function refreshCoverOverlay(hoverCell = null) {
  if (!ui.showCover || !currentRoomId || !snapshot?.map) return;
  const origin = isWalkableCell(snapshot, hoverCell) ? hoverCell : defaultCoverOrigin(snapshot);
  if (!origin || !isWalkableCell(snapshot, origin)) {
    ui.coverData = null;
    board.setState(snapshot, ui);
    return;
  }
  const [x, y] = origin;
  const rev = snapshot.room.revision;
  const roomId = currentRoomId;
  const key = `${roomId}:${rev}:${x},${y}`;
  if (coverCache.has(key)) {
    ui.coverData = coverCache.get(key);
    board.setState(snapshot, ui);
    return;
  }
  const seq = ++coverFetchSeq;
  try {
    const data = await api.getCover(roomId, x, y);
    if (coverCache.size > 400) coverCache.clear();
    coverCache.set(key, data);
    if (seq === coverFetchSeq && ui.showCover && currentRoomId === roomId) {
      ui.coverData = data;
      board.setState(snapshot, ui);
    }
  } catch {
    // Non-walkable or stale room; ignore silently.
  }
}

const board = new TacticalBoard(els.canvas, els.canvasTooltip, {
  onHoverPreview: (preview) => actions.setHoverPreview(preview, "board"),
  onHoverCell: (cell) => {
    if (ui.showCover) refreshCoverOverlay(cell);
  },
  onClickDashUnit: (cid) => actions.dashClaim(cid),
  onClickAttackTarget: (tid) => actions.submit({ action: "attack", target: tid }),
  onClickSlipTarget: (tid) => {
    const req = getActiveRequest(snapshot);
    const cells = req?.hints?.opportunist_slip_by_target?.[tid] || [];
    if (!cells.length) return;
    if (cells.length === 1) {
      const key = `${cells[0][0]},${cells[0][1]}`;
      const path = req.hints?.opportunist_slip_paths?.[key];
      ui.draftSlipTarget = null;
      actions.submit(
        path
          ? { action: "attack", target: tid, slip_path: path }
          : { action: "attack", target: tid, slip_dest: cells[0] }
      );
      return;
    }
    ui.draftSlipTarget = ui.draftSlipTarget === tid ? null : tid;
    ui.draftSlipAction = "attack";
    redraw();
  },
  onClickSlipDest: (tid, dest, actionKind = "attack") => {
    const req = getActiveRequest(snapshot);
    const key = `${dest[0]},${dest[1]}`;
    const path = req?.hints?.opportunist_slip_paths?.[key];
    ui.draftSlipTarget = null;
    ui.draftSlipAction = "attack";
    const act = actionKind || "attack";
    actions.submit(
      path
        ? { action: act, target: tid, slip_path: path }
        : { action: act, target: tid, slip_dest: dest }
    );
  },
  onClickShootTarget: (tid) => actions.submit({ action: "shoot", target: tid }),
  onClickSpellTarget: (tid) => {
    const ds = ui.draftSpell;
    if (!ds) return;
    const req = getActiveRequest(snapshot);
    const opt = (req?.fields?.spells || []).find((o) => o.spell === ds.spell);
    const sp = req?.hints?.spell_previews?.[ds.spell] || {};
    if (!opt) return;
    if (sp.split_rays > 0 && ds.splitMode) {
      const arr = [...(ds.splitTargets || [])];
      if (arr.length < 3) {
        arr.push(tid);
        ds.splitTargets = arr;
        redraw();
      }
      return;
    }
    if ((opt.max_targets || 1) > 1) {
      const arr = [...(ds.multiTargets || [])];
      const idx = arr.indexOf(tid);
      if (idx >= 0) arr.splice(idx, 1);
      else if (arr.length < opt.max_targets) arr.push(tid);
      ds.multiTargets = arr;
      redraw();
      return;
    }
    const payload = { action: "cast_spell", spell: ds.spell, targets: [tid] };
    if (ds.steps && ds.steps > 1) payload.steps = ds.steps;
    if (ds.aims && ds.aims > 0) payload.aims = ds.aims;
    actions.submit(payload);
  },
  onClickSpellCenter: (cell) => {
    const ds = ui.draftSpell;
    if (!ds) return;
    const payload = { action: "cast_spell", spell: ds.spell, center: cell };
    if (ds.evokerProtect?.length) payload.evoker_protect = ds.evokerProtect;
    actions.submit(payload);
  },
  onClickSpellLine: (cell) => {
    const ds = ui.draftSpell;
    if (!ds) return;
    const payload = { action: "cast_spell", spell: ds.spell, line_target: cell };
    if (ds.evokerProtect?.length) payload.evoker_protect = ds.evokerProtect;
    actions.submit(payload);
  },
  onClickSpellCone: (dir) => {
    const ds = ui.draftSpell;
    if (!ds) return;
    const payload = { action: "cast_spell", spell: ds.spell, direction: dir };
    if (ds.evokerProtect?.length) payload.evoker_protect = ds.evokerProtect;
    actions.submit(payload);
  },
  onClickSpellWallCell: (cell) => {
    const ds = ui.draftSpell;
    if (!ds) return;
    const arr = [...(ds.wallCells || [])];
    const idx = arr.findIndex((c) => c[0] === cell[0] && c[1] === cell[1]);
    if (idx >= 0) {
      arr.splice(idx, 1);
      ds.wallCells = arr;
      sfx.stepClick();
      redraw();
      return;
    }
    if (arr.length >= 3) {
      showToast("Force Wall is 3 squares — click a selected square to remove or click Raise", "info");
      return;
    }
    arr.push(cell);
    ds.wallCells = arr;
    sfx.stepClick();
    redraw();
  },
  onClickBarrier: (bid, meleeOk) => {
    const req = getActiveRequest(snapshot);
    const bq = req?.hints?.barrier_quotes?.[bid];
    if (meleeOk) {
      actions.submit({ action: "attack_barrier", barrier_id: bid, steps: 1, ranged: false });
    } else {
      actions.submit({
        action: "attack_barrier",
        barrier_id: bid,
        ranged: true,
        aims: 0,
        hand: bq?.ranged_hand || "",
      });
    }
  },
  onClickHelpTarget: (tid) => actions.submit({ action: "help", target: tid }),
  onClickForceMoveDest: (dest) => actions.submit({ action: "force_move", dest }),
  onClickHoldTarget: (tid) => actions.adjustHold(tid, 1),
  onDropHoldChip: (tid) => actions.adjustHold(tid, 1),
  onRightClickUnit: (tid) => {
    const req = getActiveRequest(snapshot);
    if (req?.kind === "holds") actions.adjustHold(tid, -1);
  },
  onRightClickEmpty: () => {
    if (ui.draftPath.length) {
      ui.draftPath.pop();
      redraw();
    }
  },
  onClickTile: (cell, shiftKey) => {
    const req = getActiveRequest(snapshot);
    const moves = req?.fields?.moves;
    if (!moves) return;
    const key = `${cell[0]},${cell[1]}`;
    if (shiftKey) {
      const prev = ui.draftPath.length ? ui.draftPath[ui.draftPath.length - 1] : moves.start;
      const d = Math.max(Math.abs(prev[0] - cell[0]), Math.abs(prev[1] - cell[1]));
      if (d === 1 && ui.draftPath.length < moves.max_squares) {
        ui.draftPath.push(cell);
        sfx.stepClick();
        redraw();
      } else {
        showToast("Shift+Click an adjacent square to extend your custom path", "info");
      }
      return;
    }
    if (ui.draftPath.length) {
      const last = ui.draftPath[ui.draftPath.length - 1];
      if (last[0] === cell[0] && last[1] === cell[1]) {
        actions.confirmDraftPath();
        return;
      }
    }
    if (moves.destinations && key in moves.destinations) {
      const cheapest = req.hints?.cheapest_paths?.[key];
      const ans = cheapest
        ? { action: "move", path: cheapest }
        : { action: "move", dest: cell };
      if (ui.dropProneAfterMove) ans.drop_prone = true;
      actions.submit(ans);
    }
  },
});

// --- Render Orchestration ------------------------------------------------------------

function applySnapshot(next) {
  if (snapshot && next.room.room_id === snapshot.room.room_id && next.room.revision < snapshot.room.revision) {
    return;
  }
  snapshot = next;
  ui.hoverPreview = null;
  ui._deckHoverPreview = null;
  ui._boardHoverPreview = null;
  resetDraftsForPrompt(next);
  playEventAudio(next);
  syncAiWatchdog(next);
  redraw();
  if (ui.showCover) {
    refreshCoverOverlay(board.hoverCell);
  }
}

const rosterHandlers = {
  onHoverRoster: (id) => {
    ui.hoveredRosterUnit = id;
    board.setState(snapshot, ui);
  },
  onSeatChange: async (cid, val) => {
    const payload = { combatant_id: cid, player_id: identity.id };
    if (val.startsWith("player:")) {
      const targetPid = val.slice(7);
      payload.controller = "human";
      if (targetPid === identity.id) {
        payload.claim = true;
      } else {
        payload.assign_player_id = targetPid;
      }
    } else if (val === "human_open") {
      payload.controller = "human";
      payload.release = true;
    } else if (val.startsWith("ai:")) {
      payload.controller = "ai";
      const presetId = val.slice(3);
      const found = (catalog?.ai_presets || []).find((p) => p.id === presetId);
      if (found) payload.ai_agent = found.spec;
    }
    try {
      applySnapshot(await api.updateSeat(currentRoomId, payload));
    } catch (err) {
      showToast(err.message);
    }
  },
  onAutoPassToggle: async (cid, checked) => {
    try {
      applySnapshot(
        await api.updateSeat(currentRoomId, {
          combatant_id: cid,
          auto_pass_off_turn: checked,
          player_id: identity.id,
        })
      );
    } catch (err) {
      showToast(err.message);
    }
  },
  onPrecastToggle: async (cid, spellId) => {
    const cur = [...(snapshot?.room?.precast_spells?.[cid] || [])];
    const has = cur.some((e) => e === spellId || e.startsWith(`${spellId}:`));
    const next = has
      ? cur.filter((e) => e !== spellId && !e.startsWith(`${spellId}:`))
      : [...cur, spellId];
    try {
      applySnapshot(
        await api.updateSeat(currentRoomId, {
          combatant_id: cid,
          precast_spells: next,
          player_id: identity.id,
        })
      );
    } catch (err) {
      showToast(err.message);
    }
  },
  onPrecastTarget: async (cid, spellId, targetId) => {
    const cur = [...(snapshot?.room?.precast_spells?.[cid] || [])];
    const entry = targetId && targetId !== cid ? `${spellId}:${targetId}` : spellId;
    const filtered = cur.filter((e) => e !== spellId && !e.startsWith(`${spellId}:`));
    const next = [...filtered, entry];
    try {
      applySnapshot(
        await api.updateSeat(currentRoomId, {
          combatant_id: cid,
          precast_spells: next,
          player_id: identity.id,
        })
      );
    } catch (err) {
      showToast(err.message);
    }
  },
};

function redrawRosterOnly() {
  if (!snapshot) return;
  renderRoster(snapshot, ui, catalog, identity.id, els, rosterHandlers);
}

function redraw() {
  if (!snapshot) return;
  board.setState(snapshot, ui);
  renderTopBar(snapshot, ui, els, (id) => actions.hoverUnit(id), identity.id);
  renderRoster(snapshot, ui, catalog, identity.id, els, rosterHandlers);
  renderCommandDeck(snapshot, ui, els, actions);
  renderCombatLog(snapshot, ui.compactLog, els.combatLog);

  // Overlays
  const phase = snapshot.room.phase;
  els.lobbyOverlay.classList.toggle("hidden", phase !== "lobby");
  els.gameoverOverlay.classList.toggle("hidden", phase !== "over");
  els.arenaAiDelay.value = String(snapshot.room.ai_delay_ms);
  if (phase === "over" && snapshot.result) {
    els.gameoverText.innerHTML = `<strong>Match Complete</strong> — Winner: <strong>${snapshot.result.winner || "Draw"}</strong> (${snapshot.result.reason}, ${snapshot.result.rounds} rounds)`;
  }
}

// --- Routing & Room Lifecycle --------------------------------------------------------

function setActiveView(view) {
  const inRoom = view === "arena" || view === "tabletop";
  els.appNav?.classList.toggle("hidden", inRoom);
  els.homeView.classList.toggle("hidden", view !== "home");
  els.characterView?.classList.toggle("hidden", view !== "characters");
  els.scenarioView?.classList.toggle("hidden", view !== "scenarios");
  els.arenaView.classList.toggle("hidden", view !== "arena");
  els.tabletopView?.classList.toggle("hidden", view !== "tabletop");
  els.appNavTabs?.querySelectorAll("[data-nav]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.nav === view);
  });
}

const tabletopController = new TabletopView(els.tabletopView, {
  onBackHome: () => goHome(true),
  onToast: showToast,
  getIdentity: () => identity,
  onIdentityNameChange: (clean) => {
    identity.name = clean;
    if (els.playerNameInput) els.playerNameInput.value = clean;
    if (els.arenaNameInput) els.arenaNameInput.value = clean;
  },
  getCatalog: () => catalog,
});

function leaveActiveRoom() {
  if (unsubscribeSSE) {
    unsubscribeSSE();
    unsubscribeSSE = null;
  }
  if (activeRoomType === "tabletop") {
    tabletopController.close();
  }
  currentRoomId = null;
  activeRoomType = null;
  snapshot = null;
  ui.coverData = null;
  coverCache.clear();
  hideSheetTooltip();
}

async function openRoom(roomId, pushUrl = true) {
  leaveActiveRoom();
  currentRoomId = roomId;
  lastPromptKey = null;
  lastAudioEventCount = 0;

  if (pushUrl) {
    history.pushState({ roomId }, "", `/room/${encodeURIComponent(roomId)}`);
  }

  try {
    const snap = await api.joinRoom(roomId, identity.id, identity.name);
    const isTabletop = snap.room?.room_type === "tabletop";
    activeRoomType = isTabletop ? "tabletop" : "tactical";
    if (isTabletop) {
      setActiveView("tabletop");
      tabletopController.open(roomId, snap);
      unsubscribeSSE = api.subscribe(
        roomId,
        identity.id,
        (liveSnap) => tabletopController.applySnapshot(liveSnap),
        (status) => {
          if (status === "reconnecting") {
            tabletopController.showToast("Reconnecting to tabletop stream...", "info");
          }
        }
      );
    } else {
      setActiveView("arena");
      applySnapshot(snap);
      unsubscribeSSE = api.subscribe(
        roomId,
        identity.id,
        (liveSnap) => applySnapshot(liveSnap),
        (status) => {
          if (status === "reconnecting") showToast("Reconnecting to room stream...", "info");
        }
      );
    }
  } catch (err) {
    showToast(`Could not open room: ${err.message}`);
    goHome(true);
  }
}

async function goHome(pushUrl = true) {
  leaveActiveRoom();
  if (pushUrl) {
    history.pushState({}, "", "/");
  }
  setActiveView("home");
  try {
    const cat = await api.catalog();
    populateCatalog(cat);
  } catch {
    // keep cached catalog
  }
  await refreshRooms();
}

const characterCreator = new CharacterCreator(els.characterView, {
  onToast: showToast,
  onCatalogChanged: async () => {
    try {
      populateCatalog(await api.catalog());
    } catch {
      // ignore
    }
  },
  onOpenRoom: (roomId) => openRoom(roomId, true),
  onShowTooltip: (targetEl, info, side) => showTooltipForInfo(targetEl, info, side),
  onHideTooltip: hideSheetTooltip,
  getIdentity: () => identity,
});

async function openCharacterCreator(opts = {}, pushUrl = true) {
  leaveActiveRoom();
  if (pushUrl) {
    const url = opts.characterId
      ? `/characters/${encodeURIComponent(opts.characterId)}`
      : "/characters";
    history.pushState({ view: "characters", id: opts.characterId || null }, "", url);
  }
  setActiveView("characters");
  await characterCreator.open(opts);
}

const scenarioCreator = new ScenarioCreator(els.scenarioView, {
  onToast: showToast,
  onCatalogChanged: async () => {
    try {
      populateCatalog(await api.catalog());
    } catch {
      // ignore
    }
  },
  onOpenRoom: (roomId) => openRoom(roomId, true),
  onEditCharacter: (charId) => {
    openCharacterCreator(
      {
        characterId: charId,
        returnBanner: {
          label: "Back to Scenario",
          onReturn: () => openScenarioCreator({}, true),
        },
      },
      true
    );
  },
  getIdentity: () => identity,
});

async function openScenarioCreator(opts = {}, pushUrl = true) {
  leaveActiveRoom();
  if (pushUrl) {
    const url = opts.scenarioId
      ? `/scenarios/${encodeURIComponent(opts.scenarioId)}`
      : "/scenarios";
    history.pushState({ view: "scenarios", id: opts.scenarioId || null }, "", url);
  }
  setActiveView("scenarios");
  await scenarioCreator.open(opts);
}

async function refreshRooms() {
  try {
    const { rooms } = await api.listRooms();
    if (!rooms.length) {
      els.roomsList.innerHTML = `<div class="empty-state">No rooms yet. Create one on the left to start playing!</div>`;
      return;
    }
    els.roomsList.innerHTML = rooms
      .map(
        (r) => `<div class="room-row">
          <div>
            <div class="room-row-title">${r.title} ${
              r.room_type === "tabletop"
                ? `<span class="badge badge-tabletop">TABLETOP</span>`
                : `<span class="badge">${r.phase}</span>`
            }</div>
            <div class="room-row-sub">#${r.room_id} · ${r.scenario} · ${r.ruleset} · R${r.round} · ${r.players}p</div>
          </div>
          <button class="btn btn-sm btn-primary" data-join-room="${r.room_id}">Join</button>
        </div>`
      )
      .join("");
    els.roomsList.querySelectorAll("[data-join-room]").forEach((b) =>
      b.addEventListener("click", () => openRoom(b.dataset.joinRoom))
    );
  } catch (err) {
    els.roomsList.innerHTML = `<div class="empty-state">Error loading rooms: ${err.message}</div>`;
  }
}

function populateCatalog(cat) {
  const prevScenario = els.scenarioSelect.value;
  catalog = cat;
  const customScenarios = cat.custom_scenarios || [];
  const fmtOpt = (s) => {
    const sz = s.map_size ? `${s.map_size[0]}×${s.map_size[1]}` : "all-adj";
    const obj = s.objectives?.length ? ` · ${s.objectives[0].kind}` : "";
    const label = s.source === "custom" ? `${s.name} (${sz}${obj})` : `${s.id} (${sz}${obj})`;
    return `<option value="${s.id}">${label}</option>`;
  };
  if (customScenarios.length) {
    els.scenarioSelect.innerHTML = `
      <optgroup label="Custom Scenarios (${customScenarios.length})">${customScenarios.map(fmtOpt).join("")}</optgroup>
      <optgroup label="Library Scenarios (${cat.scenarios.length})">${cat.scenarios.map(fmtOpt).join("")}</optgroup>
    `;
  } else {
    els.scenarioSelect.innerHTML = cat.scenarios.map(fmtOpt).join("");
  }
  if (prevScenario && [...els.scenarioSelect.options].some((o) => o.value === prevScenario)) {
    els.scenarioSelect.value = prevScenario;
  }
  els.rulesetSelect.innerHTML = cat.rulesets
    .map((r) => {
      const tag = r.baseline ? " (baseline)" : "";
      return `<option value="${r.name}" ${r.baseline ? "selected" : ""}>${r.name}${tag} · ${r.digest.slice(0, 7)}</option>`;
    })
    .join("");
  if (els.aiPresetSelect) {
    els.aiPresetSelect.innerHTML = [
      ...(cat.ai_presets || []).map(
        (p, idx) => `<option value="${p.id}" ${idx === 0 ? "selected" : ""}>${p.label}</option>`
      ),
      `<option value="__scenario__">Scenario Default</option>`,
    ].join("");
  }
  if (!els.specJson.value.trim()) {
    els.specJson.value = JSON.stringify(
      { ...DEFAULT_MATCH_SPEC, ruleset: catalog.baseline_ruleset || DEFAULT_MATCH_SPEC.ruleset },
      null,
      2,
    );
  }
  renderScenarioMeta();
}

function renderScenarioMeta() {
  const all = [...(catalog?.custom_scenarios || []), ...(catalog?.scenarios || [])];
  const sc = all.find((s) => s.id === els.scenarioSelect.value);
  if (!sc) return;
  const teamsTxt = Object.entries(sc.teams || {})
    .map(([t, n]) => `${t}: ${n}`)
    .join(" vs ");
  const chips = [
    sc.source === "custom" ? "Custom Scenario" : "Library Scenario",
    sc.map && sc.map_size ? `Map: ${sc.map} (${sc.map_size[0]}×${sc.map_size[1]})` : "All-adjacent arena",
    `Teams: ${teamsTxt}`,
    `Default seed: ${sc.seed}`,
    ...(sc.objectives?.length ? [`Objective: ${sc.objectives[0].kind} (${sc.objectives[0].team})`] : []),
  ];
  els.scenarioMeta.innerHTML = chips.map((c) => `<span class="meta-chip">${c}</span>`).join("");
}

// --- Top Navigation Wiring -----------------------------------------------------------
els.navBrandHome?.addEventListener("click", () => goHome(true));
els.homeGotoCharacters?.addEventListener("click", () => openCharacterCreator({}, true));
els.homeGotoScenarios?.addEventListener("click", () => openScenarioCreator({}, true));
els.homeCloneScenarioBtn?.addEventListener("click", () => {
  const val = els.scenarioSelect?.value || "";
  if (!val) {
    openScenarioCreator({}, true);
  } else if (val.startsWith("custom:")) {
    openScenarioCreator({ scenarioId: val.slice(7) }, true);
  } else {
    openScenarioCreator({ cloneBuiltin: val }, true);
  }
});
els.overEditScenarioBtn?.addEventListener("click", async () => {
  if (!currentRoomId) return;
  try {
    const remix = await api.getRoomSpec(currentRoomId);
    await openScenarioCreator({ remixSpec: remix }, true);
  } catch (err) {
    showToast(`Could not open scenario in editor: ${err.message}`);
  }
});
els.appNavTabs?.querySelectorAll("[data-nav]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const dest = btn.dataset.nav;
    if (dest === "home") goHome(true);
    else if (dest === "characters") openCharacterCreator({}, true);
    else if (dest === "scenarios") openScenarioCreator({}, true);
  });
});

// --- Event Wiring --------------------------------------------------------------------

els.playerNameInput.value = identity.name;
els.arenaNameInput.value = identity.name;
els.playerNameInput.addEventListener("change", () => {
  identity.name = savePlayerName(els.playerNameInput.value);
  els.playerNameInput.value = identity.name;
  els.arenaNameInput.value = identity.name;
});
els.arenaNameInput.addEventListener("change", async () => {
  identity.name = savePlayerName(els.arenaNameInput.value);
  els.arenaNameInput.value = identity.name;
  els.playerNameInput.value = identity.name;
  if (currentRoomId) {
    try {
      applySnapshot(await api.joinRoom(currentRoomId, identity.id, identity.name));
      showToast(`Callsign updated to ${identity.name}`, "info");
    } catch (err) {
      showToast(err.message);
    }
  }
});

let createMode = "scenario";
let createRoomType = "tactical";

function syncCreateRoomTypeUI() {
  const isTT = createRoomType === "tabletop";
  els.roomTypePicker?.querySelectorAll("[data-room-type]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.roomType === createRoomType);
  });
  els.seedFieldWrap?.classList.toggle("hidden", isTT);
  els.aiPresetFieldWrap?.classList.toggle("hidden", isTT);
  els.aiDelayFieldWrap?.classList.toggle("hidden", isTT);
  if (els.createRoomSubmitBtn) {
    els.createRoomSubmitBtn.textContent = isTT
      ? "Open Tabletop Sandbox"
      : "Create & Enter Room";
  }
}

els.roomTypePicker?.querySelectorAll("[data-room-type]").forEach((btn) => {
  btn.addEventListener("click", () => {
    createRoomType = btn.dataset.roomType || "tactical";
    syncCreateRoomTypeUI();
  });
});
syncCreateRoomTypeUI();

els.createModeTabs.querySelectorAll(".seg-tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    createMode = tab.dataset.mode;
    els.createModeTabs.querySelectorAll(".seg-tab").forEach((t) => t.classList.toggle("active", t === tab));
    els.scenarioModeFields.classList.toggle("hidden", createMode !== "scenario");
    els.specModeFields.classList.toggle("hidden", createMode !== "spec");
  });
});

els.scenarioSelect.addEventListener("change", renderScenarioMeta);
els.refreshRoomsBtn.addEventListener("click", refreshRooms);

els.createRoomForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  els.createError.textContent = "";
  identity.name = savePlayerName(els.playerNameInput.value);
  try {
    let payload;
    if (createMode === "scenario") {
      const selectedId = els.scenarioSelect.value;
      const allSc = [...(catalog?.custom_scenarios || []), ...(catalog?.scenarios || [])];
      const scMeta = allSc.find((s) => s.id === selectedId);
      const defaultTitle = scMeta?.source === "custom" ? scMeta.name : selectedId;
      payload = {
        scenario: selectedId,
        room_type: createRoomType,
        ruleset: els.rulesetSelect.value,
        title: els.roomTitleInput.value.trim() || defaultTitle,
        ai_delay_ms: Number(els.aiDelaySelect.value),
        player_id: identity.id,
        player_name: identity.name,
      };
      if (createRoomType !== "tabletop") {
        if (els.seedInput.value.trim() !== "") {
          payload.seed = Number(els.seedInput.value);
        }
        const aiPresetId = els.aiPresetSelect?.value;
        if (aiPresetId && aiPresetId !== "__scenario__") {
          const found = (catalog?.ai_presets || []).find((p) => p.id === aiPresetId);
          if (found) payload.ai_agent = found.spec;
        }
      }
    } else {
      payload = JSON.parse(els.specJson.value);
      payload.room_type = createRoomType;
      payload.title = els.roomTitleInput.value.trim() || payload.name || "Custom Match";
      payload.ai_delay_ms = Number(els.aiDelaySelect.value);
      payload.player_id = identity.id;
      payload.player_name = identity.name;
    }
    const snap = await api.createRoom(payload);
    await openRoom(snap.room.room_id);
  } catch (err) {
    els.createError.textContent = err.message;
  }
});

els.backHomeBtn.addEventListener("click", () => goHome(true));
els.startBattleBtn.addEventListener("click", () => actions.startBattle());
els.undoBtn.addEventListener("click", () => actions.undo());
els.overUndoBtn.addEventListener("click", () => actions.undo());

els.modeToggleBtn.addEventListener("click", () => {
  ui.mode = ui.mode === "tactical" ? "tabletop" : "tactical";
  localStorage.setItem("tt_ui_mode", ui.mode);
  redraw();
  showToast(
    ui.mode === "tabletop"
      ? "Minimal Assists: manual block inputs, hidden threats, draggable hold chips"
      : "Full Assists: complete previews, threat overlays, and block frontier",
    "info"
  );
});

els.threatsToggleBtn.addEventListener("click", () => actions.toggleThreats());
els.coverToggleBtn?.addEventListener("click", () => actions.toggleCover());

els.inviteBtn.addEventListener("click", async () => {
  const url = `${window.location.origin}${window.location.pathname}`;
  try {
    await navigator.clipboard.writeText(url);
    showToast("Invite link copied to clipboard!", "info");
  } catch {
    showToast(`Share URL: ${url}`, "info");
  }
});

function downloadUrl(url) {
  const a = document.createElement("a");
  a.href = url;
  a.click();
}

els.exportBtn.addEventListener("click", () => {
  if (currentRoomId) downloadUrl(`/api/rooms/${encodeURIComponent(currentRoomId)}/result?format=session`);
});
els.overExportSessionBtn.addEventListener("click", () => {
  if (currentRoomId) downloadUrl(`/api/rooms/${encodeURIComponent(currentRoomId)}/result?format=session`);
});
els.overExportJsonBtn.addEventListener("click", () => {
  if (currentRoomId) downloadUrl(`/api/rooms/${encodeURIComponent(currentRoomId)}/result`);
});

els.rematchBtn.addEventListener("click", async () => {
  if (!snapshot) return;
  try {
    const allSc = [...(catalog?.custom_scenarios || []), ...(catalog?.scenarios || [])];
    const sc = allSc.find((s) => s.name === snapshot.room.scenario);
    const payload = sc
      ? {
          scenario: sc.id,
          ruleset: snapshot.room.ruleset,
          seed: Math.floor(Math.random() * 1_000_000) + 1,
          title: snapshot.room.title,
          ai_delay_ms: snapshot.room.ai_delay_ms,
          player_id: identity.id,
          player_name: identity.name,
          ...(snapshot.room.precast_spells
            ? { precast_overrides: snapshot.room.precast_spells }
            : {}),
        }
      : {
          scenario: catalog?.scenarios[0]?.id || "party_3v3",
          seed: Math.floor(Math.random() * 1_000_000) + 1,
          player_id: identity.id,
          player_name: identity.name,
          ...(snapshot.room.precast_spells
            ? { precast_overrides: snapshot.room.precast_spells }
            : {}),
        };
    const next = await api.createRoom(payload);
    await openRoom(next.room.room_id);
  } catch (err) {
    showToast(err.message);
  }
});

els.arenaAiDelay.addEventListener("change", async () => {
  if (!currentRoomId) return;
  try {
    applySnapshot(
      await api.updateSettings(currentRoomId, identity.id, {
        ai_delay_ms: Number(els.arenaAiDelay.value),
      })
    );
  } catch (err) {
    showToast(err.message);
  }
});

els.muteBtn.textContent = sfx.muted ? "🔇" : "🔊";
els.muteBtn.addEventListener("click", () => {
  const m = sfx.toggleMute();
  els.muteBtn.textContent = m ? "🔇" : "🔊";
});

els.helpBtn.addEventListener("click", () => actions.toggleHelp());
els.closeHelpBtn.addEventListener("click", () => actions.toggleHelp(false));
els.helpModal.addEventListener("click", (e) => {
  if (e.target === els.helpModal) actions.toggleHelp(false);
});

function escapeTip(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function hideSheetTooltip() {
  els.sheetTooltip.classList.add("hidden");
}

function showTooltipForInfo(targetEl, info, anchorSide = "right") {
  if (!info) {
    hideSheetTooltip();
    return;
  }
  const linesHtml = (info.lines || []).map((l) => `<li>${escapeTip(l)}</li>`).join("");
  const potList = info.potential || [];
  const potHtml = potList.length
    ? `<div class="sheet-tip-section sheet-tip-section-pot">Potential / Situational</div>
       <ul class="sheet-tip-lines sheet-tip-potential">${potList.map((l) => `<li>${escapeTip(l)}</li>`).join("")}</ul>`
    : "";
  const curLabel = potList.length ? `<div class="sheet-tip-section">Current</div>` : "";
  els.sheetTooltip.innerHTML = `
    <div class="sheet-tip-title">${escapeTip(info.title)}</div>
    ${info.summary ? `<div class="sheet-tip-summary">${escapeTip(info.summary)}</div>` : ""}
    ${curLabel}
    ${linesHtml ? `<ul class="sheet-tip-lines">${linesHtml}</ul>` : ""}
    ${potHtml}
  `;
  els.sheetTooltip.classList.remove("hidden");

  const rect = targetEl.getBoundingClientRect();
  const tipRect = els.sheetTooltip.getBoundingClientRect();
  let left;
  let top;
  if (anchorSide === "below") {
    left = Math.max(
      10,
      Math.min(window.innerWidth - tipRect.width - 10, rect.left + rect.width / 2 - tipRect.width / 2)
    );
    const belowTop = rect.bottom + 8;
    if (belowTop + tipRect.height <= window.innerHeight - 10) {
      top = belowTop;
    } else {
      top = Math.max(10, rect.top - tipRect.height - 8);
    }
  } else {
    if (anchorSide === "left") {
      left = Math.max(10, rect.left - tipRect.width - 12);
    } else {
      const sidebarRect = els.rosterList?.getBoundingClientRect();
      const baseRight = sidebarRect && sidebarRect.width > 0 ? sidebarRect.right : rect.right;
      left = Math.min(window.innerWidth - tipRect.width - 10, baseRight + 10);
    }
    top = Math.max(10, Math.min(window.innerHeight - tipRect.height - 10, rect.top - 4));
  }
  els.sheetTooltip.style.left = `${left}px`;
  els.sheetTooltip.style.top = `${top}px`;
}

function showSheetTooltip(targetEl) {
  if (!snapshot) return;
  const uid = targetEl.dataset.tipUnit;
  const key = targetEl.dataset.tipKey;
  const unit = (snapshot.combatants || []).find((u) => u.id === uid);
  showTooltipForInfo(targetEl, unit?.explanations?.[key], "right");
}

els.rosterList.addEventListener("mousemove", (e) => {
  const target = e.target.closest?.("[data-tip-key]");
  if (target) showSheetTooltip(target);
  else hideSheetTooltip();
});
els.rosterList.addEventListener("mouseleave", hideSheetTooltip);
els.rosterList.addEventListener("scroll", hideSheetTooltip);

els.logCompactToggle.addEventListener("change", () => {
  ui.compactLog = els.logCompactToggle.checked;
  if (snapshot) renderCombatLog(snapshot, ui.compactLog, els.combatLog);
});

bindHotkeys(
  () => ({
    inArena: currentRoomId !== null && activeRoomType === "tactical",
    snap: snapshot,
    ui,
    helpOpen: ui.helpOpen,
  }),
  actions
);

async function routeFromPath(pushUrl = false) {
  const path = window.location.pathname;
  const roomMatch = path.match(/^\/room\/([^/]+)/);
  if (roomMatch) {
    await openRoom(decodeURIComponent(roomMatch[1]), pushUrl);
    return;
  }
  const charMatch = path.match(/^\/characters(?:\/([^/]+))?\/?$/);
  if (charMatch) {
    await openCharacterCreator(
      { characterId: charMatch[1] ? decodeURIComponent(charMatch[1]) : null },
      pushUrl
    );
    return;
  }
  const scenMatch = path.match(/^\/scenarios(?:\/([^/]+))?\/?$/);
  if (scenMatch) {
    await openScenarioCreator(
      { scenarioId: scenMatch[1] ? decodeURIComponent(scenMatch[1]) : null },
      pushUrl
    );
    return;
  }
  await goHome(pushUrl);
}

window.addEventListener("popstate", () => {
  routeFromPath(false);
});

// --- Bootstrap -----------------------------------------------------------------------

async function boot() {
  try {
    const cat = await api.catalog();
    populateCatalog(cat);
  } catch (err) {
    showToast(`Failed to load catalog: ${err.message}`);
  }
  await routeFromPath(false);
}

boot();
