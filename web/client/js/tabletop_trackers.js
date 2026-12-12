// The three manual, zero-rules-enforcement Stamina, HP, and Escalation trackers for Tabletop Sandbox,
// plus `renderUnitTrackerPreview()` for hovering any miniature, roster card, or initiative pill:
// 1. TokenMatView      — freeform drafting-paper mat with 2D physical disc collisions & cursor-bunching
//                        physics, slightly diagonal lines-of-5 default/tidy layout, editable/colorable
//                        boxes (Ready, Spent, Held, Returning, Injured, +custom), and inline HP/Esc boxes.
// 2. PaperclipTrackView — printed cardstock number lines (Stamina, HP, Escalation) with physical bent-wire
//                        paperclips and ZERO auto-calculated clip readouts, deltas, or progress bars.
// 3. NumbersTrackerView — plain un-enforced numeric sheet (HP, Escalation, Ready, Max, Held, Returning)
//                        plus scratchpad notes.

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

const TOKEN_R = 11;
const MIN_TOKEN_DIST = TOKEN_R * 2 + 1.2; // 23.2 logical units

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

/** Shared canvas renderer for a Token Paper Mat (used by both the interactive Desk and the Hover Preview Card). */
function drawTokenMatCanvas(ctx, cssW, cssH, dpr, ts, opts = {}) {
  const {
    theme = "dark",
    boxesOverride = null,
    tokensOverride = null,
    selectedTokenIds = null,
    editBoxesMode = false,
    selectedBoxId = null,
    marquee = null,
    pad = 6,
  } = opts;
  const isLight = theme === "light";

  ctx.save();
  ctx.scale(dpr, dpr);
  ctx.fillStyle = isLight ? "#eae1ce" : "#0e1520";
  ctx.fillRect(0, 0, cssW, cssH);

  if (!ts) {
    ctx.restore();
    return { scale: 1, ox: 0, oy: 0, mw: 640, mh: 332 };
  }

  const mw = ts.width || 640;
  const mh = ts.height || 332;
  const scale = Math.max(0.18, Math.min((cssW - pad * 2) / mw, (cssH - pad * 2) / mh));
  const ox = (cssW - mw * scale) / 2;
  const oy = (cssH - mh * scale) / 2;

  ctx.translate(ox, oy);
  ctx.scale(scale, scale);

  // Drafting paper sheet
  ctx.fillStyle = isLight ? "#fbf6eb" : "#121b28";
  ctx.beginPath();
  ctx.roundRect(0, 0, mw, mh, 10);
  ctx.fill();
  ctx.strokeStyle = isLight ? "#cfc1a5" : "#28394f";
  ctx.lineWidth = 1.4;
  ctx.stroke();

  // Tactile dot grid
  ctx.fillStyle = isLight ? "rgba(110, 95, 70, 0.22)" : "rgba(142, 160, 181, 0.16)";
  for (let y = 20; y < mh; y += 20) {
    for (let x = 20; x < mw; x += 20) {
      ctx.fillRect(x - 0.8, y - 0.8, 1.6, 1.6);
    }
  }

  const boxes = boxesOverride || ts.boxes || [];
  const tokens = tokensOverride || ts.tokens || [];

  // Draw organizational boxes (no auto-calculated token counts!)
  for (const b of boxes) {
    const p = pal(b.color);
    const isEditSel = editBoxesMode && selectedBoxId === b.id;
    ctx.save();
    ctx.fillStyle = isLight ? p.fillLight : p.fillDark;
    ctx.beginPath();
    ctx.roundRect(b.x, b.y, b.w, b.h, 8);
    ctx.fill();

    ctx.strokeStyle = isEditSel ? "#e5a93c" : p.stroke;
    ctx.lineWidth = isEditSel ? 2.4 : 1.4;
    if (editBoxesMode) ctx.setLineDash([5, 3]);
    ctx.stroke();
    ctx.setLineDash([]);

    // Header underline
    ctx.beginPath();
    ctx.moveTo(b.x + 8, b.y + 23);
    ctx.lineTo(b.x + b.w - 8, b.y + 23);
    ctx.strokeStyle = isLight ? "rgba(0,0,0,0.08)" : "rgba(255,255,255,0.08)";
    ctx.lineWidth = 1;
    ctx.stroke();

    // Box label
    ctx.fillStyle = isLight ? p.textLight : p.textDark;
    ctx.font = "700 12px -apple-system, sans-serif";
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(b.label || "Box", b.x + 10, b.y + 13);

    // Resize handle in edit mode
    if (editBoxesMode) {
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

  // Draw physical tokens (lifted/selected on top)
  const drawOrder = [...tokens].sort((a, b) => {
    const la = a._lifted ? 2 : selectedTokenIds?.has(a.id) ? 1 : 0;
    const lb = b._lifted ? 2 : selectedTokenIds?.has(b.id) ? 1 : 0;
    return la - lb;
  });

  for (const t of drawOrder) {
    const p = pal(t.color);
    const isSel = Boolean(selectedTokenIds?.has(t.id));
    const lift = t._lifted ? 3.2 : 0;
    const r = t._lifted ? TOKEN_R * 1.05 : TOKEN_R;
    ctx.save();

    // Drop shadow
    ctx.beginPath();
    ctx.arc(t.x + lift * 0.55, t.y + (t._lifted ? 5.5 : 2), r, 0, Math.PI * 2);
    ctx.fillStyle = t._lifted ? "rgba(0,0,0,0.48)" : "rgba(0,0,0,0.28)";
    ctx.fill();

    const cx = t.x;
    const cy = t.y - lift;

    if (isSel) {
      ctx.beginPath();
      ctx.arc(cx, cy, r + 3, 0, Math.PI * 2);
      ctx.strokeStyle = "#e5a93c";
      ctx.lineWidth = 2.2;
      ctx.stroke();
    }

    const grad = ctx.createRadialGradient(cx - 3.5, cy - 4, 1.5, cx, cy, r);
    grad.addColorStop(0, p.chipHi);
    grad.addColorStop(0.46, p.chip);
    grad.addColorStop(1, p.chipEdge);
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.strokeStyle = isSel ? "#fff6d6" : "rgba(0,0,0,0.42)";
    ctx.lineWidth = 1.2;
    ctx.stroke();

    // Inner coin ridge
    ctx.beginPath();
    ctx.arc(cx, cy, r - 3.2, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(255, 255, 255, 0.34)";
    ctx.lineWidth = 0.95;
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

  // Marquee selection rectangle
  if (marquee) {
    const x = Math.min(marquee.x0, marquee.x1);
    const y = Math.min(marquee.y0, marquee.y1);
    const w = Math.abs(marquee.x1 - marquee.x0);
    const h = Math.abs(marquee.y1 - marquee.y0);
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
  return { scale, ox, oy, mw, mh };
}

/** Shared static HTML builder for a Paperclip Number Line strip (no auto-calculated clip values or fill bars). */
function buildPaperclipStripHtml(cfg) {
  const {
    track,
    min,
    max,
    clips,
    selectedTrack = null,
    selectedClipId = null,
    deathMark = null,
    zeroDivider = false,
    compact = false,
  } = cfg;
  const span = Math.max(1, max - min);
  const pctOf = (v) => ((clamp(v, min, max) - min) / span) * 100;

  const assignTiers = (edge) => {
    const list = clips
      .filter((c) => (c.edge || "top") === edge)
      .sort((a, b) => a.value - b.value || String(a.id).localeCompare(String(b.id)));
    const tierEnds = [];
    const tiers = new Map();
    const minGap = Math.max(1.8, span * (compact ? 0.15 : 0.095));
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

  // Purely printed static markings (zero divider / death threshold on HP strip; NO digital progress fills!)
  let marksHtml = "";
  if (zeroDivider) {
    const zPct = pctOf(0);
    marksHtml += `<div class="pc-neg-zone" style="left:0%;width:${zPct}%"></div>`;
    marksHtml += `<div class="pc-zero-line" style="left:${zPct}%"></div>`;
    if (deathMark != null && deathMark >= min && deathMark <= max) {
      marksHtml += `<div class="pc-death-mark" style="left:${pctOf(deathMark)}%" title="Death threshold (${deathMark})">✕</div>`;
    }
  }

  // Printed integer ticks: crisp legible numerals so you read the value directly off the number line!
  const labelEvery = compact
    ? span <= 12
      ? 2
      : 5
    : span <= 28
    ? 1
    : span <= 44
    ? 2
    : 5;
  const ticksHtml = [];
  for (let v = min; v <= max; v++) {
    const isMajor = v % 5 === 0 || v === 0 || v === min || v === max;
    const showNum = isMajor || v % labelEvery === 0;
    const cls = isMajor ? "pc-tick is-major" : "pc-tick";
    ticksHtml.push(
      `<div class="${cls}" style="left:${pctOf(v)}%">${
        showNum
          ? `<span class="pc-tick-num ${isMajor ? "is-major" : "is-minor"}">${v}</span>`
          : ""
      }</div>`
    );
  }

  // Physical bent-wire paperclips — NO auto-printed value inside the flag!
  const tierStep = compact ? 18 : 22;
  const clipsHtml = clips
    .map((c) => {
      const edge = c.edge === "bottom" ? "bottom" : "top";
      const tier = edge === "top" ? topTiers.get(c.id) || 0 : botTiers.get(c.id) || 0;
      const p = pal(c.color);
      const isSel = selectedTrack === track && selectedClipId === c.id;
      const offsetPx = tier * tierStep;
      const stylePos =
        edge === "top"
          ? `left:${pctOf(c.value)}%;bottom:calc(100% + ${offsetPx}px)`
          : `left:${pctOf(c.value)}%;top:calc(100% + ${offsetPx}px)`;
      const stemH = offsetPx + (compact ? 6 : 8);
      return `<div class="pc-clip pc-clip-${edge} ${isSel ? "is-selected" : ""} ${compact ? "is-compact" : ""}" data-clip-id="${esc(c.id)}" data-track="${track}" style="${stylePos};--clip-col:${p.stroke};--clip-bg:${p.chipEdge}" title="${esc(c.label)}">
        <span class="pc-clip-flag">
          <span class="pc-clip-lbl">${esc(c.label)}</span>
        </span>
        <span class="pc-clip-wire" aria-hidden="true"></span>
        <span class="pc-clip-needle" style="height:${stemH}px" aria-hidden="true"></span>
      </div>`;
    })
    .join("");

  const topPad = (compact ? 24 : 32) + maxTopTier * tierStep;
  const botPad = (compact ? 22 : 30) + maxBotTier * tierStep;

  return `
    <div class="pc-ruler-stage ${compact ? "is-compact" : ""}" style="padding-top:${topPad}px;padding-bottom:${botPad}px">
      <div class="pc-ruler-bar" data-ruler-track="${track}">
        ${marksHtml}
        <div class="pc-ticks">${ticksHtml.join("")}</div>
        ${clipsHtml}
      </div>
    </div>
  `;
}

// ============================================================================
// TRACKER A: FREEFORM PHYSICAL TOKEN PAPER MAT (+ HP & ESC PENCIL BOXES)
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

    // 2D physical token simulation state
    // Map<id, { id, x, y, renderX, renderY, vx, vy, color, label, lifted }>
    this.simTokens = new Map();
    this._dirtySimIds = new Set();
    this._localGraceUntil = 0;

    // Interactive gesture state
    this.dragTokens = null; // { mode: "single"|"bunch", startMat, curMat, ids: Set<string>, moved, origPos: Map }
    this.marquee = null; // { x0, y0, x1, y1, baseSel }
    this.dragBox = null; // { id, mode: "move"|"resize", startMat, orig, cur, moved }
    this._lastHeaderClick = { boxId: null, ts: 0 };

    // Optimistic HP / Esc for inline pencil boxes
    this._optimisticHp = null;
    this._optimisticEsc = null;

    // Canvas transform cache
    this.scale = 1;
    this.ox = 0;
    this.oy = 0;
    this.cssW = 500;
    this.cssH = 260;
    this.dpr = 1;

    this._mount();
    this._loop = this._loop.bind(this);
    this._raf = requestAnimationFrame(this._loop);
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
            <button type="button" class="btn btn-ghost btn-xs" id="tm-tidy" title="Line tokens up in diagonal columns of 5 inside each box">Tidy</button>
          </div>
          <div class="tm-tool-grp">
            <button type="button" class="btn btn-ghost btn-xs" id="tm-add-box" title="Add a custom organizational box">+ Box</button>
            <button type="button" class="btn btn-ghost btn-xs" id="tm-edit-boxes" title="Move, resize, rename, recolor, or delete boxes">✎ Boxes</button>
          </div>
        </div>

        <div class="tm-box-editor hidden" id="tm-box-editor">
          <span class="tm-ed-lbl">Box:</span>
          <input type="text" id="tm-box-name" class="tm-box-name" maxlength="28" placeholder="Box label" />
          <div class="tm-swatch-row" id="tm-box-colors"></div>
          <button type="button" class="btn btn-danger btn-xs" id="tm-box-del">Delete Box</button>
          <span class="tm-ed-hint">Drag box to move · corner to resize</span>
        </div>

        <div class="tm-canvas-wrap" id="tm-canvas-wrap">
          <canvas id="tm-canvas"></canvas>
        </div>

        <div class="tm-vitals-footer">
          <div class="tm-pencil-box" title="Manual HP (un-enforced — type any integer including negative values)">
            <label for="tm-hp-input">HP</label>
            <input id="tm-hp-input" type="number" class="tm-pencil-input" />
            <span id="tm-hp-ref" class="tm-pencil-ref"></span>
          </div>
          <div class="tm-pencil-box" title="Manual Escalation counter">
            <label for="tm-esc-input">Escalation</label>
            <input id="tm-esc-input" type="number" min="0" class="tm-pencil-input tm-pencil-sm" />
            <button type="button" id="tm-esc-reset" class="btn-mini" title="Reset Escalation to 0">↺</button>
          </div>
          <span class="tm-phys-hint">Drag box to select · grab selection to scoop · chips push apart</span>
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
      boxEditor: q("tm-box-editor"),
      boxName: q("tm-box-name"),
      boxColors: q("tm-box-colors"),
      boxDel: q("tm-box-del"),
      canvasWrap: q("tm-canvas-wrap"),
      canvas: q("tm-canvas"),
      hpInput: q("tm-hp-input"),
      hpRef: q("tm-hp-ref"),
      escInput: q("tm-esc-input"),
      escReset: q("tm-esc-reset"),
    };
    this.ctx = this.els.canvas.getContext("2d");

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
      this._localGraceUntil = 0;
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

    // Inline HP & Escalation pencil boxes
    this.els.hpInput.addEventListener("change", () => {
      if (!this.unit || !this.canEdit) return;
      const parsed = Number.parseInt(this.els.hpInput.value, 10);
      if (Number.isNaN(parsed)) {
        this.els.hpInput.value = String(this.unit.hp);
        return;
      }
      this._optimisticHp = parsed;
      this.onAction({ action: "set_hp", combatant_id: this.unit.id, hp: parsed });
    });
    this.els.escInput.addEventListener("change", () => {
      if (!this.unit || !this.canEdit) return;
      const parsed = Math.max(0, Number.parseInt(this.els.escInput.value, 10) || 0);
      this._optimisticEsc = parsed;
      this.els.escInput.value = String(parsed);
      this.onAction({ action: "set_escalation", combatant_id: this.unit.id, escalation: parsed });
    });
    this.els.escReset.addEventListener("click", () => {
      if (!this.unit || !this.canEdit) return;
      this._optimisticEsc = 0;
      this.els.escInput.value = "0";
      this.onAction({ action: "set_escalation", combatant_id: this.unit.id, escalation: 0 });
    });

    this._bindCanvasEvents();
    this._ro = new ResizeObserver(() => {
      requestAnimationFrame(() => this._resize());
    });
    this._ro.observe(this.els.canvasWrap);
    this._resize();
  }

  destroy() {
    cancelAnimationFrame(this._raf);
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
      this.simTokens.clear();
      this._dirtySimIds.clear();
      this._optimisticHp = null;
      this._optimisticEsc = null;
      this._localGraceUntil = 0;
    } else if (unit) {
      if (this._optimisticHp === unit.hp) this._optimisticHp = null;
      if (this._optimisticEsc === (unit.escalation || 0)) this._optimisticEsc = null;
    }

    if (unit?.tokens_state) {
      const liveIds = new Set((unit.tokens_state.tokens || []).map((t) => t.id));
      for (const id of [...this.selectedTokenIds]) {
        if (!liveIds.has(id)) this.selectedTokenIds.delete(id);
      }
      this._syncSimFromServer(unit.tokens_state.tokens || [], switchedUnit);
    }

    this._syncToolbar();
    this._syncVitalsFooter();
  }

  _syncSimFromServer(serverTokens, snapImmediate) {
    const liveIds = new Set(serverTokens.map((t) => t.id));
    for (const id of [...this.simTokens.keys()]) {
      if (!liveIds.has(id)) this.simTokens.delete(id);
    }
    const inLocalGrace = performance.now() < this._localGraceUntil;
    for (const st of serverTokens) {
      const ex = this.simTokens.get(st.id);
      if (!ex || snapImmediate) {
        this.simTokens.set(st.id, {
          id: st.id,
          x: st.x,
          y: st.y,
          renderX: st.x,
          renderY: st.y,
          vx: 0,
          vy: 0,
          color: st.color,
          label: st.label || "",
          lifted: false,
        });
      } else {
        ex.color = st.color;
        ex.label = st.label || "";
        // Do not snap over an active local drag or right after our own drop settlement
        if (!this.dragTokens && !inLocalGrace) {
          ex.x = st.x;
          ex.y = st.y;
        }
      }
    }
  }

  handleKey(ev) {
    if (ev.key === "Escape") {
      if (this.editBoxesMode) {
        this.editBoxesMode = false;
        this._syncToolbar();
      } else if (this.selectedTokenIds.size > 0) {
        this.selectedTokenIds.clear();
        this._syncToolbar();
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
    this._localGraceUntil = 0;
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

  _syncVitalsFooter() {
    const e = this.els;
    const u = this.unit;
    if (!u) return;
    const hpVal = this._optimisticHp !== null ? this._optimisticHp : u.hp;
    if (document.activeElement !== e.hpInput) {
      e.hpInput.value = String(hpVal);
    }
    e.hpInput.disabled = !this.canEdit;
    e.hpInput.classList.toggle("is-negative", hpVal <= 0);
    e.hpRef.textContent =
      u.hp_death != null ? `Max ${u.hp_max} · ✕${u.hp_death}` : `Max ${u.hp_max}`;

    const escVal = this._optimisticEsc !== null ? this._optimisticEsc : (u.escalation || 0);
    if (document.activeElement !== e.escInput) {
      e.escInput.value = String(escVal);
    }
    e.escInput.disabled = !this.canEdit;
    e.escReset.disabled = !this.canEdit || escVal === 0;
  }

  _resize() {
    const wrap = this.els.canvasWrap;
    if (!wrap) return;
    const rect = wrap.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    this.cssW = Math.max(200, rect.width);
    this.cssH = Math.max(130, rect.height);
    this.dpr = dpr;
    this.els.canvas.width = Math.max(1, Math.floor(this.cssW * dpr));
    this.els.canvas.height = Math.max(1, Math.floor(this.cssH * dpr));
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
    const list = [...this.simTokens.values()];
    for (let i = list.length - 1; i >= 0; i--) {
      const t = list[i];
      if (Math.hypot(mx - t.renderX, my - t.renderY) <= TOKEN_R + 3) return t;
    }
    return null;
  }

  // --- Physical Disc Collision & Cursor-Bunching Solver ------------------------------

  _stepPhysics() {
    const ts = this.unit?.tokens_state;
    if (!ts) return;
    const mw = ts.width || 640;
    const mh = ts.height || 332;
    const minX = TOKEN_R + 2;
    const maxX = mw - TOKEN_R - 2;
    const minY = TOKEN_R + 2;
    const maxY = mh - TOKEN_R - 2;
    const all = [...this.simTokens.values()];

    if (this.dragTokens && this.dragTokens.moved && this.canEdit) {
      const dt = this.dragTokens;
      const cur = dt.curMat;
      const grabbed = all.filter((t) => dt.ids.has(t.id));

      if (dt.mode === "single" && grabbed.length === 1) {
        // Sliding a single chip across the paper: pinned to cursor, physically pushes other chips aside!
        const g = grabbed[0];
        g.x = clamp(cur.x, minX, maxX);
        g.y = clamp(cur.y, minY, maxY);
        g.renderX = g.x;
        g.renderY = g.y;
        g.lifted = true;
        this._dirtySimIds.add(g.id);

        for (let iter = 0; iter < 4; iter++) {
          for (let i = 0; i < all.length; i++) {
            for (let j = i + 1; j < all.length; j++) {
              const a = all[i];
              const b = all[j];
              const aPinned = a.id === g.id;
              const bPinned = b.id === g.id;
              let dx = b.x - a.x;
              let dy = b.y - a.y;
              let d = Math.hypot(dx, dy);
              if (d >= MIN_TOKEN_DIST) continue;
              if (d < 0.001) {
                const ang = (i * 2.39996 + j) % (Math.PI * 2);
                dx = Math.cos(ang);
                dy = Math.sin(ang);
                d = 1;
              }
              const overlap = MIN_TOKEN_DIST - d;
              const nx = dx / d;
              const ny = dy / d;
              if (aPinned) {
                b.x = clamp(b.x + nx * overlap, minX, maxX);
                b.y = clamp(b.y + ny * overlap, minY, maxY);
                this._dirtySimIds.add(b.id);
              } else if (bPinned) {
                a.x = clamp(a.x - nx * overlap, minX, maxX);
                a.y = clamp(a.y - ny * overlap, minY, maxY);
                this._dirtySimIds.add(a.id);
              } else {
                const half = overlap * 0.5;
                a.x = clamp(a.x - nx * half, minX, maxX);
                a.y = clamp(a.y - ny * half, minY, maxY);
                b.x = clamp(b.x + nx * half, minX, maxX);
                b.y = clamp(b.y + ny * half, minY, maxY);
                this._dirtySimIds.add(a.id);
                this._dirtySimIds.add(b.id);
              }
            }
          }
        }
      } else if (grabbed.length > 0) {
        // Scooping a multi-token selection: grabbed tokens bunch up snugly around the cursor!
        const cx = clamp(cur.x, minX, maxX);
        const cy = clamp(cur.y, minY, maxY);
        for (const t of grabbed) {
          t.lifted = true;
          t.x += (cx - t.x) * 0.28;
          t.y += (cy - t.y) * 0.28;
          this._dirtySimIds.add(t.id);
        }
        // Keep grabbed tokens mutually separated so they form a tight physical fistful around cursor
        for (let iter = 0; iter < 6; iter++) {
          for (let i = 0; i < grabbed.length; i++) {
            for (let j = i + 1; j < grabbed.length; j++) {
              const a = grabbed[i];
              const b = grabbed[j];
              let dx = b.x - a.x;
              let dy = b.y - a.y;
              let d = Math.hypot(dx, dy);
              if (d >= MIN_TOKEN_DIST) continue;
              if (d < 0.001) {
                const ang = ((i + 1) * 2.39996 + j * 1.1) % (Math.PI * 2);
                dx = Math.cos(ang);
                dy = Math.sin(ang);
                d = 1;
              }
              const push = (MIN_TOKEN_DIST - d) * 0.5;
              const nx = dx / d;
              const ny = dy / d;
              a.x = clamp(a.x - nx * push, minX, maxX);
              a.y = clamp(a.y - ny * push, minY, maxY);
              b.x = clamp(b.x + nx * push, minX, maxX);
              b.y = clamp(b.y + ny * push, minY, maxY);
            }
          }
        }
      }
    }

    // Smooth visual interpolation toward target physics coordinates
    for (const t of all) {
      t.renderX += (t.x - t.renderX) * 0.35;
      t.renderY += (t.y - t.renderY) * 0.35;
      if (Math.abs(t.x - t.renderX) < 0.08) t.renderX = t.x;
      if (Math.abs(t.y - t.renderY) < 0.08) t.renderY = t.y;
    }
  }

  /** Settle all overlapping discs physically on drop (dropped chips press stationary chips outward). */
  _relaxAllOnDrop(droppedIds) {
    const ts = this.unit?.tokens_state;
    if (!ts) return;
    const mw = ts.width || 640;
    const mh = ts.height || 332;
    const minX = TOKEN_R + 2;
    const maxX = mw - TOKEN_R - 2;
    const minY = TOKEN_R + 2;
    const maxY = mh - TOKEN_R - 2;
    const all = [...this.simTokens.values()];

    for (let iter = 0; iter < 16; iter++) {
      let anyOverlap = false;
      for (let i = 0; i < all.length; i++) {
        for (let j = i + 1; j < all.length; j++) {
          const a = all[i];
          const b = all[j];
          let dx = b.x - a.x;
          let dy = b.y - a.y;
          let d = Math.hypot(dx, dy);
          if (d >= MIN_TOKEN_DIST) continue;
          anyOverlap = true;
          if (d < 0.001) {
            const ang = ((i + 1) * 2.39996 + j * 1.3) % (Math.PI * 2);
            dx = Math.cos(ang);
            dy = Math.sin(ang);
            d = 1;
          }
          const overlap = MIN_TOKEN_DIST - d;
          const nx = dx / d;
          const ny = dy / d;
          const aDrop = droppedIds.has(a.id);
          const bDrop = droppedIds.has(b.id);
          // Dropped chips push stationary chips slightly harder (0.62 vs 0.38)
          const wa = aDrop && !bDrop ? 0.38 : !aDrop && bDrop ? 0.62 : 0.5;
          const wb = 1 - wa;
          a.x = clamp(a.x - nx * overlap * wa, minX, maxX);
          a.y = clamp(a.y - ny * overlap * wa, minY, maxY);
          b.x = clamp(b.x + nx * overlap * wb, minX, maxX);
          b.y = clamp(b.y + ny * overlap * wb, minY, maxY);
          this._dirtySimIds.add(a.id);
          this._dirtySimIds.add(b.id);
        }
      }
      if (!anyOverlap) break;
    }
  }

  _bindCanvasEvents() {
    const canvas = this.els.canvas;

    canvas.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0 || !this.unit?.tokens_state) return;
      const pt = this._clientToMat(ev);
      const ts = this.unit.tokens_state;
      const boxes = ts.boxes || [];

      if (this.editBoxesMode) {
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
        return;
      }

      const hitTok = this._hitToken(pt.x, pt.y);
      if (hitTok) {
        if (ev.shiftKey) {
          if (this.selectedTokenIds.has(hitTok.id)) this.selectedTokenIds.delete(hitTok.id);
          else this.selectedTokenIds.add(hitTok.id);
          this._syncToolbar();
          return;
        }
        if (!this.selectedTokenIds.has(hitTok.id)) {
          this.selectedTokenIds.clear();
          this.selectedTokenIds.add(hitTok.id);
        }
        const ids = new Set(this.selectedTokenIds);
        const origPos = new Map();
        for (const t of this.simTokens.values()) {
          origPos.set(t.id, { x: t.x, y: t.y });
        }
        this._dirtySimIds.clear();
        this.dragTokens = {
          mode: ids.size === 1 ? "single" : "bunch",
          startMat: pt,
          curMat: pt,
          ids,
          origPos,
          moved: false,
        };
        canvas.setPointerCapture?.(ev.pointerId);
        this._syncToolbar();
        return;
      }

      // Double-click box header selects all tokens inside that box
      const hitBox = boxForPoint(boxes, pt.x, pt.y);
      const now = performance.now();
      if (hitBox && pt.y <= hitBox.y + 28) {
        if (this._lastHeaderClick.boxId === hitBox.id && now - this._lastHeaderClick.ts < 360) {
          this._lastHeaderClick = { boxId: null, ts: 0 };
          if (!ev.shiftKey) this.selectedTokenIds.clear();
          for (const t of this.simTokens.values()) {
            if (boxForPoint(boxes, t.x, t.y)?.id === hitBox.id) {
              this.selectedTokenIds.add(t.id);
            }
          }
          this._syncToolbar();
          return;
        }
        this._lastHeaderClick = { boxId: hitBox.id, ts: now };
      }

      // Otherwise start marquee selection rectangle anywhere on paper (even inside boxes)
      this.marquee = {
        x0: pt.x,
        y0: pt.y,
        x1: pt.x,
        y1: pt.y,
        baseSel: new Set(ev.shiftKey ? this.selectedTokenIds : []),
      };
      if (!ev.shiftKey) this.selectedTokenIds.clear();
      canvas.setPointerCapture?.(ev.pointerId);
      this._syncToolbar();
    });

    canvas.addEventListener("pointermove", (ev) => {
      if (!this.unit?.tokens_state) return;
      const pt = this._clientToMat(ev);
      const ts = this.unit.tokens_state;
      const mw = ts.width || 640;
      const mh = ts.height || 332;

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
        return;
      }

      if (this.dragTokens && this.canEdit) {
        this.dragTokens.curMat = pt;
        if (
          !this.dragTokens.moved &&
          Math.hypot(pt.x - this.dragTokens.startMat.x, pt.y - this.dragTokens.startMat.y) > 3.5
        ) {
          this.dragTokens.moved = true;
        }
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
        for (const t of this.simTokens.values()) {
          if (t.x >= minX && t.x <= maxX && t.y >= minY && t.y <= maxY) {
            this.selectedTokenIds.add(t.id);
          }
        }
        this._syncToolbar();
        return;
      }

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
          if (origBox) this._upsertBox({ ...origBox, ...db.cur });
        }
        return;
      }
      if (this.dragTokens) {
        const dt = this.dragTokens;
        this.dragTokens = null;
        for (const t of this.simTokens.values()) t.lifted = false;

        if (dt.moved && this.canEdit) {
          // Physically settle any dropped/overlapping chips so they press outward cleanly
          this._relaxAllOnDrop(dt.ids);
          const moves = [];
          const tokById = new Map((this.unit?.tokens_state?.tokens || []).map((t) => [t.id, t]));
          for (const t of this.simTokens.values()) {
            const orig = dt.origPos.get(t.id);
            const nx = Math.round(t.x * 10) / 10;
            const ny = Math.round(t.y * 10) / 10;
            t.x = nx;
            t.y = ny;
            if (!orig || Math.hypot(nx - orig.x, ny - orig.y) >= 0.25) {
              moves.push({ id: t.id, x: nx, y: ny });
              const st = tokById.get(t.id);
              if (st) {
                st.x = nx;
                st.y = ny;
              }
            }
          }
          if (moves.length > 0) {
            this._localGraceUntil = performance.now() + 260;
            sfx.tokenClink?.();
            this.onAction({ action: "tokens_move", combatant_id: this.unit.id, moves });
          }
        }
        return;
      }
      if (this.marquee) {
        this.marquee = null;
        this._syncToolbar();
      }
    };

    canvas.addEventListener("pointerup", finish);
    canvas.addEventListener("pointercancel", finish);
  }

  _loop() {
    this._stepPhysics();
    this._draw();
    this._raf = requestAnimationFrame(this._loop);
  }

  _draw() {
    const ts = this.unit?.tokens_state;
    const boxes = (ts?.boxes || []).map((b) =>
      this.dragBox && this.dragBox.id === b.id ? { ...b, ...this.dragBox.cur } : b
    );
    const tokens = [...this.simTokens.values()].map((t) => ({
      id: t.id,
      x: t.renderX,
      y: t.renderY,
      color: t.color,
      label: t.label,
      _lifted: t.lifted,
    }));
    const tf = drawTokenMatCanvas(this.ctx, this.cssW, this.cssH, this.dpr, ts, {
      theme: this.theme,
      boxesOverride: boxes,
      tokensOverride: tokens,
      selectedTokenIds: this.selectedTokenIds,
      editBoxesMode: this.editBoxesMode,
      selectedBoxId: this.selectedBoxId,
      marquee: this.marquee,
    });
    this.scale = tf.scale;
    this.ox = tf.ox;
    this.oy = tf.oy;
  }
}

// ============================================================================
// TRACKER B: PAPERCLIPS ON NUMBER LINES (STAMINA + HP + ESCALATION, ZERO AUTO-NUMBERS)
// ============================================================================

class PaperclipTrackView {
  constructor(container, onAction) {
    this.container = container;
    this.onAction = onAction;
    this.unit = null;
    this.canEdit = true;
    this.theme = "dark";

    this.selectedClipId = null;
    this.selectedTrack = "clips"; // "clips" | "hp" | "escalation"
    this._selectNewestClip = false;
    this.dragState = null;
    this._optimisticClip = new Map();

    this._mount();
  }

  _mount() {
    this.container.innerHTML = `
      <div class="pc-wrap">
        <div class="tm-toolbar">
          <div class="tm-tool-grp">
            <button type="button" class="btn btn-ghost btn-xs" id="pc-add-clip">+ Add Clip</button>
            <label class="pc-max-lbl" title="Highest printed tick on the Stamina strip (10–60)">
              Stam Max Tick
              <input type="number" id="pc-max-tick" min="10" max="60" value="24" class="pc-max-input" />
            </label>
          </div>
          <span class="tm-phys-hint">Drag clips along printed ticks · click clip + ←/→ arrows</span>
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

        <div class="pc-strips">
          <div class="pc-strip-card">
            <div class="pc-strip-title">Stamina Number Line</div>
            <div class="pc-ruler-host" id="pc-stam-host"></div>
          </div>

          <div class="pc-strip-card" id="pc-hp-card">
            <div class="pc-strip-title">HP Number Line <span class="pc-strip-hint" id="pc-hp-hint"></span></div>
            <div class="pc-ruler-host" id="pc-hp-host"></div>
          </div>

          <div class="pc-strip-card" id="pc-esc-card">
            <div class="pc-strip-title">Escalation Number Line</div>
            <div class="pc-ruler-host" id="pc-esc-host"></div>
          </div>
        </div>
      </div>
    `;

    const q = (id) => this.container.querySelector(`#${id}`);
    this.els = {
      addClip: q("pc-add-clip"),
      maxTick: q("pc-max-tick"),
      stamHost: q("pc-stam-host"),
      hpCard: q("pc-hp-card"),
      hpHint: q("pc-hp-hint"),
      hpHost: q("pc-hp-host"),
      escHost: q("pc-esc-host"),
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
          track: this._wireTrack(this.selectedTrack),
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

    this.els.clipName.addEventListener("change", () => {
      const c = this._selectedClip();
      const val = this.els.clipName.value.trim();
      if (!c || !val || !this.canEdit) return;
      this.onAction({
        action: "clip_update",
        combatant_id: this.unit.id,
        track: this._wireTrack(this.selectedTrack),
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
        track: this._wireTrack(this.selectedTrack),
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
      const trk = this._wireTrack(this.selectedTrack);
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

  _wireTrack(t) {
    if (t === "hp") return "hp";
    if (t === "escalation") return "escalation";
    return "stamina";
  }

  _clipsForTrack(ps, track) {
    if (track === "hp") return ps.hp_clips || [];
    if (track === "escalation") return ps.esc_clips || [{ id: "esc", label: "Esc", color: "amber", value: 0, edge: "top" }];
    return ps.clips || [];
  }

  setState(unit, canEdit, theme) {
    if (this.unit?.id !== unit?.id) {
      this.selectedClipId = null;
      this._optimisticClip.clear();
    }
    this.unit = unit;
    this.canEdit = canEdit;
    this.theme = theme;

    const ps = unit?.paperclips_state;
    if (ps) {
      if (this._selectNewestClip && (ps.clips || []).length) {
        this._selectNewestClip = false;
        this.selectedTrack = "clips";
        this.selectedClipId = ps.clips[ps.clips.length - 1].id;
      }
      for (const trk of ["clips", "hp", "escalation"]) {
        for (const c of this._clipsForTrack(ps, trk)) {
          if (this._optimisticClip.get(`${trk}:${c.id}`) === c.value) {
            this._optimisticClip.delete(`${trk}:${c.id}`);
          }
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
    return this._clipsForTrack(ps, this.selectedTrack).find((c) => c.id === this.selectedClipId) || null;
  }

  _clipBounds(track) {
    const ps = this.unit?.paperclips_state;
    if (track === "hp") {
      const lim = Math.max(20, (this.unit?.hp_max || 14) + 4);
      return { min: -lim, max: lim };
    }
    if (track === "escalation") {
      return { min: 0, max: ps?.esc_max_tick || 10 };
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
      track: this._wireTrack(trk),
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
    if (document.activeElement !== e.maxTick) {
      e.maxTick.value = String(ps.max_tick || 24);
    }

    this._renderInteractiveStrip(e.stamHost, {
      track: "clips",
      min: 0,
      max: ps.max_tick || 24,
      clips: this._clipsForTrack(ps, "clips"),
      deathMark: null,
      zeroDivider: false,
    });

    const hpMax = this.unit.hp_max || 14;
    const lim = Math.max(20, hpMax + 4);
    e.hpHint.textContent =
      this.unit.hp_death != null ? `Max ${hpMax} · Death ${this.unit.hp_death}` : `Max ${hpMax}`;
    this._renderInteractiveStrip(e.hpHost, {
      track: "hp",
      min: -lim,
      max: lim,
      clips: this._clipsForTrack(ps, "hp"),
      deathMark: this.unit.hp_death,
      zeroDivider: true,
    });

    this._renderInteractiveStrip(e.escHost, {
      track: "escalation",
      min: 0,
      max: ps.esc_max_tick || 10,
      clips: this._clipsForTrack(ps, "escalation"),
      deathMark: null,
      zeroDivider: false,
    });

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

  _renderInteractiveStrip(host, cfg) {
    const { track, min, max, clips, deathMark, zeroDivider } = cfg;
    const span = Math.max(1, max - min);
    const pctOf = (v) => ((clamp(v, min, max) - min) / span) * 100;

    const liveClips = clips.map((c) => {
      const key = `${track}:${c.id}`;
      const val = this._optimisticClip.has(key) ? this._optimisticClip.get(key) : c.value;
      return { ...c, value: val };
    });

    host.innerHTML = buildPaperclipStripHtml({
      track,
      min,
      max,
      clips: liveClips,
      selectedTrack: this.selectedTrack,
      selectedClipId: this.selectedClipId,
      deathMark,
      zeroDivider,
      compact: false,
    });

    const barEl = host.querySelector(".pc-ruler-bar");
    const clientXToVal = (clientX) => {
      const rect = barEl.getBoundingClientRect();
      if (rect.width <= 1) return min;
      const frac = clamp((clientX - rect.left) / rect.width, 0, 1);
      return Math.round(min + frac * span);
    };

    barEl.addEventListener("pointerdown", (ev) => {
      if (ev.target.closest(".pc-clip")) return;
      if (!this.canEdit) return;
      if (this.selectedClipId && this.selectedTrack === track) {
        const val = clientXToVal(ev.clientX);
        this._optimisticClip.set(`${track}:${this.selectedClipId}`, val);
        sfx.clipClick?.();
        this._render();
        this.onAction({
          action: "clip_move",
          combatant_id: this.unit.id,
          track: this._wireTrack(track),
          clip_id: this.selectedClipId,
          value: val,
        });
      }
    });

    barEl.querySelectorAll(".pc-clip").forEach((clipEl) => {
      const clipId = clipEl.dataset.clipId;
      clipEl.addEventListener("pointerdown", (ev) => {
        if (ev.button !== 0) return;
        ev.stopPropagation();
        this.selectedTrack = track;
        this.selectedClipId = clipId;
        this._renderEditor();
        this.container.querySelectorAll(".pc-clip").forEach((el) => {
          el.classList.toggle(
            "is-selected",
            el.dataset.clipId === clipId && el.dataset.track === track
          );
        });
        if (!this.canEdit) return;

        const origClip = liveClips.find((c) => c.id === clipId);
        const startVal = origClip ? origClip.value : 0;
        const state = { clipId, track, startVal, curVal: startVal, startX: ev.clientX };
        this.dragState = state;
        clipEl.classList.add("is-dragging");
        clipEl.setPointerCapture?.(ev.pointerId);

        const onMove = (me) => {
          const v = clientXToVal(me.clientX);
          if (v !== state.curVal) {
            state.curVal = v;
            clipEl.style.left = `${pctOf(v)}%`;
          }
        };

        const onUp = () => {
          clipEl.removeEventListener("pointermove", onMove);
          clipEl.removeEventListener("pointerup", onUp);
          clipEl.removeEventListener("pointercancel", onUp);
          clipEl.classList.remove("is-dragging");
          this.dragState = null;

          if (state.curVal !== state.startVal) {
            this._optimisticClip.set(`${track}:${clipId}`, state.curVal);
            sfx.clipClick?.();
            this._render();
            this.onAction({
              action: "clip_move",
              combatant_id: this.unit.id,
              track: this._wireTrack(track),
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
// TRACKER C: MANUAL PENCIL & NUMBERS SHEET (HP + ESCALATION + STAMINA + NOTES)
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
      { key: "hp", label: "HP", accent: "crimson", kind: "hp" },
      { key: "escalation", label: "Escalation", accent: "amber", kind: "esc" },
      { key: "ready", label: "Ready Stamina", accent: "teal", kind: "num" },
      { key: "max_stam", label: "Max Stamina", accent: "slate", kind: "num" },
      { key: "held", label: "Held Stamina", accent: "amber", kind: "num" },
      { key: "returning", label: "Returning", accent: "violet", kind: "num" },
    ];
    this.container.innerHTML = `
      <div class="num-wrap">
        <div class="num-grid num-grid-3">
          ${fields
            .map(
              (f) => `<div class="num-card num-card-${f.accent}">
                <div class="num-label">
                  <span>${f.label}</span>
                  ${f.key === "hp" ? `<span id="num-hp-ref" class="num-subref"></span>` : ""}
                  ${
                    f.key === "escalation"
                      ? `<button type="button" class="btn-mini" id="num-esc-reset" title="Reset Escalation to 0">↺</button>`
                      : ""
                  }
                </div>
                <div class="num-controls">
                  <button type="button" class="btn-mini" data-num-step="${f.key}" data-delta="-1" title="−1 (Shift for −5)">−</button>
                  <input type="number" class="num-input" id="num-inp-${f.key}" ${f.key === "escalation" ? 'min="0"' : ""} />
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
      hp: this.container.querySelector("#num-inp-hp"),
      escalation: this.container.querySelector("#num-inp-escalation"),
      ready: this.container.querySelector("#num-inp-ready"),
      max_stam: this.container.querySelector("#num-inp-max_stam"),
      held: this.container.querySelector("#num-inp-held"),
      returning: this.container.querySelector("#num-inp-returning"),
      hold_notes: this.container.querySelector("#num-hold-notes"),
      notes: this.container.querySelector("#num-notes"),
    };
    this.hpRefEl = this.container.querySelector("#num-hp-ref");
    this.escResetEl = this.container.querySelector("#num-esc-reset");

    const commitNumeric = (key, val) => {
      if (!this.unit || !this.canEdit) return;
      const clean = key === "escalation" ? Math.max(0, val) : val;
      this._optimistic.set(key, clean);
      this.inputs[key].value = String(clean);
      if (key === "hp") {
        this.onAction({ action: "set_hp", combatant_id: this.unit.id, hp: clean });
      } else if (key === "escalation") {
        this.onAction({ action: "set_escalation", combatant_id: this.unit.id, escalation: clean });
      } else {
        this.onAction({
          action: "numbers_update",
          combatant_id: this.unit.id,
          field: key,
          value: clean,
        });
      }
    };

    for (const key of ["hp", "escalation", "ready", "max_stam", "held", "returning"]) {
      this.inputs[key].addEventListener("change", () => {
        if (!this.unit || !this.canEdit) return;
        const parsed = Number.parseInt(this.inputs[key].value, 10);
        if (Number.isNaN(parsed)) {
          this.inputs[key].value = String(this._serverVal(key));
          return;
        }
        commitNumeric(key, parsed);
      });
    }

    this.container.querySelectorAll("[data-num-step]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        if (!this.unit || !this.canEdit) return;
        const key = btn.dataset.numStep;
        const step = Number(btn.dataset.delta) * (ev.shiftKey ? 5 : 1);
        const cur = this._optimistic.has(key) ? this._optimistic.get(key) : this._serverVal(key);
        commitNumeric(key, cur + step);
      });
    });

    this.escResetEl.addEventListener("click", () => commitNumeric("escalation", 0));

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

  _serverVal(key) {
    if (!this.unit) return 0;
    if (key === "hp") return Number(this.unit.hp ?? 0);
    if (key === "escalation") return Number(this.unit.escalation ?? 0);
    return Number(this.unit.numbers_state?.[key] ?? 0);
  }

  destroy() {}

  setState(unit, canEdit) {
    if (this.unit?.id !== unit?.id) {
      this._optimistic.clear();
    }
    this.unit = unit;
    this.canEdit = canEdit;
    const ns = unit?.numbers_state || {};
    for (const key of ["hp", "escalation", "ready", "max_stam", "held", "returning"]) {
      const sv = this._serverVal(key);
      if (this._optimistic.get(key) === sv) this._optimistic.delete(key);
      const val = this._optimistic.has(key) ? this._optimistic.get(key) : sv;
      const inp = this.inputs[key];
      if (document.activeElement !== inp) inp.value = String(val);
      inp.disabled = !canEdit;
    }
    this.inputs.hp.classList.toggle("is-negative", Number(this.inputs.hp.value) <= 0);
    if (this.hpRefEl && unit) {
      this.hpRefEl.textContent =
        unit.hp_death != null ? `/${unit.hp_max} (✕${unit.hp_death})` : `/${unit.hp_max}`;
    }
    if (this.escResetEl) {
      this.escResetEl.disabled = !canEdit || Number(this.inputs.escalation.value) === 0;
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
// HOST CONTROLLER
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

// ============================================================================
// FLOATING HOVER CHARACTER SHEET PREVIEW (renders the unit's actual tracker!)
// ============================================================================

export function renderUnitTrackerPreview(cardEl, unit, opts = {}) {
  const { theme = "dark", teamColor = "#38b6ff", ownerLabel = "Shared" } = opts;
  const mode = unit.tracker_mode || "tokens";
  const conds = unit.conditions || [];
  const condHtml = conds.length
    ? `<div class="tt-hv-conds">${conds.map((c) => `<span class="tt-hv-cond">${esc(c)}</span>`).join("")}</div>`
    : "";

  let bodyHtml = "";
  if (mode === "tokens") {
    const hpDeath = unit.hp_death != null ? ` · ✕${unit.hp_death}` : "";
    bodyHtml = `
      <div class="tt-hv-mat-wrap">
        <canvas class="tt-hv-mat-canvas" width="336" height="176"></canvas>
      </div>
      <div class="tt-hv-pencil-row">
        <span class="tt-hv-pencil"><strong>HP</strong> <span class="tt-hv-box ${unit.hp <= 0 ? "is-low" : ""}">${unit.hp}</span> <span class="tt-hv-sub">/ ${unit.hp_max}${hpDeath}</span></span>
        <span class="tt-hv-pencil"><strong>Esc</strong> <span class="tt-hv-box">${unit.escalation || 0}</span></span>
      </div>
    `;
  } else if (mode === "paperclips") {
    const ps = unit.paperclips_state || {};
    const hpMax = unit.hp_max || 14;
    const hpLim = Math.max(20, hpMax + 4);
    const stamHtml = buildPaperclipStripHtml({
      track: "clips",
      min: 0,
      max: ps.max_tick || 24,
      clips: ps.clips || [],
      compact: true,
    });
    const hpHtml = buildPaperclipStripHtml({
      track: "hp",
      min: -hpLim,
      max: hpLim,
      clips: ps.hp_clips || [],
      deathMark: unit.hp_death,
      zeroDivider: true,
      compact: true,
    });
    const escHtml = buildPaperclipStripHtml({
      track: "escalation",
      min: 0,
      max: ps.esc_max_tick || 10,
      clips: ps.esc_clips || [{ id: "esc", label: "Esc", color: "amber", value: 0, edge: "top" }],
      compact: true,
    });
    bodyHtml = `
      <div class="tt-hv-strips">
        <div class="tt-hv-strip-lbl">Stamina</div>
        ${stamHtml}
        <div class="tt-hv-strip-lbl">HP (Max ${hpMax}${unit.hp_death != null ? ` · ✕${unit.hp_death}` : ""})</div>
        ${hpHtml}
        <div class="tt-hv-strip-lbl">Escalation</div>
        ${escHtml}
      </div>
    `;
  } else {
    const ns = unit.numbers_state || {};
    bodyHtml = `
      <div class="tt-hv-num-grid">
        <div class="tt-hv-num"><span>HP</span><strong class="${unit.hp <= 0 ? "is-low" : ""}">${unit.hp}</strong></div>
        <div class="tt-hv-num"><span>Esc</span><strong>${unit.escalation || 0}</strong></div>
        <div class="tt-hv-num"><span>Ready</span><strong>${ns.ready ?? 0}</strong></div>
        <div class="tt-hv-num"><span>Max</span><strong>${ns.max_stam ?? 0}</strong></div>
        <div class="tt-hv-num"><span>Held</span><strong>${ns.held ?? 0}</strong></div>
        <div class="tt-hv-num"><span>Ret</span><strong>${ns.returning ?? 0}</strong></div>
      </div>
      ${ns.hold_notes ? `<div class="tt-hv-note"><strong>Holds:</strong> ${esc(ns.hold_notes)}</div>` : ""}
      ${ns.notes ? `<div class="tt-hv-note">${esc(ns.notes)}</div>` : ""}
    `;
  }

  cardEl.classList.toggle("tt-paper-light", theme === "light");
  cardEl.innerHTML = `
    <div class="tt-hv-head">
      <span class="tt-hv-title">
        <span class="init-dot" style="background:${teamColor}"></span>
        <strong>${esc(unit.id)}</strong>
        <span class="tt-hv-meta">${esc(unit.team)} · ${esc(unit.active_loadout)}</span>
      </span>
      <span class="tt-hv-owner">${esc(ownerLabel)}</span>
    </div>
    ${condHtml}
    <div class="tt-hv-body">${bodyHtml}</div>
  `;

  if (mode === "tokens") {
    const canvas = cardEl.querySelector(".tt-hv-mat-canvas");
    if (canvas) {
      const dpr = window.devicePixelRatio || 1;
      const cssW = 336;
      const cssH = 176;
      canvas.width = Math.round(cssW * dpr);
      canvas.height = Math.round(cssH * dpr);
      canvas.style.width = `${cssW}px`;
      canvas.style.height = `${cssH}px`;
      drawTokenMatCanvas(canvas.getContext("2d"), cssW, cssH, dpr, unit.tokens_state, {
        theme,
        pad: 4,
      });
    }
  }
}
