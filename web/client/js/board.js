// 60fps HTML5 Canvas battlefield renderer with 0ms hover previews, threat overlays,
// held-stamina tethers, event animations, and Tabletop Mode draggable stamina chips.

const TEAM_COLORS = ["#38b6ff", "#ef6461", "#5ad47b", "#e5a93c"];

function teamColor(team, teams) {
  const idx = Math.max(0, teams.indexOf(team));
  return TEAM_COLORS[idx % TEAM_COLORS.length];
}

function shortLabel(id) {
  if (id.length <= 3) return id.toUpperCase();
  const m = id.match(/^([a-zA-Z]+?)(\d+)$/);
  if (m) return (m[1][0] + m[2]).toUpperCase().slice(0, 3);
  if (id.includes("_")) {
    const parts = id.split("_").filter(Boolean);
    if (parts.length >= 2) {
      return (parts[0][0] + parts[1].slice(0, 2)).toUpperCase();
    }
  }
  return id.slice(0, 3).toUpperCase();
}

function keyOf(x, y) {
  return `${x},${y}`;
}

function distCheb(a, b) {
  return Math.max(Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1]));
}

export class TacticalBoard {
  constructor(canvas, tooltipEl, callbacks) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.tooltipEl = tooltipEl;
    this.cb = callbacks;

    this.snapshot = null;
    this.uiState = null;

    // Camera in CSS pixels
    this.tile = 48;
    this.offsetX = 40;
    this.offsetY = 40;
    this.hasFitted = false;
    this.userMovedCamera = false;
    this.lastMapKey = null;

    // Pointer state
    this.hoverCell = null;
    this.hoverUnitId = null;
    this.mousePx = { x: 0, y: 0 };
    this.draggingPan = false;
    this.dragMoved = false;
    this.panStart = { x: 0, y: 0, ox: 0, oy: 0 };

    // Skeuomorphic Hold chip dragging (Tabletop Mode)
    this.draggingChip = false;
    this.chipTrayRect = null;

    // Animation state
    this.visualPos = new Map(); // id -> {x, y} in grid coords
    this.effects = []; // {kind, t0, dur, ...}
    this.lastEventCount = 0;

    this._bindEvents();
    this._resizeObserver = new ResizeObserver(() => this._resize());
    this._resizeObserver.observe(canvas.parentElement);
    this._resize();
    this._loop = this._loop.bind(this);
    this._raf = requestAnimationFrame(this._loop);
  }

  destroy() {
    cancelAnimationFrame(this._raf);
    this._resizeObserver.disconnect();
  }

  setState(snapshot, uiState) {
    const prevSnap = this.snapshot;
    this.snapshot = snapshot;
    this.uiState = uiState;

    const mapKey = snapshot?.map
      ? `${snapshot.map.name}:${snapshot.map.width}x${snapshot.map.height}`
      : "all_adjacent";
    if (mapKey !== this.lastMapKey) {
      this.lastMapKey = mapKey;
      this.hasFitted = false;
      this.visualPos.clear();
      this.effects = [];
      this.lastEventCount = 0;
    }

    if (snapshot) {
      this._syncVisualPositions(snapshot);
      this._spawnEventEffects(prevSnap, snapshot);
      if (!this.hasFitted) {
        this.fitToView();
        this.hasFitted = true;
      }
    }
  }

  fitToView() {
    const rect = this.canvas.parentElement.getBoundingClientRect();
    const w = Math.max(200, rect.width);
    const h = Math.max(200, rect.height);
    this.userMovedCamera = false;
    const map = this.snapshot?.map;
    if (!map) {
      this.tile = 56;
      this.offsetX = w / 2;
      this.offsetY = h / 2;
      return;
    }
    const pad = 28;
    const tx = Math.floor((w - pad * 2) / map.width);
    const ty = Math.floor((h - pad * 2) / map.height);
    this.tile = Math.max(14, Math.min(68, Math.min(tx, ty)));
    this.offsetX = Math.floor((w - map.width * this.tile) / 2);
    this.offsetY = Math.floor((h - map.height * this.tile) / 2);
  }

  panBy(dx, dy) {
    this.userMovedCamera = true;
    this.offsetX += dx;
    this.offsetY += dy;
  }

  zoomAt(factor, cx, cy) {
    const oldTile = this.tile;
    const nextTile = Math.max(14, Math.min(96, oldTile * factor));
    if (nextTile === oldTile) return;
    this.userMovedCamera = true;
    const scale = nextTile / oldTile;
    this.offsetX = cx - (cx - this.offsetX) * scale;
    this.offsetY = cy - (cy - this.offsetY) * scale;
    this.tile = nextTile;
  }

  _resize() {
    const rect = this.canvas.parentElement.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    this.canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    this.canvas.height = Math.max(1, Math.floor(rect.height * dpr));
    this.cssW = rect.width;
    this.cssH = rect.height;
    this.dpr = dpr;
    if (this.snapshot && (!this.hasFitted || !this.userMovedCamera)) {
      this.fitToView();
      this.hasFitted = true;
    }
  }

  _syncVisualPositions(snap) {
    const units = snap.combatants || [];
    const ring = this._duelRingPositions(units);
    for (const u of units) {
      const target = u.pos ? { x: u.pos[0], y: u.pos[1] } : ring.get(u.id);
      if (!target) continue;
      if (!this.visualPos.has(u.id)) {
        this.visualPos.set(u.id, { x: target.x, y: target.y });
      }
    }
  }

  _duelRingPositions(units) {
    const map = new Map();
    const n = units.length || 1;
    const radius = 2.4;
    units.forEach((u, i) => {
      const ang = (Math.PI * 2 * i) / n - Math.PI;
      map.set(u.id, { x: Math.cos(ang) * radius, y: Math.sin(ang) * radius });
    });
    return map;
  }

  _unitPos(u) {
    if (u.pos) return { x: u.pos[0], y: u.pos[1] };
    return this._duelRingPositions(this.snapshot?.combatants || []).get(u.id) || { x: 0, y: 0 };
  }

  _cellCenterPx(gx, gy) {
    if (!this.snapshot?.map) {
      return {
        x: this.offsetX + gx * this.tile,
        y: this.offsetY + gy * this.tile,
      };
    }
    return {
      x: this.offsetX + (gx + 0.5) * this.tile,
      y: this.offsetY + (gy + 0.5) * this.tile,
    };
  }

  _pxToCell(px, py) {
    const map = this.snapshot?.map;
    if (!map) return null;
    const gx = Math.floor((px - this.offsetX) / this.tile);
    const gy = Math.floor((py - this.offsetY) / this.tile);
    if (gx < 0 || gy < 0 || gx >= map.width || gy >= map.height) return null;
    return [gx, gy];
  }

  _unitAtPx(px, py) {
    const units = this.snapshot?.combatants || [];
    // Prefer active units over downed bodies sharing a square (v0.12.3).
    const ordered = [...units].sort((a, b) => (a.status === "active" ? -1 : 1));
    const r = Math.max(14, this.tile * 0.42);
    for (const u of ordered) {
      const p = this.visualPos.get(u.id) || this._unitPos(u);
      const c = this._cellCenterPx(p.x, p.y);
      const d = Math.hypot(px - c.x, py - c.y);
      if (d <= r) return u;
    }
    return null;
  }

  _spawnEventEffects(prevSnap, nextSnap) {
    const events = nextSnap.events || [];
    if (!prevSnap || events.length <= this.lastEventCount) {
      this.lastEventCount = events.length;
      return;
    }
    const fresh = events.slice(this.lastEventCount);
    this.lastEventCount = events.length;
    const now = performance.now();
    const byId = new Map((nextSnap.combatants || []).map((u) => [u.id, u]));

    for (const ev of fresh) {
      const k = ev.event;
      if (k === "AttackDeclared" || k === "OpportunityDeclared" || k === "ShotDeclared") {
        const fromId = ev.attacker || ev.shooter;
        const toId = ev.target;
        const a = byId.get(fromId);
        const b = byId.get(toId);
        if (a && b) {
          this.effects.push({
            kind: k === "ShotDeclared" ? "shot" : "slash",
            from: this._unitPos(a),
            to: this._unitPos(b),
            t0: now,
            dur: 520,
          });
        }
      } else if (k === "AttackRolled" && ev.crit_dice > 0) {
        const a = byId.get(ev.attacker);
        if (a) {
          this.effects.push({
            kind: "float",
            pos: this._unitPos(a),
            text: `CRIT ×${ev.crit_dice}!`,
            color: "#ffd56b",
            t0: now,
            dur: 1050,
          });
        }
      } else if (k === "Injured" && ev.damage > 0) {
        const u = byId.get(ev.who);
        if (u) {
          this.effects.push({
            kind: "float",
            pos: this._unitPos(u),
            text: `-${ev.damage} HP`,
            color: "#ff6b6b",
            t0: now,
            dur: 1100,
          });
        }
      } else if (k === "BlocksDeclared" && (ev.perfect > 0 || ev.grazing > 0)) {
        const u = byId.get(ev.defender);
        if (u) {
          this.effects.push({
            kind: "float",
            pos: this._unitPos(u),
            text: `${ev.perfect}P ${ev.grazing}G`,
            color: "#6ff3df",
            t0: now,
            dur: 900,
          });
        }
      } else if (k === "Recovered" && ev.amount > 0) {
        const u = byId.get(ev.who);
        if (u) {
          this.effects.push({
            kind: "float",
            pos: this._unitPos(u),
            text: `+${ev.amount} STAM`,
            color: "#4de8ce",
            t0: now,
            dur: 850,
          });
        }
      } else if (k === "OpportunityProvoked") {
        const u = byId.get(ev.mover);
        if (u) {
          this.effects.push({
            kind: "float",
            pos: this._unitPos(u),
            text: "OA!",
            color: "#ff9b54",
            t0: now,
            dur: 850,
          });
        }
      } else if (k === "HoldSet" && ev.tokens > 0) {
        const u = byId.get(ev.target);
        if (u) {
          this.effects.push({
            kind: "float",
            pos: this._unitPos(u),
            text: `HELD ${ev.tokens}`,
            color: "#f5c35e",
            t0: now,
            dur: 900,
          });
        }
      }
    }
  }

  // --- Pointer Events ---------------------------------------------------------------

  _bindEvents() {
    const c = this.canvas;
    c.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      const pos = this._eventPx(e);
      const unit = this._unitAtPx(pos.x, pos.y);
      if (unit && this.cb.onRightClickUnit) {
        this.cb.onRightClickUnit(unit.id);
      } else if (this.cb.onRightClickEmpty) {
        this.cb.onRightClickEmpty();
      }
    });

    c.addEventListener("mousedown", (e) => {
      if (e.button !== 0) return;
      const pos = this._eventPx(e);
      this.mousePx = pos;
      // Check Tabletop Mode draggable chip tray first.
      if (this._pointInTray(pos.x, pos.y)) {
        const rem = this._remainingHoldBudget();
        if (rem > 0) {
          this.draggingChip = true;
          c.classList.add("dragging");
          return;
        }
      }
      this.draggingPan = true;
      this.dragMoved = false;
      this.panStart = { x: pos.x, y: pos.y, ox: this.offsetX, oy: this.offsetY };
    });

    window.addEventListener("mousemove", (e) => {
      const pos = this._eventPx(e);
      this.mousePx = pos;
      if (this.draggingChip) return;
      if (this.draggingPan) {
        const dx = pos.x - this.panStart.x;
        const dy = pos.y - this.panStart.y;
        if (Math.hypot(dx, dy) > 5) {
          this.dragMoved = true;
          c.classList.add("dragging");
        }
        if (this.dragMoved) {
          this.userMovedCamera = true;
          this.offsetX = this.panStart.ox + dx;
          this.offsetY = this.panStart.oy + dy;
        }
        return;
      }
      const inCanvas = pos.x >= 0 && pos.y >= 0 && pos.x <= this.cssW && pos.y <= this.cssH;
      if (!inCanvas) {
        this.hoverCell = null;
        this.hoverUnitId = null;
        this.cb.onHoverPreview?.(null);
        this._hideTooltip();
        return;
      }
      this.hoverCell = this._pxToCell(pos.x, pos.y);
      const unit = this._unitAtPx(pos.x, pos.y);
      this.hoverUnitId = unit ? unit.id : null;
      this._updateCursorAndTooltip();
    });

    window.addEventListener("mouseup", (e) => {
      const pos = this._eventPx(e);
      if (this.draggingChip) {
        this.draggingChip = false;
        c.classList.remove("dragging");
        const unit = this._unitAtPx(pos.x, pos.y);
        if (unit && this.cb.onDropHoldChip) {
          this.cb.onDropHoldChip(unit.id);
        }
        return;
      }
      if (!this.draggingPan) return;
      this.draggingPan = false;
      c.classList.remove("dragging");
      if (!this.dragMoved) {
        this._handleClick(pos, e.shiftKey);
      }
    });

    c.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        const pos = this._eventPx(e);
        const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
        this.zoomAt(factor, pos.x, pos.y);
      },
      { passive: false }
    );
  }

  _eventPx(e) {
    const r = this.canvas.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  _pointInTray(px, py) {
    const r = this.chipTrayRect;
    return r && px >= r.x && px <= r.x + r.w && py >= r.y && py <= r.y + r.h;
  }

  _remainingHoldBudget() {
    const req = this._activeReq();
    if (!req || req.kind !== "holds") return 0;
    const total = req.fields.stamina || 0;
    const draft = this.uiState?.draftHolds || {};
    const used = Object.values(draft).reduce((a, b) => a + b, 0);
    return Math.max(0, total - used);
  }

  _activeReq() {
    const p = this.snapshot?.pending;
    if (!p) return null;
    if (p.dash_phase) {
      return p.dash_phase.active_request || null;
    }
    if (!p.can_act || !p.request) return null;
    return p.request;
  }

  _handleClick(pos, shiftKey) {
    const unit = this._unitAtPx(pos.x, pos.y);
    const cell = this._pxToCell(pos.x, pos.y);
    const req = this._activeReq();

    // During freeform Dash Phase picker, clicking one of your eligible units claims it to act!
    const dp = this.snapshot?.pending?.dash_phase;
    if (!req && unit && dp && dp.mode === "choose") {
      const mine = (dp.my_units || []).find(
        (u) => u.id === unit.id && (u.status === "undecided" || u.status === "claimed")
      );
      if (mine) {
        this.cb.onClickDashUnit?.(unit.id);
        return;
      }
    }

    if (req && unit) {
      const f = req.fields || {};
      if (req.kind === "holds" && (f.targets || []).includes(unit.id)) {
        this.cb.onClickHoldTarget?.(unit.id);
        return;
      }
      if (req.kind === "turn" || req.kind === "off_turn") {
        if (this.uiState?.subMode === "help" && (f.help_targets || []).includes(unit.id)) {
          this.cb.onClickHelpTarget?.(unit.id);
          return;
        }
        if ((f.targets || []).includes(unit.id)) {
          this.cb.onClickAttackTarget?.(unit.id);
          return;
        }
        if ((f.shots || []).includes(unit.id)) {
          this.cb.onClickShootTarget?.(unit.id);
          return;
        }
        if ((f.help_targets || []).includes(unit.id)) {
          this.cb.onClickHelpTarget?.(unit.id);
          return;
        }
      }
    }

    if (req && cell && req.fields?.moves) {
      this.cb.onClickTile?.(cell, shiftKey);
      return;
    }

    if (unit) {
      this.cb.onSelectUnit?.(unit.id);
    }
  }

  _updateCursorAndTooltip() {
    const req = this._activeReq();
    const ui = this.uiState || {};
    const tactical = ui.mode !== "tabletop";
    let interactive = false;
    const lines = [];
    let moveHoverPreview = null;

    if (this._pointInTray(this.mousePx.x, this.mousePx.y) && this._remainingHoldBudget() > 0) {
      interactive = true;
      lines.push("Drag chip onto an enemy token to set a Hold");
    }

    if (req && this.hoverUnitId) {
      const f = req.fields || {};
      if (req.kind === "holds" && (f.targets || []).includes(this.hoverUnitId)) {
        interactive = true;
        lines.push(`Click to Hold +1 on ${this.hoverUnitId} (right-click -1)`);
      } else if ((f.targets || []).includes(this.hoverUnitId)) {
        interactive = true;
        const q = req.hints?.attack_quotes?.[this.hoverUnitId];
        if (q && q.length) {
          const d0 = q[0].damage;
          const dmgTxt = d0 ? ` · avg ${d0.avg} (${d0.min}–${d0.max})` : "";
          lines.push(`Attack ${this.hoverUnitId} (1 step: ${q[0].total} stam${dmgTxt})`);
          moveHoverPreview = { who: req.who, stamCost: q[0].total, hpLoss: 0 };
        } else {
          lines.push(`Attack ${this.hoverUnitId}`);
        }
      } else if ((f.shots || []).includes(this.hoverUnitId)) {
        interactive = true;
        const sp = req.hints?.shot_previews?.[this.hoverUnitId];
        if (sp) {
          const covName = ["no cover", "half cover", "3/4 cover"][sp.cover] || "";
          lines.push(`Shoot ${this.hoverUnitId}: ${sp.distance} sq · ${sp.band} · ${covName}`);
          const q0 = sp.quotes?.find((x) => x.aims >= (sp.required || 0)) || sp.quotes?.[0];
          if (q0) {
            const dmgTxt = q0.damage ? ` · avg ${q0.damage.avg} (${q0.damage.min}–${q0.damage.max})` : "";
            lines.push(`${q0.aims} aim: ${q0.total} stam${dmgTxt}`);
            moveHoverPreview = { who: req.who, stamCost: q0.total, hpLoss: 0 };
          }
        } else {
          lines.push(`Shoot ${this.hoverUnitId}`);
        }
      }
    }

    if (req && this.hoverCell && req.fields?.moves) {
      const moves = req.fields.moves;
      const k = keyOf(this.hoverCell[0], this.hoverCell[1]);
      if (moves.destinations && k in moves.destinations) {
        interactive = true;
        const path = this._previewPathFor(this.hoverCell, req);
        if (path && path.length) {
          const steps = path.length;
          const cost = moves.price_by_length?.[steps] ?? 0;
          moveHoverPreview = { who: req.who, stamCost: cost, hpLoss: 0 };
          const oas = tactical ? this._countPathOAs(moves.start, path, req.hints?.threat_map) : 0;
          const oaStr = oas > 0 ? ` · ⚠ ${oas} OA trigger${oas > 1 ? "s" : ""}` : "";
          lines.push(`Move (${this.hoverCell[0]},${this.hoverCell[1]}): ${steps} sq · ${cost} stam${oaStr}`);
          if (req.kind === "react") {
            const cov = req.fields.cover_after?.[k];
            const dmg = req.fields.damage_after?.[k] ?? req.fields.damage;
            const def = req.fields.defense_after?.[k] ?? req.fields.defense;
            const covTxt = ["No cover", "Half cover", "3/4 cover", "3/4 cover (total)"][cov ?? 0];
            lines.push(`Dive: ${covTxt}${def != null ? ` · Block ${dmg} vs Def ${def}` : ""}`);
          }
          if (ui.draftPath?.length) {
            lines.push("Shift+Click to extend · Click end or Space to go");
          } else {
            lines.push("Click to move · Shift+Click for custom path");
          }
        }
      }
    }

    this.cb.onHoverPreview?.(moveHoverPreview);

    if (!lines.length && this.hoverUnitId) {
      const u = (this.snapshot?.combatants || []).find((x) => x.id === this.hoverUnitId);
      if (u) {
        const stam = u.stamina_exact ? `${u.stamina}/${u.stamina_max}` : `~${u.stamina}/${u.stamina_max}`;
        const cond = u.prone ? " · PRONE" : "";
        lines.push(`${u.id} (${u.build})${cond} · HP ${u.hp}/${u.hp_max} · Stam ${stam}`);
        lines.push(`MD ${u.melee_defense} · RD ${u.ranged_defense}${u.prone ? "+1" : ""} · Arm ${u.armor} · ${u.weapon || "unarmed"}`);
      }
    }

    this.canvas.classList.toggle("pointer", interactive);
    if (lines.length) {
      this.tooltipEl.innerHTML = lines.map((l) => `<div>${escapeHtml(l)}</div>`).join("");
      this.tooltipEl.classList.remove("hidden");
      const left = Math.min(this.cssW - 265, this.mousePx.x + 16);
      const top = Math.max(8, Math.min(this.cssH - 80, this.mousePx.y + 16));
      this.tooltipEl.style.left = `${left}px`;
      this.tooltipEl.style.top = `${top}px`;
    } else {
      this._hideTooltip();
    }
  }

  _hideTooltip() {
    this.tooltipEl.classList.add("hidden");
  }

  _previewPathFor(cell, req) {
    const ui = this.uiState || {};
    const moves = req.fields?.moves;
    if (!moves) return null;
    if (ui.draftPath && ui.draftPath.length) {
      const last = ui.draftPath[ui.draftPath.length - 1];
      if (last[0] === cell[0] && last[1] === cell[1]) return ui.draftPath;
      if (distCheb(last, cell) === 1 && ui.draftPath.length < moves.max_squares) {
        return [...ui.draftPath, cell];
      }
      return ui.draftPath;
    }
    const k = keyOf(cell[0], cell[1]);
    return req.hints?.cheapest_paths?.[k] || null;
  }

  _countPathOAs(start, path, threatMap) {
    if (!threatMap || !start || !path?.length) return 0;
    let total = 0;
    let prev = start;
    for (const step of path) {
      const k = keyOf(prev[0], prev[1]);
      if (threatMap[k]?.length) total += threatMap[k].length;
      prev = step;
    }
    return total;
  }

  // --- Main Render Loop -------------------------------------------------------------

  _loop(now) {
    this._render(now);
    this._raf = requestAnimationFrame(this._loop);
  }

  _render(now) {
    const ctx = this.ctx;
    ctx.save();
    ctx.scale(this.dpr, this.dpr);
    ctx.fillStyle = "#0a0e14";
    ctx.fillRect(0, 0, this.cssW, this.cssH);

    const snap = this.snapshot;
    if (!snap) {
      ctx.restore();
      return;
    }

    // Smooth visual interpolation toward authoritative positions.
    const units = snap.combatants || [];
    const ring = this._duelRingPositions(units);
    for (const u of units) {
      const target = u.pos ? { x: u.pos[0], y: u.pos[1] } : ring.get(u.id);
      if (!target) continue;
      const cur = this.visualPos.get(u.id) || { x: target.x, y: target.y };
      cur.x += (target.x - cur.x) * 0.24;
      cur.y += (target.y - cur.y) * 0.24;
      if (Math.hypot(target.x - cur.x, target.y - cur.y) < 0.01) {
        cur.x = target.x;
        cur.y = target.y;
      }
      this.visualPos.set(u.id, cur);
    }

    const teams = [...new Set(units.map((u) => u.team))];
    const req = this._activeReq();
    const ui = this.uiState || {};
    const tactical = ui.mode !== "tabletop";

    if (snap.map) {
      this._drawGrid(ctx, snap.map, snap.objectives || []);
      this._drawRangeBands(ctx, snap, req, ui);
      this._drawThreats(ctx, snap, req, ui, tactical);
      this._drawMoveOverlay(ctx, req, ui, tactical);
      this._drawDraftAndHoverPath(ctx, req, ui, tactical);
    } else {
      this._drawDuelRing(ctx);
    }

    this._drawHoldTethers(ctx, snap, ui);
    this._drawShotPreview(ctx, snap, req);
    this._drawUnits(ctx, snap, teams, req, ui, now);
    this._drawEffects(ctx, now);
    this._drawChipTray(ctx, req, ui);

    ctx.restore();
  }

  _drawGrid(ctx, map, objectives) {
    const t = this.tile;
    const ox = this.offsetX;
    const oy = this.offsetY;
    const objCells = new Set();
    for (const o of objectives) {
      for (const c of o.cells || []) objCells.add(keyOf(c[0], c[1]));
    }

    // Board drop shadow
    ctx.fillStyle = "rgba(0,0,0,0.45)";
    ctx.fillRect(ox + 6, oy + 6, map.width * t, map.height * t);

    for (let y = 0; y < map.height; y++) {
      for (let x = 0; x < map.width; x++) {
        const px = ox + x * t;
        const py = oy + y * t;
        const ter = map.terrain[y][x];
        if (ter === "wall") {
          ctx.fillStyle = "#1b2431";
          ctx.fillRect(px, py, t, t);
          ctx.fillStyle = "#263345";
          ctx.fillRect(px + 2, py + 2, t - 4, t - 6);
          ctx.strokeStyle = "#111822";
          ctx.lineWidth = 1;
          ctx.strokeRect(px + 0.5, py + 0.5, t - 1, t - 1);
        } else if (ter === "low") {
          ctx.fillStyle = "#141b24";
          ctx.fillRect(px, py, t, t);
          // Low cover crate / barricade
          const p = Math.max(3, t * 0.14);
          ctx.fillStyle = "#4d3c2b";
          ctx.fillRect(px + p, py + p, t - p * 2, t - p * 2);
          ctx.strokeStyle = "#8a6d4d";
          ctx.lineWidth = 1.5;
          ctx.strokeRect(px + p, py + p, t - p * 2, t - p * 2);
          ctx.beginPath();
          ctx.moveTo(px + p, py + p);
          ctx.lineTo(px + t - p, py + t - p);
          ctx.strokeStyle = "rgba(255,220,170,0.22)";
          ctx.stroke();
        } else if (ter === "pillar") {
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
          // Floor or exit
          ctx.fillStyle = (x + y) % 2 === 0 ? "#131922" : "#151c26";
          ctx.fillRect(px, py, t, t);
          if (ter === "exit") {
            ctx.fillStyle = "rgba(56, 217, 192, 0.16)";
            ctx.fillRect(px + 1, py + 1, t - 2, t - 2);
            ctx.fillStyle = "#38d9c0";
            ctx.font = `700 ${Math.max(10, t * 0.34)}px monospace`;
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText("»", px + t / 2, py + t / 2);
          }
          if (objCells.has(keyOf(x, y))) {
            ctx.fillStyle = "rgba(229, 169, 60, 0.13)";
            ctx.fillRect(px + 1, py + 1, t - 2, t - 2);
            ctx.strokeStyle = "rgba(229, 169, 60, 0.48)";
            ctx.lineWidth = 1;
            ctx.strokeRect(px + 2.5, py + 2.5, t - 5, t - 5);
          }
          ctx.strokeStyle = "rgba(255,255,255,0.04)";
          ctx.lineWidth = 1;
          ctx.strokeRect(px + 0.5, py + 0.5, t - 1, t - 1);
        }
      }
    }

    // Subtle edge coordinates
    if (t >= 26) {
      ctx.fillStyle = "rgba(142, 160, 181, 0.55)";
      ctx.font = `10px monospace`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      for (let x = 0; x < map.width; x++) {
        ctx.fillText(String(x), ox + (x + 0.5) * t, oy - 11);
      }
      ctx.textAlign = "right";
      for (let y = 0; y < map.height; y++) {
        ctx.fillText(String(y), ox - 8, oy + (y + 0.5) * t);
      }
    }
  }

  _drawDuelRing(ctx) {
    ctx.save();
    ctx.beginPath();
    ctx.arc(this.offsetX, this.offsetY, this.tile * 3.2, 0, Math.PI * 2);
    ctx.fillStyle = "#131922";
    ctx.fill();
    ctx.strokeStyle = "#2b3b50";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = "rgba(142, 160, 181, 0.45)";
    ctx.font = "11px monospace";
    ctx.textAlign = "center";
    ctx.fillText("ALL-ADJACENT ARENA", this.offsetX, this.offsetY - this.tile * 3.45);
    ctx.restore();
  }

  _drawRangeBands(ctx, snap, req, ui) {
    const map = snap.map;
    if (!map) return;
    const units = snap.combatants || [];
    const focusId =
      ui.hoveredRosterUnit ||
      this.hoverUnitId ||
      req?.who ||
      snap.turn_of ||
      null;
    const u = units.find((x) => x.id === focusId && x.status === "active" && x.weapon_ranged && x.pos);
    if (!u) return;

    const mode = snap.room?.ranged_band_mode || "linear";
    const penStep = snap.room?.ranged_band_penalty || 2;
    const [cx, cy] = u.pos;
    const maxR = Math.max(map.width, map.height);
    const rings = [];

    if (mode === "linear") {
      const bw = u.weapon_band_width || u.band_width || 0;
      if (bw <= 0) return;
      for (let k = 1; k * bw < maxR; k++) {
        rings.push({ r: k * bw, label: `-${k * penStep}` });
      }
    } else {
      const names = ["S", "M", "L"];
      (u.weapon_ranges || []).forEach((r, i) => {
        if (r > 0) rings.push({ r, label: names[i] || `B${i + 1}` });
      });
    }
    if (!rings.length) return;

    const t = this.tile;
    const ox = this.offsetX;
    const oy = this.offsetY;
    const boardW = map.width * t;
    const boardH = map.height * t;

    ctx.save();
    ctx.beginPath();
    ctx.rect(ox, oy, boardW, boardH);
    ctx.clip();

    rings.forEach(({ r, label }, idx) => {
      const x0 = ox + (cx - r) * t;
      const y0 = oy + (cy - r) * t;
      const x1 = ox + (cx + r + 1) * t;
      const y1 = oy + (cy + r + 1) * t;
      const alpha = Math.max(0.18, 0.42 - idx * 0.06);
      ctx.strokeStyle = `rgba(140, 200, 255, ${alpha})`;
      ctx.lineWidth = 1.25;
      ctx.setLineDash([4, 4]);
      ctx.strokeRect(x0 + 0.5, y0 + 0.5, x1 - x0 - 1, y1 - y0 - 1);
      ctx.setLineDash([]);

      // Place one subtle band penalty tag along a visible edge of the ring.
      if (t >= 15) {
        const edgeX = x1 <= ox + boardW - 6 ? x1 : x0 >= ox + 6 ? x0 : ox + boardW - 14;
        const lx = Math.min(ox + boardW - 14, Math.max(ox + 14, edgeX));
        const ly = Math.min(oy + boardH - 8, Math.max(oy + 10, oy + (cy + 0.5) * t));
        ctx.font = "700 9px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        const tw = ctx.measureText(label).width + 6;
        ctx.fillStyle = "rgba(12, 18, 28, 0.88)";
        ctx.fillRect(lx - tw / 2, ly - 6, tw, 12);
        ctx.fillStyle = `rgba(175, 222, 255, ${Math.min(0.95, alpha + 0.5)})`;
        ctx.fillText(label, lx, ly + 0.5);
      }
    });

    ctx.restore();
  }

  _drawThreats(ctx, snap, req, ui, tactical) {
    const t = this.tile;
    const allThreats = snap.all_threats || {};
    const inspected = ui.hoveredRosterUnit || this.hoverUnitId;
    const showAllEnemy = tactical && (ui.showThreats || ui.altHeld);

    if (showAllEnemy) {
      const threatMap = req?.hints?.threat_map;
      if (threatMap) {
        for (const [k, enemies] of Object.entries(threatMap)) {
          if (!enemies.length) continue;
          const [x, y] = k.split(",").map(Number);
          this._fillThreatCell(ctx, x, y, "rgba(232, 84, 84, 0.16)", "rgba(232, 84, 84, 0.42)");
        }
      } else {
        for (const cells of Object.values(allThreats)) {
          for (const [x, y] of cells) {
            this._fillThreatCell(ctx, x, y, "rgba(232, 84, 84, 0.11)", "rgba(232, 84, 84, 0.28)");
          }
        }
      }
    }

    if (inspected && allThreats[inspected]?.length && (tactical || ui.hoveredRosterUnit)) {
      for (const [x, y] of allThreats[inspected]) {
        this._fillThreatCell(ctx, x, y, "rgba(229, 169, 60, 0.16)", "rgba(229, 169, 60, 0.55)");
      }
    }
  }

  _fillThreatCell(ctx, x, y, fill, stroke) {
    const t = this.tile;
    const px = this.offsetX + x * t;
    const py = this.offsetY + y * t;
    ctx.fillStyle = fill;
    ctx.fillRect(px + 2, py + 2, t - 4, t - 4);
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 1;
    ctx.strokeRect(px + 2.5, py + 2.5, t - 5, t - 5);
  }

  _drawMoveOverlay(ctx, req, ui, tactical) {
    if (!req || !req.fields?.moves) return;
    const moves = req.fields.moves;
    const t = this.tile;
    const prices = moves.price_by_length || [];
    const coverAfter = req.fields.cover_after || {};
    const baseCover = req.fields.cover ?? 0;

    for (const [k, minDist] of Object.entries(moves.destinations || {})) {
      const [x, y] = k.split(",").map(Number);
      const px = this.offsetX + x * t;
      const py = this.offsetY + y * t;
      const cost = prices[minDist] ?? 0;
      const isFree = cost === 0;
      const betterCover = req.kind === "react" && (coverAfter[k] ?? 0) > baseCover;

      ctx.fillStyle = betterCover
        ? "rgba(56, 217, 192, 0.28)"
        : isFree
        ? "rgba(56, 217, 192, 0.14)"
        : "rgba(229, 169, 60, 0.12)";
      ctx.fillRect(px + 2, py + 2, t - 4, t - 4);

      ctx.strokeStyle = betterCover
        ? "rgba(56, 217, 192, 0.85)"
        : isFree
        ? "rgba(56, 217, 192, 0.42)"
        : "rgba(229, 169, 60, 0.36)";
      ctx.lineWidth = betterCover ? 1.8 : 1;
      ctx.strokeRect(px + 2.5, py + 2.5, t - 5, t - 5);

      if (t >= 32 && tactical) {
        if (betterCover) {
          ctx.fillStyle = "#8bf3e3";
          ctx.font = "700 10px monospace";
          ctx.textAlign = "right";
          ctx.textBaseline = "top";
          ctx.fillText(coverAfter[k] >= 2 ? "¾" : "½", px + t - 4, py + 3);
        } else if (cost > 0) {
          ctx.fillStyle = "rgba(245, 195, 94, 0.78)";
          ctx.font = "10px monospace";
          ctx.textAlign = "right";
          ctx.textBaseline = "top";
          ctx.fillText(String(cost), px + t - 4, py + 3);
        }
      }
    }
  }

  _drawDraftAndHoverPath(ctx, req, ui, tactical) {
    if (!req || !req.fields?.moves) return;
    const moves = req.fields.moves;
    let path = null;
    if (this.hoverCell && keyOf(this.hoverCell[0], this.hoverCell[1]) in (moves.destinations || {})) {
      path = this._previewPathFor(this.hoverCell, req);
    } else if (ui.draftPath?.length) {
      path = ui.draftPath;
    }
    if (!path || !path.length) return;

    const full = [moves.start, ...path];
    ctx.save();
    ctx.beginPath();
    full.forEach((cell, idx) => {
      const c = this._cellCenterPx(cell[0], cell[1]);
      if (idx === 0) ctx.moveTo(c.x, c.y);
      else ctx.lineTo(c.x, c.y);
    });
    ctx.strokeStyle = ui.draftPath?.length ? "#ffd56b" : "#4de8ce";
    ctx.lineWidth = 3;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.stroke();

    const threatMap = req.hints?.threat_map || {};
    for (let i = 0; i < full.length - 1; i++) {
      const leaving = full[i];
      const c = this._cellCenterPx(leaving[0], leaving[1]);
      if (tactical && threatMap[keyOf(leaving[0], leaving[1])]?.length) {
        ctx.beginPath();
        ctx.arc(c.x, c.y, 8, 0, Math.PI * 2);
        ctx.fillStyle = "#e85454";
        ctx.fill();
        ctx.fillStyle = "#fff";
        ctx.font = "700 10px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("!", c.x, c.y + 0.5);
      }
    }

    const end = full[full.length - 1];
    const ec = this._cellCenterPx(end[0], end[1]);
    ctx.beginPath();
    ctx.arc(ec.x, ec.y, 5, 0, Math.PI * 2);
    ctx.fillStyle = ui.draftPath?.length ? "#ffd56b" : "#4de8ce";
    ctx.fill();
    ctx.restore();
  }

  _drawHoldTethers(ctx, snap, ui) {
    const units = snap.combatants || [];
    const byId = new Map(units.map((u) => [u.id, u]));

    const drawArc = (fromU, toU, count, highlight) => {
      const p1 = this.visualPos.get(fromU.id) || this._unitPos(fromU);
      const p2 = this.visualPos.get(toU.id) || this._unitPos(toU);
      const c1 = this._cellCenterPx(p1.x, p1.y);
      const c2 = this._cellCenterPx(p2.x, p2.y);
      const mx = (c1.x + c2.x) / 2;
      const my = (c1.y + c2.y) / 2 - 14;
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(c1.x, c1.y);
      ctx.quadraticCurveTo(mx, my, c2.x, c2.y);
      ctx.setLineDash([5, 4]);
      ctx.strokeStyle = highlight ? "rgba(245, 195, 94, 0.95)" : "rgba(229, 169, 60, 0.55)";
      ctx.lineWidth = highlight ? 2.4 : 1.5;
      ctx.stroke();
      ctx.setLineDash([]);

      // Token count pill at midpoint
      ctx.beginPath();
      ctx.arc(mx, my + 7, 9, 0, Math.PI * 2);
      ctx.fillStyle = "#2b2110";
      ctx.fill();
      ctx.strokeStyle = "#f5c35e";
      ctx.lineWidth = 1.4;
      ctx.stroke();
      ctx.fillStyle = "#ffe5a3";
      ctx.font = "700 10px monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(String(count), mx, my + 7.5);
      ctx.restore();
    };

    for (const u of units) {
      for (const [tid, n] of Object.entries(u.holds || {})) {
        if (n <= 0) continue;
        const target = byId.get(tid);
        if (!target) continue;
        const hi = this.hoverUnitId === u.id || this.hoverUnitId === tid;
        drawArc(u, target, n, hi);
      }
    }

    // Draft holds preview during HoldRequest
    const req = this._activeReq();
    if (req && req.kind === "holds" && ui.draftHolds) {
      const me = byId.get(req.who);
      if (me) {
        for (const [tid, n] of Object.entries(ui.draftHolds)) {
          if (n <= 0) continue;
          const target = byId.get(tid);
          if (target) drawArc(me, target, n, true);
        }
      }
    }
  }

  _drawShotPreview(ctx, snap, req) {
    if (!req || !this.hoverUnitId) return;
    const shots = req.fields?.shots || [];
    if (!shots.includes(this.hoverUnitId)) return;
    const units = snap.combatants || [];
    const me = units.find((u) => u.id === req.who);
    const target = units.find((u) => u.id === this.hoverUnitId);
    if (!me || !target) return;
    const c1 = this._cellCenterPx(this._unitPos(me).x, this._unitPos(me).y);
    const c2 = this._cellCenterPx(this._unitPos(target).x, this._unitPos(target).y);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(c1.x, c1.y);
    ctx.lineTo(c2.x, c2.y);
    ctx.setLineDash([6, 4]);
    ctx.strokeStyle = "rgba(255, 190, 85, 0.85)";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.restore();
  }

  _drawUnits(ctx, snap, teams, req, ui, now) {
    const units = snap.combatants || [];
    const dp = snap.pending?.dash_phase || null;
    const pendingWho = dp
      ? dp.active_who || null
      : snap.pending?.request?.who || snap.pending?.who || null;
    const dashPickable = new Set(
      dp && dp.mode === "choose"
        ? (dp.my_units || [])
            .filter((u) => u.status === "undecided" || u.status === "claimed")
            .map((u) => u.id)
        : []
    );
    const preview = ui?.hoverPreview || null;
    // Draw downed bodies first so active creatures standing on them render on top (v0.12.3).
    const sorted = [...units].sort((a, b) => (a.status === "active" ? 1 : -1));
    const r = Math.max(12, Math.min(24, this.tile * 0.34));

    for (const u of sorted) {
      if (u.status === "fled") continue;
      const vp = this.visualPos.get(u.id) || this._unitPos(u);
      const c = this._cellCenterPx(vp.x, vp.y);
      const col = teamColor(u.team, teams);
      const active = u.status === "active";
      const isTurn = snap.turn_of === u.id && snap.room.phase === "active";
      const isNext = !snap.turn_of && snap.next_turn_of === u.id && snap.room.phase === "active";
      const isPriority = u.id === pendingWho && snap.room.phase === "active";
      const isHovered = ui?.hoveredRosterUnit === u.id;
      const isTargetable =
        req &&
        ((req.fields?.targets || []).includes(u.id) ||
          (req.fields?.shots || []).includes(u.id) ||
          (req.kind === "holds" && (req.fields?.targets || []).includes(u.id)));

      ctx.save();
      if (!active) ctx.globalAlpha = 0.55;

      // Active-turn halo (teal) or Up-Next halo during dash phase
      if (isTurn) {
        ctx.beginPath();
        ctx.arc(c.x, c.y, r + 4.5, 0, Math.PI * 2);
        ctx.strokeStyle = "rgba(56, 217, 192, 0.92)";
        ctx.lineWidth = 2.6;
        ctx.stroke();
      } else if (isNext) {
        ctx.beginPath();
        ctx.arc(c.x, c.y, r + 4.5, 0, Math.PI * 2);
        ctx.strokeStyle = "rgba(56, 217, 192, 0.65)";
        ctx.lineWidth = 1.8;
        ctx.setLineDash([4, 3]);
        ctx.stroke();
        ctx.setLineDash([]);
      }

      // Priority pulse ring (or hovered/pickable highlight)
      if (isPriority) {
        const pulse = 0.55 + 0.45 * Math.sin(now / 260);
        ctx.beginPath();
        ctx.arc(c.x, c.y, r + 6 + pulse * 3, 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(229, 169, 60, ${0.48 + 0.45 * pulse})`;
        ctx.lineWidth = 2.5;
        ctx.stroke();
      } else if (isTargetable) {
        ctx.beginPath();
        ctx.arc(c.x, c.y, r + 4, 0, Math.PI * 2);
        ctx.strokeStyle = req.kind === "holds" ? "rgba(245, 195, 94, 0.8)" : "rgba(232, 84, 84, 0.85)";
        ctx.lineWidth = 2;
        ctx.setLineDash([4, 3]);
        ctx.stroke();
        ctx.setLineDash([]);
      } else if (dashPickable.has(u.id)) {
        ctx.beginPath();
        ctx.arc(c.x, c.y, r + 4.5, 0, Math.PI * 2);
        ctx.strokeStyle = isHovered ? "rgba(229, 169, 60, 0.95)" : "rgba(56, 217, 192, 0.42)";
        ctx.lineWidth = isHovered ? 2.6 : 1.6;
        ctx.stroke();
      } else if (isHovered) {
        ctx.beginPath();
        ctx.arc(c.x, c.y, r + 5, 0, Math.PI * 2);
        ctx.strokeStyle = "rgba(255, 255, 255, 0.72)";
        ctx.lineWidth = 2;
        ctx.stroke();
      }

      // Main token body
      ctx.beginPath();
      ctx.arc(c.x, c.y, r, 0, Math.PI * 2);
      ctx.fillStyle = active ? "#16202e" : "#1c171b";
      ctx.fill();
      ctx.strokeStyle = active ? col : "#7a4c4c";
      ctx.lineWidth = u.shield ? 3.5 : 2.2;
      ctx.stroke();

      // Label inside token
      const label = shortLabel(u.id);
      ctx.fillStyle = active ? "#eef4fb" : "#b59a9a";
      ctx.font = `700 ${Math.max(9, Math.floor(r * 0.66))}px monospace`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(u.status === "dead" ? "✕" : label, c.x, c.y - (active ? 2 : 0));

      // Weapon glyph subscript
      if (active && r >= 15) {
        const glyph = u.weapon_ranged ? "➶" : u.weapon_reach >= 2 ? "⇶" : "⚔";
        ctx.fillStyle = "rgba(200, 218, 238, 0.72)";
        ctx.font = `${Math.max(8, Math.floor(r * 0.46))}px sans-serif`;
        ctx.fillText(glyph, c.x, c.y + r * 0.48);
      }

      // Escalation badge on top-right shoulder of token
      const escCount = u.counters?.actions_this_turn || 0;
      const offEsc = u.counters?.off_turn_costs || 0;
      if (active && (escCount > 0 || offEsc > 0)) {
        const bx = c.x + r * 0.72;
        const by = c.y - r * 0.72;
        const badgeTxt = escCount > 0 ? `+${escCount}` : `o+${offEsc}`;
        const bw = badgeTxt.length > 2 ? 22 : 17;
        ctx.fillStyle = escCount > 0 ? "#c9851c" : "#b84b39";
        ctx.strokeStyle = "#0c1016";
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.roundRect(bx - bw / 2, by - 7, bw, 14, 5);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#fff7e2";
        ctx.font = "700 9px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(badgeTxt, bx, by + 0.5);
      }

      // Prone condition badge at top-left of token
      if (active && u.prone && this.tile >= 24) {
        const px = c.x - r * 0.72;
        const py = c.y - r * 0.72;
        ctx.fillStyle = "#c77d1a";
        ctx.strokeStyle = "#0c1016";
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.roundRect(px - 15, py - 7, 30, 14, 5);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#fff7e2";
        ctx.font = "700 8px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("PRN", px, py + 0.5);
      }

      // Miniature HP + 3-state Stamina bars directly below active tokens
      if (active && this.tile >= 24) {
        const bw = Math.max(24, this.tile * 0.8);
        const bx = c.x - bw / 2;
        const by = c.y + r + 3;
        const hpLoss = preview && preview.who === u.id ? preview.hpLoss || 0 : 0;
        const stamSpend = preview && preview.who === u.id ? preview.stamCost || 0 : 0;
        const pulse = 0.68 + 0.32 * Math.sin(now / 180);

        // HP bar with hover injury preview
        ctx.fillStyle = "rgba(0,0,0,0.8)";
        ctx.fillRect(bx, by, bw, 4);
        const hpMax = Math.max(1, u.hp_max);
        const hpRem = Math.max(0, u.hp - hpLoss);
        const hpRemW = bw * Math.max(0, Math.min(1, hpRem / hpMax));
        const hpLossW = bw * Math.max(0, Math.min(1 - hpRem / hpMax, Math.min(u.hp, hpLoss) / hpMax));
        ctx.fillStyle = "#e85454";
        ctx.fillRect(bx, by, hpRemW, 4);
        if (hpLossW > 0) {
          ctx.fillStyle = `rgba(255, 177, 66, ${pulse})`;
          ctx.fillRect(bx + hpRemW, by, hpLossW, 4);
        }

        // Stamina bar scaled to full-HP max stamina, with spend preview & injured-cap zone
        const sy = by + 5;
        ctx.fillStyle = "rgba(0,0,0,0.8)";
        ctx.fillRect(bx, sy, bw, 4);
        const sFull = Math.max(1, u.stamina_max_full || u.stamina_max);
        const sCurMax = Math.max(0, Math.min(sFull, u.stamina_max));
        const heldTotal = Object.values(u.holds || {}).reduce((a, b) => a + b, 0);
        const retTotal = u.returning || 0;
        const readyRem = Math.max(0, u.stamina - stamSpend);
        const spendShown = Math.min(u.stamina, stamSpend);
        const wReady = bw * Math.max(0, Math.min(1, readyRem / sFull));
        const wSpend = bw * Math.max(0, Math.min(1 - readyRem / sFull, spendShown / sFull));
        const wHeld = bw * Math.max(0, Math.min(1 - u.stamina / sFull, heldTotal / sFull));
        const wRet = bw * Math.max(0, Math.min(1 - (u.stamina + heldTotal) / sFull, retTotal / sFull));

        ctx.fillStyle = "#38d9c0";
        ctx.fillRect(bx, sy, wReady, 4);
        if (wSpend > 0) {
          ctx.fillStyle = `rgba(255, 159, 67, ${pulse})`;
          ctx.fillRect(bx + wReady, sy, wSpend, 4);
        }
        ctx.fillStyle = "#f0b443";
        ctx.fillRect(bx + wReady + wSpend, sy, wHeld, 4);
        ctx.fillStyle = "#9580e8";
        ctx.fillRect(bx + wReady + wSpend + wHeld, sy, wRet, 4);

        // Injured lost max-stamina capacity at the right end of the bar
        const lostCap = Math.max(0, sFull - sCurMax);
        if (lostCap > 0) {
          const wLost = bw * (lostCap / sFull);
          ctx.fillStyle = "#6c1f29";
          ctx.fillRect(bx + bw - wLost, sy, wLost, 4);
          ctx.fillStyle = "rgba(255, 110, 110, 0.7)";
          ctx.fillRect(bx + bw - wLost, sy, 1, 4);
        }
      }

      ctx.restore();
    }
  }

  _drawEffects(ctx, now) {
    const alive = [];
    for (const ef of this.effects) {
      const p = (now - ef.t0) / ef.dur;
      if (p >= 1) continue;
      alive.push(ef);
      ctx.save();
      if (ef.kind === "slash" || ef.kind === "shot") {
        const c1 = this._cellCenterPx(ef.from.x, ef.from.y);
        const c2 = this._cellCenterPx(ef.to.x, ef.to.y);
        ctx.globalAlpha = 1 - p;
        ctx.beginPath();
        ctx.moveTo(c1.x, c1.y);
        ctx.lineTo(c2.x, c2.y);
        ctx.strokeStyle = ef.kind === "shot" ? "#ffd56b" : "#ff6b6b";
        ctx.lineWidth = ef.kind === "shot" ? 2.5 : 4;
        ctx.stroke();
      } else if (ef.kind === "float") {
        const c = this._cellCenterPx(ef.pos.x, ef.pos.y);
        ctx.globalAlpha = 1 - p * p;
        ctx.font = "700 13px monospace";
        ctx.textAlign = "center";
        ctx.fillStyle = "#000";
        ctx.fillText(ef.text, c.x + 1, c.y - 22 - p * 26 + 1);
        ctx.fillStyle = ef.color;
        ctx.fillText(ef.text, c.x, c.y - 22 - p * 26);
      }
      ctx.restore();
    }
    this.effects = alive;
  }

  _drawChipTray(ctx, req, ui) {
    this.chipTrayRect = null;
    if (!req || req.kind !== "holds" || ui.mode !== "tabletop") return;

    const rem = this._remainingHoldBudget();
    const w = 230;
    const h = 58;
    const x = Math.floor((this.cssW - w) / 2);
    const y = this.cssH - h - 14;
    this.chipTrayRect = { x, y, w, h };

    ctx.save();
    ctx.fillStyle = "rgba(20, 28, 39, 0.94)";
    ctx.strokeStyle = "#e5a93c";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, 10);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = "#ffe2a4";
    ctx.font = "700 11px monospace";
    ctx.textAlign = "left";
    ctx.fillText(`READY CHIPS (${rem}) — DRAG ONTO FOE`, x + 12, y + 18);

    const shown = Math.min(rem, 12);
    for (let i = 0; i < shown; i++) {
      const cx = x + 22 + i * 16;
      const cy = y + 39;
      ctx.beginPath();
      ctx.arc(cx, cy, 10, 0, Math.PI * 2);
      ctx.fillStyle = "#2abfa8";
      ctx.fill();
      ctx.strokeStyle = "#e6fffb";
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }

    if (this.draggingChip) {
      ctx.beginPath();
      ctx.arc(this.mousePx.x, this.mousePx.y, 12, 0, Math.PI * 2);
      ctx.fillStyle = "#f0b443";
      ctx.fill();
      ctx.strokeStyle = "#fff";
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.fillStyle = "#0d1117";
      ctx.font = "700 11px monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("1", this.mousePx.x, this.mousePx.y + 0.5);
    }
    ctx.restore();
  }
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}
