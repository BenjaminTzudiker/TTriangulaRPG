// Dedicated HTML5 Canvas Map Editor for Scenario Creator:
// Terrain painting (with Shift-rectangle fill), unit drag-and-drop placement,
// zone painting, live canonical `sim/` Cover [C] overlay, and Range [R] bands.

const TEAM_COLORS = ["#38b6ff", "#ef6461", "#5ad47b", "#e5a93c", "#b07eff", "#ff9153"];

const TERRAIN_FROM_CHAR = {
  ".": "floor",
  "#": "wall",
  "=": "low",
  o: "pillar",
  ">": "exit",
};

function keyOf(x, y) {
  return `${x},${y}`;
}

export class MapEditor {
  constructor(canvas, tooltipEl, callbacks = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.tooltip = tooltipEl;
    this.cb = callbacks;

    this.rows = []; // string[]
    this.width = 0;
    this.height = 0;
    this.combatants = []; // [{ id, team, spawn: [x,y]|null, weapon_ranged, weapon_band_width, weapon_ranges }]
    this.zoneCells = new Set(); // "x,y"
    this.selectedUnitId = null;

    this.tool = "unit"; // unit | . | # | = | o | > | zone
    this.showCover = false;
    this.coverData = null;
    this.showRange = true;
    this.rangedBandMode = "linear";

    this.tile = 44;
    this.offsetX = 40;
    this.offsetY = 40;
    this.cssW = 640;
    this.cssH = 420;
    this.dpr = Math.min(2, window.devicePixelRatio || 1);

    this.hoverCell = null;
    this._lastHoverKey = null;
    this.mousePx = { x: 0, y: 0 };

    // Interaction modes
    this._painting = false;
    this._paintErase = false;
    this._rectStart = null; // Shift-drag rect start cell
    this._draggingUnitId = null;
    this._panning = false;
    this._panStart = { x: 0, y: 0, ox: 0, oy: 0 };
    this._strokeChanged = false;
    this._destroyed = false;

    this._bindEvents();
    this._resizeObserver = new ResizeObserver(() => this.resize());
    this._resizeObserver.observe(canvas.parentElement || canvas);
    this.resize();
    this._loop();
  }

  destroy() {
    this._destroyed = true;
    this._resizeObserver?.disconnect();
  }

  setState({
    mapText,
    combatants,
    zoneCells,
    selectedUnitId,
    tool,
    showCover,
    coverData,
    showRange,
    refit = false,
  }) {
    const prevW = this.width;
    const prevH = this.height;
    if (typeof mapText === "string") {
      const parsed = mapText
        .split("\n")
        .map((r) => r.trimEnd())
        .filter((r) => r.length > 0 && !r.startsWith(";"));
      this.rows = parsed;
      this.height = parsed.length;
      this.width = parsed[0]?.length || 0;
    }
    if (combatants !== undefined) this.combatants = combatants || [];
    if (zoneCells !== undefined) {
      this.zoneCells = new Set((zoneCells || []).map((c) => keyOf(c[0], c[1])));
    }
    if (selectedUnitId !== undefined) this.selectedUnitId = selectedUnitId;
    if (tool !== undefined) this.tool = tool;
    if (showCover !== undefined) this.showCover = showCover;
    if (coverData !== undefined) this.coverData = coverData;
    if (showRange !== undefined) this.showRange = showRange;

    if (refit || prevW !== this.width || prevH !== this.height) {
      this.fit();
    }
  }

  resize() {
    const parent = this.canvas.parentElement;
    if (!parent) return;
    const r = parent.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) return;
    this.cssW = Math.floor(r.width);
    this.cssH = Math.floor(r.height);
    this.canvas.width = Math.floor(this.cssW * this.dpr);
    this.canvas.height = Math.floor(this.cssH * this.dpr);
    this.fit();
  }

  fit() {
    if (!this.width || !this.height) return;
    const pad = 42;
    const tx = (this.cssW - pad * 2) / this.width;
    const ty = (this.cssH - pad * 2) / this.height;
    this.tile = Math.max(16, Math.min(58, Math.floor(Math.min(tx, ty))));
    this.offsetX = Math.floor((this.cssW - this.width * this.tile) / 2);
    this.offsetY = Math.floor((this.cssH - this.height * this.tile) / 2);
  }

  _eventPx(e) {
    const r = this.canvas.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  _pxToCell(px, py) {
    if (!this.width || !this.height) return null;
    const x = Math.floor((px - this.offsetX) / this.tile);
    const y = Math.floor((py - this.offsetY) / this.tile);
    if (x < 0 || y < 0 || x >= this.width || y >= this.height) return null;
    return [x, y];
  }

  _cellCenterPx(x, y) {
    return {
      x: this.offsetX + (x + 0.5) * this.tile,
      y: this.offsetY + (y + 0.5) * this.tile,
    };
  }

  _charAt(x, y) {
    return this.rows[y]?.[x] || "#";
  }

  _isWalkable(x, y) {
    const ch = this._charAt(x, y);
    return ch === "." || ch === ">";
  }

  _unitAtCell(cell) {
    if (!cell) return null;
    return this.combatants.find(
      (u) => Array.isArray(u.spawn) && u.spawn[0] === cell[0] && u.spawn[1] === cell[1]
    );
  }

  _bindEvents() {
    const c = this.canvas;
    c.addEventListener("contextmenu", (e) => e.preventDefault());

    c.addEventListener("mousedown", (e) => {
      const pos = this._eventPx(e);
      const cell = this._pxToCell(pos.x, pos.y);

      // Middle click or Alt+drag pans camera
      if (e.button === 1 || (e.button === 0 && e.altKey)) {
        this._panning = true;
        this._panStart = { x: pos.x, y: pos.y, ox: this.offsetX, oy: this.offsetY };
        return;
      }

      if (!cell) return;

      // Right-click: erase terrain to floor (or clear unit spawn / zone cell)
      if (e.button === 2) {
        if (this.tool === "zone") {
          this.cb.onBeginStroke?.();
          this._painting = true;
          this._paintErase = true;
          this._applyZoneCell(cell, false);
          return;
        }
        if (this.tool === "unit") {
          const hit = this._unitAtCell(cell);
          if (hit) this.cb.onMoveUnit?.(hit.id, null);
          return;
        }
        this.cb.onBeginStroke?.();
        this._painting = true;
        this._paintErase = true;
        this._applyTerrainCell(cell, ".");
        return;
      }

      if (e.button !== 0) return;

      if (this.tool === "unit") {
        const hit = this._unitAtCell(cell);
        if (hit) {
          this.selectedUnitId = hit.id;
          this._draggingUnitId = hit.id;
          this.cb.onSelectUnit?.(hit.id);
          return;
        }
        if (this.selectedUnitId && this._isWalkable(cell[0], cell[1])) {
          this.cb.onMoveUnit?.(this.selectedUnitId, cell);
        }
        return;
      }

      if (this.tool === "zone") {
        this.cb.onBeginStroke?.();
        if (e.shiftKey) {
          this._rectStart = cell;
          this._paintErase = this.zoneCells.has(keyOf(cell[0], cell[1]));
        } else {
          this._painting = true;
          this._paintErase = this.zoneCells.has(keyOf(cell[0], cell[1]));
          this._applyZoneCell(cell, !this._paintErase);
        }
        return;
      }

      // Terrain tool
      this.cb.onBeginStroke?.();
      if (e.shiftKey) {
        this._rectStart = cell;
        this._paintErase = false;
      } else {
        this._painting = true;
        this._paintErase = false;
        this._applyTerrainCell(cell, this.tool);
      }
    });

    window.addEventListener("mousemove", (e) => {
      if (this._destroyed) return;
      const pos = this._eventPx(e);
      this.mousePx = pos;
      if (this._panning) {
        this.offsetX = this._panStart.ox + (pos.x - this._panStart.x);
        this.offsetY = this._panStart.oy + (pos.y - this._panStart.y);
        return;
      }
      const inCanvas = pos.x >= 0 && pos.y >= 0 && pos.x <= this.cssW && pos.y <= this.cssH;
      if (!inCanvas) {
        this.hoverCell = null;
        if (this._lastHoverKey !== null) {
          this._lastHoverKey = null;
          this.cb.onHoverCell?.(null);
        }
        this._hideTooltip();
        return;
      }
      const cell = this._pxToCell(pos.x, pos.y);
      this.hoverCell = cell;
      const ck = cell ? keyOf(cell[0], cell[1]) : null;
      if (ck !== this._lastHoverKey) {
        this._lastHoverKey = ck;
        this.cb.onHoverCell?.(cell);
      }
      if (this._painting && cell) {
        if (this.tool === "zone") {
          this._applyZoneCell(cell, !this._paintErase);
        } else if (this.tool !== "unit") {
          this._applyTerrainCell(cell, this._paintErase ? "." : this.tool);
        }
      }
      this._updateTooltip();
    });

    window.addEventListener("mouseup", (e) => {
      if (this._destroyed) return;
      if (this._panning) {
        this._panning = false;
        return;
      }
      const pos = this._eventPx(e);
      const cell = this._pxToCell(pos.x, pos.y);
      if (this._draggingUnitId) {
        const uid = this._draggingUnitId;
        this._draggingUnitId = null;
        if (cell && this._isWalkable(cell[0], cell[1]) && !this._unitAtCell(cell)) {
          this.cb.onMoveUnit?.(uid, cell);
        }
        return;
      }
      if (this._rectStart && cell) {
        const x0 = Math.min(this._rectStart[0], cell[0]);
        const x1 = Math.max(this._rectStart[0], cell[0]);
        const y0 = Math.min(this._rectStart[1], cell[1]);
        const y1 = Math.max(this._rectStart[1], cell[1]);
        const batch = [];
        for (let y = y0; y <= y1; y++) {
          for (let x = x0; x <= x1; x++) batch.push([x, y]);
        }
        if (this.tool === "zone") {
          this.cb.onPaintZoneCells?.(batch, !this._paintErase);
        } else if (this.tool !== "unit") {
          this.cb.onPaintTerrainCells?.(batch, this.tool);
        }
        this._rectStart = null;
        this.cb.onEndStroke?.();
        return;
      }
      this._rectStart = null;
      if (this._painting) {
        this._painting = false;
        if (this._strokeChanged) {
          this._strokeChanged = false;
          this.cb.onEndStroke?.();
        }
      }
    });

    c.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        const pos = this._eventPx(e);
        const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
        const nextTile = Math.max(14, Math.min(72, this.tile * factor));
        const ratio = nextTile / this.tile;
        this.offsetX = pos.x - (pos.x - this.offsetX) * ratio;
        this.offsetY = pos.y - (pos.y - this.offsetY) * ratio;
        this.tile = nextTile;
      },
      { passive: false }
    );
  }

  _applyTerrainCell(cell, ch) {
    if (this._charAt(cell[0], cell[1]) === ch) return;
    this._strokeChanged = true;
    this.cb.onPaintTerrainCells?.([cell], ch);
  }

  _applyZoneCell(cell, add) {
    if (!this._isWalkable(cell[0], cell[1])) return;
    const k = keyOf(cell[0], cell[1]);
    if (add && this.zoneCells.has(k)) return;
    if (!add && !this.zoneCells.has(k)) return;
    this._strokeChanged = true;
    this.cb.onPaintZoneCells?.([cell], add);
  }

  _hideTooltip() {
    if (this.tooltip) this.tooltip.classList.add("hidden");
  }

  _updateTooltip() {
    if (!this.tooltip) return;
    if (!this.hoverCell) {
      this._hideTooltip();
      return;
    }
    const [x, y] = this.hoverCell;
    const ch = this._charAt(x, y);
    const terName = TERRAIN_FROM_CHAR[ch] || "floor";
    const lines = [`(${x}, ${y}) · ${terName}`];
    const u = this._unitAtCell(this.hoverCell);
    if (u) {
      lines.push(`Unit: ${u.id} (${u.team})${u.weapon ? ` · ${u.weapon}` : ""}`);
    }
    if (this.zoneCells.has(keyOf(x, y))) {
      lines.push("Objective Zone square");
    }
    if (this.showCover && this.coverData?.origin) {
      const orig = this.coverData.origin;
      if (orig[0] === x && orig[1] === y) {
        lines.push("Cover inspection origin (hover any floor square)");
      } else {
        const entry = this.coverData.cells?.[keyOf(x, y)];
        if (entry) {
          lines.push(entry.cover >= 2 ? "¾ Cover (+2 RD)" : "½ Cover (+1 RD)");
        }
      }
    }
    this.tooltip.textContent = lines.join("\n");
    this.tooltip.classList.remove("hidden");
    const tx = Math.min(this.cssW - 210, this.mousePx.x + 14);
    const ty = Math.max(8, this.mousePx.y - 24);
    this.tooltip.style.left = `${tx}px`;
    this.tooltip.style.top = `${ty}px`;
  }

  _loop() {
    if (this._destroyed) return;
    this._draw();
    requestAnimationFrame(() => this._loop());
  }

  _draw() {
    const ctx = this.ctx;
    ctx.save();
    ctx.scale(this.dpr, this.dpr);
    ctx.fillStyle = "#0b0f15";
    ctx.fillRect(0, 0, this.cssW, this.cssH);

    if (!this.width || !this.height) {
      ctx.restore();
      return;
    }

    const t = this.tile;
    const ox = this.offsetX;
    const oy = this.offsetY;

    // Board shadow
    ctx.fillStyle = "rgba(0,0,0,0.45)";
    ctx.fillRect(ox + 6, oy + 6, this.width * t, this.height * t);

    // Terrain & zones
    for (let y = 0; y < this.height; y++) {
      for (let x = 0; x < this.width; x++) {
        const px = ox + x * t;
        const py = oy + y * t;
        const ch = this._charAt(x, y);
        if (ch === "#") {
          ctx.fillStyle = "#1b2431";
          ctx.fillRect(px, py, t, t);
          ctx.fillStyle = "#263345";
          ctx.fillRect(px + 2, py + 2, t - 4, t - 6);
          ctx.strokeStyle = "#111822";
          ctx.lineWidth = 1;
          ctx.strokeRect(px + 0.5, py + 0.5, t - 1, t - 1);
        } else if (ch === "=") {
          ctx.fillStyle = "#141b24";
          ctx.fillRect(px, py, t, t);
          const p = Math.max(3, t * 0.14);
          ctx.fillStyle = "#4d3c2b";
          ctx.fillRect(px + p, py + p, t - p * 2, t - p * 2);
          ctx.strokeStyle = "#8a6d4d";
          ctx.lineWidth = 1.5;
          ctx.strokeRect(px + p, py + p, t - p * 2, t - p * 2);
        } else if (ch === "o") {
          ctx.fillStyle = "#141b24";
          ctx.fillRect(px, py, t, t);
          ctx.beginPath();
          ctx.arc(px + t / 2, py + t / 2, t * 0.34, 0, Math.PI * 2);
          ctx.fillStyle = "#34445a";
          ctx.fill();
          ctx.strokeStyle = "#536987";
          ctx.lineWidth = 2;
          ctx.stroke();
        } else {
          ctx.fillStyle = (x + y) % 2 === 0 ? "#131922" : "#151c26";
          ctx.fillRect(px, py, t, t);
          if (ch === ">") {
            ctx.fillStyle = "rgba(56, 217, 192, 0.2)";
            ctx.fillRect(px + 1, py + 1, t - 2, t - 2);
            ctx.fillStyle = "#38d9c0";
            ctx.font = `700 ${Math.max(10, t * 0.36)}px monospace`;
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText("»", px + t / 2, py + t / 2);
          }
          if (this.zoneCells.has(keyOf(x, y))) {
            ctx.fillStyle = "rgba(229, 169, 60, 0.18)";
            ctx.fillRect(px + 1, py + 1, t - 2, t - 2);
            ctx.strokeStyle = "rgba(229, 169, 60, 0.65)";
            ctx.lineWidth = 1.4;
            ctx.strokeRect(px + 2.5, py + 2.5, t - 5, t - 5);
          }
          ctx.strokeStyle = "rgba(255,255,255,0.04)";
          ctx.lineWidth = 1;
          ctx.strokeRect(px + 0.5, py + 0.5, t - 1, t - 1);
        }
      }
    }

    // Coordinates
    if (t >= 20) {
      ctx.fillStyle = "rgba(142, 160, 181, 0.55)";
      ctx.font = "10px monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      for (let x = 0; x < this.width; x++) {
        ctx.fillText(String(x), ox + (x + 0.5) * t, oy - 11);
      }
      ctx.textAlign = "right";
      for (let y = 0; y < this.height; y++) {
        ctx.fillText(String(y), ox - 8, oy + (y + 0.5) * t);
      }
    }

    // Cover overlay
    if (this.showCover && this.coverData?.origin) {
      this._drawCoverOverlay(ctx);
    }

    // Range bands for selected ranged unit
    if (this.showRange) {
      this._drawRangeBands(ctx);
    }

    // Shift-rect drag preview
    if (this._rectStart && this.hoverCell) {
      const x0 = Math.min(this._rectStart[0], this.hoverCell[0]);
      const x1 = Math.max(this._rectStart[0], this.hoverCell[0]);
      const y0 = Math.min(this._rectStart[1], this.hoverCell[1]);
      const y1 = Math.max(this._rectStart[1], this.hoverCell[1]);
      ctx.fillStyle = "rgba(56, 217, 192, 0.2)";
      ctx.fillRect(ox + x0 * t, oy + y0 * t, (x1 - x0 + 1) * t, (y1 - y0 + 1) * t);
      ctx.strokeStyle = "#38d9c0";
      ctx.lineWidth = 2;
      ctx.strokeRect(ox + x0 * t + 1, oy + y0 * t + 1, (x1 - x0 + 1) * t - 2, (y1 - y0 + 1) * t - 2);
    } else if (this.hoverCell) {
      const [hx, hy] = this.hoverCell;
      ctx.strokeStyle = "rgba(255, 255, 255, 0.45)";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(ox + hx * t + 1, oy + hy * t + 1, t - 2, t - 2);
    }

    // Combatant tokens
    const teams = [...new Set(this.combatants.map((u) => u.team))];
    for (const u of this.combatants) {
      if (!Array.isArray(u.spawn)) continue;
      if (this._draggingUnitId === u.id) continue;
      this._drawUnitToken(ctx, u, u.spawn[0], u.spawn[1], teams, u.id === this.selectedUnitId);
    }
    if (this._draggingUnitId) {
      const du = this.combatants.find((u) => u.id === this._draggingUnitId);
      if (du) {
        const dropCell = this.hoverCell && this._isWalkable(this.hoverCell[0], this.hoverCell[1])
          ? this.hoverCell
          : du.spawn;
        if (dropCell) {
          this._drawUnitToken(ctx, du, dropCell[0], dropCell[1], teams, true, 0.78);
        }
      }
    }

    ctx.restore();
  }

  _drawCoverOverlay(ctx) {
    const t = this.tile;
    const ox = this.offsetX;
    const oy = this.offsetY;
    const orig = this.coverData.origin;
    const cells = this.coverData.cells || {};
    ctx.save();
    for (let y = 0; y < this.height; y++) {
      for (let x = 0; x < this.width; x++) {
        if (!this._isWalkable(x, y)) continue;
        const px = ox + x * t;
        const py = oy + y * t;
        if (x === orig[0] && y === orig[1]) {
          ctx.fillStyle = "rgba(56, 182, 255, 0.25)";
          ctx.fillRect(px + 1, py + 1, t - 2, t - 2);
          ctx.strokeStyle = "#56ccf2";
          ctx.lineWidth = 2;
          ctx.strokeRect(px + 2, py + 2, t - 4, t - 4);
          continue;
        }
        const entry = cells[keyOf(x, y)];
        if (!entry) continue;
        const isThreeQ = entry.cover >= 2;
        ctx.fillStyle = isThreeQ ? "rgba(56, 217, 192, 0.26)" : "rgba(229, 169, 60, 0.22)";
        ctx.fillRect(px + 1, py + 1, t - 2, t - 2);
        ctx.strokeStyle = isThreeQ ? "rgba(56, 217, 192, 0.78)" : "rgba(229, 169, 60, 0.68)";
        ctx.lineWidth = 1.2;
        ctx.strokeRect(px + 1.5, py + 1.5, t - 3, t - 3);
        if (t >= 20) {
          ctx.fillStyle = isThreeQ ? "#8bf3e3" : "#f7d486";
          ctx.font = `700 ${Math.max(9, Math.floor(t * 0.28))}px monospace`;
          ctx.textAlign = "right";
          ctx.textBaseline = "bottom";
          ctx.fillText(isThreeQ ? "¾" : "½", px + t - 3, py + t - 2);
        }
      }
    }
    ctx.restore();
  }

  _drawRangeBands(ctx) {
    const unit = this.combatants.find((u) => u.id === this.selectedUnitId);
    const hasThrown = Boolean(unit?.thrown_weapon && (unit?.thrown_band_width || 0) > 0);
    if (!unit || (!unit.weapon_ranged && !hasThrown) || !Array.isArray(unit.spawn)) return;
    const isThrownOnly = !unit.weapon_ranged && hasThrown;
    const [cx, cy] = unit.spawn;
    const t = this.tile;
    const ox = this.offsetX;
    const oy = this.offsetY;
    const bw = isThrownOnly ? unit.thrown_band_width || 0 : unit.weapon_band_width || 0;
    const rings = [];
    if (bw > 0) {
      const maxD = Math.max(cx, this.width - 1 - cx, cy, this.height - 1 - cy);
      const maxB = isThrownOnly ? 4 : 6;
      for (let b = 1; b <= maxB; b++) {
        const r = b * bw;
        if (r > maxD + bw) break;
        const lbl = b === 1 ? (isThrownOnly ? "T0" : "0") : `${isThrownOnly ? "T" : ""}-${(b - 1) * 2}`;
        rings.push({ r, label: lbl });
      }
    } else if (unit.weapon_ranges?.length) {
      const labels = ["S", "M", "L"];
      unit.weapon_ranges.forEach((r, idx) => rings.push({ r, label: labels[idx] || String(r) }));
    }
    if (!rings.length) return;
    ctx.save();
    ctx.beginPath();
    ctx.rect(ox, oy, this.width * t, this.height * t);
    ctx.clip();
    rings.forEach(({ r, label }, idx) => {
      const x0 = ox + (cx - r) * t;
      const y0 = oy + (cy - r) * t;
      const x1 = ox + (cx + r + 1) * t;
      const y1 = oy + (cy + r + 1) * t;
      const alpha = Math.max(0.22, 0.55 - idx * 0.07);
      ctx.strokeStyle = isThrownOnly
        ? `rgba(245, 196, 102, ${alpha})`
        : `rgba(110, 210, 255, ${alpha})`;
      ctx.lineWidth = 1.4;
      ctx.setLineDash([5, 4]);
      ctx.strokeRect(x0 + 0.5, y0 + 0.5, x1 - x0 - 1, y1 - y0 - 1);
      ctx.setLineDash([]);
      if (t >= 16) {
        const lx = Math.min(ox + this.width * t - 14, Math.max(ox + 14, x1));
        const ly = Math.min(oy + this.height * t - 8, Math.max(oy + 10, oy + (cy + 0.5) * t));
        ctx.fillStyle = "rgba(12, 18, 28, 0.9)";
        ctx.fillRect(lx - 12, ly - 6, 24, 12);
        ctx.fillStyle = isThrownOnly ? "#ffd98c" : "#9fe2ff";
        ctx.font = "700 9px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(label, lx, ly + 0.5);
      }
    });
    ctx.restore();
  }

  _drawUnitToken(ctx, u, x, y, teams, selected, alpha = 1) {
    const c = this._cellCenterPx(x, y);
    const r = Math.max(10, Math.min(22, this.tile * 0.37));
    const color = TEAM_COLORS[Math.max(0, teams.indexOf(u.team)) % TEAM_COLORS.length];

    ctx.save();
    ctx.globalAlpha = alpha;
    if (selected) {
      ctx.beginPath();
      ctx.arc(c.x, c.y, r + 4, 0, Math.PI * 2);
      ctx.strokeStyle = "#f5c35e";
      ctx.lineWidth = 2.4;
      ctx.stroke();
    }
    ctx.beginPath();
    ctx.arc(c.x, c.y, r, 0, Math.PI * 2);
    ctx.fillStyle = "#16202e";
    ctx.fill();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.6;
    ctx.stroke();

    const initials = u.id.slice(0, 3).toUpperCase();
    ctx.fillStyle = "#eef5ff";
    ctx.font = `700 ${Math.max(9, Math.floor(r * 0.65))}px monospace`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(initials, c.x, c.y + 0.5);

    // Small controller / ranged badge
    const badge = u.weapon_ranged ? "🏹" : u.default_controller === "human" ? "H" : "AI";
    if (this.tile >= 28) {
      ctx.fillStyle = "#0e1520";
      ctx.fillRect(c.x + r - 11, c.y - r - 3, 14, 11);
      ctx.fillStyle = u.default_controller === "human" ? "#38d9c0" : "#8ea0b5";
      ctx.font = "700 8px monospace";
      ctx.fillText(badge, c.x + r - 4, c.y - r + 2.5);
    }
    ctx.restore();
  }
}
