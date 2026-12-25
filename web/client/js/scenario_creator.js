// Scenario Creator studio: interactive canvas map editor, unit placement,
// O1 objectives & zone painter, live `sim/` validation & cover/range overlays,
// JSON/TOML/ZIP import & export, and 1-click Save & Launch Room.

import { api } from "./api.js";
import { MapEditor } from "./map_editor.js";

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
  }[c]));
}

function deepClone(obj) {
  return JSON.parse(JSON.stringify(obj));
}

function defaultMapText(w = 12, h = 8) {
  const rows = [];
  for (let y = 0; y < h; y++) {
    let row = "";
    for (let x = 0; x < w; x++) {
      if (y === 0 || y === h - 1 || x === 0 || x === w - 1) row += "#";
      else if ((x === 5 || x === 6) && (y === 3 || y === 4)) row += "=";
      else row += ".";
    }
    rows.push(row);
  }
  return rows.join("\n");
}

function defaultScenarioDraft(ruleset = "v0.14.0") {
  return {
    id: null,
    name: "New Skirmish",
    notes: "",
    spec: {
      name: "New Skirmish",
      ruleset,
      round_cap: 30,
      seed: 1,
      arena: "map",
      map_name: "custom_arena",
      map_text: defaultMapText(12, 8),
      combatants: [
        {
          id: "hero",
          team: "party",
          build: "l1_sample",
          loadout: "",
          spawn: [2, 3],
          default_controller: "human",
          agent: { kind: "tactical", commit: "chipkill", target: "smart", holds: "smart", dash: "proactive", prone: "smart", abilities: "use" },
        },
        {
          id: "foe",
          team: "foes",
          build: "l1_sample",
          loadout: "",
          spawn: [9, 3],
          default_controller: "ai",
          agent: { kind: "tactical", commit: "chipkill", target: "smart", holds: "smart", dash: "proactive", prone: "smart", abilities: "use" },
        },
      ],
      zones: [],
      objectives: [],
    },
  };
}

function parseRows(mapText) {
  return String(mapText || "")
    .split("\n")
    .map((r) => r.trimEnd())
    .filter((r) => r.length > 0 && !r.startsWith(";"));
}

function isWalkableInText(mapText, x, y) {
  const rows = parseRows(mapText);
  const ch = rows[y]?.[x];
  return ch === "." || ch === ">";
}

function firstFreeWalkable(mapText, combatants) {
  const rows = parseRows(mapText);
  const occ = new Set(
    (combatants || [])
      .filter((c) => Array.isArray(c.spawn))
      .map((c) => `${c.spawn[0]},${c.spawn[1]}`)
  );
  for (let y = 0; y < rows.length; y++) {
    for (let x = 0; x < rows[y].length; x++) {
      const ch = rows[y][x];
      if ((ch === "." || ch === ">") && !occ.has(`${x},${y}`)) return [x, y];
    }
  }
  return null;
}

export class ScenarioCreator {
  constructor(rootEl, opts = {}) {
    this.root = rootEl;
    this.onToast = opts.onToast || (() => {});
    this.onCatalogChanged = opts.onCatalogChanged || (async () => {});
    this.onOpenRoom = opts.onOpenRoom || (async () => {});
    this.onEditCharacter = opts.onEditCharacter || (async () => {});
    this.getIdentity = opts.getIdentity || (() => ({ id: "p1", name: "Player" }));

    this.schema = null;
    this.catalog = null;
    this.scenarios = [];
    this.draft = defaultScenarioDraft();
    this.dirty = false;

    this.selectedUnitId = "hero";
    this.tool = "unit"; // unit | . | # | = | o | > | zone
    this.showCover = false;
    this.showRange = true;
    this.coverData = null;
    this.coverCache = new Map();
    this.coverSeq = 0;

    this.preview = null;
    this.previewSeq = 0;
    this.previewTimer = null;

    this.undoStack = [];
    this.redoStack = [];
    this._strokeSnapshot = null;

    this.search = "";
    this.importOpen = false;
    this.editor = null;
    this._mounted = false;
  }

  async open(opts = {}) {
    const cat = await api.catalog();
    this.catalog = cat;
    const rs = this.draft.spec.ruleset || cat.baseline_ruleset || "v0.14.0";
    if (!this.schema || this.schema.ruleset !== rs) {
      this.schema = await api.builderSchema(rs);
    }
    const { scenarios } = await api.listScenarios();
    this.scenarios = scenarios || [];

    if (opts.scenarioId) {
      await this.loadCustom(opts.scenarioId);
    } else if (opts.cloneBuiltin) {
      await this.cloneBuiltin(opts.cloneBuiltin);
    } else if (opts.remixSpec) {
      this.loadRemix(opts.remixSpec);
    } else if (!this._mounted) {
      this.draft = defaultScenarioDraft(cat.baseline_ruleset || "v0.14.0");
      this.dirty = false;
      this.selectedUnitId = this.draft.spec.combatants[0]?.id || null;
    }

    this._mounted = true;
    this._renderShell();
    this._mountCanvas();
    this._renderAll();
    this.schedulePreview(0);
  }

  async refreshList() {
    const [{ scenarios }, cat] = await Promise.all([api.listScenarios(), api.catalog()]);
    this.scenarios = scenarios || [];
    this.catalog = cat;
    this._renderLibrary();
  }

  async loadCustom(id) {
    try {
      const rec = await api.getScenario(id);
      this.draft = {
        id: rec.id,
        name: rec.name || rec.id,
        notes: rec.notes || "",
        spec: deepClone(rec.spec),
      };
      this._normalizeDraft();
      this.dirty = false;
      this.undoStack = [];
      this.redoStack = [];
      this.coverCache.clear();
      this.coverData = null;
      if (this._mounted) {
        this._renderAll();
        this._syncCanvas(true);
        this.schedulePreview(0);
      }
    } catch (err) {
      this.onToast(`Could not load scenario: ${err.message}`);
    }
  }

  async cloneBuiltin(id) {
    try {
      const rec = await api.getBuiltinScenario(id);
      this.draft = {
        id: null,
        name: rec.name || `${id} (Copy)`,
        notes: `Cloned from built-in scenario '${id}'`,
        spec: deepClone(rec.spec),
      };
      this._normalizeDraft();
      this.dirty = true;
      this.undoStack = [];
      this.redoStack = [];
      this.coverCache.clear();
      this.coverData = null;
      if (this._mounted) {
        this._renderAll();
        this._syncCanvas(true);
        this.schedulePreview(0);
      }
      this.onToast(`Cloned '${id}' into Scenario Creator`, "info");
    } catch (err) {
      this.onToast(`Could not clone scenario: ${err.message}`);
    }
  }

  loadRemix(remixObj) {
    this.draft = {
      id: null,
      name: remixObj.name || remixObj.spec?.name || "Remixed Scenario",
      notes: remixObj.notes || "",
      spec: deepClone(remixObj.spec),
    };
    this._normalizeDraft();
    this.dirty = true;
    this.undoStack = [];
    this.redoStack = [];
    this.coverCache.clear();
    this.coverData = null;
    if (this._mounted) {
      this._renderAll();
      this._syncCanvas(true);
      this.schedulePreview(0);
    }
  }

  _normalizeDraft() {
    const s = this.draft.spec;
    s.ruleset = s.ruleset || this.catalog?.baseline_ruleset || "v0.14.0";
    s.round_cap = Number(s.round_cap || 30);
    s.seed = Number(s.seed ?? 1);
    s.arena = s.arena || (s.map_text || s.map ? "map" : "all_adjacent");
    if (s.arena === "map" && !s.map_text) {
      s.map_text = defaultMapText(12, 8);
    }
    s.combatants = Array.isArray(s.combatants) ? s.combatants : [];
    s.zones = Array.isArray(s.zones) ? s.zones : [];
    s.objectives = Array.isArray(s.objectives) ? s.objectives : [];
    this.selectedUnitId = s.combatants[0]?.id || null;
  }

  startNew() {
    this.draft = defaultScenarioDraft(this.catalog?.baseline_ruleset || "v0.14.0");
    this.dirty = false;
    this.selectedUnitId = this.draft.spec.combatants[0]?.id || null;
    this.undoStack = [];
    this.redoStack = [];
    this.coverCache.clear();
    this.coverData = null;
    this._renderAll();
    this._syncCanvas(true);
    this.schedulePreview(0);
  }

  // --- Undo / Redo -------------------------------------------------------------------

  _snapshotState() {
    return {
      map_text: this.draft.spec.map_text || "",
      combatants: deepClone(this.draft.spec.combatants || []),
      zones: deepClone(this.draft.spec.zones || []),
    };
  }

  _pushUndo(snap = null) {
    this.undoStack.push(snap || this._snapshotState());
    if (this.undoStack.length > 50) this.undoStack.shift();
    this.redoStack = [];
  }

  undo() {
    if (!this.undoStack.length) return;
    this.redoStack.push(this._snapshotState());
    const prev = this.undoStack.pop();
    this.draft.spec.map_text = prev.map_text;
    this.draft.spec.combatants = prev.combatants;
    this.draft.spec.zones = prev.zones;
    this.coverCache.clear();
    this.dirty = true;
    this._renderToolbar();
    this._renderInspector();
    this._syncCanvas(false);
    this.schedulePreview(60);
  }

  redo() {
    if (!this.redoStack.length) return;
    this.undoStack.push(this._snapshotState());
    const next = this.redoStack.pop();
    this.draft.spec.map_text = next.map_text;
    this.draft.spec.combatants = next.combatants;
    this.draft.spec.zones = next.zones;
    this.coverCache.clear();
    this.dirty = true;
    this._renderToolbar();
    this._renderInspector();
    this._syncCanvas(false);
    this.schedulePreview(60);
  }

  // --- Map Mutations -----------------------------------------------------------------

  paintTerrainCells(cells, ch) {
    const rows = parseRows(this.draft.spec.map_text).map((r) => r.split(""));
    let changed = false;
    for (const [x, y] of cells) {
      if (y < 0 || y >= rows.length || x < 0 || x >= rows[y].length) continue;
      if (rows[y][x] !== ch) {
        rows[y][x] = ch;
        changed = true;
      }
    }
    if (!changed) return;
    this.draft.spec.map_text = rows.map((r) => r.join("")).join("\n");
    // Remove zone cells that became non-walkable
    if (ch !== "." && ch !== ">") {
      for (const z of this.draft.spec.zones || []) {
        z.cells = (z.cells || []).filter(([zx, zy]) => isWalkableInText(this.draft.spec.map_text, zx, zy));
      }
    }
    this.coverCache.clear();
    this.dirty = true;
    this._syncCanvas(false);
    this.schedulePreview(120);
  }

  paintZoneCells(cells, add) {
    const s = this.draft.spec;
    if (!s.zones.length) {
      s.zones.push({ id: "objective_zone", cells: [] });
    }
    const z = s.zones[0];
    const set = new Set((z.cells || []).map(([x, y]) => `${x},${y}`));
    for (const [x, y] of cells) {
      if (!isWalkableInText(s.map_text, x, y)) continue;
      const k = `${x},${y}`;
      if (add) set.add(k);
      else set.delete(k);
    }
    z.cells = [...set].map((k) => k.split(",").map(Number));
    this.dirty = true;
    this._syncCanvas(false);
    this._renderInspector();
    this.schedulePreview(120);
  }

  resizeMap(newW, newH) {
    const w = Math.max(4, Math.min(40, Math.floor(Number(newW) || 12)));
    const h = Math.max(4, Math.min(40, Math.floor(Number(newH) || 8)));
    this._pushUndo();
    const oldRows = parseRows(this.draft.spec.map_text);
    const next = [];
    for (let y = 0; y < h; y++) {
      let row = "";
      for (let x = 0; x < w; x++) {
        row += oldRows[y]?.[x] || ".";
      }
      next.push(row);
    }
    this.draft.spec.map_text = next.join("\n");
    for (const c of this.draft.spec.combatants) {
      if (Array.isArray(c.spawn)) {
        const [cx, cy] = c.spawn;
        if (cx >= w || cy >= h || !isWalkableInText(this.draft.spec.map_text, cx, cy)) {
          c.spawn = firstFreeWalkable(this.draft.spec.map_text, this.draft.spec.combatants.filter((u) => u !== c));
        }
      }
    }
    for (const z of this.draft.spec.zones) {
      z.cells = (z.cells || []).filter(([zx, zy]) => zx < w && zy < h && isWalkableInText(this.draft.spec.map_text, zx, zy));
    }
    this.coverCache.clear();
    this.coverData = null;
    this.dirty = true;
    this._renderToolbar();
    this._renderInspector();
    this._syncCanvas(true);
    this.schedulePreview(80);
  }

  fillBorderWalls() {
    this._pushUndo();
    const rows = parseRows(this.draft.spec.map_text).map((r) => r.split(""));
    const h = rows.length;
    const w = rows[0]?.length || 0;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        if (y === 0 || y === h - 1 || x === 0 || x === w - 1) rows[y][x] = "#";
      }
    }
    this.draft.spec.map_text = rows.map((r) => r.join("")).join("\n");
    this.coverCache.clear();
    this.dirty = true;
    this._syncCanvas(false);
    this.schedulePreview(80);
  }

  clearMapFloor() {
    this._pushUndo();
    const rows = parseRows(this.draft.spec.map_text);
    const h = rows.length || 8;
    const w = rows[0]?.length || 12;
    this.draft.spec.map_text = Array.from({ length: h }, () => ".".repeat(w)).join("\n");
    this.coverCache.clear();
    this.dirty = true;
    this._syncCanvas(false);
    this.schedulePreview(80);
  }

  loadMapTemplate(mapId) {
    const found = (this.schema?.maps || []).find((m) => m.id === mapId);
    if (!found) return;
    this._pushUndo();
    this.draft.spec.map_name = found.id;
    this.draft.spec.map_text = found.map_text;
    // Place combatants onto the template's spawns or nearest walkable floor
    const spawnPool = Object.values(found.spawns || {}).flat();
    let poolIdx = 0;
    const placed = [];
    for (const c of this.draft.spec.combatants) {
      if (Array.isArray(c.spawn) && isWalkableInText(found.map_text, c.spawn[0], c.spawn[1]) && !placed.some((p) => p[0] === c.spawn[0] && p[1] === c.spawn[1])) {
        placed.push(c.spawn);
        continue;
      }
      let nextPos = null;
      while (poolIdx < spawnPool.length) {
        const cand = spawnPool[poolIdx++];
        if (!placed.some((p) => p[0] === cand[0] && p[1] === cand[1])) {
          nextPos = [...cand];
          break;
        }
      }
      if (!nextPos) {
        nextPos = firstFreeWalkable(found.map_text, placed.map((p) => ({ spawn: p })));
      }
      c.spawn = nextPos;
      if (nextPos) placed.push(nextPos);
    }
    this.draft.spec.zones = [];
    this.coverCache.clear();
    this.coverData = null;
    this.dirty = true;
    this._renderToolbar();
    this._renderInspector();
    this._syncCanvas(true);
    this.schedulePreview(80);
    this.onToast(`Loaded map template '${mapId}'`, "info");
  }

  // --- Preview & Cover ---------------------------------------------------------------

  markDirty() {
    this.dirty = true;
    this.schedulePreview(110);
  }

  schedulePreview(delayMs = 110) {
    clearTimeout(this.previewTimer);
    this.previewTimer = setTimeout(() => this._fetchPreview(), delayMs);
  }

  async _fetchPreview() {
    const seq = ++this.previewSeq;
    try {
      const res = await api.previewScenario({ spec: this.draft.spec });
      if (seq !== this.previewSeq) return;
      this.preview = res;
      this._renderValidationBar();
      this._renderInspector();
      this._syncCanvas(false);
    } catch (err) {
      if (seq !== this.previewSeq) return;
      this.preview = { valid: false, errors: [err.message], warnings: [], combatants: [] };
      this._renderValidationBar();
    }
  }

  async refreshCoverAt(cell) {
    if (!this.showCover || this.draft.spec.arena !== "map") return;
    if (!cell || !isWalkableInText(this.draft.spec.map_text, cell[0], cell[1])) return;
    const combs = (this.draft.spec.combatants || [])
      .filter((c) => Array.isArray(c.spawn))
      .map((c) => c.spawn);
    const key = `${this.draft.spec.ruleset}:${cell[0]},${cell[1]}:${JSON.stringify(combs)}`;
    if (this.coverCache.has(key)) {
      this.coverData = this.coverCache.get(key);
      this._syncCanvas(false);
      return;
    }
    const seq = ++this.coverSeq;
    try {
      const data = await api.previewCover({
        map_text: this.draft.spec.map_text,
        ruleset: this.draft.spec.ruleset,
        x: cell[0],
        y: cell[1],
        combatants: combs,
      });
      if (this.coverCache.size > 300) this.coverCache.clear();
      this.coverCache.set(key, data);
      if (seq === this.coverSeq && this.showCover) {
        this.coverData = data;
        this._syncCanvas(false);
      }
    } catch {
      // ignore non-walkable hover
    }
  }

  // --- Save / Export / Launch --------------------------------------------------------

  async saveScenario({ saveAsCopy = false } = {}) {
    try {
      const name = (this.draft.name || "").trim() || "Custom Scenario";
      this.draft.name = name;
      this.draft.spec.name = name;
      const payload = {
        name,
        notes: this.draft.notes || "",
        spec: this.draft.spec,
      };
      let saved;
      if (this.draft.id && !saveAsCopy) {
        saved = await api.updateScenario(this.draft.id, payload);
      } else {
        if (saveAsCopy) {
          payload.name = `${name} Copy`;
          payload.spec = { ...deepClone(this.draft.spec), name: payload.name };
        }
        saved = await api.createScenario(payload);
      }
      this.draft.id = saved.id;
      this.draft.name = saved.name;
      this.draft.spec.name = saved.name;
      this.dirty = false;
      await this.refreshList();
      await this.onCatalogChanged();
      this._renderSettings();
      this._renderValidationBar();
      this.onToast(`Saved scenario '${saved.name}'`, "info");
      return saved;
    } catch (err) {
      this.onToast(`Save failed: ${err.message}`);
      return null;
    }
  }

  async deleteCurrent() {
    if (!this.draft.id) return;
    const id = this.draft.id;
    const name = this.draft.name;
    try {
      await api.deleteScenario(id);
      this.draft.id = null;
      this.dirty = true;
      await this.refreshList();
      await this.onCatalogChanged();
      this._renderSettings();
      this._renderValidationBar();
      this.onToast(`Deleted scenario '${name}'`, "info");
    } catch (err) {
      this.onToast(`Delete failed: ${err.message}`);
    }
  }

  exportDraft(format = "json") {
    if (this.draft.id && !this.dirty) {
      const a = document.createElement("a");
      a.href = api.scenarioExportUrl(this.draft.id, format);
      a.click();
      return;
    }
    if (format !== "json") {
      this.onToast("Save the scenario first to export TOML or CLI ZIP bundle", "info");
      return;
    }
    const env = {
      format: "ttriangularpg.scenario.v1",
      id: this.draft.id || "draft_scenario",
      name: this.draft.name || "Draft Scenario",
      notes: this.draft.notes || "",
      spec: this.draft.spec,
    };
    const blob = new Blob([JSON.stringify(env, null, 2) + "\n"], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(this.draft.id || "scenario").replace(/[^a-z0-9_-]/gi, "_")}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async saveAndLaunch(roomType = "tactical") {
    const saved = await this.saveScenario();
    const identity = this.getIdentity();
    try {
      const roomPayload = saved
        ? {
            scenario: `custom:${saved.id}`,
            room_type: roomType,
            title: saved.name,
            ai_delay_ms: 450,
            player_id: identity.id,
            player_name: identity.name,
          }
        : {
            ...deepClone(this.draft.spec),
            room_type: roomType,
            title: this.draft.name || "Custom Scenario",
            ai_delay_ms: 450,
            player_id: identity.id,
            player_name: identity.name,
          };
      const snap = await api.createRoom(roomPayload);
      await this.onOpenRoom(snap.room.room_id);
    } catch (err) {
      this.onToast(`Launch failed: ${err.message}`);
    }
  }

  // --- Shell & Canvas ----------------------------------------------------------------

  _renderShell() {
    this.root.innerHTML = `
      <div class="scenario-shell">
        <aside class="creator-sidebar" id="sc-left">
          <div id="sc-library" class="sc-lib-panel"></div>
          <div id="sc-settings" class="sc-settings-panel"></div>
        </aside>
        <main class="sc-center">
          <div class="sc-toolbar" id="sc-toolbar"></div>
          <div class="sc-stage" id="sc-stage">
            <canvas id="sc-map-canvas"></canvas>
            <div id="sc-map-tooltip" class="canvas-tooltip hidden"></div>
            <div id="sc-alladj-overlay" class="sc-alladj-box hidden">
              <h3>All-Adjacent Arena</h3>
              <p>No grid map — all combatants start adjacent in melee reach. Switch Arena Type to <strong>Grid Map</strong> on the left to paint walls, cover, exits, and zones.</p>
            </div>
          </div>
          <div class="sc-bottom-bar" id="sc-bottom-bar"></div>
        </main>
        <aside class="sc-right" id="sc-inspector"></aside>
      </div>
      <div id="sc-import-modal" class="modal hidden"></div>
    `;
  }

  _mountCanvas() {
    if (this.editor) {
      this.editor.destroy();
      this.editor = null;
    }
    const canvas = this.root.querySelector("#sc-map-canvas");
    const tip = this.root.querySelector("#sc-map-tooltip");
    if (!canvas) return;
    this.editor = new MapEditor(canvas, tip, {
      onBeginStroke: () => {
        this._strokeSnapshot = this._snapshotState();
      },
      onEndStroke: () => {
        if (this._strokeSnapshot) {
          this._pushUndo(this._strokeSnapshot);
          this._strokeSnapshot = null;
          this._renderToolbar();
        }
      },
      onPaintTerrainCells: (cells, ch) => this.paintTerrainCells(cells, ch),
      onPaintZoneCells: (cells, add) => this.paintZoneCells(cells, add),
      onSelectUnit: (uid) => {
        this.selectedUnitId = uid;
        this._syncCanvas(false);
        this._renderInspector();
      },
      onMoveUnit: (uid, cell) => {
        const u = this.draft.spec.combatants.find((c) => c.id === uid);
        if (!u) return;
        this._pushUndo();
        u.spawn = cell ? [cell[0], cell[1]] : null;
        this.coverCache.clear();
        this.dirty = true;
        this._syncCanvas(false);
        this._renderToolbar();
        this._renderInspector();
        this.schedulePreview(80);
      },
      onHoverCell: (cell) => {
        if (this.showCover && cell) this.refreshCoverAt(cell);
      },
    });
    this._syncCanvas(true);
  }

  _syncCanvas(refit = false) {
    const isMap = this.draft.spec.arena === "map";
    const overlay = this.root.querySelector("#sc-alladj-overlay");
    if (overlay) overlay.classList.toggle("hidden", isMap);
    if (!this.editor) return;
    const cardsById = new Map((this.preview?.combatants || []).map((c) => [c.id, c]));
    const enriched = (this.draft.spec.combatants || []).map((c) => {
      const card = cardsById.get(c.id);
      return {
        ...c,
        weapon: card?.weapon || null,
        weapon_ranged: Boolean(card?.weapon_ranged),
        weapon_band_width: card?.weapon_band_width || 0,
        weapon_ranges: card?.weapon_ranges || [],
        thrown_weapon: card?.thrown_weapon || null,
        thrown_band_width: card?.thrown_band_width || 0,
      };
    });
    const zoneCells = this.draft.spec.zones?.[0]?.cells || [];
    this.editor.setState({
      mapText: isMap ? this.draft.spec.map_text : "",
      combatants: enriched,
      zoneCells,
      selectedUnitId: this.selectedUnitId,
      tool: this.tool,
      showCover: this.showCover,
      coverData: this.coverData,
      showRange: this.showRange,
      refit,
    });
  }

  _renderAll() {
    this._renderLibrary();
    this._renderSettings();
    this._renderToolbar();
    this._renderValidationBar();
    this._renderInspector();
    this._renderImportModal();
  }

  _renderLibrary() {
    const el = this.root.querySelector("#sc-library");
    if (!el) return;
    const q = this.search.trim().toLowerCase();
    const customList = this.scenarios.filter(
      (s) => !q || s.name.toLowerCase().includes(q) || s.id.toLowerCase().includes(q)
    );
    const builtinList = (this.catalog?.scenarios || []).filter(
      (s) => !q || s.id.toLowerCase().includes(q) || s.name.toLowerCase().includes(q)
    );

    const customHtml = customList.length
      ? customList
          .map((s) => {
            const active = this.draft.id === s.id ? "active" : "";
            const nUnits = s.spec?.combatants?.length || 0;
            return `<div class="lib-item ${active}" data-sc-load="${esc(s.id)}">
              <div class="lib-item-main">
                <div class="lib-item-title">${esc(s.name)}</div>
                <div class="lib-item-sub">${nUnits} units · ${esc(s.spec?.ruleset || "v0.14.0")}</div>
              </div>
              <button class="btn-icon" data-sc-del-id="${esc(s.id)}" title="Delete scenario">✕</button>
            </div>`;
          })
          .join("")
      : `<div class="lib-empty">No saved scenarios yet. Paint a map or clone a library scenario.</div>`;

    const builtinHtml = builtinList
      .map(
        (s) => `<div class="lib-item lib-item-builtin" data-sc-clone="${esc(s.id)}">
          <div class="lib-item-main">
            <div class="lib-item-title">${esc(s.id)}</div>
            <div class="lib-item-sub">${s.map_size ? `${s.map_size[0]}×${s.map_size[1]}` : "all-adj"} · clone</div>
          </div>
          <span class="badge">Clone</span>
        </div>`
      )
      .join("");

    el.innerHTML = `
      <div class="lib-head">
        <h3>Scenarios</h3>
        <div class="lib-head-btns">
          <button type="button" class="btn btn-sm btn-primary" id="sc-new-btn">+ New</button>
          <button type="button" class="btn btn-sm btn-ghost" id="sc-import-btn">Import</button>
        </div>
      </div>
      <input class="lib-search" id="sc-search" type="text" placeholder="Filter scenarios..." value="${esc(this.search)}" />
      <div class="lib-scroll sc-lib-scroll">
        <div class="lib-section-label">Saved Custom (${customList.length})</div>
        <div class="lib-list">${customHtml}</div>
        <div class="lib-section-label">Clone Built-in (${builtinList.length})</div>
        <div class="lib-list">${builtinHtml}</div>
      </div>
    `;

    el.querySelector("#sc-new-btn")?.addEventListener("click", () => this.startNew());
    el.querySelector("#sc-import-btn")?.addEventListener("click", () => {
      this.importOpen = true;
      this._renderImportModal();
    });
    const searchEl = el.querySelector("#sc-search");
    searchEl?.addEventListener("input", () => {
      this.search = searchEl.value;
      const caret = searchEl.selectionStart;
      this._renderLibrary();
      const again = this.root.querySelector("#sc-search");
      if (again) {
        again.focus();
        again.setSelectionRange(caret, caret);
      }
    });
    el.querySelectorAll("[data-sc-load]").forEach((row) =>
      row.addEventListener("click", (e) => {
        if (e.target.closest("[data-sc-del-id]")) return;
        this.loadCustom(row.dataset.scLoad);
      })
    );
    el.querySelectorAll("[data-sc-del-id]").forEach((btn) =>
      btn.addEventListener("click", async (e) => {
        e.stopPropagation();
        const sid = btn.dataset.scDelId;
        try {
          await api.deleteScenario(sid);
          if (this.draft.id === sid) {
            this.draft.id = null;
            this.dirty = true;
          }
          await this.refreshList();
          await this.onCatalogChanged();
          this._renderValidationBar();
          this.onToast(`Deleted scenario '${sid}'`, "info");
        } catch (err) {
          this.onToast(`Delete failed: ${err.message}`);
        }
      })
    );
    el.querySelectorAll("[data-sc-clone]").forEach((row) =>
      row.addEventListener("click", () => this.cloneBuiltin(row.dataset.scClone))
    );
  }

  _renderSettings() {
    const el = this.root.querySelector("#sc-settings");
    if (!el) return;
    const s = this.draft.spec;
    const rulesets = this.schema?.rulesets || this.catalog?.rulesets || [];
    const rsOpts = rulesets
      .map(
        (r) =>
          `<option value="${esc(r.name)}" ${r.name === s.ruleset ? "selected" : ""}>${esc(r.name)}${r.baseline ? " (baseline)" : ""}</option>`
      )
      .join("");

    el.innerHTML = `
      <div class="lib-section-label">Scenario Settings</div>
      <div class="form-stack sc-settings-stack">
        <div class="field">
          <label for="sc-name">Title</label>
          <input id="sc-name" type="text" maxlength="48" value="${esc(this.draft.name)}" />
        </div>
        <div class="field">
          <label for="sc-ruleset">RuleSet</label>
          <select id="sc-ruleset">${rsOpts}</select>
        </div>
        <div class="sc-two-col">
          <div class="field">
            <label for="sc-arena">Arena</label>
            <select id="sc-arena">
              <option value="map" ${s.arena === "map" ? "selected" : ""}>Grid Map</option>
              <option value="all_adjacent" ${s.arena === "all_adjacent" ? "selected" : ""}>All-Adjacent</option>
            </select>
          </div>
          <div class="field">
            <label for="sc-rounds">Rounds</label>
            <input id="sc-rounds" type="number" min="1" max="200" value="${s.round_cap}" />
          </div>
        </div>
        <div class="field">
          <label for="sc-seed">Default Seed</label>
          <input id="sc-seed" type="number" value="${s.seed}" />
        </div>
      </div>
    `;

    el.querySelector("#sc-name")?.addEventListener("input", (e) => {
      this.draft.name = e.target.value;
      this.draft.spec.name = e.target.value;
      this.markDirty();
    });
    el.querySelector("#sc-ruleset")?.addEventListener("change", (e) => {
      this.draft.spec.ruleset = e.target.value;
      this.coverCache.clear();
      this.markDirty();
    });
    el.querySelector("#sc-arena")?.addEventListener("change", (e) => {
      const nextArena = e.target.value;
      this.draft.spec.arena = nextArena;
      if (nextArena === "map") {
        if (!this.draft.spec.map_text) this.draft.spec.map_text = defaultMapText(12, 8);
        for (const c of this.draft.spec.combatants) {
          if (!Array.isArray(c.spawn)) {
            c.spawn = firstFreeWalkable(this.draft.spec.map_text, this.draft.spec.combatants);
          }
        }
      } else {
        for (const c of this.draft.spec.combatants) c.spawn = null;
        this.draft.spec.zones = [];
        this.draft.spec.objectives = [];
      }
      this._renderToolbar();
      this._renderInspector();
      this._syncCanvas(true);
      this.markDirty();
    });
    el.querySelector("#sc-rounds")?.addEventListener("change", (e) => {
      this.draft.spec.round_cap = Math.max(1, Math.min(200, Number(e.target.value) || 30));
      this.markDirty();
    });
    el.querySelector("#sc-seed")?.addEventListener("change", (e) => {
      this.draft.spec.seed = Number(e.target.value) || 1;
      this.markDirty();
    });
  }

  _renderToolbar() {
    const el = this.root.querySelector("#sc-toolbar");
    if (!el) return;
    if (this.draft.spec.arena !== "map") {
      el.innerHTML = `<div class="toolbar-note">All-Adjacent mode — configure teams and characters on the right.</div>`;
      return;
    }
    const rows = parseRows(this.draft.spec.map_text);
    const curW = rows[0]?.length || 12;
    const curH = rows.length || 8;
    const tools = [
      { id: "unit", label: "Units", title: "Select & drag units or click floor to place selected unit" },
      { id: ".", label: "Floor .", title: "Paint walkable floor (Shift+Drag = rectangle)" },
      { id: "#", label: "Wall #", title: "Paint tall wall — blocks movement, sight & reach" },
      { id: "=", label: "Cover =", title: "Paint low cover crate/barricade — blocks movement, grants cover" },
      { id: "o", label: "Pillar o", title: "Paint pillar — blocks movement, sight & reach" },
      { id: ">", label: "Exit >", title: "Paint exit square (for Escape objectives)" },
      { id: "zone", label: "Zone ★", title: "Paint objective zone squares (gold)" },
    ];
    const toolBtns = tools
      .map(
        (t) =>
          `<button type="button" class="btn btn-sm ${this.tool === t.id ? "btn-teal" : "btn-ghost"}" data-map-tool="${esc(t.id)}" title="${esc(t.title)}">${esc(t.label)}</button>`
      )
      .join("");
    const tplOpts = [
      `<option value="">Load Map Template...</option>`,
      ...(this.schema?.maps || []).map(
        (m) => `<option value="${esc(m.id)}">${esc(m.id)} (${m.width}×${m.height})</option>`
      ),
    ].join("");

    el.innerHTML = `
      <div class="toolbar-row">
        <div class="tool-group">${toolBtns}</div>
        <div class="tool-group">
          <button type="button" class="btn btn-sm btn-ghost" id="sc-undo" ${!this.undoStack.length ? "disabled" : ""} title="Undo map change">↶</button>
          <button type="button" class="btn btn-sm btn-ghost" id="sc-redo" ${!this.redoStack.length ? "disabled" : ""} title="Redo map change">↷</button>
        </div>
        <div class="tool-group">
          <button type="button" class="btn btn-sm ${this.showCover ? "btn-teal" : "btn-ghost"}" id="sc-toggle-cover" title="Hover any square to view canonical sim/ cover from it">Cover</button>
          <button type="button" class="btn btn-sm ${this.showRange ? "btn-teal" : "btn-ghost"}" id="sc-toggle-range" title="Show selected ranged unit's range bands">Range</button>
          <button type="button" class="btn btn-sm btn-ghost" id="sc-fit-map" title="Reset camera zoom & center">Fit</button>
        </div>
      </div>
      <div class="toolbar-row toolbar-row-sub">
        <div class="tool-group">
          <span class="toolbar-lbl">Size</span>
          <input id="sc-map-w" class="size-inp" type="number" min="4" max="40" value="${curW}" />
          <span class="toolbar-lbl">×</span>
          <input id="sc-map-h" class="size-inp" type="number" min="4" max="40" value="${curH}" />
          <button type="button" class="btn btn-sm btn-ghost" id="sc-resize-btn">Resize</button>
          <button type="button" class="btn btn-sm btn-ghost" id="sc-border-btn" title="Surround edges with walls">Borders</button>
          <button type="button" class="btn btn-sm btn-ghost" id="sc-clear-btn" title="Clear all tiles to floor">Clear</button>
        </div>
        <div class="tool-group">
          <select id="sc-template-sel" class="select-compact">${tplOpts}</select>
          <span class="toolbar-hint">Shift+Drag = Rect · Right-Click = Erase · Wheel = Zoom</span>
        </div>
      </div>
    `;

    el.querySelectorAll("[data-map-tool]").forEach((b) =>
      b.addEventListener("click", () => {
        this.tool = b.dataset.mapTool;
        this._renderToolbar();
        this._syncCanvas(false);
      })
    );
    el.querySelector("#sc-undo")?.addEventListener("click", () => this.undo());
    el.querySelector("#sc-redo")?.addEventListener("click", () => this.redo());
    el.querySelector("#sc-toggle-cover")?.addEventListener("click", () => {
      this.showCover = !this.showCover;
      if (!this.showCover) this.coverData = null;
      this._renderToolbar();
      this._syncCanvas(false);
      if (this.showCover) {
        const sel = this.draft.spec.combatants.find((c) => c.id === this.selectedUnitId && Array.isArray(c.spawn));
        if (sel) this.refreshCoverAt(sel.spawn);
      }
    });
    el.querySelector("#sc-toggle-range")?.addEventListener("click", () => {
      this.showRange = !this.showRange;
      this._renderToolbar();
      this._syncCanvas(false);
    });
    el.querySelector("#sc-fit-map")?.addEventListener("click", () => this.editor?.fit());
    el.querySelector("#sc-resize-btn")?.addEventListener("click", () => {
      const w = el.querySelector("#sc-map-w").value;
      const h = el.querySelector("#sc-map-h").value;
      this.resizeMap(w, h);
    });
    el.querySelector("#sc-border-btn")?.addEventListener("click", () => this.fillBorderWalls());
    el.querySelector("#sc-clear-btn")?.addEventListener("click", () => this.clearMapFloor());
    el.querySelector("#sc-template-sel")?.addEventListener("change", (e) => {
      if (e.target.value) {
        this.loadMapTemplate(e.target.value);
        e.target.value = "";
      }
    });
  }

  _renderValidationBar() {
    const el = this.root.querySelector("#sc-bottom-bar");
    if (!el) return;
    const p = this.preview;
    const valid = Boolean(p?.valid);
    const errs = p?.errors || [];
    const warns = p?.warnings || [];

    const msgHtml = !p
      ? `<span class="muted-text">Validating scenario...</span>`
      : valid
      ? `<span class="val-ok">✓ Valid Scenario${warns.length ? ` · ⚠ ${esc(warns[0])}` : ""}</span>`
      : `<span class="val-err" title="${esc(errs.join("\n"))}">✕ ${esc(errs[0])}${errs.length > 1 ? ` (+${errs.length - 1} more)` : ""}</span>`;

    el.innerHTML = `
      <div class="val-msg">${msgHtml}</div>
      <div class="val-actions">
        <button type="button" class="btn btn-sm btn-ghost" id="sc-exp-json">JSON</button>
        <button type="button" class="btn btn-sm btn-ghost" id="sc-exp-toml" title="Export sim/ scenario TOML">TOML</button>
        <button type="button" class="btn btn-sm btn-ghost" id="sc-exp-zip" title="Export CLI-ready ZIP bundle with custom builds">CLI ZIP</button>
        ${this.draft.id ? `<button type="button" class="btn btn-sm btn-danger" id="sc-del-btn">Delete</button>` : ""}
        <button type="button" class="btn btn-sm" id="sc-save-btn" ${!valid ? "disabled" : ""}>${this.draft.id ? "Save" : "Save"}</button>
        ${this.draft.id ? `<button type="button" class="btn btn-sm btn-ghost" id="sc-save-copy-btn" ${!valid ? "disabled" : ""}>Copy</button>` : ""}
        <button type="button" class="btn btn-sm btn-teal" id="sc-launch-tabletop-btn" ${!valid ? "disabled" : ""} title="Save and launch in rules-free Tabletop Sandbox">Tabletop Sandbox →</button>
        <button type="button" class="btn btn-sm btn-primary" id="sc-launch-btn" ${!valid ? "disabled" : ""}>Save &amp; Launch Room →</button>
      </div>
    `;

    el.querySelector("#sc-exp-json")?.addEventListener("click", () => this.exportDraft("json"));
    el.querySelector("#sc-exp-toml")?.addEventListener("click", () => this.exportDraft("toml"));
    el.querySelector("#sc-exp-zip")?.addEventListener("click", () => this.exportDraft("zip"));
    el.querySelector("#sc-del-btn")?.addEventListener("click", () => this.deleteCurrent());
    el.querySelector("#sc-save-btn")?.addEventListener("click", () => this.saveScenario());
    el.querySelector("#sc-save-copy-btn")?.addEventListener("click", () =>
      this.saveScenario({ saveAsCopy: true })
    );
    el.querySelector("#sc-launch-tabletop-btn")?.addEventListener("click", () =>
      this.saveAndLaunch("tabletop")
    );
    el.querySelector("#sc-launch-btn")?.addEventListener("click", () =>
      this.saveAndLaunch("tactical")
    );
  }

  _renderInspector() {
    const el = this.root.querySelector("#sc-inspector");
    if (!el) return;
    const s = this.draft.spec;
    const combs = s.combatants || [];
    const cardsById = new Map((this.preview?.combatants || []).map((c) => [c.id, c]));
    const customChars = this.catalog?.custom_characters || [];
    const builtinBuilds = this.catalog?.builds || [];
    const aiPresets = this.catalog?.ai_presets || [];
    const teams = [...new Set(combs.map((c) => c.team))];

    const unitCardsHtml = combs
      .map((c, idx) => {
        const isSel = c.id === this.selectedUnitId;
        const card = cardsById.get(c.id);
        const isCustomRef = typeof c.build === "string" && c.build.startsWith("custom:");
        const isInlineObj = c.build && typeof c.build === "object";
        const buildSelectVal = isInlineObj ? "__inline__" : String(c.build || "l1_sample");
        const teamIdx = Math.max(0, teams.indexOf(c.team));
        const spawnTxt =
          s.arena === "map"
            ? Array.isArray(c.spawn)
              ? `(${c.spawn[0]}, ${c.spawn[1]})`
              : "unplaced!"
            : "adj";

        const buildOpts = [
          ...(isInlineObj ? [`<option value="__inline__" selected>Inline: ${esc(c.build.name || c.id)}</option>`] : []),
          ...(customChars.length
            ? [
                `<optgroup label="Custom Characters (${customChars.length})">${customChars
                  .map(
                    (ch) =>
                      `<option value="${esc(ch.ref)}" ${buildSelectVal === ch.ref ? "selected" : ""}>${esc(ch.name)} (L${ch.level})</option>`
                  )
                  .join("")}</optgroup>`,
              ]
            : []),
          `<optgroup label="Built-in Builds">${builtinBuilds
            .map(
              (b) => `<option value="${esc(b)}" ${buildSelectVal === b ? "selected" : ""}>${esc(b)}</option>`
            )
            .join("")}</optgroup>`,
        ].join("");

        const loadoutsList =
          card?.loadouts ||
          (isCustomRef
            ? customChars.find((ch) => ch.ref === c.build)?.loadouts
            : null) ||
          [];
        const loOpts = [
          `<option value="" ${!c.loadout ? "selected" : ""}>(Default)</option>`,
          ...loadoutsList.map(
            (lo) => `<option value="${esc(lo)}" ${c.loadout === lo ? "selected" : ""}>${esc(lo)}</option>`
          ),
        ].join("");

        const aiIdx = aiPresets.findIndex(
          (p) => JSON.stringify(p.spec) === JSON.stringify(c.agent)
        );
        const aiOpts = aiPresets
          .map(
            (p, i) =>
              `<option value="${esc(p.id)}" ${(aiIdx >= 0 ? aiIdx === i : i === 0) ? "selected" : ""}>${esc(p.label)}</option>`
          )
          .join("");

        const derivedLine = card
          ? `<div class="unit-derived">HP ${card.hp_max} · Stam ${card.stamina_max_full} · MD ${card.melee_defense} · RD ${card.ranged_defense} · ${esc(card.weapon || "unarmed")} (${esc(card.weapon_damage || "—")})</div>`
          : "";

        const precastable = (card?.spells || []).filter(
          (sp) => sp.precast_mode && sp.precast_mode !== "none"
        );
        let precastFieldHtml = "";
        if (isSel && precastable.length) {
          const curPrecast = Array.isArray(c.precast_spells) ? c.precast_spells : [];
          const teammates = combs.filter((x) => x.team === c.team).map((x) => x.id);
          const chips = precastable
            .map((sp) => {
              const match = curPrecast.find((e) => e === sp.id || e.startsWith(`${sp.id}:`));
              const isOn = Boolean(match);
              const curTarget =
                match && match.includes(":") ? match.slice(match.indexOf(":") + 1) : c.id;
              const tgtSel =
                isOn && sp.precast_mode === "ally" && teammates.length > 1
                  ? `<select class="precast-target" data-sc-precast-target-idx="${idx}" data-sc-precast-target-spell="${esc(sp.id)}" title="Pre-cast target">
                      ${teammates
                        .map(
                          (tid) =>
                            `<option value="${esc(tid)}" ${curTarget === tid ? "selected" : ""}>→ ${tid === c.id ? `Self (${esc(tid)})` : esc(tid)}</option>`
                        )
                        .join("")}
                    </select>`
                  : "";
              return `<span class="precast-item">
                <button type="button" class="precast-chip ${isOn ? "is-on" : ""}" data-sc-precast-idx="${idx}" data-sc-precast-spell="${esc(sp.id)}" title="Start combat with ${esc(sp.name)} sustained (${sp.sustain} held stam)">✧ ${esc(sp.name)} · ${sp.sustain}s</button>${tgtSel}
              </span>`;
            })
            .join("");
          precastFieldHtml = `<div class="field">
            <label>Pre-cast Wards (before Round 1)</label>
            <div class="precast-chips">${chips}</div>
          </div>`;
        }

        return `<div class="sc-unit-card ${isSel ? "is-selected" : ""}" data-u-select="${esc(c.id)}">
          <div class="sc-unit-head">
            <span class="team-dot team-dot-${teamIdx % 4}"></span>
            <input class="unit-id-inp" type="text" value="${esc(c.id)}" data-u-idx="${idx}" data-u-field="id" maxlength="24" />
            <span class="badge">${esc(spawnTxt)}</span>
            <button type="button" class="btn-icon" data-u-dup="${idx}" title="Duplicate unit">⧉</button>
            <button type="button" class="btn-icon" data-u-del="${idx}" title="Remove unit">✕</button>
          </div>
          ${derivedLine}
          ${
            isSel
              ? `<div class="sc-unit-body">
                  <div class="sc-two-col">
                    <div class="field">
                      <label>Team</label>
                      <input type="text" value="${esc(c.team)}" data-u-idx="${idx}" data-u-field="team" maxlength="20" />
                    </div>
                    <div class="field">
                      <label>Default Seat</label>
                      <select data-u-idx="${idx}" data-u-field="default_controller">
                        <option value="human" ${c.default_controller === "human" ? "selected" : ""}>Human</option>
                        <option value="ai" ${c.default_controller !== "human" ? "selected" : ""}>AI</option>
                      </select>
                    </div>
                  </div>
                  <div class="field">
                    <label>Character Build ${isCustomRef ? `<button type="button" class="link-btn" data-u-edit-char="${esc(c.build.slice(7))}">Edit Character ✎</button>` : ""}</label>
                    <select data-u-idx="${idx}" data-u-field="build">${buildOpts}</select>
                  </div>
                  <div class="sc-two-col">
                    <div class="field">
                      <label>Starting Loadout</label>
                      <select data-u-idx="${idx}" data-u-field="loadout">${loOpts}</select>
                    </div>
                    ${
                      c.default_controller !== "human"
                        ? `<div class="field">
                            <label>AI Profile</label>
                            <select data-u-idx="${idx}" data-u-field="ai_preset">${aiOpts}</select>
                          </div>`
                        : `<div class="field">
                            <label>Placement</label>
                            <button type="button" class="btn btn-sm btn-ghost" data-u-place="${esc(c.id)}">Place on Map</button>
                          </div>`
                    }
                  </div>
                  ${precastFieldHtml}
                </div>`
              : ""
          }
        </div>`;
      })
      .join("");

    // Objective & Zone editor (O1)
    const obj = s.objectives?.[0] || null;
    const objKind = obj?.kind || "none";
    const zoneCellCount = s.zones?.[0]?.cells?.length || 0;
    const teamOpts = (teams.length ? teams : ["party", "foes"])
      .map((t) => `<option value="${esc(t)}" ${obj?.team === t ? "selected" : ""}>${esc(t)}</option>`)
      .join("");

    let objFieldsHtml = "";
    if (obj && s.arena === "map") {
      objFieldsHtml = `
        <div class="sc-two-col">
          <div class="field">
            <label>Pursuing Team</label>
            <select id="sc-obj-team">${teamOpts}</select>
          </div>
          <div class="field">
            <label>Deadline Round</label>
            <input id="sc-obj-deadline" type="number" min="1" max="200" value="${obj.deadline || 10}" />
          </div>
        </div>
        ${
          objKind === "hold"
            ? `<div class="sc-two-col">
                <div class="field">
                  <label>Control</label>
                  <select id="sc-obj-control">
                    <option value="present" ${obj.control === "present" ? "selected" : ""}>Present</option>
                    <option value="uncontested" ${obj.control === "uncontested" ? "selected" : ""}>Uncontested</option>
                    <option value="majority" ${obj.control === "majority" ? "selected" : ""}>Majority</option>
                  </select>
                </div>
                <div class="field">
                  <label>Scoring</label>
                  <select id="sc-obj-score">
                    <option value="consecutive" ${obj.score === "consecutive" ? "selected" : ""}>Consecutive</option>
                    <option value="cumulative" ${obj.score === "cumulative" ? "selected" : ""}>Cumulative</option>
                    <option value="final" ${obj.score === "final" ? "selected" : ""}>Final Round</option>
                  </select>
                </div>
              </div>
              ${
                obj.score !== "final"
                  ? `<div class="field">
                      <label>Rounds to Hold</label>
                      <input id="sc-obj-rounds" type="number" min="1" max="50" value="${obj.rounds || 2}" />
                    </div>`
                  : ""
              }`
            : `<div class="field">
                <label>Units Required (${objKind})</label>
                <input id="sc-obj-count" type="number" min="1" max="20" value="${obj.count || 1}" />
              </div>`
        }
        ${
          objKind === "reach" || objKind === "hold"
            ? `<div class="zone-paint-row">
                <span class="muted-text">Zone squares: <strong>${zoneCellCount}</strong></span>
                <button type="button" class="btn btn-sm ${this.tool === "zone" ? "btn-teal" : "btn-ghost"}" id="sc-paint-zone-btn">Paint Zone ★</button>
              </div>`
            : `<div class="muted-text">Tip: paint Exit <code>&gt;</code> squares on the map for units to escape through.</div>`
        }
      `;
    }

    el.innerHTML = `
      <div class="sc-insp-section">
        <div class="creator-card-head">
          <h3>Combatants (${combs.length})</h3>
          <button type="button" class="btn btn-sm btn-teal" id="sc-add-unit">+ Add Unit</button>
        </div>
        <div class="sc-units-list">${unitCardsHtml}</div>
      </div>

      ${
        s.arena === "map"
          ? `<div class="sc-insp-section">
              <div class="creator-card-head">
                <h3>Objective (O1)</h3>
              </div>
              <div class="form-stack">
                <div class="field">
                  <label for="sc-obj-kind">Win Condition</label>
                  <select id="sc-obj-kind">
                    <option value="none" ${objKind === "none" ? "selected" : ""}>None (Elimination)</option>
                    <option value="hold" ${objKind === "hold" ? "selected" : ""}>Hold Zone</option>
                    <option value="reach" ${objKind === "reach" ? "selected" : ""}>Reach Zone</option>
                    <option value="escape" ${objKind === "escape" ? "selected" : ""}>Escape via Exits (&gt;)</option>
                  </select>
                </div>
                ${objFieldsHtml}
              </div>
            </div>`
          : ""
      }
    `;

    el.querySelector("#sc-add-unit")?.addEventListener("click", () => {
      this._pushUndo();
      const existingIds = new Set(combs.map((c) => c.id));
      let idx = combs.length + 1;
      let nextId = `unit_${idx}`;
      while (existingIds.has(nextId)) {
        idx += 1;
        nextId = `unit_${idx}`;
      }
      const nextTeam = combs.length % 2 === 0 ? "party" : "foes";
      const spawn =
        s.arena === "map" ? firstFreeWalkable(s.map_text, combs) : null;
      combs.push({
        id: nextId,
        team: nextTeam,
        build: customChars[0]?.ref || "l1_sample",
        loadout: "",
        spawn,
        default_controller: nextTeam === "party" ? "human" : "ai",
        agent: aiPresets[0]?.spec || { kind: "tactical", commit: "chipkill" },
      });
      this.selectedUnitId = nextId;
      this.dirty = true;
      this._renderInspector();
      this._syncCanvas(false);
      this.schedulePreview(60);
    });

    el.querySelectorAll("[data-u-select]").forEach((card) =>
      card.addEventListener("click", (e) => {
        if (e.target.closest("input, select, button")) return;
        this.selectedUnitId = card.dataset.uSelect;
        this._renderInspector();
        this._syncCanvas(false);
      })
    );

    el.querySelectorAll("[data-u-del]").forEach((btn) =>
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const idx = Number(btn.dataset.uDel);
        this._pushUndo();
        combs.splice(idx, 1);
        if (!combs.some((c) => c.id === this.selectedUnitId)) {
          this.selectedUnitId = combs[0]?.id || null;
        }
        this.dirty = true;
        this._renderInspector();
        this._syncCanvas(false);
        this.schedulePreview(60);
      })
    );

    el.querySelectorAll("[data-u-dup]").forEach((btn) =>
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const idx = Number(btn.dataset.uDup);
        const orig = combs[idx];
        if (!orig) return;
        this._pushUndo();
        const existingIds = new Set(combs.map((c) => c.id));
        let n = 2;
        let nextId = `${orig.id}_${n}`;
        while (existingIds.has(nextId)) {
          n += 1;
          nextId = `${orig.id}_${n}`;
        }
        const copy = deepClone(orig);
        copy.id = nextId;
        copy.spawn = s.arena === "map" ? firstFreeWalkable(s.map_text, combs) : null;
        combs.splice(idx + 1, 0, copy);
        this.selectedUnitId = nextId;
        this.dirty = true;
        this._renderInspector();
        this._syncCanvas(false);
        this.schedulePreview(60);
      })
    );

    el.querySelectorAll("[data-u-place]").forEach((btn) =>
      btn.addEventListener("click", () => {
        this.selectedUnitId = btn.dataset.uPlace;
        this.tool = "unit";
        this._renderToolbar();
        this._syncCanvas(false);
        this.onToast(`Click any floor square to place '${this.selectedUnitId}'`, "info");
      })
    );

    el.querySelectorAll("[data-u-edit-char]").forEach((btn) =>
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        this.onEditCharacter(btn.dataset.uEditChar);
      })
    );

    el.querySelectorAll("[data-u-field]").forEach((ctrl) =>
      ctrl.addEventListener("change", () => {
        const idx = Number(ctrl.dataset.uIdx);
        const field = ctrl.dataset.uField;
        const u = combs[idx];
        if (!u) return;
        if (field === "id") {
          const clean = ctrl.value.trim().replace(/\s+/g, "_");
          if (clean && clean !== u.id) {
            const oldId = u.id;
            if (this.selectedUnitId === oldId) this.selectedUnitId = clean;
            u.id = clean;
            for (const other of combs) {
              if (Array.isArray(other.precast_spells)) {
                other.precast_spells = other.precast_spells.map((entry) =>
                  entry.endsWith(`:${oldId}`)
                    ? `${entry.slice(0, entry.length - oldId.length)}${clean}`
                    : entry
                );
              }
            }
          }
        } else if (field === "team") {
          u.team = ctrl.value.trim() || "party";
        } else if (field === "build") {
          if (ctrl.value !== "__inline__") {
            u.build = ctrl.value;
            u.loadout = "";
            u.precast_spells = [];
          }
        } else if (field === "loadout") {
          u.loadout = ctrl.value;
        } else if (field === "default_controller") {
          u.default_controller = ctrl.value;
        } else if (field === "ai_preset") {
          const found = aiPresets.find((p) => p.id === ctrl.value);
          if (found) u.agent = deepClone(found.spec);
        }
        this.dirty = true;
        this._renderInspector();
        this._syncCanvas(false);
        this.schedulePreview(80);
      })
    );
    el.querySelectorAll("[data-sc-precast-spell]").forEach((btn) =>
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const idx = Number(btn.dataset.scPrecastIdx);
        const spId = btn.dataset.scPrecastSpell;
        const u = combs[idx];
        if (!u || !spId) return;
        const cur = Array.isArray(u.precast_spells) ? [...u.precast_spells] : [];
        const has = cur.some((entry) => entry === spId || entry.startsWith(`${spId}:`));
        u.precast_spells = has
          ? cur.filter((entry) => entry !== spId && !entry.startsWith(`${spId}:`))
          : [...cur, spId];
        this.dirty = true;
        this._renderInspector();
        this.schedulePreview(80);
      })
    );
    el.querySelectorAll("[data-sc-precast-target-spell]").forEach((sel) =>
      sel.addEventListener("change", (e) => {
        e.stopPropagation();
        const idx = Number(sel.dataset.scPrecastTargetIdx);
        const spId = sel.dataset.scPrecastTargetSpell;
        const u = combs[idx];
        if (!u || !spId) return;
        const tgt = e.target.value;
        const cur = Array.isArray(u.precast_spells) ? [...u.precast_spells] : [];
        const filtered = cur.filter((entry) => entry !== spId && !entry.startsWith(`${spId}:`));
        u.precast_spells = [...filtered, tgt && tgt !== u.id ? `${spId}:${tgt}` : spId];
        this.dirty = true;
        this._renderInspector();
        this.schedulePreview(80);
      })
    );

    // Objective handlers
    el.querySelector("#sc-obj-kind")?.addEventListener("change", (e) => {
      const kind = e.target.value;
      if (kind === "none") {
        s.objectives = [];
        s.zones = [];
      } else {
        const team = teams[0] || "party";
        const needsZone = kind === "hold" || kind === "reach";
        if (needsZone && !s.zones.length) {
          // Seed up to 4 nearest walkable squares to map center so Hold/Reach is immediately valid.
          const rows = parseRows(s.map_text);
          const w = rows[0]?.length || 8;
          const h = rows.length || 6;
          const cx = (w - 1) / 2;
          const cy = (h - 1) / 2;
          const walkable = [];
          for (let y = 0; y < h; y++) {
            for (let x = 0; x < w; x++) {
              if (isWalkableInText(s.map_text, x, y)) {
                const dist = Math.hypot(x - cx, y - cy);
                walkable.push({ cell: [x, y], dist });
              }
            }
          }
          walkable.sort((a, b) => a.dist - b.dist);
          const seedCells = walkable.slice(0, 4).map((it) => it.cell);
          s.zones = [{ id: "objective_zone", cells: seedCells }];
        }
        if (!needsZone) s.zones = [];
        s.objectives = [
          {
            id: `${kind}_obj`,
            kind,
            team,
            zone: needsZone ? s.zones[0].id : null,
            deadline: Math.min(10, s.round_cap || 30),
            count: kind === "hold" ? 0 : 1,
            control: kind === "hold" ? "uncontested" : "",
            score: kind === "hold" ? "consecutive" : "",
            rounds: kind === "hold" ? 2 : 0,
          },
        ];
      }
      this.dirty = true;
      this._renderInspector();
      this._syncCanvas(false);
      this.schedulePreview(60);
    });

    const updateObj = (fn) => {
      if (!s.objectives?.[0]) return;
      fn(s.objectives[0]);
      this.dirty = true;
      this._renderInspector();
      this.schedulePreview(80);
    };
    el.querySelector("#sc-obj-team")?.addEventListener("change", (e) =>
      updateObj((o) => {
        o.team = e.target.value;
        delete o.who;
      })
    );
    el.querySelector("#sc-obj-deadline")?.addEventListener("change", (e) =>
      updateObj((o) => {
        o.deadline = Math.max(1, Number(e.target.value) || 10);
      })
    );
    el.querySelector("#sc-obj-control")?.addEventListener("change", (e) =>
      updateObj((o) => {
        o.control = e.target.value;
      })
    );
    el.querySelector("#sc-obj-score")?.addEventListener("change", (e) =>
      updateObj((o) => {
        o.score = e.target.value;
        if (o.score === "final") o.rounds = 0;
        else if (!o.rounds) o.rounds = 2;
      })
    );
    el.querySelector("#sc-obj-rounds")?.addEventListener("change", (e) =>
      updateObj((o) => {
        o.rounds = Math.max(1, Number(e.target.value) || 2);
      })
    );
    el.querySelector("#sc-obj-count")?.addEventListener("change", (e) =>
      updateObj((o) => {
        o.count = Math.max(1, Number(e.target.value) || 1);
      })
    );
    el.querySelector("#sc-paint-zone-btn")?.addEventListener("click", () => {
      this.tool = "zone";
      this._renderToolbar();
      this._syncCanvas(false);
      this.onToast("Click or Shift+Drag on floor squares to paint the Objective Zone", "info");
    });
  }

  _renderImportModal() {
    const modal = this.root.querySelector("#sc-import-modal");
    if (!modal) return;
    if (!this.importOpen) {
      modal.classList.add("hidden");
      modal.innerHTML = "";
      return;
    }
    modal.classList.remove("hidden");
    modal.innerHTML = `
      <div class="modal-card modal-card-narrow">
        <div class="card-head">
          <h2>Import Scenario (JSON or TOML)</h2>
          <button type="button" class="btn btn-ghost btn-sm" id="sc-imp-close">✕</button>
        </div>
        <div class="form-stack">
          <div class="field">
            <label for="sc-imp-file">Choose a .json or .toml scenario file</label>
            <input id="sc-imp-file" type="file" accept=".json,.toml,application/json,text/plain" />
          </div>
          <div class="field">
            <label for="sc-imp-text">Or paste JSON / scenario TOML directly</label>
            <textarea id="sc-imp-text" rows="10" spellcheck="false" placeholder='{"format":"ttriangularpg.scenario.v1", ...} or [scenario] ...'></textarea>
          </div>
          <div class="form-actions">
            <button type="button" class="btn btn-primary" id="sc-imp-go">Import &amp; Open</button>
            <span id="sc-imp-err" class="error-inline"></span>
          </div>
        </div>
      </div>
    `;
    let chosenFilename = "";
    const close = () => {
      this.importOpen = false;
      this._renderImportModal();
    };
    modal.addEventListener("click", (e) => {
      if (e.target === modal) close();
    });
    modal.querySelector("#sc-imp-close")?.addEventListener("click", close);
    modal.querySelector("#sc-imp-file")?.addEventListener("change", async (e) => {
      const f = e.target.files?.[0];
      if (!f) return;
      chosenFilename = f.name;
      modal.querySelector("#sc-imp-text").value = await f.text();
    });
    modal.querySelector("#sc-imp-go")?.addEventListener("click", async () => {
      const text = modal.querySelector("#sc-imp-text").value;
      const errEl = modal.querySelector("#sc-imp-err");
      errEl.textContent = "";
      try {
        const saved = await api.importScenario({
          text,
          filename: chosenFilename || undefined,
          save: true,
          import_bundled: true,
        });
        await this.refreshList();
        await this.onCatalogChanged();
        close();
        await this.loadCustom(saved.id);
        const extra = saved.imported_characters?.length
          ? ` (+${saved.imported_characters.length} bundled character${saved.imported_characters.length > 1 ? "s" : ""})`
          : "";
        this.onToast(`Imported '${saved.name}'${extra}`, "info");
      } catch (err) {
        errEl.textContent = err.message;
      }
    });
  }
}
