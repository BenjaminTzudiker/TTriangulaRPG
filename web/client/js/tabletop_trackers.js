// The three manual, zero-rules-enforcement Stamina Trackers for Tabletop Sandbox:
// 1. TokenMatCanvas  — freeform drafting-paper mat with physical tokens, editable/colorable
//                      organizational boxes (Ready, Spent, Held, Returning, Injured, +custom),
//                      and marquee box-drag multi-select.
// 2. PaperclipTrack  — printed cardstock number line with draggable top/bottom-edge paperclips,
//                      anti-overlap fanning, live drag delta callout, and optional HP strip.
// 3. NumbersTracker  — plain un-enforced numeric sheet with steppers and scratchpad notes.

import { sfx } from "./audio.js";

export const TRACKER_COLORS = [
  "teal",
  "slate",
  "amber",
  "violet",
  "crimson",
  "blue",
  "emerald",
  "gold",
];

export const COLOR_PALETTE = {
  teal: {
    stroke: "#38d9c0",
    fillDark: "rgba(56, 217, 192, 0.11)",
    fillLight: "rgba(18, 148, 128, 0.12)",
    chip: "#2ecbb3",
    chipHi: "#8cf5e5",
    chipEdge: "#116658",
    textDark: "#82f3e0",
    textLight: "#0d6356",
  },
  slate: {
    stroke: "#7f95b0",
    fillDark: "rgba(127, 149, 176, 0.11)",
    fillLight: "rgba(95, 114, 138, 0.11)",
    chip: "#8ea4bf",
    chipHi: "#d4e1f0",
    chipEdge: "#445870",
    textDark: "#c1d1e3",
    textLight: "#3b4b5e",
  },
  amber: {
    stroke: "#f0a93a",
    fillDark: "rgba(240, 169, 58, 0.12)",
    fillLight: "rgba(212, 133, 21, 0.13)",
    chip: "#eba134",
    chipHi: "#ffe0a6",
    chipEdge: "#945a0a",
    textDark: "#fad07d",
    textLight: "#854f04",
  },
  violet: {
    stroke: "#a084f5",
    fillDark: "rgba(160, 132, 245, 0.12)",
    fillLight: "rgba(124, 94, 214, 0.12)",
    chip: "#9d82f0",
    chipHi: "#dfd4ff",
    chipEdge: "#5338a3",
    textDark: "#cbb9ff",
    textLight: "#4c329e",
  },
  crimson: {
    stroke: "#eb5c5c",
    fillDark: "rgba(235, 92, 92, 0.13)",
    fillLight: "rgba(209, 58, 58, 0.12)",
    chip: "#e35656",
    chipHi: "#ffc4c4",
    chipEdge: "#8a2020",
    textDark: "#ffabab",
    textLight: "#911c1c",
  },
  blue: {
    stroke: "#4aa6ff",
    fillDark: "rgba(74, 166, 255, 0.12)",
    fillLight: "rgba(42, 124, 212, 0.12)",
    chip: "#4aa6ff",
    chipHi: "#badeff",
    chipEdge: "#19589c",
    textDark: "#9fd0ff",
    textLight: "#144f8f",
  },
  emerald: {
    stroke: "#4cd47a",
    fillDark: "rgba(76, 212, 122, 0.12)",
    fillLight: "rgba(35, 166, 82, 0.12)",
    chip: "#46cc74",
    chipHi: "#b8f7cd",
    chipEdge: "#187037",
    textDark: "#9cf0b9",
    textLight: "#156932",
  },
  gold: {
    stroke: "#e5c646",
    fillDark: "rgba(229, 198, 70, 0.13)",
    fillLight: "rgba(191, 154, 18, 0.13)",
    chip: "#e3c23b",
    chipHi: "#fff0ad",
    chipEdge: "#856a0a",
    textDark: "#fae68e",
    textLight: "#735a04",
  },
};

function pal(name) {
  return COLOR_PALETTE[name] || COLOR_PALETTE.teal;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
  }[c]));
}

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

function boxForPoint(boxes, x, y) {
  for (let i = boxes.length - 1; i >= 0; i--) {
    const b = boxes[i];
    if (x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h) return b;
  }
  return null;
}

// ============================================================================
// TRACKER A: FREEFORM TOKEN PAPER MAT
// ============================================================================

class TokenMatView {
  constructor(container, onAction) {
    this.container = container;
    this.onAction = onAction;
    this.unit = null;
    this.canEdit = true;
    this.theme = "dark";

    this.addColor = "teal";
    this.editBoxesMode = false;
    this.selectedTokenIds = new Set();
    this.selectedBoxId = null;

    // Interactive gesture state
    this.dragTokens = null; // { startMat, orig: Map<id,{x,y}>, curOffsets: Map<id,{x,y}>, moved }
    this.marquee = null; // { x0, y0, x1, y1, additive }
    this.dragBox = null; // { id, mode: "move"|"resize", startMat, orig: {x,y,w,h}, cur: {x,y,w,h}, moved }
    this._lastHeaderClick = { boxId: null, ts: 0 };

    // Transform cache from logical mat -> CSS px
    this.scale = 1;
    this.ox = 0;
    this.oy = 0;
    this.cssW = 500;
    this.cssH = 260;
    this.dpr = 1;

    this._mount();
  }

  _mount() {
    this.container.innerHTML = `
      <div class="tm-wrap">
        <div class="tm-toolbar">
          <div class="tm-tool-grp">
            <div class="tm-swatch-row" id="tm-add-colors" title="New token color"></div>
            <button type="button" class="btn btn-ghost btn-xs" id="tm-add-1" title="Add 1 token to Ready">+1</button>
            <button type="button" class="btn btn-ghost btn-xs" id="tm-add-5" title="Add 5 tokens to Ready">+5</button>
            <button type="button" class="btn btn-ghost btn-xs" id="tm-del-sel" disabled title="Delete selected tokens (Backspace)">Del</button>
            <button type="button" class="btn btn-ghost btn-xs" id="tm-tidy" title="Neatly line up tokens inside each box">Tidy</button>
          </div>
          <div class="tm-tool-grp">
            <button type="button" class="btn btn-ghost btn-xs" id="tm-add-box" title="Add a custom organizational box">+ Box</button>
            <button type="button" class="btn btn-ghost btn-xs" id="tm-edit-boxes" title="Move, resize, rename, recolor, or delete boxes">✎ Boxes</button>
            <label class="tm-check" title="Show geometric count badges on each box">
              <input type="checkbox" id="tm-show-counts" checked />
              <span>Counts</span>
            </label>
          </div>
        </div>

        <div class="tm-box-editor hidden" id="tm-box-editor">
          <span class="tm-ed-lbl">Box:</span>
          <input type="text" id="tm-box-name" class="tm-box-name" maxlength="28" placeholder="Box label" />
          <div class="tm-swatch-row" id="tm-box-colors"></div>
          <button type="button" class="btn btn-danger btn-xs" id="tm-box-del">Delete Box</button>
          <span class="tm-ed-hint">Drag box to move · bottom-right corner to resize</span>
        </div>

        <div class="tm-canvas-wrap" id="tm-canvas-wrap">
          <canvas id="tm-canvas"></canvas>
        </div>
      </div>
    `;

    const q = (id) => this.container.querySelector(`#${id}`);
    this.els = {
      addColors: q("tm-add-colors"),
      add1: q("tm-add-1"),
      add5: q("tm-add-5"),
      delSel: q("tm-del-sel"),
      tidy: q("tm-tidy"),
      addBox: q("tm-add-box"),
      editBoxes: q("tm-edit-boxes"),
      showCounts: q("tm-show-counts"),
      boxEditor: q("tm-box-editor"),
      boxName: q("tm-box-name"),
      boxColors: q("tm-box-colors"),
      boxDel: q("tm-box-del"),
      canvasWrap: q("tm-canvas-wrap"),
      canvas: q("tm-canvas"),
    };
    this.ctx = this.els.canvas.getContext("2d");

    // Populate add-token swatches (compact 4 primary + full 8 for boxes)
    const tokColors = ["teal", "amber", "violet", "crimson", "blue", "gold"];
    this.els.addColors.innerHTML = tokColors
      .map(
        (c) =>
          `<button type="button" class="tm-swatch ${c === this.addColor ? "active" : ""}" data-tok-col="${c}" style="background:${pal(c).chip}" title="Token color: ${c}"></button>`
      )
      .join("");
    this.els.addColors.querySelectorAll("[data-tok-col]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.addColor = btn.dataset.tokCol;
        this.els.addColors
          .querySelectorAll("[data-tok-col]")
          .forEach((b) => b.classList.toggle("active", b === btn));
      });
    });

    this.els.boxColors.innerHTML = TRACKER_COLORS.map(
      (c) =>
        `<button type="button" class="tm-swatch" data-box-col="${c}" style="background:${pal(c).stroke}" title="Box color: ${c}"></button>`
    ).join("");
    this.els.boxColors.querySelectorAll("[data-box-col]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const box = this._selectedBox();
        if (!box || !this.canEdit) return;
        const typedLabel = this.els.boxName.value.trim();
        this._upsertBox({ ...box, label: typedLabel || box.label, color: btn.dataset.boxCol });
      });
    });

    this.els.add1.addEventListener("click", () => this._addTokens(1));
    this.els.add5.addEventListener("click", () => this._addTokens(5));
    this.els.delSel.addEventListener("click", () => this.deleteSelectedTokens());
    this.els.tidy.addEventListener("click", () => {
      if (!this.unit || !this.canEdit) return;
      this.onAction({ action: "tokens_tidy", combatant_id: this.unit.id });
    });
    this.els.addBox.addEventListener("click", () => {
      if (!this.unit || !this.canEdit) return;
      const boxes = this.unit.tokens_state?.boxes || [];
      const n = boxes.length + 1;
      const slotIdx = Math.max(0, n - 6);
      const newBox = {
        id: `box_${Date.now().toString(36).slice(-4)}`,
        label: `Tray ${n}`,
        color: TRACKER_COLORS[n % TRACKER_COLORS.length],
        x: 444 - ((slotIdx * 24) % 160),
        y: 20 + ((slotIdx * 20) % 72),
        w: 176,
        h: 82,
      };
      this.editBoxesMode = true;
      this.selectedBoxId = newBox.id;
      this.selectedTokenIds.clear();
      this._upsertBox(newBox);
      this._syncToolbar();
      this.draw();
    });
    this.els.editBoxes.addEventListener("click", () => {
      this.editBoxesMode = !this.editBoxesMode;
      if (this.editBoxesMode) {
        this.selectedTokenIds.clear();
        const boxes = this.unit?.tokens_state?.boxes || [];
        if (!this.selectedBoxId || !boxes.some((b) => b.id === this.selectedBoxId)) {
          this.selectedBoxId = boxes[0]?.id || null;
        }
      }
      this._syncToolbar();
      this.draw();
    });
    this.els.showCounts.addEventListener("change", () => {
      if (!this.unit || !this.canEdit) return;
      this.onAction({
        action: "tokens_settings",
        combatant_id: this.unit.id,
        show_counts: this.els.showCounts.checked,
      });
    });

    this.els.boxName.addEventListener("change", () => {
      const box = this._selectedBox();
      const val = this.els.boxName.value.trim();
      if (!box || !val || !this.canEdit) return;
      this._upsertBox({ ...box, label: val });
    });
    this.els.boxDel.addEventListener("click", () => {
      const box = this._selectedBox();
      if (!box || !this.canEdit) return;
      this.selectedBoxId = null;
      this.onAction({
        action: "boxes_delete",
        combatant_id: this.unit.id,
        box_id: box.id,
      });
    });

    this._bindCanvasEvents();
    this._ro = new ResizeObserver(() => {
      requestAnimationFrame(() => this._resize());
    });
    this._ro.observe(this.els.canvasWrap);
    this._resize();
  }

  destroy() {
    this._ro?.disconnect();
  }

  setState(unit, canEdit, theme) {
    const switchedUnit = this.unit?.id !== unit?.id;
    this.unit = unit;
    this.canEdit = canEdit;
    this.theme = theme;
    if (switchedUnit) {
      this.selectedTokenIds.clear();
      this.selectedBoxId = null;
      this.dragTokens = null;
      this.marquee = null;
      this.dragBox = null;
    } else if (unit?.tokens_state) {
      const liveIds = new Set((unit.tokens_state.tokens || []).map((t) => t.id));
      for (const id of [...this.selectedTokenIds]) {
        if (!liveIds.has(id)) this.selectedTokenIds.delete(id);
      }
    }
    this._syncToolbar();
    this.draw();
  }

  handleKey(ev) {
    if (ev.key === "Escape") {
      if (this.editBoxesMode) {
        this.editBoxesMode = false;
        this._syncToolbar();
        this.draw();
      } else if (this.selectedTokenIds.size > 0) {
        this.selectedTokenIds.clear();
        this._syncToolbar();
        this.draw();
      }
      return;
    }
    if ((ev.key === "Backspace" || ev.key === "Delete") && this.selectedTokenIds.size > 0) {
      ev.preventDefault();
      this.deleteSelectedTokens();
    }
  }

  deleteSelectedTokens() {
    if (!this.unit || !this.canEdit || !this.selectedTokenIds.size) return;
    const ids = [...this.selectedTokenIds];
    this.selectedTokenIds.clear();
    this._syncToolbar();
    this.onAction({ action: "tokens_delete", combatant_id: this.unit.id, ids });
  }

  _addTokens(count) {
    if (!this.unit || !this.canEdit) return;
    const boxes = this.unit.tokens_state?.boxes || [];
    const targetBox = boxes.find((b) => b.id === "ready") || boxes[0];
    this.onAction({
      action: "tokens_add",
      combatant_id: this.unit.id,
      count,
      color: this.addColor,
      box_id: targetBox?.id || "",
    });
  }

  _upsertBox(box) {
    if (!this.unit || !this.canEdit) return;
    this.onAction({ action: "boxes_upsert", combatant_id: this.unit.id, box });
  }

  _selectedBox() {
    const boxes = this.unit?.tokens_state?.boxes || [];
    return boxes.find((b) => b.id === this.selectedBoxId) || null;
  }

  _syncToolbar() {
    const e = this.els;
    const ts = this.unit?.tokens_state;
    const dis = !this.canEdit || !ts;
    e.add1.disabled = dis;
    e.add5.disabled = dis;
    e.tidy.disabled = dis;
    e.addBox.disabled = dis;
    e.editBoxes.disabled = dis;
    e.showCounts.disabled = dis;
    if (ts) e.showCounts.checked = ts.show_counts !== false;

    const nSel = this.selectedTokenIds.size;
    e.delSel.disabled = dis || nSel === 0;
    e.delSel.textContent = nSel > 0 ? `Del (${nSel})` : "Del";
    e.editBoxes.classList.toggle("btn-active", this.editBoxesMode);

    const box = this.editBoxesMode ? this._selectedBox() : null;
    e.boxEditor.classList.toggle("hidden", !box);
    if (box) {
      if (document.activeElement !== e.boxName) {
        e.boxName.value = box.label || "";
      }
      e.boxColors.querySelectorAll("[data-box-col]").forEach((b) => {
        b.classList.toggle("active", b.dataset.boxCol === box.color);
      });
    }
  }

  _resize() {
    const wrap = this.els.canvasWrap;
    if (!wrap) return;
    const rect = wrap.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    this.cssW = Math.max(200, rect.width);
    this.cssH = Math.max(140, rect.height);
    this.dpr = dpr;
    this.els.canvas.width = Math.max(1, Math.floor(this.cssW * dpr));
    this.els.canvas.height = Math.max(1, Math.floor(this.cssH * dpr));
    this.draw();
  }

  _matTransform() {
    const ts = this.unit?.tokens_state;
    const mw = ts?.width || 640;
    const mh = ts?.height || 300;
    const pad = 6;
    const scale = Math.min((this.cssW - pad * 2) / mw, (this.cssH - pad * 2) / mh);
    const ox = (this.cssW - mw * scale) / 2;
    const oy = (this.cssH - mh * scale) / 2;
    this.scale = Math.max(0.2, scale);
    this.ox = ox;
    this.oy = oy;
    return { mw, mh, scale: this.scale, ox, oy };
  }

  _clientToMat(ev) {
    const rect = this.els.canvas.getBoundingClientRect();
    const px = ev.clientX - rect.left;
    const py = ev.clientY - rect.top;
    return {
      x: (px - this.ox) / this.scale,
      y: (py - this.oy) / this.scale,
    };
  }

  _hitToken(mx, my) {
    const tokens = this.unit?.tokens_state?.tokens || [];
    for (let i = tokens.length - 1; i >= 0; i--) {
      const t = tokens[i];
      if (Math.hypot(mx - t.x, my - t.y) <= 15) return t;
    }
    return null;
  }

  _bindCanvasEvents() {
    const canvas = this.els.canvas;

    canvas.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0 || !this.unit?.tokens_state) return;
      const pt = this._clientToMat(ev);
      const ts = this.unit.tokens_state;
      const boxes = ts.boxes || [];

      if (this.editBoxesMode) {
        // Hit topmost box
        const hitBox = boxForPoint(boxes, pt.x, pt.y);
        if (hitBox) {
          this.selectedBoxId = hitBox.id;
          const inCorner = pt.x >= hitBox.x + hitBox.w - 18 && pt.y >= hitBox.y + hitBox.h - 18;
          this.dragBox = {
            id: hitBox.id,
            mode: inCorner ? "resize" : "move",
            startMat: pt,
            orig: { x: hitBox.x, y: hitBox.y, w: hitBox.w, h: hitBox.h },
            cur: { x: hitBox.x, y: hitBox.y, w: hitBox.w, h: hitBox.h },
            moved: false,
          };
          canvas.setPointerCapture?.(ev.pointerId);
        } else {
          this.selectedBoxId = null;
        }
        this._syncToolbar();
        this.draw();
        return;
      }

      // Check token hit first
      const hitTok = this._hitToken(pt.x, pt.y);
      if (hitTok) {
        if (ev.shiftKey) {
          if (this.selectedTokenIds.has(hitTok.id)) {
            this.selectedTokenIds.delete(hitTok.id);
          } else {
            this.selectedTokenIds.add(hitTok.id);
          }
          this._syncToolbar();
          this.draw();
          return;
        }
        if (!this.selectedTokenIds.has(hitTok.id)) {
          this.selectedTokenIds.clear();
          this.selectedTokenIds.add(hitTok.id);
        }
        const orig = new Map();
        const curOffsets = new Map();
        for (const t of ts.tokens || []) {
          if (this.selectedTokenIds.has(t.id)) {
            orig.set(t.id, { x: t.x, y: t.y });
            curOffsets.set(t.id, { x: t.x, y: t.y });
          }
        }
        this.dragTokens = { startMat: pt, orig, curOffsets, moved: false };
        canvas.setPointerCapture?.(ev.pointerId);
        this._syncToolbar();
        this.draw();
        return;
      }

      // Double-click a box header selects all tokens currently resting inside that box!
      const hitBox = boxForPoint(boxes, pt.x, pt.y);
      const now = performance.now();
      if (hitBox && pt.y <= hitBox.y + 28) {
        if (this._lastHeaderClick.boxId === hitBox.id && now - this._lastHeaderClick.ts < 360) {
          this._lastHeaderClick = { boxId: null, ts: 0 };
          if (!ev.shiftKey) this.selectedTokenIds.clear();
          for (const t of ts.tokens || []) {
            if (boxForPoint(boxes, t.x, t.y)?.id === hitBox.id) {
              this.selectedTokenIds.add(t.id);
            }
          }
          this._syncToolbar();
          this.draw();
          return;
        }
        this._lastHeaderClick = { boxId: hitBox.id, ts: now };
      }

      // Otherwise begin a marquee selection box right on the paper (even inside boxes!)
      this.marquee = {
        x0: pt.x,
        y0: pt.y,
        x1: pt.x,
        y1: pt.y,
        additive: ev.shiftKey,
        baseSel: new Set(ev.shiftKey ? this.selectedTokenIds : []),
      };
      if (!ev.shiftKey) this.selectedTokenIds.clear();
      canvas.setPointerCapture?.(ev.pointerId);
      this._syncToolbar();
      this.draw();
    });

    canvas.addEventListener("pointermove", (ev) => {
      if (!this.unit?.tokens_state) return;
      const pt = this._clientToMat(ev);
      const ts = this.unit.tokens_state;
      const mw = ts.width || 640;
      const mh = ts.height || 300;

      if (this.dragBox && this.canEdit) {
        const dx = pt.x - this.dragBox.startMat.x;
        const dy = pt.y - this.dragBox.startMat.y;
        if (Math.hypot(dx, dy) > 2) this.dragBox.moved = true;
        if (this.dragBox.mode === "move") {
          this.dragBox.cur.x = Math.round(clamp(this.dragBox.orig.x + dx, 4, mw - this.dragBox.orig.w - 4));
          this.dragBox.cur.y = Math.round(clamp(this.dragBox.orig.y + dy, 4, mh - this.dragBox.orig.h - 4));
        } else {
          this.dragBox.cur.w = Math.round(clamp(this.dragBox.orig.w + dx, 76, mw - this.dragBox.orig.x - 4));
          this.dragBox.cur.h = Math.round(clamp(this.dragBox.orig.h + dy, 56, mh - this.dragBox.orig.y - 4));
        }
        this.draw();
        return;
      }

      if (this.dragTokens && this.canEdit) {
        const dx = pt.x - this.dragTokens.startMat.x;
        const dy = pt.y - this.dragTokens.startMat.y;
        if (Math.hypot(dx, dy) > 2) this.dragTokens.moved = true;
        for (const [id, o] of this.dragTokens.orig.entries()) {
          this.dragTokens.curOffsets.set(id, {
            x: Math.round(clamp(o.x + dx, 13, mw - 13) * 10) / 10,
            y: Math.round(clamp(o.y + dy, 13, mh - 13) * 10) / 10,
          });
        }
        this.draw();
        return;
      }

      if (this.marquee) {
        this.marquee.x1 = pt.x;
        this.marquee.y1 = pt.y;
        const minX = Math.min(this.marquee.x0, this.marquee.x1);
        const maxX = Math.max(this.marquee.x0, this.marquee.x1);
        const minY = Math.min(this.marquee.y0, this.marquee.y1);
        const maxY = Math.max(this.marquee.y0, this.marquee.y1);
        this.selectedTokenIds = new Set(this.marquee.baseSel);
        for (const t of ts.tokens || []) {
          if (t.x >= minX && t.x <= maxX && t.y >= minY && t.y <= maxY) {
            this.selectedTokenIds.add(t.id);
          }
        }
        this._syncToolbar();
        this.draw();
        return;
      }

      // Hover cursor hints
      if (this.editBoxesMode) {
        const hitBox = boxForPoint(ts.boxes || [], pt.x, pt.y);
        if (hitBox && pt.x >= hitBox.x + hitBox.w - 18 && pt.y >= hitBox.y + hitBox.h - 18) {
          canvas.style.cursor = "nwse-resize";
        } else if (hitBox) {
          canvas.style.cursor = "move";
        } else {
          canvas.style.cursor = "default";
        }
      } else {
        const hitTok = this._hitToken(pt.x, pt.y);
        canvas.style.cursor = hitTok ? (this.canEdit ? "grab" : "default") : "crosshair";
      }
    });

    const finish = () => {
      if (this.dragBox) {
        const db = this.dragBox;
        this.dragBox = null;
        if (db.moved && this.canEdit) {
          const origBox = (this.unit?.tokens_state?.boxes || []).find((b) => b.id === db.id);
          if (origBox) {
            this._upsertBox({ ...origBox, ...db.cur });
          }
        }
        this.draw();
        return;
      }
      if (this.dragTokens) {
        const dt = this.dragTokens;
        this.dragTokens = null;
        if (dt.moved && this.canEdit) {
          const moves = [];
          for (const [id, pos] of dt.curOffsets.entries()) {
            moves.push({ id, x: pos.x, y: pos.y });
          }
          // Apply optimistically to local copy so there's zero snap-back flicker before SSE arrives
          const tokById = new Map((this.unit?.tokens_state?.tokens || []).map((t) => [t.id, t]));
          for (const m of moves) {
            const t = tokById.get(m.id);
            if (t) {
              t.x = m.x;
              t.y = m.y;
            }
          }
          sfx.tokenClink?.();
          this.onAction({ action: "tokens_move", combatant_id: this.unit.id, moves });
        }
        this.draw();
        return;
      }
      if (this.marquee) {
        this.marquee = null;
        this._syncToolbar();
        this.draw();
      }
    };

    canvas.addEventListener("pointerup", finish);
    canvas.addEventListener("pointercancel", finish);
  }

  draw() {
    const ctx = this.ctx;
    if (!ctx) return;
    const ts = this.unit?.tokens_state;
    const isLight = this.theme === "light";

    ctx.save();
    ctx.scale(this.dpr, this.dpr);
    ctx.fillStyle = isLight ? "#eae1ce" : "#0e1520";
    ctx.fillRect(0, 0, this.cssW, this.cssH);

    if (!ts) {
      ctx.restore();
      return;
    }

    const { mw, mh, scale, ox, oy } = this._matTransform();
    ctx.translate(ox, oy);
    ctx.scale(scale, scale);

    // Drafting paper background sheet
    ctx.fillStyle = isLight ? "#fbf6eb" : "#121b28";
    ctx.beginPath();
    ctx.roundRect(0, 0, mw, mh, 10);
    ctx.fill();
    ctx.strokeStyle = isLight ? "#cfc1a5" : "#28394f";
    ctx.lineWidth = 1.4;
    ctx.stroke();

    // Tactile dot grid on paper
    ctx.fillStyle = isLight ? "rgba(110, 95, 70, 0.22)" : "rgba(142, 160, 181, 0.16)";
    for (let y = 20; y < mh; y += 20) {
      for (let x = 20; x < mw; x += 20) {
        ctx.fillRect(x - 0.8, y - 0.8, 1.6, 1.6);
      }
    }

    const boxes = (ts.boxes || []).map((b) =>
      this.dragBox && this.dragBox.id === b.id ? { ...b, ...this.dragBox.cur } : b
    );
    const tokens = (ts.tokens || []).map((t) => {
      const ov = this.dragTokens?.curOffsets?.get(t.id);
      return ov ? { ...t, x: ov.x, y: ov.y, _lifted: true } : t;
    });

    // Geometric count per box (only displayed if show_counts is on)
    const counts = new Map(boxes.map((b) => [b.id, 0]));
    for (const t of tokens) {
      const hit = boxForPoint(boxes, t.x, t.y);
      if (hit) counts.set(hit.id, (counts.get(hit.id) || 0) + 1);
    }

    // Draw organizational boxes
    for (const b of boxes) {
      const p = pal(b.color);
      const isEditSel = this.editBoxesMode && this.selectedBoxId === b.id;
      ctx.save();
      ctx.fillStyle = isLight ? p.fillLight : p.fillDark;
      ctx.beginPath();
      ctx.roundRect(b.x, b.y, b.w, b.h, 8);
      ctx.fill();

      ctx.strokeStyle = isEditSel ? "#e5a93c" : p.stroke;
      ctx.lineWidth = isEditSel ? 2.4 : 1.4;
      if (this.editBoxesMode) ctx.setLineDash([5, 3]);
      ctx.stroke();
      ctx.setLineDash([]);

      // Subtle header underline
      ctx.beginPath();
      ctx.moveTo(b.x + 8, b.y + 23);
      ctx.lineTo(b.x + b.w - 8, b.y + 23);
      ctx.strokeStyle = isLight ? "rgba(0,0,0,0.08)" : "rgba(255,255,255,0.08)";
      ctx.lineWidth = 1;
      ctx.stroke();

      // Box title
      ctx.fillStyle = isLight ? p.textLight : p.textDark;
      ctx.font = "700 12px -apple-system, sans-serif";
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillText(b.label || "Box", b.x + 10, b.y + 13);

      // Geometric count badge (purely visual tally; toggleable off for manual counting!)
      if (ts.show_counts !== false) {
        const cntStr = String(counts.get(b.id) || 0);
        ctx.font = "700 11px ui-monospace, monospace";
        const tw = Math.max(18, ctx.measureText(cntStr).width + 10);
        ctx.fillStyle = isLight ? "rgba(255,255,255,0.75)" : "rgba(12,18,26,0.65)";
        ctx.beginPath();
        ctx.roundRect(b.x + b.w - tw - 7, b.y + 4, tw, 16, 8);
        ctx.fill();
        ctx.strokeStyle = p.stroke;
        ctx.lineWidth = 0.9;
        ctx.stroke();
        ctx.fillStyle = isLight ? p.textLight : p.textDark;
        ctx.textAlign = "center";
        ctx.fillText(cntStr, b.x + b.w - tw / 2 - 7, b.y + 12.5);
      }

      // Resize corner handle when in Edit Boxes mode
      if (this.editBoxesMode) {
        ctx.beginPath();
        ctx.moveTo(b.x + b.w - 13, b.y + b.h - 3);
        ctx.lineTo(b.x + b.w - 3, b.y + b.h - 3);
        ctx.lineTo(b.x + b.w - 3, b.y + b.h - 13);
        ctx.closePath();
        ctx.fillStyle = isEditSel ? "#e5a93c" : p.stroke;
        ctx.fill();
      }
      ctx.restore();
    }

    // Draw tokens (non-selected first, lifted/selected on top)
    const drawOrder = [...tokens].sort((a, b) => {
      const sa = this.selectedTokenIds.has(a.id) ? 1 : 0;
      const sb = this.selectedTokenIds.has(b.id) ? 1 : 0;
      return sa - sb;
    });
    for (const t of drawOrder) {
      const p = pal(t.color);
      const isSel = this.selectedTokenIds.has(t.id);
      const lift = t._lifted ? 2.5 : 0;
      const r = 12.5;
      ctx.save();

      // Drop shadow
      ctx.beginPath();
      ctx.arc(t.x + lift * 0.5, t.y + (t._lifted ? 5 : 2), r, 0, Math.PI * 2);
      ctx.fillStyle = t._lifted ? "rgba(0,0,0,0.45)" : "rgba(0,0,0,0.28)";
      ctx.fill();

      const cx = t.x;
      const cy = t.y - lift;

      // Selection halo
      if (isSel) {
        ctx.beginPath();
        ctx.arc(cx, cy, r + 3.2, 0, Math.PI * 2);
        ctx.strokeStyle = "#e5a93c";
        ctx.lineWidth = 2.4;
        ctx.stroke();
      }

      // Tactile token chip body
      const grad = ctx.createRadialGradient(cx - 4, cy - 4.5, 1.5, cx, cy, r);
      grad.addColorStop(0, p.chipHi);
      grad.addColorStop(0.45, p.chip);
      grad.addColorStop(1, p.chipEdge);
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.fillStyle = grad;
      ctx.fill();
      ctx.strokeStyle = isSel ? "#fff6d6" : "rgba(0,0,0,0.4)";
      ctx.lineWidth = 1.2;
      ctx.stroke();

      // Inner coin ridge
      ctx.beginPath();
      ctx.arc(cx, cy, r - 3.6, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(255, 255, 255, 0.34)";
      ctx.lineWidth = 1;
      ctx.stroke();

      if (t.label) {
        ctx.fillStyle = "#0b1118";
        ctx.font = "800 8px ui-monospace, monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(t.label, cx, cy + 0.5);
      }
      ctx.restore();
    }

    // Marquee drag box
    if (this.marquee) {
      const x = Math.min(this.marquee.x0, this.marquee.x1);
      const y = Math.min(this.marquee.y0, this.marquee.y1);
      const w = Math.abs(this.marquee.x1 - this.marquee.x0);
      const h = Math.abs(this.marquee.y1 - this.marquee.y0);
      ctx.save();
      ctx.fillStyle = "rgba(229, 169, 60, 0.14)";
      ctx.fillRect(x, y, w, h);
      ctx.strokeStyle = "#e5a93c";
      ctx.lineWidth = 1.5;
      ctx.setLineDash([5, 3]);
      ctx.strokeRect(x, y, w, h);
      ctx.restore();
    }

    ctx.restore();
  }
}

// ============================================================================
// TRACKER B: PAPERCLIPS ON A NUMBER LINE
// ============================================================================

class PaperclipTrackView {
  constructor(container, onAction) {
    this.container = container;
    this.onAction = onAction;
    this.unit = null;
    this.canEdit = true;
    this.theme = "dark";

    this.selectedClipId = null;
    this.selectedTrack = "clips"; // "clips" | "hp"
    this._selectNewestClip = false;
    this.dragState = null; // { clipId, track, startVal, curVal, el, trackEl }
    this._optimisticClip = new Map(); // `${track}:${id}` -> val

    this._mount();
  }

  _mount() {
    this.container.innerHTML = `
      <div class="pc-wrap">
        <div class="tm-toolbar">
          <div class="tm-tool-grp">
            <button type="button" class="btn btn-ghost btn-xs" id="pc-add-clip">+ Add Clip</button>
            <label class="pc-max-lbl" title="Highest integer tick on the stamina strip (10–60)">
              Max Tick
              <input type="number" id="pc-max-tick" min="10" max="60" value="24" class="pc-max-input" />
            </label>
          </div>
          <div class="tm-tool-grp">
            <label class="tm-check" title="Show floating change badge while dragging a paperclip">
              <input type="checkbox" id="pc-show-delta" checked />
              <span>Drag Δ</span>
            </label>
            <label class="tm-check" title="Show secondary HP paperclip number line">
              <input type="checkbox" id="pc-hp-toggle" checked />
              <span>HP Strip</span>
            </label>
          </div>
        </div>

        <div class="pc-strips">
          <div class="pc-strip-card">
            <div class="pc-strip-title">Stamina Number Line <span class="pc-strip-hint">Drag clips · click clip + ←/→ arrows or click any tick</span></div>
            <div class="pc-ruler-host" id="pc-stam-host"></div>
          </div>

          <div class="pc-strip-card" id="pc-hp-card">
            <div class="pc-strip-title">HP Number Line <span class="pc-strip-hint" id="pc-hp-hint"></span></div>
            <div class="pc-ruler-host" id="pc-hp-host"></div>
          </div>
        </div>

        <div class="tm-box-editor hidden" id="pc-clip-editor">
          <span class="tm-ed-lbl">Clip:</span>
          <input type="text" id="pc-clip-name" class="tm-box-name" maxlength="18" placeholder="Clip label" />
          <div class="tm-swatch-row" id="pc-clip-colors"></div>
          <button type="button" class="btn btn-ghost btn-xs" id="pc-clip-edge" title="Flip clip between top and bottom edge">Flip Edge</button>
          <button type="button" class="btn-mini" id="pc-clip-dec" title="Move clip −1">−</button>
          <button type="button" class="btn-mini" id="pc-clip-inc" title="Move clip +1">+</button>
          <button type="button" class="btn btn-danger btn-xs" id="pc-clip-del">Remove</button>
        </div>
      </div>
    `;

    const q = (id) => this.container.querySelector(`#${id}`);
    this.els = {
      addClip: q("pc-add-clip"),
      maxTick: q("pc-max-tick"),
      showDelta: q("pc-show-delta"),
      hpToggle: q("pc-hp-toggle"),
      stamHost: q("pc-stam-host"),
      hpCard: q("pc-hp-card"),
      hpHint: q("pc-hp-hint"),
      hpHost: q("pc-hp-host"),
      editor: q("pc-clip-editor"),
      clipName: q("pc-clip-name"),
      clipColors: q("pc-clip-colors"),
      clipEdge: q("pc-clip-edge"),
      clipDec: q("pc-clip-dec"),
      clipInc: q("pc-clip-inc"),
      clipDel: q("pc-clip-del"),
    };

    this.els.clipColors.innerHTML = TRACKER_COLORS.map(
      (c) =>
        `<button type="button" class="tm-swatch" data-clip-col="${c}" style="background:${pal(c).stroke}" title="Clip color: ${c}"></button>`
    ).join("");
    this.els.clipColors.querySelectorAll("[data-clip-col]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const c = this._selectedClip();
        if (!c || !this.canEdit) return;
        const typedLabel = this.els.clipName.value.trim();
        this.onAction({
          action: "clip_update",
          combatant_id: this.unit.id,
          track: this.selectedTrack === "hp" ? "hp" : "stamina",
          clip_id: c.id,
          label: typedLabel || c.label,
          color: btn.dataset.clipCol,
        });
      });
    });

    this.els.addClip.addEventListener("click", () => {
      if (!this.unit || !this.canEdit) return;
      const n = (this.unit.paperclips_state?.clips || []).length + 1;
      this._selectNewestClip = true;
      this.onAction({
        action: "clip_add",
        combatant_id: this.unit.id,
        track: "stamina",
        label: `Clip ${n}`,
        color: TRACKER_COLORS[n % TRACKER_COLORS.length],
        edge: n % 2 === 0 ? "bottom" : "top",
        value: 0,
      });
    });

    this.els.maxTick.addEventListener("change", () => {
      if (!this.unit || !this.canEdit) return;
      const v = clamp(Number.parseInt(this.els.maxTick.value, 10) || 24, 10, 60);
      this.onAction({
        action: "paperclips_settings",
        combatant_id: this.unit.id,
        max_tick: v,
      });
    });
    this.els.showDelta.addEventListener("change", () => {
      if (!this.unit || !this.canEdit) return;
      this.onAction({
        action: "paperclips_settings",
        combatant_id: this.unit.id,
        show_delta: this.els.showDelta.checked,
      });
    });
    this.els.hpToggle.addEventListener("change", () => {
      if (!this.unit || !this.canEdit) return;
      this.onAction({
        action: "paperclips_settings",
        combatant_id: this.unit.id,
        hp_track_enabled: this.els.hpToggle.checked,
      });
    });

    this.els.clipName.addEventListener("change", () => {
      const c = this._selectedClip();
      const val = this.els.clipName.value.trim();
      if (!c || !val || !this.canEdit) return;
      this.onAction({
        action: "clip_update",
        combatant_id: this.unit.id,
        track: this.selectedTrack === "hp" ? "hp" : "stamina",
        clip_id: c.id,
        label: val,
      });
    });
    this.els.clipEdge.addEventListener("click", () => {
      const c = this._selectedClip();
      if (!c || !this.canEdit) return;
      const typedLabel = this.els.clipName.value.trim();
      this.onAction({
        action: "clip_update",
        combatant_id: this.unit.id,
        track: this.selectedTrack === "hp" ? "hp" : "stamina",
        clip_id: c.id,
        label: typedLabel || c.label,
        edge: c.edge === "top" ? "bottom" : "top",
      });
    });
    this.els.clipDec.addEventListener("click", (ev) => this._nudgeSelected(ev.shiftKey ? -5 : -1));
    this.els.clipInc.addEventListener("click", (ev) => this._nudgeSelected(ev.shiftKey ? 5 : 1));
    this.els.clipDel.addEventListener("click", () => {
      const c = this._selectedClip();
      if (!c || !this.canEdit) return;
      const delId = c.id;
      const trk = this.selectedTrack === "hp" ? "hp" : "stamina";
      this.selectedClipId = null;
      this.onAction({
        action: "clip_delete",
        combatant_id: this.unit.id,
        track: trk,
        clip_id: delId,
      });
    });
  }

  destroy() {}

  setState(unit, canEdit, theme) {
    if (this.unit?.id !== unit?.id) {
      this.selectedClipId = null;
      this._optimisticClip.clear();
    }
    this.unit = unit;
    this.canEdit = canEdit;
    this.theme = theme;
    // Reconcile optimistic values
    const ps = unit?.paperclips_state;
    if (ps) {
      if (this._selectNewestClip && (ps.clips || []).length) {
        this._selectNewestClip = false;
        this.selectedTrack = "clips";
        this.selectedClipId = ps.clips[ps.clips.length - 1].id;
      }
      for (const c of ps.clips || []) {
        if (this._optimisticClip.get(`clips:${c.id}`) === c.value) {
          this._optimisticClip.delete(`clips:${c.id}`);
        }
      }
      for (const c of ps.hp_clips || []) {
        if (this._optimisticClip.get(`hp:${c.id}`) === c.value) {
          this._optimisticClip.delete(`hp:${c.id}`);
        }
      }
    }
    if (!this.dragState) {
      this._render();
    }
  }

  handleKey(ev) {
    if (!this.selectedClipId || !this.canEdit) return;
    if (ev.key === "ArrowLeft") {
      ev.preventDefault();
      this._nudgeSelected(ev.shiftKey ? -5 : -1);
    } else if (ev.key === "ArrowRight") {
      ev.preventDefault();
      this._nudgeSelected(ev.shiftKey ? 5 : 1);
    } else if (ev.key === "Escape") {
      this.selectedClipId = null;
      this._renderEditor();
      this._render();
    }
  }

  _selectedClip() {
    const ps = this.unit?.paperclips_state;
    if (!ps || !this.selectedClipId) return null;
    const arr = this.selectedTrack === "hp" ? ps.hp_clips || [] : ps.clips || [];
    return arr.find((c) => c.id === this.selectedClipId) || null;
  }

  _clipBounds(track) {
    const ps = this.unit?.paperclips_state;
    if (track === "hp") {
      const lim = Math.max(20, (this.unit?.hp_max || 14) + 4);
      return { min: -lim, max: lim };
    }
    return { min: 0, max: ps?.max_tick || 24 };
  }

  _nudgeSelected(delta) {
    const c = this._selectedClip();
    if (!c || !this.canEdit) return;
    const trk = this.selectedTrack;
    const key = `${trk}:${c.id}`;
    const cur = this._optimisticClip.has(key) ? this._optimisticClip.get(key) : c.value;
    const { min, max } = this._clipBounds(trk);
    const next = clamp(cur + delta, min, max);
    if (next === cur) return;
    this._optimisticClip.set(key, next);
    sfx.clipClick?.();
    this._render();
    this.onAction({
      action: "clip_move",
      combatant_id: this.unit.id,
      track: trk === "hp" ? "hp" : "stamina",
      clip_id: c.id,
      value: next,
    });
  }

  _render() {
    const ps = this.unit?.paperclips_state;
    if (!ps) return;
    const e = this.els;
    const dis = !this.canEdit;
    e.addClip.disabled = dis;
    e.maxTick.disabled = dis;
    e.showDelta.disabled = dis;
    e.hpToggle.disabled = dis;
    if (document.activeElement !== e.maxTick) {
      e.maxTick.value = String(ps.max_tick || 24);
    }
    e.showDelta.checked = ps.show_delta !== false;
    e.hpToggle.checked = ps.hp_track_enabled !== false;

    this._renderStrip(e.stamHost, {
      track: "clips",
      min: 0,
      max: ps.max_tick || 24,
      clips: ps.clips || [],
      showDelta: ps.show_delta !== false,
      deathMark: null,
      zeroDivider: false,
    });

    const showHp = ps.hp_track_enabled !== false;
    e.hpCard.classList.toggle("hidden", !showHp);
    if (showHp) {
      const hpMax = this.unit.hp_max || 14;
      const lim = Math.max(20, hpMax + 4);
      e.hpHint.textContent =
        this.unit.hp_death != null ? `Max ${hpMax} · Death ${this.unit.hp_death}` : `Max ${hpMax}`;
      this._renderStrip(e.hpHost, {
        track: "hp",
        min: -lim,
        max: lim,
        clips: ps.hp_clips || [],
        showDelta: ps.show_delta !== false,
        deathMark: this.unit.hp_death,
        zeroDivider: true,
      });
    }

    this._renderEditor();
  }

  _renderEditor() {
    const e = this.els;
    const c = this._selectedClip();
    e.editor.classList.toggle("hidden", !c);
    if (!c) return;
    if (document.activeElement !== e.clipName) {
      e.clipName.value = c.label || "";
    }
    e.clipName.disabled = !this.canEdit;
    e.clipEdge.disabled = !this.canEdit;
    e.clipDec.disabled = !this.canEdit;
    e.clipInc.disabled = !this.canEdit;
    e.clipDel.disabled = !this.canEdit;
    e.clipColors.querySelectorAll("[data-clip-col]").forEach((b) => {
      b.classList.toggle("active", b.dataset.clipCol === c.color);
    });
  }

  _renderStrip(host, cfg) {
    const { track, min, max, clips, showDelta, deathMark, zeroDivider } = cfg;
    const span = Math.max(1, max - min);
    const pctOf = (v) => ((clamp(v, min, max) - min) / span) * 100;

    // Resolve live values (with optimistic updates)
    const liveClips = clips.map((c) => {
      const key = `${track}:${c.id}`;
      const val = this._optimisticClip.has(key) ? this._optimisticClip.get(key) : c.value;
      return { ...c, value: val };
    });

    // Assign vertical tier per edge so adjacent/same-value clips never hide each other
    const assignTiers = (edge) => {
      const list = liveClips
        .filter((c) => (c.edge || "top") === edge)
        .sort((a, b) => a.value - b.value || String(a.id).localeCompare(String(b.id)));
      const tierEnds = [];
      const tiers = new Map();
      const minGap = Math.max(1.8, span * 0.09);
      for (const c of list) {
        let t = 0;
        while (tierEnds[t] !== undefined && c.value - tierEnds[t] < minGap) {
          t++;
        }
        tierEnds[t] = c.value;
        tiers.set(c.id, t);
      }
      return tiers;
    };
    const topTiers = assignTiers("top");
    const botTiers = assignTiers("bottom");
    const maxTopTier = Math.max(0, ...topTiers.values());
    const maxBotTier = Math.max(0, ...botTiers.values());

    // Soft visual fill for Ready clip on stamina track (purely decorative!)
    let fillHtml = "";
    if (track === "clips") {
      const ready = liveClips.find((c) => c.id === "ready" || c.label.toLowerCase() === "ready");
      if (ready && ready.value > 0) {
        fillHtml += `<div class="pc-bar-fill" style="left:0%;width:${pctOf(ready.value)}%"></div>`;
      }
      const maxC = liveClips.find((c) => c.id === "max" || c.label.toLowerCase() === "max");
      if (maxC) {
        fillHtml += `<div class="pc-cap-line" style="left:${pctOf(maxC.value)}%"></div>`;
      }
    } else if (zeroDivider) {
      const zPct = pctOf(0);
      fillHtml += `<div class="pc-neg-zone" style="left:0%;width:${zPct}%"></div>`;
      fillHtml += `<div class="pc-zero-line" style="left:${zPct}%"></div>`;
      if (deathMark != null && deathMark >= min && deathMark <= max) {
        fillHtml += `<div class="pc-death-mark" style="left:${pctOf(deathMark)}%" title="Death threshold (${deathMark})">✕</div>`;
      }
    }

    // Tick marks
    const majorStep = span > 36 ? 5 : 5;
    const ticksHtml = [];
    for (let v = min; v <= max; v++) {
      const isMajor = v % majorStep === 0 || v === min || v === max;
      const cls = isMajor ? "pc-tick is-major" : "pc-tick";
      ticksHtml.push(
        `<div class="${cls}" style="left:${pctOf(v)}%">${
          isMajor ? `<span class="pc-tick-num">${v}</span>` : ""
        }</div>`
      );
    }

    // Paperclip handles (authentic bent wire + colored flag)
    const clipsHtml = liveClips
      .map((c) => {
        const edge = c.edge === "bottom" ? "bottom" : "top";
        const tier = edge === "top" ? topTiers.get(c.id) || 0 : botTiers.get(c.id) || 0;
        const p = pal(c.color);
        const isSel = this.selectedTrack === track && this.selectedClipId === c.id;
        const offsetPx = tier * 24;
        const stylePos =
          edge === "top"
            ? `left:${pctOf(c.value)}%;bottom:calc(100% + ${offsetPx}px)`
            : `left:${pctOf(c.value)}%;top:calc(100% + ${offsetPx}px)`;
        return `<div class="pc-clip pc-clip-${edge} ${isSel ? "is-selected" : ""}" data-clip-id="${esc(c.id)}" data-track="${track}" style="${stylePos};--clip-col:${p.stroke};--clip-bg:${p.chipEdge}" title="${esc(c.label)}: ${c.value} (drag or click to select)">
          <span class="pc-clip-wire" aria-hidden="true"></span>
          <span class="pc-clip-flag">
            <span class="pc-clip-lbl">${esc(c.label)}</span>
            <strong class="pc-clip-val">${c.value}</strong>
          </span>
        </div>`;
      })
      .join("");

    const topPad = 36 + maxTopTier * 24;
    const botPad = 34 + maxBotTier * 24;

    host.innerHTML = `
      <div class="pc-ruler-stage" style="padding-top:${topPad}px;padding-bottom:${botPad}px">
        <div class="pc-ruler-bar" data-ruler-track="${track}">
          ${fillHtml}
          <div class="pc-ticks">${ticksHtml.join("")}</div>
          ${clipsHtml}
          <div class="pc-drag-pill hidden"></div>
        </div>
      </div>
    `;

    const barEl = host.querySelector(".pc-ruler-bar");
    const dragPill = host.querySelector(".pc-drag-pill");

    const clientXToVal = (clientX) => {
      const rect = barEl.getBoundingClientRect();
      if (rect.width <= 1) return min;
      const frac = clamp((clientX - rect.left) / rect.width, 0, 1);
      return Math.round(min + frac * span);
    };

    // Click empty bar to jump selected clip straight to that tick
    barEl.addEventListener("pointerdown", (ev) => {
      if (ev.target.closest(".pc-clip")) return;
      if (!this.canEdit) return;
      if (this.selectedClipId && this.selectedTrack === track) {
        const val = clientXToVal(ev.clientX);
        const key = `${track}:${this.selectedClipId}`;
        this._optimisticClip.set(key, val);
        sfx.clipClick?.();
        this._render();
        this.onAction({
          action: "clip_move",
          combatant_id: this.unit.id,
          track: track === "hp" ? "hp" : "stamina",
          clip_id: this.selectedClipId,
          value: val,
        });
      }
    });

    // Drag individual paperclips
    barEl.querySelectorAll(".pc-clip").forEach((clipEl) => {
      const clipId = clipEl.dataset.clipId;
      clipEl.addEventListener("pointerdown", (ev) => {
        if (ev.button !== 0) return;
        ev.stopPropagation();
        this.selectedTrack = track;
        this.selectedClipId = clipId;
        this._renderEditor();
        barEl.querySelectorAll(".pc-clip").forEach((el) => {
          el.classList.toggle("is-selected", el.dataset.clipId === clipId);
        });
        if (!this.canEdit) return;

        const origClip = liveClips.find((c) => c.id === clipId);
        const startVal = origClip ? origClip.value : 0;
        const state = {
          clipId,
          track,
          startVal,
          curVal: startVal,
          moved: false,
          startX: ev.clientX,
        };
        this.dragState = state;
        clipEl.classList.add("is-dragging");
        clipEl.setPointerCapture?.(ev.pointerId);

        const onMove = (me) => {
          if (Math.abs(me.clientX - state.startX) > 3) state.moved = true;
          const v = clientXToVal(me.clientX);
          if (v !== state.curVal) {
            state.curVal = v;
            clipEl.style.left = `${pctOf(v)}%`;
            const valSpan = clipEl.querySelector(".pc-clip-val");
            if (valSpan) valSpan.textContent = String(v);
            if (showDelta && dragPill) {
              const d = v - state.startVal;
              const ds = d > 0 ? `+${d}` : String(d);
              dragPill.textContent = `${origClip?.label || "Clip"}: ${state.startVal} → ${v} (${ds})`;
              dragPill.style.left = `${pctOf(v)}%`;
              dragPill.classList.remove("hidden");
            }
          }
        };

        const onUp = () => {
          clipEl.removeEventListener("pointermove", onMove);
          clipEl.removeEventListener("pointerup", onUp);
          clipEl.removeEventListener("pointercancel", onUp);
          clipEl.classList.remove("is-dragging");
          if (dragPill) dragPill.classList.add("hidden");
          this.dragState = null;

          if (state.curVal !== state.startVal) {
            this._optimisticClip.set(`${track}:${clipId}`, state.curVal);
            sfx.clipClick?.();
            this._render();
            this.onAction({
              action: "clip_move",
              combatant_id: this.unit.id,
              track: track === "hp" ? "hp" : "stamina",
              clip_id: clipId,
              value: state.curVal,
            });
          } else {
            this._render();
          }
        };

        clipEl.addEventListener("pointermove", onMove);
        clipEl.addEventListener("pointerup", onUp);
        clipEl.addEventListener("pointercancel", onUp);
      });
    });
  }
}

// ============================================================================
// TRACKER C: MANUAL PENCIL & NUMBERS SHEET
// ============================================================================

class NumbersTrackerView {
  constructor(container, onAction) {
    this.container = container;
    this.onAction = onAction;
    this.unit = null;
    this.canEdit = true;
    this._optimistic = new Map();
    this._mount();
  }

  _mount() {
    const fields = [
      { key: "ready", label: "Ready Stamina", accent: "teal" },
      { key: "max_stam", label: "Max Stamina", accent: "crimson" },
      { key: "held", label: "Held Stamina", accent: "amber" },
      { key: "returning", label: "Returning Stamina", accent: "violet" },
    ];
    this.container.innerHTML = `
      <div class="num-wrap">
        <div class="num-grid">
          ${fields
            .map(
              (f) => `<div class="num-card num-card-${f.accent}">
                <div class="num-label">${f.label}</div>
                <div class="num-controls">
                  <button type="button" class="btn-mini" data-num-step="${f.key}" data-delta="-1" title="−1 (Shift for −5)">−</button>
                  <input type="number" class="num-input" id="num-inp-${f.key}" data-num-field="${f.key}" />
                  <button type="button" class="btn-mini" data-num-step="${f.key}" data-delta="1" title="+1 (Shift for +5)">+</button>
                </div>
              </div>`
            )
            .join("")}
        </div>
        <div class="num-notes">
          <div class="field">
            <label for="num-hold-notes">Active Holds / Allocations</label>
            <input id="num-hold-notes" type="text" maxlength="200" placeholder="e.g. 2s on spearman, 1s reach hold..." />
          </div>
          <div class="field">
            <label for="num-notes">Scratchpad Notes</label>
            <textarea id="num-notes" rows="2" maxlength="200" placeholder="Freeform reminders (no rules enforced)..."></textarea>
          </div>
        </div>
      </div>
    `;

    this.inputs = {
      ready: this.container.querySelector("#num-inp-ready"),
      max_stam: this.container.querySelector("#num-inp-max_stam"),
      held: this.container.querySelector("#num-inp-held"),
      returning: this.container.querySelector("#num-inp-returning"),
      hold_notes: this.container.querySelector("#num-hold-notes"),
      notes: this.container.querySelector("#num-notes"),
    };

    for (const key of ["ready", "max_stam", "held", "returning"]) {
      this.inputs[key].addEventListener("change", () => {
        if (!this.unit || !this.canEdit) return;
        const parsed = Number.parseInt(this.inputs[key].value, 10);
        if (Number.isNaN(parsed)) {
          this.inputs[key].value = String(this.unit.numbers_state?.[key] ?? 0);
          return;
        }
        this._optimistic.set(key, parsed);
        this.onAction({
          action: "numbers_update",
          combatant_id: this.unit.id,
          field: key,
          value: parsed,
        });
      });
    }

    this.container.querySelectorAll("[data-num-step]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        if (!this.unit || !this.canEdit) return;
        const key = btn.dataset.numStep;
        const step = Number(btn.dataset.delta) * (ev.shiftKey ? 5 : 1);
        const cur = this._optimistic.has(key)
          ? this._optimistic.get(key)
          : Number(this.unit.numbers_state?.[key] ?? 0);
        const next = cur + step;
        this._optimistic.set(key, next);
        this.inputs[key].value = String(next);
        this.onAction({
          action: "numbers_update",
          combatant_id: this.unit.id,
          field: key,
          value: next,
        });
      });
    });

    for (const key of ["hold_notes", "notes"]) {
      this.inputs[key].addEventListener("change", () => {
        if (!this.unit || !this.canEdit) return;
        this.onAction({
          action: "numbers_update",
          combatant_id: this.unit.id,
          field: key,
          value: this.inputs[key].value,
        });
      });
    }
  }

  destroy() {}

  setState(unit, canEdit) {
    if (this.unit?.id !== unit?.id) {
      this._optimistic.clear();
    }
    this.unit = unit;
    this.canEdit = canEdit;
    const ns = unit?.numbers_state || {};
    for (const key of ["ready", "max_stam", "held", "returning"]) {
      if (this._optimistic.get(key) === ns[key]) this._optimistic.delete(key);
      const val = this._optimistic.has(key) ? this._optimistic.get(key) : (ns[key] ?? 0);
      const inp = this.inputs[key];
      if (document.activeElement !== inp) inp.value = String(val);
      inp.disabled = !canEdit;
    }
    for (const key of ["hold_notes", "notes"]) {
      const inp = this.inputs[key];
      if (document.activeElement !== inp) inp.value = String(ns[key] ?? "");
      inp.disabled = !canEdit;
    }
    this.container.querySelectorAll("[data-num-step]").forEach((b) => {
      b.disabled = !canEdit;
    });
  }

  handleKey() {}
}

// ============================================================================
// HOST CONTROLLER (mounts once, swaps modes seamlessly without losing focus)
// ============================================================================

export class TabletopTrackerHost {
  constructor(onAction) {
    this.onAction = onAction;
    this.slot = null;
    this.mode = null;
    this.view = null;
    this.lastUnit = null;
    this.lastCanEdit = true;
    this.theme = "dark";
  }

  setTheme(theme) {
    this.theme = theme;
    if (this.view && this.lastUnit) {
      this.view.setState(this.lastUnit, this.lastCanEdit, this.theme);
    }
  }

  render(slot, unit, { canEdit = true, theme = "dark" } = {}) {
    this.slot = slot;
    this.lastUnit = unit;
    this.lastCanEdit = canEdit;
    this.theme = theme;
    const desiredMode = unit?.tracker_mode || "tokens";

    if (this.mode !== desiredMode || !this.view) {
      this.view?.destroy?.();
      slot.innerHTML = "";
      this.mode = desiredMode;
      if (desiredMode === "paperclips") {
        this.view = new PaperclipTrackView(slot, this.onAction);
      } else if (desiredMode === "numbers") {
        this.view = new NumbersTrackerView(slot, this.onAction);
      } else {
        this.view = new TokenMatView(slot, this.onAction);
      }
    }
    this.view.setState(unit, canEdit, theme);
  }

  handleKey(ev) {
    this.view?.handleKey?.(ev);
  }
}
