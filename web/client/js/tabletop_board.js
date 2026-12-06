// Freeform 60fps HTML5 Canvas battlemap for Tabletop Sandbox rooms.
// Zero rules enforcement: drag any controlled miniature to any square, measure Chebyshev
// distance & range bands with the tape-measure ruler (M), inspect cover sightlines (C),
// and drop Alt+Click pings for other players at the table.

const TEAM_COLORS = ["#38b6ff", "#ef6461", "#5ad47b", "#e5a93c", "#b48ef7", "#38d9c0"];

function teamColor(team, teams) {
  const idx = Math.max(0, teams.indexOf(team));
  return TEAM_COLORS[idx % TEAM_COLORS.length];
}

function shortLabel(id) {
  if (!id) return "?";
  if (id.length <= 3) return id.toUpperCase();
  const m = id.match(/^([a-zA-Z]+?)(\d+)$/);
  if (m) return (m[1][0] + m[2]).toUpperCase().slice(0, 3);
  if (id.includes("_")) {
    const parts = id.split("_").filter(Boolean);
    if (parts.length >= 2) return (parts[0][0] + parts[1].slice(0, 2)).toUpperCase();
  }
  return id.slice(0, 3).toUpperCase();
}

function distCheb(a, b) {
  return Math.max(Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1]));
}

function condIcon(cond) {
  const low = String(cond || "").toLowerCase();
  if (low === "dead") return "✕";
  if (low === "dying") return "⚠";
  if (low === "stabilized") return "✚";
  if (low === "prone") return "⬇";
  if (low.includes("skip")) return "⏭";
  return "•";
}

export class TabletopBoard {
  constructor(canvas, tooltipEl, callbacks = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.tooltipEl = tooltipEl;
    this.cb = callbacks;

    this.snapshot = null;
    this.state = {
      selectedUnitId: null,
      rulerActive: false,
      showCover: false,
      coverData: null,
      playerId: null,
      gmMode: false,
    };

    // Camera
    this.tile = 44;
    this.offsetX = 36;
    this.offsetY = 30;
    this.cssW = 640;
    this.cssH = 360;
    this.dpr = 1;
    this.hasFitted = false;
    this.userMovedCamera = false;
    this.lastMapKey = null;

    // Interactions
    this.hoverCell = null;
    this.hoverUnitId = null;
    this.mousePx = { x: 0, y: 0 };
    this._lastCoverKey = null;

    // Miniature dragging
    this.dragUnit = null; // { id, startPos, startPx, curPx, moved, canEdit }

    // Camera panning
    this.panning = false;
    this.panStart = { x: 0, y: 0, ox: 0, oy: 0 };

    // Tape-measure ruler
    this.rulerStart = null; // [x, y]
    this.rulerEnd = null; // [x, y]
    this.rulerDragging = false;

    // Smooth position interpolation for remote updates
    this.visualPos = new Map(); // id -> { x, y }
    this._allAdjLayout = new Map(); // id -> { cx, cy } in CSS px when no grid map

    this._bindEvents();
    this._ro = new ResizeObserver(() => {
      requestAnimationFrame(() => this._resize());
    });
    this._ro.observe(canvas.parentElement);
    this._resize();
    this._loop = this._loop.bind(this);
    this._raf = requestAnimationFrame(this._loop);
  }

  destroy() {
    cancelAnimationFrame(this._raf);
    this._ro.disconnect();
  }

  setState(snapshot, state = {}) {
    this.snapshot = snapshot;
    this.state = { ...this.state, ...state };

    const mapKey = snapshot?.map
      ? `${snapshot.map.name}:${snapshot.map.width}x${snapshot.map.height}`
      : "all_adjacent";
    if (mapKey !== this.lastMapKey) {
      this.lastMapKey = mapKey;
      this.hasFitted = false;
      this.visualPos.clear();
      this.rulerStart = null;
      this.rulerEnd = null;
    }

    if (snapshot) {
      for (const u of snapshot.combatants || []) {
        if (!u.pos) continue;
        if (!this.visualPos.has(u.id)) {
          this.visualPos.set(u.id, { x: u.pos[0], y: u.pos[1] });
        }
      }
      if (!this.hasFitted) {
        this.fitToView();
        this.hasFitted = true;
      }
    }
  }

  clearRuler() {
    this.rulerStart = null;
    this.rulerEnd = null;
    this.rulerDragging = false;
  }

  fitToView() {
    const rect = this.canvas.parentElement?.getBoundingClientRect();
    if (!rect) return;
    const w = Math.max(220, rect.width);
    const h = Math.max(160, rect.height);
    this.userMovedCamera = false;
    const map = this.snapshot?.map;
    if (!map) {
      this.tile = 52;
      this.offsetX = w / 2;
      this.offsetY = h / 2;
      return;
    }
    const padX = 34;
    const padY = 28;
    const tx = Math.floor((w - padX * 2) / map.width);
    const ty = Math.floor((h - padY * 2) / map.height);
    this.tile = Math.max(18, Math.min(68, Math.min(tx, ty)));
    this.offsetX = Math.floor((w - map.width * this.tile) / 2);
    this.offsetY = Math.floor((h - map.height * this.tile) / 2);
  }

  zoomAt(factor, cx, cy) {
    const oldTile = this.tile;
    const nextTile = Math.max(16, Math.min(96, oldTile * factor));
    if (nextTile === oldTile) return;
    this.userMovedCamera = true;
    const scale = nextTile / oldTile;
    this.offsetX = cx - (cx - this.offsetX) * scale;
    this.offsetY = cy - (cy - this.offsetY) * scale;
    this.tile = nextTile;
  }

  panBy(dx, dy) {
    this.userMovedCamera = true;
    this.offsetX += dx;
    this.offsetY += dy;
  }

  _resize() {
    const parent = this.canvas.parentElement;
    if (!parent) return;
    const rect = parent.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    this.cssW = Math.max(1, rect.width);
    this.cssH = Math.max(1, rect.height);
    this.dpr = dpr;
    this.canvas.width = Math.max(1, Math.floor(this.cssW * dpr));
    this.canvas.height = Math.max(1, Math.floor(this.cssH * dpr));
    if (this.snapshot && (!this.hasFitted || !this.userMovedCamera)) {
      this.fitToView();
      this.hasFitted = true;
    }
  }

  _cellCenterPx(x, y) {
    return {
      x: this.offsetX + (x + 0.5) * this.tile,
      y: this.offsetY + (y + 0.5) * this.tile,
    };
  }

  _pxToCell(px, py) {
    const map = this.snapshot?.map;
    if (!map) return null;
    const x = Math.floor((px - this.offsetX) / this.tile);
    const y = Math.floor((py - this.offsetY) / this.tile);
    if (x < 0 || y < 0 || x >= map.width || y >= map.height) return null;
    return [x, y];
  }

  _hitUnit(px, py) {
    const units = this.snapshot?.combatants || [];
    const map = this.snapshot?.map;
    // Check in reverse order so topmost drawn token wins; prioritize selected unit slightly
    const ordered = [...units].sort((a, b) => {
      if (a.id === this.state.selectedUnitId) return 1;
      if (b.id === this.state.selectedUnitId) return -1;
      return 0;
    });
    for (let i = ordered.length - 1; i >= 0; i--) {
      const u = ordered[i];
      let cx;
      let cy;
      let r;
      if (map && u.pos) {
        const vp = this.visualPos.get(u.id) || { x: u.pos[0], y: u.pos[1] };
        const p = this._cellCenterPx(vp.x, vp.y);
        cx = p.x;
        cy = p.y;
        r = Math.max(14, this.tile * 0.42);
      } else {
        const p = this._allAdjLayout.get(u.id);
        if (!p) continue;
        cx = p.x;
        cy = p.y;
        r = 24;
      }
      if (Math.hypot(px - cx, py - cy) <= r) {
        return u;
      }
    }
    return null;
  }

  _bindEvents() {
    const getLocal = (e) => {
      const rect = this.canvas.getBoundingClientRect();
      return { x: e.clientX - rect.left, y: e.clientY - rect.top };
    };

    this.canvas.addEventListener("pointerdown", (e) => {
      const pt = getLocal(e);
      this.mousePx = pt;
      const cell = this._pxToCell(pt.x, pt.y);

      // Alt+Click drops a board ping!
      if (e.altKey && e.button === 0 && cell) {
        e.preventDefault();
        this.cb.onPing?.(cell);
        return;
      }

      // Middle click or right click pans
      if (e.button === 1 || e.button === 2) {
        e.preventDefault();
        this.panning = true;
        this.panStart = { x: pt.x, y: pt.y, ox: this.offsetX, oy: this.offsetY };
        this.canvas.setPointerCapture?.(e.pointerId);
        return;
      }
      if (e.button !== 0) return;

      // Ruler mode: drag to measure between any two cells
      if (this.state.rulerActive && cell) {
        e.preventDefault();
        this.rulerStart = cell;
        this.rulerEnd = cell;
        this.rulerDragging = true;
        this.canvas.setPointerCapture?.(e.pointerId);
        return;
      }

      // Check miniature hit
      const hit = this._hitUnit(pt.x, pt.y);
      if (hit) {
        const canEdit = Boolean(hit.can_edit || this.state.gmMode);
        this.dragUnit = {
          id: hit.id,
          startPos: hit.pos ? [...hit.pos] : null,
          startPx: pt,
          curPx: pt,
          moved: false,
          canEdit,
        };
        this.canvas.setPointerCapture?.(e.pointerId);
        return;
      }

      // Empty map space drags to pan camera
      this.panning = true;
      this.panStart = { x: pt.x, y: pt.y, ox: this.offsetX, oy: this.offsetY };
      this.canvas.setPointerCapture?.(e.pointerId);
    });

    this.canvas.addEventListener("pointermove", (e) => {
      const pt = getLocal(e);
      this.mousePx = pt;
      const cell = this._pxToCell(pt.x, pt.y);
      this.hoverCell = cell;

      if (this.rulerDragging) {
        if (cell) this.rulerEnd = cell;
        this._updateTooltip();
        return;
      }

      if (this.dragUnit) {
        this.dragUnit.curPx = pt;
        if (
          !this.dragUnit.moved &&
          Math.hypot(pt.x - this.dragUnit.startPx.x, pt.y - this.dragUnit.startPx.y) > 5
        ) {
          this.dragUnit.moved = true;
        }
        this._updateTooltip();
        return;
      }

      if (this.panning) {
        this.userMovedCamera = true;
        this.offsetX = this.panStart.ox + (pt.x - this.panStart.x);
        this.offsetY = this.panStart.oy + (pt.y - this.panStart.y);
        return;
      }

      const hit = this._hitUnit(pt.x, pt.y);
      this.hoverUnitId = hit?.id || null;

      // Update cursor
      if (this.state.rulerActive) {
        this.canvas.style.cursor = "crosshair";
      } else if (hit) {
        this.canvas.style.cursor = hit.can_edit || this.state.gmMode ? "grab" : "pointer";
      } else {
        this.canvas.style.cursor = "default";
      }

      // Cover overlay hover refresh
      if (this.state.showCover && cell) {
        const ck = `${cell[0]},${cell[1]}`;
        if (ck !== this._lastCoverKey) {
          this._lastCoverKey = ck;
          this.cb.onHoverCoverCell?.(cell);
        }
      }
      this._updateTooltip();
    });

    const finishPointer = (e) => {
      const pt = getLocal(e);
      if (this.rulerDragging) {
        this.rulerDragging = false;
        const cell = this._pxToCell(pt.x, pt.y);
        if (cell) this.rulerEnd = cell;
        return;
      }
      if (this.dragUnit) {
        const d = this.dragUnit;
        this.dragUnit = null;
        if (!d.moved) {
          this.cb.onSelectUnit?.(d.id);
        } else if (this.snapshot?.map) {
          const dest = this._pxToCell(pt.x, pt.y);
          if (dest) {
            if (!d.canEdit) {
              this.cb.onBlockedEdit?.(d.id);
            } else if (!d.startPos || dest[0] !== d.startPos[0] || dest[1] !== d.startPos[1]) {
              // Optimistically snap visualPos so it feels instantaneous
              this.visualPos.set(d.id, { x: dest[0], y: dest[1] });
              this.cb.onMoveUnit?.(d.id, dest);
            }
          }
        }
        this._updateTooltip();
        return;
      }
      if (this.panning) {
        this.panning = false;
      }
    };

    this.canvas.addEventListener("pointerup", finishPointer);
    this.canvas.addEventListener("pointercancel", finishPointer);
    this.canvas.addEventListener("pointerleave", () => {
      this.hoverCell = null;
      this.hoverUnitId = null;
      if (this.tooltipEl) this.tooltipEl.classList.add("hidden");
    });
    this.canvas.addEventListener("contextmenu", (e) => e.preventDefault());
    this.canvas.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        const pt = getLocal(e);
        const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
        this.zoomAt(factor, pt.x, pt.y);
      },
      { passive: false }
    );
  }

  _updateTooltip() {
    if (!this.tooltipEl || !this.snapshot) return;
    if (this.dragUnit?.moved && this.hoverCell && this.dragUnit.startPos) {
      const dist = distCheb(this.dragUnit.startPos, this.hoverCell);
      const lockedNote = this.dragUnit.canEdit ? "" : " · read-only seat";
      this._showTip(
        `${this.dragUnit.id} → (${this.hoverCell[0]}, ${this.hoverCell[1]}) · ${dist} sq (${dist * 5} ft)${lockedNote}`
      );
      return;
    }
    if (this.hoverUnitId) {
      const u = (this.snapshot.combatants || []).find((x) => x.id === this.hoverUnitId);
      if (u) {
        const seat = this.snapshot.room?.seats?.[u.id];
        const players = this.snapshot.room?.players || {};
        const owner = seat?.player_id ? players[seat.player_id] || "Player" : "Shared";
        const conds = (u.conditions || []).length ? ` · ${u.conditions.join(", ")}` : "";
        const escTxt = u.escalation > 0 ? ` · Esc ${u.escalation}` : "";
        this._showTip(`${u.id} (${u.team}) · HP ${u.hp}/${u.hp_max}${escTxt}${conds} · ${owner}`);
        return;
      }
    }
    if (this.state.showCover && this.hoverCell && this.state.coverData?.cells) {
      const key = `${this.hoverCell[0]},${this.hoverCell[1]}`;
      const info = this.state.coverData.cells[key];
      const orig = this.state.coverData.origin;
      if (orig) {
        const dist = distCheb(orig, this.hoverCell);
        const covLbl = !info
          ? "Clear LoS"
          : info.cover >= 3
          ? "Full Cover (Blocked)"
          : info.cover === 2
          ? "3/4 Cover (+2 RD)"
          : "Half Cover (+1 RD)";
        this._showTip(
          `(${this.hoverCell[0]}, ${this.hoverCell[1]}) · ${dist} sq from (${orig[0]}, ${orig[1]}) · ${covLbl}`
        );
        return;
      }
    }
    this.tooltipEl.classList.add("hidden");
  }

  _showTip(text) {
    if (!this.tooltipEl) return;
    this.tooltipEl.textContent = text;
    this.tooltipEl.classList.remove("hidden");
    const pad = 12;
    const x = Math.min(this.cssW - 240, Math.max(8, this.mousePx.x + pad));
    const y = Math.min(this.cssH - 36, Math.max(8, this.mousePx.y + pad));
    this.tooltipEl.style.left = `${x}px`;
    this.tooltipEl.style.top = `${y}px`;
  }

  _loop(now) {
    this._render(now);
    this._raf = requestAnimationFrame(this._loop);
  }

  _render(now) {
    const ctx = this.ctx;
    ctx.save();
    ctx.scale(this.dpr, this.dpr);

    // Rich dark battlemat backdrop
    ctx.fillStyle = "#0e1520";
    ctx.fillRect(0, 0, this.cssW, this.cssH);

    const snap = this.snapshot;
    if (!snap) {
      ctx.restore();
      return;
    }

    // Lerp remote unit positions smoothly
    for (const u of snap.combatants || []) {
      if (!u.pos) continue;
      if (this.dragUnit?.moved && this.dragUnit.id === u.id) continue;
      const vp = this.visualPos.get(u.id);
      if (!vp) {
        this.visualPos.set(u.id, { x: u.pos[0], y: u.pos[1] });
      } else {
        vp.x += (u.pos[0] - vp.x) * 0.28;
        vp.y += (u.pos[1] - vp.y) * 0.28;
        if (Math.abs(vp.x - u.pos[0]) < 0.01) vp.x = u.pos[0];
        if (Math.abs(vp.y - u.pos[1]) < 0.01) vp.y = u.pos[1];
      }
    }

    if (snap.map) {
      this._drawGrid(ctx, snap.map);
      if (this.state.showCover && this.state.coverData) {
        this._drawCover(ctx, this.state.coverData);
      }
      if (this.hoverCell && !this.panning) {
        const [hx, hy] = this.hoverCell;
        ctx.strokeStyle = this.state.rulerActive
          ? "rgba(229, 169, 60, 0.85)"
          : "rgba(230, 237, 245, 0.35)";
        ctx.lineWidth = 1.5;
        ctx.strokeRect(
          this.offsetX + hx * this.tile + 1,
          this.offsetY + hy * this.tile + 1,
          this.tile - 2,
          this.tile - 2
        );
      }
      this._drawUnitsGrid(ctx, snap, now);
      this._drawRuler(ctx, snap);
      this._drawPings(ctx, snap.pings || []);
    } else {
      this._drawAllAdjacent(ctx, snap, now);
    }

    ctx.restore();
  }

  _drawGrid(ctx, map) {
    const t = this.tile;
    const ox = this.offsetX;
    const oy = this.offsetY;
    const mw = map.width * t;
    const mh = map.height * t;

    // Subtle board shadow & frame
    ctx.fillStyle = "rgba(0, 0, 0, 0.35)";
    ctx.fillRect(ox + 4, oy + 5, mw, mh);
    ctx.strokeStyle = "#2b3d54";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(ox - 0.5, oy - 0.5, mw + 1, mh + 1);

    const rows = map.rows || [];
    for (let y = 0; y < map.height; y++) {
      const row = rows[y] || "";
      for (let x = 0; x < map.width; x++) {
        const ch = row[x] || ".";
        const px = ox + x * t;
        const py = oy + y * t;
        const checker = (x + y) % 2 === 0;
        ctx.fillStyle = checker ? "#16202e" : "#192434";
        ctx.fillRect(px, py, t, t);

        if (ch === "#") {
          ctx.fillStyle = "#2b384a";
          ctx.fillRect(px + 1, py + 1, t - 2, t - 2);
          ctx.fillStyle = "#3a4b63";
          ctx.fillRect(px + 2, py + 2, t - 4, Math.max(3, t * 0.16));
          ctx.strokeStyle = "#121a24";
          ctx.lineWidth = 1;
          ctx.strokeRect(px + 1, py + 1, t - 2, t - 2);
        } else if (ch === "=") {
          const pad = Math.max(3, t * 0.14);
          ctx.fillStyle = "#6c5234";
          ctx.fillRect(px + pad, py + pad, t - pad * 2, t - pad * 2);
          ctx.strokeStyle = "#c2995f";
          ctx.lineWidth = 1.25;
          ctx.strokeRect(px + pad, py + pad, t - pad * 2, t - pad * 2);
          ctx.beginPath();
          ctx.moveTo(px + pad + 2, py + t / 2);
          ctx.lineTo(px + t - pad - 2, py + t / 2);
          ctx.strokeStyle = "rgba(255, 224, 178, 0.35)";
          ctx.stroke();
        } else if (ch === "o") {
          ctx.beginPath();
          ctx.arc(px + t / 2, py + t / 2, t * 0.34, 0, Math.PI * 2);
          ctx.fillStyle = "#3a4b63";
          ctx.fill();
          ctx.strokeStyle = "#5c7391";
          ctx.lineWidth = 1.5;
          ctx.stroke();
        } else if (ch === ">") {
          ctx.fillStyle = "rgba(90, 212, 123, 0.16)";
          ctx.fillRect(px + 1, py + 1, t - 2, t - 2);
          ctx.fillStyle = "#5ad47b";
          ctx.font = `700 ${Math.max(10, t * 0.36)}px monospace`;
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText("»", px + t / 2, py + t / 2);
        }

        // Crisp subtle grid lines
        ctx.strokeStyle = "rgba(142, 160, 181, 0.12)";
        ctx.lineWidth = 1;
        ctx.strokeRect(px, py, t, t);
      }
    }

    // Subtle edge coordinates (0, 1, 2...)
    if (t >= 20) {
      ctx.fillStyle = "rgba(142, 160, 181, 0.55)";
      ctx.font = `600 ${Math.min(11, Math.max(8, t * 0.25))}px ui-monospace, monospace`;
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      for (let x = 0; x < map.width; x++) {
        ctx.fillText(String(x), ox + (x + 0.5) * t, oy - 4);
      }
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      for (let y = 0; y < map.height; y++) {
        ctx.fillText(String(y), ox - 5, oy + (y + 0.5) * t);
      }
    }
  }

  _drawCover(ctx, coverData) {
    const t = this.tile;
    const ox = this.offsetX;
    const oy = this.offsetY;
    const cells = coverData.cells || {};
    for (const [key, info] of Object.entries(cells)) {
      const [xs, ys] = key.split(",");
      const x = Number(xs);
      const y = Number(ys);
      const lvl = Number(info.cover || 0);
      if (lvl <= 0) continue;
      ctx.fillStyle =
        lvl >= 3
          ? "rgba(232, 84, 84, 0.28)"
          : lvl === 2
          ? "rgba(229, 140, 60, 0.26)"
          : "rgba(229, 195, 60, 0.2)";
      ctx.fillRect(ox + x * t + 1, oy + y * t + 1, t - 2, t - 2);
    }
    if (coverData.origin) {
      const [cx, cy] = coverData.origin;
      ctx.strokeStyle = "#38d9c0";
      ctx.lineWidth = 2;
      ctx.strokeRect(ox + cx * t + 1.5, oy + cy * t + 1.5, t - 3, t - 3);
    }
  }

  _drawUnitsGrid(ctx, snap, now) {
    const units = snap.combatants || [];
    const teams = [...new Set(units.map((u) => u.team))];
    const players = snap.room?.players || {};
    const seats = snap.room?.seats || {};

    // Group units sharing the same square so stacked miniatures stay slightly fanned & selectable
    const cellGroups = new Map();
    for (const u of units) {
      if (!u.pos) continue;
      const k = `${u.pos[0]},${u.pos[1]}`;
      if (!cellGroups.has(k)) cellGroups.set(k, []);
      cellGroups.get(k).push(u.id);
    }

    // Draw non-dragged units first, dragged unit on top
    const ordered = [...units].sort((a, b) => {
      if (this.dragUnit?.moved && a.id === this.dragUnit.id) return 1;
      if (this.dragUnit?.moved && b.id === this.dragUnit.id) return -1;
      if (a.id === this.state.selectedUnitId) return 1;
      if (b.id === this.state.selectedUnitId) return -1;
      return 0;
    });

    for (const u of ordered) {
      if (!u.pos) continue;
      const isDragging = Boolean(this.dragUnit?.moved && this.dragUnit.id === u.id);
      const vp = this.visualPos.get(u.id) || { x: u.pos[0], y: u.pos[1] };
      let p = this._cellCenterPx(vp.x, vp.y);

      // Subtle fan offset when multiple units occupy the exact same cell
      const grp = cellGroups.get(`${u.pos[0]},${u.pos[1]}`) || [];
      if (grp.length > 1 && !isDragging) {
        const idx = grp.indexOf(u.id);
        const angle = (idx / grp.length) * Math.PI * 2 - Math.PI / 4;
        const spread = Math.min(10, this.tile * 0.2);
        p = { x: p.x + Math.cos(angle) * spread, y: p.y + Math.sin(angle) * spread };
      }

      if (isDragging) {
        // Origin ghost + dashed drag path + target cell highlight + distance callout
        const origP = this._cellCenterPx(u.pos[0], u.pos[1]);
        ctx.save();
        ctx.beginPath();
        ctx.arc(origP.x, origP.y, Math.max(10, this.tile * 0.34), 0, Math.PI * 2);
        ctx.fillStyle = "rgba(230, 237, 245, 0.14)";
        ctx.fill();
        ctx.setLineDash([4, 3]);
        ctx.strokeStyle = "rgba(230, 237, 245, 0.45)";
        ctx.lineWidth = 1.5;
        ctx.stroke();

        const targetCell = this._pxToCell(this.dragUnit.curPx.x, this.dragUnit.curPx.y);
        const endPt = targetCell ? this._cellCenterPx(targetCell[0], targetCell[1]) : this.dragUnit.curPx;
        if (targetCell) {
          ctx.fillStyle = this.dragUnit.canEdit
            ? "rgba(56, 217, 192, 0.22)"
            : "rgba(232, 84, 84, 0.22)";
          ctx.fillRect(
            this.offsetX + targetCell[0] * this.tile + 1,
            this.offsetY + targetCell[1] * this.tile + 1,
            this.tile - 2,
            this.tile - 2
          );
        }
        ctx.beginPath();
        ctx.moveTo(origP.x, origP.y);
        ctx.lineTo(endPt.x, endPt.y);
        ctx.strokeStyle = this.dragUnit.canEdit ? "#38d9c0" : "#e85454";
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.restore();

        p = { x: this.dragUnit.curPx.x, y: this.dragUnit.curPx.y - 4 };
        this._drawToken(ctx, u, p.x, p.y, Math.max(13, this.tile * 0.38), teams, seats, players, snap, now, true);

        if (targetCell) {
          const dist = distCheb(u.pos, targetCell);
          this._drawPill(ctx, p.x, p.y - Math.max(20, this.tile * 0.56), `${dist} sq`, "#0e1520", "#38d9c0");
        }
        continue;
      }

      const r = Math.max(12, Math.min(24, this.tile * 0.37));
      this._drawToken(ctx, u, p.x, p.y, r, teams, seats, players, snap, now, false);
    }
  }

  _drawAllAdjacent(ctx, snap, now) {
    const units = snap.combatants || [];
    const teams = [...new Set(units.map((u) => u.team))];
    const players = snap.room?.players || {};
    const seats = snap.room?.seats || {};
    this._allAdjLayout.clear();

    const cx = this.cssW / 2;
    const cy = this.cssH / 2;
    const rx = Math.min(this.cssW * 0.38, 220);
    const ry = Math.min(this.cssH * 0.36, 110);

    // Subtle tabletop felt ellipse
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(cx, cy, rx + 46, ry + 38, 0, 0, Math.PI * 2);
    ctx.fillStyle = "#15202e";
    ctx.fill();
    ctx.strokeStyle = "#2b3d54";
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.fillStyle = "rgba(142, 160, 181, 0.5)";
    ctx.font = "600 11px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("All-Adjacent Tabletop Mat — click any miniature to open its Desk", cx, cy + ry + 26);
    ctx.restore();

    units.forEach((u, idx) => {
      const ang = (idx / Math.max(1, units.length)) * Math.PI * 2 - Math.PI / 2;
      const ux = cx + Math.cos(ang) * rx;
      const uy = cy + Math.sin(ang) * ry;
      this._allAdjLayout.set(u.id, { x: ux, y: uy });
      this._drawToken(ctx, u, ux, uy, 22, teams, seats, players, snap, now, false);
    });
  }

  _drawToken(ctx, u, cx, cy, r, teams, seats, players, snap, now, lifted) {
    const col = teamColor(u.team, teams);
    const isTurn = snap.turn_of === u.id;
    const isSelected = this.state.selectedUnitId === u.id;
    const conds = u.conditions || [];
    const isDead = conds.some((c) => String(c).toLowerCase() === "dead");
    const isProne = conds.some((c) => String(c).toLowerCase() === "prone");

    ctx.save();
    if (isDead) ctx.globalAlpha = 0.55;

    // Active turn warm pulsing halo
    if (isTurn) {
      const pulse = 0.55 + 0.35 * Math.sin(now * 0.005);
      ctx.beginPath();
      ctx.arc(cx, cy, r + 6, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(229, 169, 60, ${pulse})`;
      ctx.lineWidth = 3;
      ctx.stroke();
    }

    // Selected Desk teal ring
    if (isSelected) {
      ctx.beginPath();
      ctx.arc(cx, cy, r + 3.5, 0, Math.PI * 2);
      ctx.strokeStyle = "#38d9c0";
      ctx.lineWidth = 2.2;
      ctx.stroke();
    }

    // Drop shadow
    ctx.beginPath();
    ctx.arc(cx, cy + (lifted ? 6 : 2.5), r, 0, Math.PI * 2);
    ctx.fillStyle = lifted ? "rgba(0, 0, 0, 0.55)" : "rgba(0, 0, 0, 0.38)";
    ctx.fill();

    // Miniature disc
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    const grad = ctx.createRadialGradient(cx - r * 0.3, cy - r * 0.35, r * 0.1, cx, cy, r);
    grad.addColorStop(0, "#ffffff33");
    grad.addColorStop(1, "#00000033");
    ctx.fillStyle = col;
    ctx.fill();
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.lineWidth = isProne ? 2 : 1.6;
    if (isProne) ctx.setLineDash([4, 2]);
    ctx.strokeStyle = isSelected ? "#ffffff" : "rgba(12, 16, 22, 0.85)";
    ctx.stroke();
    ctx.setLineDash([]);

    // Short label inside disc
    ctx.fillStyle = "#0b1017";
    ctx.font = `800 ${Math.max(9, Math.round(r * 0.68))}px -apple-system, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(shortLabel(u.id), cx, cy + 0.5);

    // HP pill along bottom of miniature
    const hpText = `${u.hp}/${u.hp_max}`;
    const hpBg = u.hp <= 0 ? "#8f2424" : u.hp <= u.hp_max / 2 ? "#7a5315" : "#111b27";
    const hpFg = u.hp <= 0 ? "#ffd4d4" : "#e6edf5";
    this._drawMiniTag(ctx, cx, cy + r + 5, hpText, hpBg, hpFg);

    // Escalation pip (top-right) when > 0
    if ((u.escalation || 0) > 0) {
      this._drawMiniTag(ctx, cx + r * 0.78, cy - r * 0.78, `E${u.escalation}`, "#c46b1a", "#fff7e6");
    }

    // Condition badges (top-left)
    if (conds.length) {
      const icons = conds.slice(0, 2).map(condIcon).join("");
      this._drawMiniTag(ctx, cx - r * 0.78, cy - r * 0.78, icons, "#382442", "#f5d7ff");
    }

    // Ownership star if claimed by you
    const seat = seats[u.id];
    if (seat?.player_id && seat.player_id === this.state.playerId) {
      ctx.fillStyle = "#ffe082";
      ctx.font = "700 10px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("★", cx, cy - r - 5);
    } else if (seat?.player_id && players[seat.player_id]) {
      const initials = players[seat.player_id].slice(0, 2).toUpperCase();
      this._drawMiniTag(ctx, cx, cy - r - 7, initials, "#1d2838", "#9cb4cf");
    }

    ctx.restore();
  }

  _drawMiniTag(ctx, cx, cy, text, bg, fg) {
    ctx.save();
    ctx.font = "700 9px ui-monospace, monospace";
    const w = Math.max(18, ctx.measureText(text).width + 8);
    const h = 13;
    ctx.fillStyle = bg;
    ctx.beginPath();
    ctx.roundRect(cx - w / 2, cy - h / 2, w, h, 4);
    ctx.fill();
    ctx.strokeStyle = "rgba(255, 255, 255, 0.16)";
    ctx.lineWidth = 0.8;
    ctx.stroke();
    ctx.fillStyle = fg;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, cx, cy + 0.5);
    ctx.restore();
  }

  _drawPill(ctx, cx, cy, text, bg, border) {
    ctx.save();
    ctx.font = "700 11px ui-monospace, monospace";
    const w = ctx.measureText(text).width + 14;
    const h = 20;
    ctx.fillStyle = bg;
    ctx.beginPath();
    ctx.roundRect(cx - w / 2, cy - h / 2, w, h, 6);
    ctx.fill();
    ctx.strokeStyle = border;
    ctx.lineWidth = 1.4;
    ctx.stroke();
    ctx.fillStyle = "#f2f6fb";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, cx, cy + 0.5);
    ctx.restore();
  }

  _drawRuler(ctx, snap) {
    if (!this.rulerStart || !this.rulerEnd) return;
    const p1 = this._cellCenterPx(this.rulerStart[0], this.rulerStart[1]);
    const p2 = this._cellCenterPx(this.rulerEnd[0], this.rulerEnd[1]);
    const dist = distCheb(this.rulerStart, this.rulerEnd);

    ctx.save();
    // Highlight endpoints
    for (const c of [this.rulerStart, this.rulerEnd]) {
      ctx.fillStyle = "rgba(229, 169, 60, 0.2)";
      ctx.fillRect(
        this.offsetX + c[0] * this.tile + 1,
        this.offsetY + c[1] * this.tile + 1,
        this.tile - 2,
        this.tile - 2
      );
    }

    ctx.beginPath();
    ctx.moveTo(p1.x, p1.y);
    ctx.lineTo(p2.x, p2.y);
    ctx.strokeStyle = "#e5a93c";
    ctx.lineWidth = 2.5;
    ctx.setLineDash([6, 4]);
    ctx.stroke();
    ctx.setLineDash([]);

    for (const pt of [p1, p2]) {
      ctx.beginPath();
      ctx.arc(pt.x, pt.y, 4.5, 0, Math.PI * 2);
      ctx.fillStyle = "#e5a93c";
      ctx.fill();
    }

    // Lookup range band hint from selected unit's prefilled sheet (zero math!)
    let bandHint = "";
    const sel = (snap.combatants || []).find((u) => u.id === this.state.selectedUnitId);
    const lo = sel?.sheet?.loadouts?.[sel.active_loadout];
    const rw = lo?.ranged_attacks?.[0];
    if (rw && dist > 0 && rw.band_width > 0) {
      const bandIdx = Math.ceil(dist / rw.band_width) - 1;
      const bandRow = rw.bands?.[bandIdx];
      if (bandRow) {
        bandHint = ` · ${bandRow.band} (${bandRow.penalty >= 0 ? `+${bandRow.penalty}` : bandRow.penalty})`;
      } else {
        bandHint = ` · Band ${bandIdx + 1}`;
      }
    }

    const midX = (p1.x + p2.x) / 2;
    const midY = (p1.y + p2.y) / 2 - 16;
    this._drawPill(ctx, midX, midY, `${dist} sq · ${dist * 5} ft${bandHint}`, "#131a24", "#e5a93c");
    ctx.restore();
  }

  _drawPings(ctx, pings) {
    const nowSec = Date.now() / 1000;
    for (const ping of pings) {
      const age = Math.max(0, nowSec - Number(ping.ts || 0));
      if (age > 3.0) continue;
      const pct = age / 3.0;
      const pt = this._cellCenterPx(ping.x, ping.y);
      ctx.save();
      ctx.beginPath();
      ctx.arc(pt.x, pt.y, 8 + pct * this.tile * 0.9, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(56, 217, 192, ${Math.max(0, 1 - pct)})`;
      ctx.lineWidth = 3 * (1 - pct * 0.6);
      ctx.stroke();
      if (age < 2.2) {
        this._drawMiniTag(ctx, pt.x, pt.y - 18, ping.by || "Ping", "#10282a", "#38d9c0");
      }
      ctx.restore();
    }
  }
}
