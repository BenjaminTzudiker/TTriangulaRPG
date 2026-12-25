// 60fps HTML5 Canvas battlefield renderer with 0ms hover previews, threat overlays,
// held-stamina tethers, event animations, and Tabletop Mode draggable stamina chips.

import { analyzeUnitOwnership } from "./hud.js";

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
    this.floatQueues = new Map(); // unitId -> Array<{text, color, pos}>
    this.floatNextAt = new Map(); // unitId -> timestamp (ms)
    this.lastEventCount = 0;
    this._lastHoverCellKey = null;
    this._wasInCanvas = false;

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
      this.floatQueues.clear();
      this.floatNextAt.clear();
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

  _enqueueFloat(unitId, pos, text, color) {
    if (!unitId || !text) return;
    let q = this.floatQueues.get(unitId);
    if (!q) {
      q = [];
      this.floatQueues.set(unitId, q);
    }
    if (q.length >= 10) q.shift();
    q.push({ unitId, pos: { x: pos.x, y: pos.y }, text, color });
  }

  _drainFloatQueues(now) {
    const byId = new Map((this.snapshot?.combatants || []).map((u) => [u.id, u]));
    for (const [uid, q] of this.floatQueues.entries()) {
      if (!q.length) continue;
      const readyAt = this.floatNextAt.get(uid) || 0;
      if (now < readyAt) continue;
      const item = q.shift();
      const backlog = q.length;
      // Slight delay between queued popups; speeds up smoothly when several are queued.
      const gap = Math.max(115, Math.round(320 / (1 + backlog * 0.45)));
      const dur = Math.max(680, Math.round(1120 / (1 + backlog * 0.22)));
      const u = byId.get(uid);
      const vp = this.visualPos.get(uid) || (u ? this._unitPos(u) : item.pos);
      this.effects.push({
        kind: "float",
        unitId: uid,
        pos: { x: vp.x, y: vp.y },
        text: item.text,
        color: item.color,
        t0: now,
        dur,
      });
      this.floatNextAt.set(uid, now + gap);
    }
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

    const prettyAbility = (name) =>
      String(name || "ability")
        .replace(/^poised_guard_(\d+)$/, "POISED GUARD ×$1")
        .replace(/_/g, " ")
        .toUpperCase();

    for (const ev of fresh) {
      const k = ev.event;
      if (k === "AttackDeclared" || k === "OpportunityDeclared" || k === "ShotDeclared") {
        const fromId = ev.attacker || ev.shooter;
        const toId = ev.target;
        const a = byId.get(fromId);
        const b = byId.get(toId);
        if (a && b) {
          this.effects.push({
            kind: k === "ShotDeclared" ? "shot" : k === "OpportunityDeclared" ? "oa" : "slash",
            from: this._unitPos(a),
            to: this._unitPos(b),
            label:
              k === "ShotDeclared"
                ? ev.aims > 0
                  ? `➶ +${ev.aims}`
                  : "➶"
                : k === "OpportunityDeclared"
                ? `⚡ OA ×${ev.steps}`
                : `⚔ ×${ev.steps}`,
            t0: now,
            dur: k === "OpportunityDeclared" ? 950 : 850,
          });
        }
        if (a) {
          if (k === "AttackDeclared") {
            this._enqueueFloat(fromId, this._unitPos(a), `⚔ ATK ×${ev.steps}`, "#ff9482");
          } else if (k === "OpportunityDeclared") {
            this._enqueueFloat(fromId, this._unitPos(a), `⚡ OA ×${ev.steps}`, "#ff9b54");
          } else if (k === "ShotDeclared") {
            const txt = ev.aims > 0 ? `➶ SHOT +${ev.aims} AIM` : "➶ SHOT";
            this._enqueueFloat(fromId, this._unitPos(a), txt, "#ffd56b");
          }
        }
      } else if (k === "ShotCancelled") {
        const a = byId.get(ev.shooter);
        if (a) this._enqueueFloat(ev.shooter, this._unitPos(a), "CANCELLED", "#b8c4d4");
      } else if (k === "ShotMissed") {
        const a = byId.get(ev.shooter);
        if (a) this._enqueueFloat(ev.shooter, this._unitPos(a), "MISS", "#b8c4d4");
      } else if (k === "AttackRolled") {
        const a = byId.get(ev.attacker);
        if (a) {
          const txt =
            ev.crit_dice > 0 ? `ROLL ${ev.total} · CRIT×${ev.crit_dice}!` : `ROLL ${ev.total}`;
          this._enqueueFloat(
            ev.attacker,
            this._unitPos(a),
            txt,
            ev.crit_dice > 0 ? "#ffd56b" : "#dce8f8"
          );
        }
      } else if (k === "MentalRolled") {
        const a = byId.get(ev.caster);
        if (a) {
          const txt =
            ev.crit_dice > 0 ? `MENTAL ${ev.total} · CRIT×${ev.crit_dice}!` : `MENTAL ${ev.total}`;
          this._enqueueFloat(
            ev.caster,
            this._unitPos(a),
            txt,
            ev.crit_dice > 0 ? "#ffd56b" : "#c9a6ff"
          );
        }
      } else if (k === "RangePenalized" && ev.penalty > 0) {
        const u = byId.get(ev.target);
        if (u) this._enqueueFloat(ev.target, this._unitPos(u), `RANGE -${ev.penalty}`, "#8cc8ff");
      } else if (k === "Dived") {
        const u = byId.get(ev.target);
        if (u) {
          const covTag = ev.cover >= 2 ? " ¾" : ev.cover === 1 ? " ½" : "";
          this._enqueueFloat(ev.target, this._unitPos(u), `DIVE${covTag}`, "#6ff3df");
        }
      } else if (k === "BlocksDeclared" && (ev.perfect > 0 || ev.grazing > 0)) {
        const u = byId.get(ev.defender);
        if (u) {
          this._enqueueFloat(
            ev.defender,
            this._unitPos(u),
            `${ev.perfect}P ${ev.grazing}G`,
            "#6ff3df"
          );
        }
      } else if (k === "AttackResolved" && ev.injury === 0) {
        const u = byId.get(ev.target);
        if (u) this._enqueueFloat(ev.target, this._unitPos(u), "STOPPED!", "#5ad47b");
      } else if (k === "Injured" && ev.damage > 0) {
        const u = byId.get(ev.who);
        if (u) {
          const p = this._unitPos(u);
          this._enqueueFloat(ev.who, p, `-${ev.damage} HP`, "#ff6b6b");
          if (ev.status_after === "dead") {
            this._enqueueFloat(ev.who, p, "DEAD!", "#ff4757");
          } else if (ev.status_after === "incapacitated") {
            this._enqueueFloat(ev.who, p, "DOWN!", "#ff7f50");
          }
        }
      } else if (k === "Recovered" && ev.amount > 0) {
        const u = byId.get(ev.who);
        if (u) this._enqueueFloat(ev.who, this._unitPos(u), `+${ev.amount} STAM`, "#4de8ce");
      } else if (k === "Spent" && (ev.category === "off_turn_move" || ev.category === "extra_move")) {
        const u = byId.get(ev.who);
        if (u && ev.amount > 0) {
          this._enqueueFloat(ev.who, this._unitPos(u), `DASH -${ev.amount}`, "#f5c35e");
        }
      } else if (k === "OpportunityProvoked") {
        const u = byId.get(ev.mover);
        if (u) this._enqueueFloat(ev.mover, this._unitPos(u), "PROVOKES OA", "#ffb86c");
      } else if (k === "OpportunityAvoided" && (ev.enemies || []).length > 0) {
        const u = byId.get(ev.mover);
        if (u) this._enqueueFloat(ev.mover, this._unitPos(u), "AVOIDED OA", "#72e8d4");
      } else if (k === "OpportunityDeclined") {
        const u = byId.get(ev.attacker);
        if (u) this._enqueueFloat(ev.attacker, this._unitPos(u), "DECLINED OA", "#a9bacf");
      } else if (k === "OpportunityUnavailable") {
        const u = byId.get(ev.attacker);
        if (u) {
          const shortTag = {
            no_stamina: "STAM",
            cap_too_low: "CAP",
            needs_hold: "HOLD",
            no_oa_after_intercept: "INTERCEPT",
            no_weapon: "NO WPN",
          }[ev.reason];
          const txt = shortTag ? `CAN'T OA (${shortTag})` : "CAN'T OA";
          this._enqueueFloat(ev.attacker, this._unitPos(u), txt, "#8796aa");
        }
      } else if (k === "HoldSet" && ev.tokens > 0) {
        if (ev.target === "*") {
          const u = byId.get(ev.who);
          if (u) this._enqueueFloat(ev.who, this._unitPos(u), `HOLD REACH ${ev.tokens}`, "#f5c35e");
        } else {
          const u = byId.get(ev.target);
          if (u) this._enqueueFloat(ev.target, this._unitPos(u), `HELD ${ev.tokens}`, "#f5c35e");
        }
      } else if (k === "Drew") {
        const u = byId.get(ev.who);
        if (u) {
          this._enqueueFloat(ev.who, this._unitPos(u), `DRAW ${ev.loadout}`, "#9bc4ff");
        }
      } else if (k === "WeaponThrown") {
        const u = byId.get(ev.who);
        if (u) {
          this._enqueueFloat(ev.who, this._unitPos(u), `THREW ${ev.weapon}`, "#ffd56b");
        }
      } else if (k === "AbilityUsed") {
        const u = byId.get(ev.who);
        if (u) {
          this._enqueueFloat(
            ev.who,
            this._unitPos(u),
            `✦ ${prettyAbility(ev.ability)}`,
            "#e4b8ff"
          );
        }
      } else if (k === "SpellDeclared") {
        const u = byId.get(ev.caster);
        if (u) {
          const spLabel = String(ev.spell || "spell").replace(/_/g, " ").toUpperCase();
          this._enqueueFloat(ev.caster, this._unitPos(u), `✧ ${spLabel}`, "#c696ff");
        }
      } else if (k === "MentalResolved") {
        const u = byId.get(ev.target);
        if (u) {
          const txt = ev.threshold > 0 ? `MIND ${ev.threshold}+` : "RESISTED";
          this._enqueueFloat(ev.target, this._unitPos(u), txt, ev.threshold > 0 ? "#d28bff" : "#5ad47b");
        }
      } else if (k === "BarrierCreated" && ev.cells?.length) {
        const mid = ev.cells[Math.floor(ev.cells.length / 2)];
        this._enqueueFloat(ev.barrier_id, { x: mid[0], y: mid[1] }, `WALL ${ev.hp}HP`, "#79d8ff");
      } else if (k === "BarrierDestroyed") {
        const u = byId.get(ev.caster);
        if (u) this._enqueueFloat(ev.caster, this._unitPos(u), "WALL SHATTERED!", "#ff8a65");
      } else if (k === "UnshakenPreserved" && ev.kept > 0) {
        const u = byId.get(ev.who);
        if (u) this._enqueueFloat(ev.who, this._unitPos(u), `UNSHAKEN (${ev.kept}s)`, "#f5c35e");
      } else if (k === "Collapsed") {
        const u = byId.get(ev.who);
        if (u) this._enqueueFloat(ev.who, this._unitPos(u), "INCAPACITATED", "#e85454");
      } else if (k === "ProneChanged") {
        const u = byId.get(ev.who);
        if (u) {
          this._enqueueFloat(
            ev.who,
            this._unitPos(u),
            ev.prone ? "PRONE" : "STOOD UP",
            "#f5b856"
          );
        }
      } else if (k === "DyingRolled") {
        const u = byId.get(ev.who);
        if (u) {
          const st = ev.status_after;
          const txt =
            st === "stabilized"
              ? "STABILIZED!"
              : st === "dead"
              ? "DEAD!"
              : `DYING ${ev.total}`;
          const col = st === "stabilized" ? "#5ad47b" : st === "dead" ? "#ff4757" : "#ff7f50";
          this._enqueueFloat(ev.who, this._unitPos(u), txt, col);
        }
      } else if (k === "DyingHelped") {
        const h = byId.get(ev.helper);
        const t = byId.get(ev.target);
        if (h && t) {
          this.effects.push({
            kind: "help",
            from: this._unitPos(h),
            to: this._unitPos(t),
            label: ev.succeeded ? "+ STABLE" : "+ HELP",
            t0: now,
            dur: 950,
          });
        }
        if (t) {
          this._enqueueFloat(
            ev.target,
            this._unitPos(t),
            ev.succeeded ? "STABILIZED!" : `HELP FAIL (${ev.total})`,
            ev.succeeded ? "#5ad47b" : "#ff9b54"
          );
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
        if (this._wasInCanvas) {
          this._wasInCanvas = false;
          this.hoverCell = null;
          this.hoverUnitId = null;
          if (this._lastHoverCellKey !== null) {
            this._lastHoverCellKey = null;
            this.cb.onHoverCell?.(null);
          }
          this.cb.onHoverPreview?.(null);
          this._hideTooltip();
        }
        return;
      }
      this._wasInCanvas = true;
      this.hoverCell = this._pxToCell(pos.x, pos.y);
      const cellKey = this.hoverCell ? keyOf(this.hoverCell[0], this.hoverCell[1]) : null;
      if (cellKey !== this._lastHoverCellKey) {
        this._lastHoverCellKey = cellKey;
        this.cb.onHoverCell?.(this.hoverCell);
      }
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

    // Spell targeting click interception when a spell draft is active on your turn
    if (req && req.kind === "turn" && this.uiState?.draftSpell) {
      const ds = this.uiState.draftSpell;
      const opt = (req.fields?.spells || []).find((o) => o.spell === ds.spell);
      const sp = req.hints?.spell_previews?.[ds.spell] || {};
      if (opt) {
        if (unit && (opt.targets || []).includes(unit.id)) {
          this.cb.onClickSpellTarget?.(unit.id);
          return;
        }
        if (cell) {
          const ck = keyOf(cell[0], cell[1]);
          if (sp.center_cells && ck in sp.center_cells) {
            this.cb.onClickSpellCenter?.(cell);
            return;
          }
          if (sp.pillar_cells && sp.pillar_cells.some((c) => c[0] === cell[0] && c[1] === cell[1])) {
            this.cb.onClickSpellCenter?.(cell);
            return;
          }
          if (sp.teleport_cells && sp.teleport_cells.some((c) => c[0] === cell[0] && c[1] === cell[1])) {
            this.cb.onClickSpellCenter?.(cell);
            return;
          }
          if (sp.line_cells && ck in sp.line_cells) {
            this.cb.onClickSpellLine?.(cell);
            return;
          }
          if (sp.cone_cells && (opt.directions || []).length) {
            const meU = (this.snapshot?.combatants || []).find((u) => u.id === req.who);
            const mp = meU?.pos;
            if (mp) {
              const dx = Math.sign(cell[0] - mp[0]);
              const dy = Math.sign(cell[1] - mp[1]);
              const dk = `${dx},${dy}`;
              if (dk in sp.cone_cells) {
                this.cb.onClickSpellCone?.([dx, dy]);
                return;
              }
            }
          }
          if (opt.wall_valid && (sp.wall_eligible_cells || []).some((c) => c[0] === cell[0] && c[1] === cell[1])) {
            this.cb.onClickSpellWallCell?.(cell);
            return;
          }
        }
      }
    }

    // Clicking a Force Wall barrier cell when it is melee- or ranged-targetable
    if (req && req.kind === "turn" && cell && (this.snapshot?.barriers || []).length) {
      const bar = (this.snapshot.barriers || []).find(
        (b) => b.hp > 0 && (b.cells || []).some((c) => c[0] === cell[0] && c[1] === cell[1])
      );
      if (bar) {
        const meleeOk = (req.fields?.barrier_targets || []).includes(bar.id);
        const rangedOk = (req.fields?.ranged_barrier_targets || []).includes(bar.id);
        if (meleeOk || rangedOk) {
          this.cb.onClickBarrier?.(bar.id, meleeOk);
          return;
        }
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
        if (req.kind === "off_turn" && req.hints?.opportunist_slip_by_target?.[unit.id]?.length) {
          this.cb.onClickSlipTarget?.(unit.id);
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

    if (req && cell && req.kind === "off_turn" && this.uiState?.draftSlipTarget) {
      const slipAct = this.uiState.draftSlipAction || "attack";
      const slipMap =
        slipAct === "shoot"
          ? req.hints?.opportunist_shot_slip_by_target
          : slipAct === "sand"
          ? req.hints?.opportunist_sand_slip_by_target
          : req.hints?.opportunist_slip_by_target;
      const slipCells = slipMap?.[this.uiState.draftSlipTarget] || [];
      if (slipCells.some((d) => d[0] === cell[0] && d[1] === cell[1])) {
        this.cb.onClickSlipDest?.(this.uiState.draftSlipTarget, cell, slipAct);
        return;
      }
    }

    if (req && cell && req.kind === "force_move") {
      const dests = req.fields?.destinations || [];
      if (dests.some((d) => d[0] === cell[0] && d[1] === cell[1])) {
        this.cb.onClickForceMoveDest?.(cell);
        return;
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

    if (req && req.kind === "turn" && ui.draftSpell) {
      const ds = ui.draftSpell;
      const opt = (req.fields?.spells || []).find((o) => o.spell === ds.spell);
      const sp = req.hints?.spell_previews?.[ds.spell] || {};
      if (opt) {
        let baseCost = opt.quote?.total ?? 0;
        if (sp.uses_aim && (sp.aim_quotes || []).length) {
          const curAims = Math.max(0, Math.min(opt.max_aims || 0, ds.aims || 0));
          const curQ = sp.aim_quotes.find((q) => q.aims === curAims) || sp.aim_quotes[0];
          baseCost = curQ?.total ?? baseCost;
        } else if (sp.variable_steps && (sp.step_quotes || []).length) {
          const curSteps = Math.max(1, Math.min(opt.max_steps || 1, ds.steps || 1));
          const curQ = sp.step_quotes.find((q) => q.steps === curSteps) || sp.step_quotes[0];
          baseCost = curQ?.total ?? baseCost;
        }
        let spellCost = baseCost + (opt.sustain || 0);
        let spellHoverMatch = false;
        if (this.hoverUnitId && (opt.targets || []).includes(this.hoverUnitId)) {
          spellHoverMatch = true;
          if ((opt.max_targets || 1) > 1 && !sp.split_rays) {
            const chosen = ds.multiTargets || [];
            const on = chosen.includes(this.hoverUnitId);
            const nextCount = on ? Math.max(0, chosen.length - 1) : Math.min(opt.max_targets, chosen.length + 1);
            const extraPer = sp.sustain_extra_per_target || 0;
            const nextSus = nextCount > 0 ? (opt.sustain || 0) + extraPer * Math.max(0, nextCount - 1) : 0;
            spellCost = nextCount > 0 ? baseCost + nextSus : 0;
          }
          lines.push(`Cast ${opt.name} → ${this.hoverUnitId} (${spellCost} stam)`);
        } else if (this.hoverCell) {
          const ck = keyOf(this.hoverCell[0], this.hoverCell[1]);
          if (sp.center_cells && ck in sp.center_cells) {
            spellHoverMatch = true;
            lines.push(`Cast ${opt.name} at (${this.hoverCell[0]},${this.hoverCell[1]}) · ${spellCost} stam`);
          } else if (sp.line_cells && ck in sp.line_cells) {
            spellHoverMatch = true;
            lines.push(`Fire ${opt.name} toward (${this.hoverCell[0]},${this.hoverCell[1]}) · ${spellCost} stam`);
          } else if (sp.cone_cells && (opt.directions || []).length) {
            const meU = (this.snapshot?.combatants || []).find((u) => u.id === req.who);
            const mp = meU?.pos;
            if (mp) {
              const dx = Math.sign(this.hoverCell[0] - mp[0]);
              const dy = Math.sign(this.hoverCell[1] - mp[1]);
              if (`${dx},${dy}` in sp.cone_cells) {
                spellHoverMatch = true;
                lines.push(`Cast ${opt.name} cone · ${spellCost} stam`);
              }
            }
          } else if (
            opt.wall_valid &&
            (sp.wall_eligible_cells || []).some((c) => c[0] === this.hoverCell[0] && c[1] === this.hoverCell[1])
          ) {
            spellHoverMatch = true;
            lines.push(`Place ${opt.name} square (${this.hoverCell[0]},${this.hoverCell[1]}) · ${spellCost} stam`);
          }
        }
        if (spellHoverMatch) {
          interactive = true;
          moveHoverPreview = { who: req.who, stamCost: spellCost, heldCost: 0, hpLoss: 0 };
        }
      }
    }

    if (!moveHoverPreview && req && req.kind === "turn" && this.hoverCell && (this.snapshot?.barriers || []).length) {
      const bar = (this.snapshot.barriers || []).find(
        (b) => b.hp > 0 && (b.cells || []).some((c) => c[0] === this.hoverCell[0] && c[1] === this.hoverCell[1])
      );
      if (bar) {
        const meleeOk = (req.fields?.barrier_targets || []).includes(bar.id);
        const rangedOk = (req.fields?.ranged_barrier_targets || []).includes(bar.id);
        if (meleeOk || rangedOk) {
          const bq = req.hints?.barrier_quotes?.[bar.id];
          const q0 = meleeOk ? bq?.melee?.[0] : bq?.ranged?.[0];
          interactive = true;
          lines.push(
            `Attack Wall ${bar.id} (${bar.hp}/${bar.hp_max} HP${q0 ? ` · ${q0.total} stam` : ""})`
          );
          if (q0) {
            moveHoverPreview = { who: req.who, stamCost: q0.total, heldCost: 0, hpLoss: 0 };
          }
        }
      }
    }

    if (!moveHoverPreview && req && this.hoverUnitId) {
      const f = req.fields || {};
      if (req.kind === "holds" && (f.targets || []).includes(this.hoverUnitId)) {
        interactive = true;
        const maxStam = f.stamina || 0;
        const used = Object.values(ui.draftHolds || {}).reduce((a, b) => a + b, 0);
        const nextUsed = Math.min(maxStam, used + 1);
        lines.push(`Click to Hold +1 on ${this.hoverUnitId} (right-click -1)`);
        if (nextUsed > 0) {
          moveHoverPreview = { who: req.who, stamCost: nextUsed, heldCost: 0, hpLoss: 0 };
        }
      } else if ((f.targets || []).includes(this.hoverUnitId)) {
        interactive = true;
        const q = req.hints?.attack_quotes?.[this.hoverUnitId];
        if (q && q.length) {
          const d0 = q[0].damage;
          const dmgTxt = d0 ? ` · avg ${d0.avg} (${d0.min}–${d0.max})` : "";
          lines.push(`Attack ${this.hoverUnitId} (1 step: ${q[0].total} stam${dmgTxt})`);
          moveHoverPreview = { who: req.who, stamCost: q[0].total, heldCost: 0, hpLoss: 0 };
        } else {
          lines.push(`Attack ${this.hoverUnitId}`);
        }
      } else if (req.kind === "off_turn" && req.hints?.opportunist_slip_by_target?.[this.hoverUnitId]?.length) {
        interactive = true;
        const q = req.hints?.attack_quotes?.[this.hoverUnitId];
        const q0 = q?.[0];
        lines.push(`Slip → Attack ${this.hoverUnitId}${q0 ? ` (1 step: ${q0.total} stam)` : ""}`);
        if (q0) {
          moveHoverPreview = { who: req.who, stamCost: q0.total, heldCost: 0, hpLoss: 0 };
        }
      } else if ((f.shots || []).includes(this.hoverUnitId)) {
        interactive = true;
        const sp = req.hints?.shot_previews?.[this.hoverUnitId];
        if (sp) {
          const covName = ["no cover", "half cover", "3/4 cover"][sp.cover] || "";
          const verb = sp.is_thrown ? `Throw ${sp.weapon_name || "weapon"} → ` : "Shoot ";
          lines.push(`${verb}${this.hoverUnitId}: ${sp.distance} sq · ${sp.band} · ${covName}`);
          const q0 = sp.quotes?.find((x) => x.aims >= (sp.required || 0)) || sp.quotes?.[0];
          if (q0) {
            const dmgTxt = q0.damage ? ` · avg ${q0.damage.avg} (${q0.damage.min}–${q0.damage.max})` : "";
            lines.push(`${q0.aims} aim: ${q0.total} stam${dmgTxt}`);
            moveHoverPreview = { who: req.who, stamCost: q0.total, heldCost: 0, hpLoss: 0 };
          }
        } else {
          lines.push(`Shoot ${this.hoverUnitId}`);
        }
      } else if ((f.help_targets || []).includes(this.hoverUnitId)) {
        interactive = true;
        const helpCost = req.hints?.help_cost ?? 2;
        lines.push(`Help ${this.hoverUnitId} (${helpCost} stam)`);
        moveHoverPreview = { who: req.who, stamCost: helpCost, heldCost: 0, hpLoss: 0 };
      }
    }

    if (!moveHoverPreview && req && this.hoverCell && req.kind === "off_turn" && ui.draftSlipTarget) {
      const slipAct = ui.draftSlipAction || "attack";
      const slipMap =
        slipAct === "shoot"
          ? req.hints?.opportunist_shot_slip_by_target
          : slipAct === "sand"
          ? req.hints?.opportunist_sand_slip_by_target
          : req.hints?.opportunist_slip_by_target;
      const slipCells = slipMap?.[ui.draftSlipTarget] || [];
      if (slipCells.some((d) => d[0] === this.hoverCell[0] && d[1] === this.hoverCell[1])) {
        interactive = true;
        let cost = 0;
        if (slipAct === "attack") {
          cost = req.hints?.attack_quotes?.[ui.draftSlipTarget]?.[0]?.total || 0;
        } else if (slipAct === "shoot") {
          const sp = req.hints?.shot_previews?.[ui.draftSlipTarget];
          const q0 = sp?.quotes?.find((x) => x.aims >= (sp.required || 0)) || sp?.quotes?.[0];
          cost = q0?.total || 0;
        } else if (slipAct === "sand") {
          cost = req.fields?.sand_cost ?? 1;
        }
        lines.push(
          `Slip to (${this.hoverCell[0]},${this.hoverCell[1]}) & ${slipAct} ${ui.draftSlipTarget}${cost ? ` (${cost} stam)` : ""}`
        );
        if (cost > 0) {
          moveHoverPreview = { who: req.who, stamCost: cost, heldCost: 0, hpLoss: 0 };
        }
      }
    }

    if (req && this.hoverCell && req.kind === "force_move") {
      const dests = req.fields?.destinations || [];
      if (dests.some((d) => d[0] === this.hoverCell[0] && d[1] === this.hoverCell[1])) {
        interactive = true;
        lines.push(`Push ${req.fields.target} to (${this.hoverCell[0]}, ${this.hoverCell[1]})`);
      }
    }

    if (!moveHoverPreview && req && this.hoverCell && req.fields?.moves) {
      const moves = req.fields.moves;
      const k = keyOf(this.hoverCell[0], this.hoverCell[1]);
      if (moves.destinations && k in moves.destinations) {
        interactive = true;
        const path = this._previewPathFor(this.hoverCell, req);
        if (path && path.length) {
          const steps = path.length;
          const cost = moves.price_by_length?.[steps] ?? 0;
          moveHoverPreview = { who: req.who, stamCost: cost, heldCost: 0, hpLoss: 0 };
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
        const ownership = analyzeUnitOwnership(this.snapshot, ui?.playerId ?? null);
        const own = ownership.byId.get(u.id);
        const stam = u.stamina_exact ? `${u.stamina}/${u.stamina_max}` : `~${u.stamina}/${u.stamina_max}`;
        const conds = [];
        if (u.status === "dead") conds.push("DEAD");
        else if (u.dying) conds.push(`DYING (dead at ${u.hp_death})`);
        else if (u.status === "incapacitated") conds.push(u.hp < 0 ? "DOWN (STABILIZED)" : "DOWN (0 HP)");
        else {
          if (u.prone) conds.push("PRONE");
          if (u.skip_next_recovery) conds.push("SKIP REC");
        }
        const cond = conds.length ? ` · ${conds.join(" · ")}` : "";
        const ctrl = own ? ` · ${own.controlLabel}` : "";
        const weapLabel = u.weapon || (u.main_thrown ? "empty hand (unarmed)" : "unarmed");
        const thrownTag =
          u.thrown_weapon && !u.weapon_ranged
            ? ` · Thrown ${u.thrown_weapon} band ${u.thrown_band_width}`
            : "";
        lines.push(`${u.id} (${u.build})${cond} · HP ${u.hp}/${u.hp_max} · Stam ${stam}`);
        lines.push(`MD ${u.melee_defense} · RD ${u.ranged_defense}${u.prone ? "+1" : ""} · Arm ${u.armor} · ${weapLabel}${thrownTag}${ctrl}`);
      }
    }

    if (ui.showCover && ui.coverData && this.hoverCell) {
      const orig = ui.coverData.origin;
      const hk = keyOf(this.hoverCell[0], this.hoverCell[1]);
      if (orig && orig[0] === this.hoverCell[0] && orig[1] === this.hoverCell[1]) {
        lines.push(`Cover view from (${orig[0]},${orig[1]}) — showing cover at all other squares`);
      } else if (orig) {
        const info = ui.coverData.cells?.[hk];
        const lvl = info ? info.cover : 0;
        const terr = info ? info.terrain : 0;
        const label =
          lvl === 0
            ? "No cover"
            : lvl === 1
            ? terr === 0
              ? "Half cover (+1, creature)"
              : "Half cover (+1)"
            : lvl === 2
            ? "3/4 cover (+2)"
            : "Total cover (no LOS)";
        lines.push(`Cover from (${orig[0]},${orig[1]}) → (${this.hoverCell[0]},${this.hoverCell[1]}): ${label}`);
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
      this._drawCoverOverlay(ctx, snap.map, ui);
      this._drawRangeBands(ctx, snap, req, ui);
      this._drawThreats(ctx, snap, req, ui, tactical);
      this._drawBarriers(ctx, snap, req, now);
      this._drawMoveOverlay(ctx, req, ui, tactical);
      this._drawSpellOverlay(ctx, snap, req, ui, now);
      this._drawDraftAndHoverPath(ctx, req, ui, tactical);
    } else {
      this._drawDuelRing(ctx);
    }

    this._drainFloatQueues(now);
    this._drawHoldTethers(ctx, snap, ui);
    this._drawContextConnectors(ctx, snap, req, ui, now);
    this._drawUnits(ctx, snap, teams, req, ui, now);
    this._drawEffects(ctx, now);
    this._drawCoverLegend(ctx, snap.map, ui);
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

  _drawCoverOverlay(ctx, map, ui) {
    if (!ui?.showCover || !ui.coverData || !map) return;
    const data = ui.coverData;
    const orig = data.origin;
    if (!orig) return;
    const cells = data.cells || {};
    const t = this.tile;
    const ox = this.offsetX;
    const oy = this.offsetY;

    ctx.save();
    for (let y = 0; y < map.height; y++) {
      for (let x = 0; x < map.width; x++) {
        const ter = map.terrain[y][x];
        if (ter !== "floor" && ter !== "exit") continue;
        const px = ox + x * t;
        const py = oy + y * t;
        if (x === orig[0] && y === orig[1]) {
          // Highlight the inspected origin square with a crisp cyan crosshair frame.
          ctx.fillStyle = "rgba(56, 182, 255, 0.22)";
          ctx.fillRect(px + 1, py + 1, t - 2, t - 2);
          ctx.strokeStyle = "#56ccf2";
          ctx.lineWidth = 2.2;
          ctx.strokeRect(px + 2, py + 2, t - 4, t - 4);
          continue;
        }
        const info = cells[keyOf(x, y)];
        if (!info || !info.cover) continue;
        const lvl = info.cover;
        const fromCreatureOnly = lvl === 1 && info.terrain === 0;
        if (lvl === 1) {
          ctx.fillStyle = fromCreatureOnly
            ? "rgba(245, 195, 94, 0.19)"
            : "rgba(245, 195, 94, 0.25)";
          ctx.fillRect(px + 1, py + 1, t - 2, t - 2);
          ctx.strokeStyle = "rgba(245, 195, 94, 0.65)";
          ctx.lineWidth = 1;
          ctx.strokeRect(px + 1.5, py + 1.5, t - 3, t - 3);
        } else if (lvl === 2) {
          ctx.fillStyle = "rgba(56, 217, 192, 0.28)";
          ctx.fillRect(px + 1, py + 1, t - 2, t - 2);
          ctx.strokeStyle = "rgba(56, 217, 192, 0.78)";
          ctx.lineWidth = 1.2;
          ctx.strokeRect(px + 1.5, py + 1.5, t - 3, t - 3);
        } else {
          // Total cover (no LOS)
          ctx.fillStyle = "rgba(116, 78, 172, 0.34)";
          ctx.fillRect(px + 1, py + 1, t - 2, t - 2);
          ctx.strokeStyle = "rgba(164, 128, 224, 0.45)";
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(px + 4, py + t - 4);
          ctx.lineTo(px + t - 4, py + 4);
          ctx.stroke();
        }
        if (t >= 22) {
          ctx.font = `700 ${Math.max(9, Math.min(11, Math.floor(t * 0.26)))}px monospace`;
          ctx.textAlign = "left";
          ctx.textBaseline = "top";
          ctx.fillStyle =
            lvl === 1 ? "#ffe099" : lvl === 2 ? "#8bf3e3" : "rgba(210, 186, 250, 0.85)";
          const sym = lvl === 1 ? (fromCreatureOnly ? "½·" : "½") : lvl === 2 ? "¾" : "✕";
          ctx.fillText(sym, px + 3, py + 2);
        }
      }
    }
    ctx.restore();
  }

  _drawCoverLegend(ctx, map, ui) {
    if (!ui?.showCover || !map) return;
    const orig = ui.coverData?.origin;
    const title = orig ? `COVER FROM (${orig[0]},${orig[1]})` : "COVER VIEW — HOVER A SQUARE";
    const items = [
      { color: "#f5c35e", text: "½ Half (+1)" },
      { color: "#38d9c0", text: "¾ 3/4 (+2)" },
      { color: "#a480e0", text: "✕ Total" },
    ];
    ctx.save();
    ctx.font = "700 10px monospace";
    const padX = 10;
    let w = ctx.measureText(title).width + 16;
    for (const it of items) w += ctx.measureText(it.text).width + 22;
    const x = 12;
    const y = 12;
    const h = 24;
    ctx.fillStyle = "rgba(12, 18, 28, 0.90)";
    ctx.strokeStyle = "rgba(86, 204, 242, 0.55)";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.roundRect(x, y, Math.min(this.cssW - 24, w + padX), h, 6);
    ctx.fill();
    ctx.stroke();

    ctx.textBaseline = "middle";
    ctx.textAlign = "left";
    let cx = x + padX;
    ctx.fillStyle = "#8ce0ff";
    ctx.fillText(title, cx, y + h / 2 + 0.5);
    cx += ctx.measureText(title).width + 14;
    for (const it of items) {
      ctx.fillStyle = it.color;
      ctx.fillRect(cx, y + 7, 8, 10);
      cx += 12;
      ctx.fillStyle = "#dbe6f5";
      ctx.fillText(it.text, cx, y + h / 2 + 0.5);
      cx += ctx.measureText(it.text).width + 10;
    }
    ctx.restore();
  }

  _drawRangeBands(ctx, snap, req, ui) {
    const map = snap.map;
    if (!map) return;
    const units = snap.combatants || [];
    const hasBands = (x) =>
      x.status === "active" &&
      Boolean(x.pos) &&
      (Boolean(x.weapon_ranged) || (Boolean(x.thrown_weapon) && (x.thrown_band_width || 0) > 0));
    const reqUnit = req
      ? units.find((x) => x.id === req.who && hasBands(x))
      : null;

    // If controlling a ranged or thrown-weapon unit and hovering a reachable move square
    // (or plotting a path), keep focus on that unit and shift the range bands dynamically!
    let u = null;
    let origin = null;
    let isPreviewOrigin = false;
    if (reqUnit && req.fields?.moves) {
      const dests = req.fields.moves.destinations || {};
      if (this.hoverCell && keyOf(this.hoverCell[0], this.hoverCell[1]) in dests) {
        const previewPath = this._previewPathFor(this.hoverCell, req);
        origin = previewPath?.length ? previewPath[previewPath.length - 1] : this.hoverCell;
        u = reqUnit;
        isPreviewOrigin = origin[0] !== reqUnit.pos[0] || origin[1] !== reqUnit.pos[1];
      } else if (ui.draftPath?.length) {
        origin = ui.draftPath[ui.draftPath.length - 1];
        u = reqUnit;
        isPreviewOrigin = origin[0] !== reqUnit.pos[0] || origin[1] !== reqUnit.pos[1];
      }
    }

    if (!u) {
      const candidates = [ui.hoveredRosterUnit, this.hoverUnitId, req?.who, snap.turn_of];
      for (const cid of candidates) {
        if (!cid) continue;
        const found = units.find((x) => x.id === cid && hasBands(x));
        if (found) {
          u = found;
          origin = found.pos;
          break;
        }
      }
    }
    if (!u || !origin) return;

    const isThrownOnly = !u.weapon_ranged && Boolean(u.thrown_weapon);
    const mode = isThrownOnly ? "linear" : snap.room?.ranged_band_mode || "linear";
    const penStep = snap.room?.ranged_band_penalty || 2;
    const [cx, cy] = origin;
    const maxR = Math.max(map.width, map.height);
    const rings = [];

    if (mode === "linear") {
      const bw = isThrownOnly
        ? u.thrown_band_width || 0
        : u.weapon_band_width || u.band_width || 0;
      if (bw <= 0) return;
      const maxRings = isThrownOnly ? 4 : 12;
      for (let k = 1; k <= maxRings && k * bw < maxR; k++) {
        rings.push({ r: k * bw, label: `${isThrownOnly ? "T" : ""}-${k * penStep}` });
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
      const baseAlpha = isPreviewOrigin ? 0.58 : 0.42;
      const alpha = Math.max(0.2, baseAlpha - idx * 0.06);
      if (isThrownOnly) {
        ctx.strokeStyle = isPreviewOrigin
          ? `rgba(255, 224, 118, ${alpha})`
          : `rgba(245, 196, 102, ${alpha})`;
      } else {
        ctx.strokeStyle = isPreviewOrigin
          ? `rgba(88, 224, 255, ${alpha})`
          : `rgba(140, 200, 255, ${alpha})`;
      }
      ctx.lineWidth = isPreviewOrigin ? 1.6 : 1.25;
      ctx.setLineDash(isPreviewOrigin ? [6, 3] : [4, 4]);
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
        ctx.fillStyle = "rgba(12, 18, 28, 0.9)";
        ctx.fillRect(lx - tw / 2, ly - 6, tw, 12);
        if (isThrownOnly) {
          ctx.fillStyle = isPreviewOrigin
            ? `rgba(255, 236, 150, ${Math.min(0.98, alpha + 0.45)})`
            : `rgba(255, 214, 130, ${Math.min(0.95, alpha + 0.5)})`;
        } else {
          ctx.fillStyle = isPreviewOrigin
            ? `rgba(130, 240, 255, ${Math.min(0.98, alpha + 0.45)})`
            : `rgba(175, 222, 255, ${Math.min(0.95, alpha + 0.5)})`;
        }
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

  _drawBarriers(ctx, snap, req, now) {
    const barriers = snap?.barriers || [];
    if (!barriers.length) return;
    const t = this.tile;
    const ox = this.offsetX;
    const oy = this.offsetY;
    const pulse = 0.72 + 0.28 * Math.sin(now / 320);
    const meleeSet = new Set(req?.fields?.barrier_targets || []);
    const rangedSet = new Set(req?.fields?.ranged_barrier_targets || []);

    ctx.save();
    for (const b of barriers) {
      if (b.hp <= 0 || !b.cells?.length) continue;
      const targetable = meleeSet.has(b.id) || rangedSet.has(b.id);
      for (const [x, y] of b.cells) {
        const px = ox + x * t;
        const py = oy + y * t;
        ctx.fillStyle = targetable
          ? `rgba(125, 210, 255, ${0.34 + 0.16 * pulse})`
          : "rgba(116, 178, 255, 0.30)";
        ctx.fillRect(px + 2, py + 2, t - 4, t - 4);
        ctx.strokeStyle = targetable ? "#ffd56b" : "#7ad4ff";
        ctx.lineWidth = targetable ? 2.2 : 1.8;
        ctx.strokeRect(px + 2.5, py + 2.5, t - 5, t - 5);
        ctx.beginPath();
        ctx.moveTo(px + 5, py + t - 5);
        ctx.lineTo(px + t - 5, py + 5);
        ctx.strokeStyle = "rgba(214, 240, 255, 0.42)";
        ctx.lineWidth = 1.2;
        ctx.stroke();
      }
      const mid = b.cells[Math.floor(b.cells.length / 2)];
      const c = this._cellCenterPx(mid[0], mid[1]);
      if (t >= 24) {
        const lbl = `${b.hp}/${b.hp_max || 24}`;
        ctx.font = "700 9px monospace";
        const bw = Math.max(28, ctx.measureText(lbl).width + 8);
        ctx.fillStyle = "rgba(10, 20, 34, 0.9)";
        ctx.strokeStyle = "#7ad4ff";
        ctx.lineWidth = 1.1;
        ctx.beginPath();
        ctx.roundRect(c.x - bw / 2, c.y - 7, bw, 14, 5);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#d8f3ff";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(lbl, c.x, c.y + 0.5);
      }
    }
    ctx.restore();
  }

  _drawSpellOverlay(ctx, snap, req, ui, now) {
    if (!req || req.kind !== "turn" || !ui?.draftSpell) return;
    const ds = ui.draftSpell;
    const opt = (req.fields?.spells || []).find((o) => o.spell === ds.spell);
    const sp = req.hints?.spell_previews?.[ds.spell];
    if (!opt || !sp) return;
    const t = this.tile;
    const ox = this.offsetX;
    const oy = this.offsetY;
    const pulse = 0.65 + 0.35 * Math.sin(now / 220);

    const fillCells = (cells, fill, stroke, lw = 1.6) => {
      for (const [x, y] of cells || []) {
        const px = ox + x * t;
        const py = oy + y * t;
        ctx.fillStyle = fill;
        ctx.fillRect(px + 2, py + 2, t - 4, t - 4);
        if (stroke) {
          ctx.strokeStyle = stroke;
          ctx.lineWidth = lw;
          ctx.strokeRect(px + 2.5, py + 2.5, t - 5, t - 5);
        }
      }
    };

    ctx.save();
    if (sp.center_cells) {
      fillCells(opt.centers, "rgba(198, 150, 255, 0.08)", "rgba(198, 150, 255, 0.25)", 1);
      if (this.hoverCell) {
        const hk = keyOf(this.hoverCell[0], this.hoverCell[1]);
        if (hk in sp.center_cells) {
          fillCells(
            sp.center_cells[hk],
            `rgba(255, 118, 84, ${0.28 + 0.14 * pulse})`,
            "#ff9f59",
            2
          );
        }
      }
    } else if (sp.pillar_cells) {
      fillCells(sp.pillar_cells, "rgba(120, 210, 255, 0.14)", "rgba(120, 210, 255, 0.45)", 1.2);
      if (this.hoverCell && sp.pillar_cells.some((c) => c[0] === this.hoverCell[0] && c[1] === this.hoverCell[1])) {
        fillCells([this.hoverCell], `rgba(120, 210, 255, ${0.36 + 0.16 * pulse})`, "#7dd3fc", 2.2);
      }
    } else if (sp.teleport_cells) {
      fillCells(sp.teleport_cells, "rgba(96, 230, 198, 0.14)", "rgba(96, 230, 198, 0.45)", 1.2);
      if (this.hoverCell && sp.teleport_cells.some((c) => c[0] === this.hoverCell[0] && c[1] === this.hoverCell[1])) {
        fillCells([this.hoverCell], `rgba(96, 230, 198, ${0.36 + 0.16 * pulse})`, "#5eead4", 2.2);
      }
    } else if (sp.cone_cells) {
      let dirKey = ds.hoverDir;
      if (!dirKey && this.hoverCell) {
        const meU = (snap.combatants || []).find((u) => u.id === req.who);
        if (meU?.pos) {
          const dx = Math.sign(this.hoverCell[0] - meU.pos[0]);
          const dy = Math.sign(this.hoverCell[1] - meU.pos[1]);
          const cand = `${dx},${dy}`;
          if (cand in sp.cone_cells) dirKey = cand;
        }
      }
      if (dirKey && sp.cone_cells[dirKey]) {
        fillCells(
          sp.cone_cells[dirKey],
          `rgba(255, 130, 68, ${0.30 + 0.14 * pulse})`,
          "#ffb36b",
          2
        );
      }
    } else if (sp.burst_cells) {
      fillCells(sp.burst_cells, `rgba(176, 132, 255, ${0.26 + 0.14 * pulse})`, "#c696ff", 2);
    } else if (sp.line_cells) {
      fillCells(opt.line_targets, "rgba(116, 200, 255, 0.07)", "rgba(116, 200, 255, 0.22)", 1);
      if (this.hoverCell) {
        const hk = keyOf(this.hoverCell[0], this.hoverCell[1]);
        if (hk in sp.line_cells) {
          fillCells(
            sp.line_cells[hk],
            `rgba(104, 212, 255, ${0.32 + 0.15 * pulse})`,
            "#7be3ff",
            2
          );
        }
      }
    } else if (sp.aura_cells) {
      fillCells(sp.aura_cells, `rgba(245, 205, 94, ${0.20 + 0.12 * pulse})`, "#f5cd5e", 1.8);
    } else if (opt.wall_valid && sp.wall_eligible_cells) {
      fillCells(sp.wall_eligible_cells, "rgba(110, 205, 255, 0.10)", "rgba(110, 205, 255, 0.32)", 1);
      fillCells(ds.wallCells || [], "rgba(110, 215, 255, 0.48)", "#ffffff", 2.2);
      (ds.wallCells || []).forEach(([x, y], idx) => {
        const c = this._cellCenterPx(x, y);
        ctx.fillStyle = "#ffffff";
        ctx.font = "700 11px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(String(idx + 1), c.x, c.y);
      });
    } else if ((opt.targets || []).length) {
      const byId = new Map((snap.combatants || []).map((u) => [u.id, u]));
      const r = Math.max(14, Math.min(26, t * 0.38));
      for (const tid of opt.targets) {
        const tu = byId.get(tid);
        if (!tu) continue;
        const p = this.visualPos.get(tid) || this._unitPos(tu);
        const c = this._cellCenterPx(p.x, p.y);
        ctx.beginPath();
        ctx.arc(c.x, c.y, r + 5, 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(198, 150, 255, ${0.6 + 0.4 * pulse})`;
        ctx.lineWidth = 2.6;
        ctx.stroke();
      }
    }
    ctx.restore();
  }

  _drawMoveOverlay(ctx, req, ui, tactical) {
    if (!req) return;
    const t = this.tile;

    // Shove / Duelist Footwork / ForcedMove destination squares
    if (req.kind === "force_move" && req.fields?.destinations?.length) {
      const fmTag = req.fields?.ability === "duelist_footwork" ? "STEP" : "PUSH";
      for (const [x, y] of req.fields.destinations) {
        const px = this.offsetX + x * t;
        const py = this.offsetY + y * t;
        ctx.fillStyle = "rgba(56, 217, 192, 0.25)";
        ctx.fillRect(px + 2, py + 2, t - 4, t - 4);
        ctx.strokeStyle = "rgba(56, 217, 192, 0.9)";
        ctx.lineWidth = 2;
        ctx.strokeRect(px + 2.5, py + 2.5, t - 5, t - 5);
        if (t >= 26) {
          ctx.fillStyle = "#8bf3e3";
          ctx.font = "700 10px monospace";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText(fmTag, px + t / 2, py + t / 2);
        }
      }
    }

    // Opportunist free slip destination squares (when selecting a slip square for attack/shoot/sand)
    if (req.kind === "off_turn" && ui?.draftSlipTarget) {
      const slipAct = ui.draftSlipAction || "attack";
      const slipMap =
        slipAct === "shoot"
          ? req.hints?.opportunist_shot_slip_by_target
          : slipAct === "sand"
          ? req.hints?.opportunist_sand_slip_by_target
          : req.hints?.opportunist_slip_by_target;
      const slipCells = slipMap?.[ui.draftSlipTarget] || [];
      for (const [x, y] of slipCells) {
        const px = this.offsetX + x * t;
        const py = this.offsetY + y * t;
        ctx.fillStyle =
          slipAct === "shoot"
            ? "rgba(56, 182, 255, 0.26)"
            : slipAct === "sand"
            ? "rgba(56, 217, 192, 0.26)"
            : "rgba(232, 84, 84, 0.26)";
        ctx.fillRect(px + 2, py + 2, t - 4, t - 4);
        ctx.strokeStyle =
          slipAct === "shoot"
            ? "rgba(110, 200, 255, 0.95)"
            : slipAct === "sand"
            ? "rgba(110, 240, 220, 0.95)"
            : "rgba(255, 130, 120, 0.95)";
        ctx.lineWidth = 2;
        ctx.strokeRect(px + 2.5, py + 2.5, t - 5, t - 5);
        if (t >= 26) {
          ctx.fillStyle = "#ffffff";
          ctx.font = "700 10px monospace";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText("SLIP", px + t / 2, py + t / 2);
        }
      }
      return;
    }

    // Selected Sweep arc cells preview
    if (req.kind === "steps" && typeof ui?.draftSweepIdx === "number" && ui.draftSweepIdx >= 0) {
      const arc = req.fields?.sweep_arcs?.[ui.draftSweepIdx];
      if (arc?.cells?.length) {
        for (const [x, y] of arc.cells) {
          const px = this.offsetX + x * t;
          const py = this.offsetY + y * t;
          ctx.fillStyle = "rgba(232, 84, 84, 0.24)";
          ctx.fillRect(px + 2, py + 2, t - 4, t - 4);
          ctx.strokeStyle = "rgba(245, 195, 94, 0.95)";
          ctx.lineWidth = 2;
          ctx.strokeRect(px + 2.5, py + 2.5, t - 5, t - 5);
        }
      }
    }

    if (!req.fields?.moves) return;
    const moves = req.fields.moves;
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
        const meleeDive = req.kind === "react" ? req.fields?.melee_dive_bonus || 0 : 0;
        if (meleeDive > 0) {
          ctx.fillStyle = "#8bf3e3";
          ctx.font = "700 9px monospace";
          ctx.textAlign = "right";
          ctx.textBaseline = "top";
          ctx.fillText(`+${meleeDive}MD`, px + t - 3, py + 3);
        } else if (betterCover) {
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

    const drawReachHold = (holder, count, highlight) => {
      const p = this.visualPos.get(holder.id) || this._unitPos(holder);
      if (!p || count <= 0) return;
      const cells = snap.all_threats?.[holder.id] || [];
      if (cells.length) {
        ctx.save();
        const fill = highlight ? "rgba(245, 195, 94, 0.16)" : "rgba(245, 195, 94, 0.08)";
        const stroke = highlight ? "rgba(245, 195, 94, 0.72)" : "rgba(245, 195, 94, 0.38)";
        const t = this.tile;
        ctx.setLineDash([4, 3]);
        for (const [x, y] of cells) {
          const px = this.offsetX + x * t;
          const py = this.offsetY + y * t;
          ctx.fillStyle = fill;
          ctx.fillRect(px + 2, py + 2, t - 4, t - 4);
          ctx.strokeStyle = stroke;
          ctx.lineWidth = highlight ? 1.5 : 1;
          ctx.strokeRect(px + 2.5, py + 2.5, t - 5, t - 5);
        }
        ctx.setLineDash([]);
        ctx.restore();
      }
      const c = this._cellCenterPx(p.x, p.y);
      const rad = Math.max(18, this.tile * 0.48);
      ctx.save();
      ctx.beginPath();
      ctx.arc(c.x, c.y, rad, 0, Math.PI * 2);
      ctx.setLineDash([4, 3]);
      ctx.strokeStyle = highlight ? "#ffd570" : "rgba(245, 195, 94, 0.9)";
      ctx.lineWidth = highlight ? 2.6 : 2;
      ctx.stroke();
      ctx.setLineDash([]);

      // Prominent "R:N" amber badge at top of ring
      const pillTxt = `R:${count}`;
      ctx.font = "700 9.5px monospace";
      const pw = Math.max(24, ctx.measureText(pillTxt).width + 8);
      const ph = 14;
      const px = c.x - pw / 2;
      const py = c.y - rad - ph / 2;
      ctx.beginPath();
      ctx.roundRect(px, py, pw, ph, 6);
      ctx.fillStyle = "#2b2110";
      ctx.fill();
      ctx.strokeStyle = "#f5c35e";
      ctx.lineWidth = 1.4;
      ctx.stroke();
      ctx.fillStyle = "#ffe5a3";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(pillTxt, c.x, py + ph / 2 + 0.5);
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
      if ((u.reach_hold || 0) > 0) {
        const hi = this.hoverUnitId === u.id || ui.hoveredRosterUnit === u.id;
        drawReachHold(u, u.reach_hold, hi);
      }
    }

    // Draft holds preview during HoldRequest (including Hold the Line reach hold)
    const req = this._activeReq();
    if (req && req.kind === "holds") {
      const me = byId.get(req.who);
      if (me) {
        if ((ui.draftReachHold || 0) > 0) {
          drawReachHold(me, ui.draftReachHold, true);
        } else if (ui.draftHolds) {
          for (const [tid, n] of Object.entries(ui.draftHolds)) {
            if (n <= 0) continue;
            const target = byId.get(tid);
            if (target) drawArc(me, target, n, true);
          }
        }
      }
    } else if (req && req.kind === "off_turn" && (ui.draftDashReachHold || 0) > 0) {
      const me = byId.get(req.who);
      if (me) drawReachHold(me, ui.draftDashReachHold, true);
    }
  }

  _drawDirectedArc(ctx, fromPos, toPos, opts = {}) {
    const c1 = this._cellCenterPx(fromPos.x, fromPos.y);
    const c2 = this._cellCenterPx(toPos.x, toPos.y);
    const dx = c2.x - c1.x;
    const dy = c2.y - c1.y;
    const dist = Math.hypot(dx, dy);
    if (dist < 4) return;

    const r = Math.max(12, Math.min(24, this.tile * 0.34));
    const ux = dx / dist;
    const uy = dy / dist;
    const sx = c1.x + ux * Math.min(r * 0.85, dist * 0.3);
    const sy = c1.y + uy * Math.min(r * 0.85, dist * 0.3);
    const ex = c2.x - ux * Math.min(r + 5, dist * 0.35);
    const ey = c2.y - uy * Math.min(r + 5, dist * 0.35);

    const curve = opts.curve ?? 0;
    const nx = -uy;
    const ny = ux;
    const mx = (sx + ex) / 2 + nx * curve;
    const my = (sy + ey) / 2 + ny * curve;

    ctx.save();
    if (opts.alpha != null) ctx.globalAlpha = opts.alpha;
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    if (curve) ctx.quadraticCurveTo(mx, my, ex, ey);
    else ctx.lineTo(ex, ey);
    if (opts.dash) ctx.setLineDash(opts.dash);
    ctx.strokeStyle = opts.color || "#ff6b6b";
    ctx.lineWidth = opts.width || 2.4;
    ctx.lineCap = "round";
    ctx.stroke();
    ctx.setLineDash([]);

    // Directional arrowhead at target edge
    const tangX = curve ? ex - mx : ex - sx;
    const tangY = curve ? ey - my : ey - sy;
    const ang = Math.atan2(tangY, tangX);
    const headLen = opts.headLen || 9;
    ctx.beginPath();
    ctx.moveTo(ex, ey);
    ctx.lineTo(ex - headLen * Math.cos(ang - 0.44), ey - headLen * Math.sin(ang - 0.44));
    ctx.lineTo(ex - headLen * Math.cos(ang + 0.44), ey - headLen * Math.sin(ang + 0.44));
    ctx.closePath();
    ctx.fillStyle = opts.color || "#ff6b6b";
    ctx.fill();

    // Optional midpoint pill badge
    if (opts.label) {
      const bx = curve ? 0.25 * sx + 0.5 * mx + 0.25 * ex : (sx + ex) / 2;
      const by = curve ? 0.25 * sy + 0.5 * my + 0.25 * ey : (sy + ey) / 2;
      ctx.font = "700 10px monospace";
      const tw = ctx.measureText(opts.label).width + 10;
      const th = 16;
      ctx.fillStyle = opts.badgeBg || "rgba(14, 19, 28, 0.92)";
      ctx.strokeStyle = opts.color || "#ff6b6b";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.roundRect(bx - tw / 2, by - th / 2, tw, th, 6);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = opts.badgeText || "#fff4e6";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(opts.label, bx, by + 0.5);
    }
    ctx.restore();
  }

  _drawContextConnectors(ctx, snap, req, ui, now) {
    const units = snap.combatants || [];
    const byId = new Map(units.map((u) => [u.id, u]));
    const posOf = (id) => {
      const u = byId.get(id);
      return u ? this.visualPos.get(u.id) || this._unitPos(u) : null;
    };
    const pulse = 0.72 + 0.28 * Math.sin(now / 220);

    // Inspect pending decision (even when waiting on another player/AI, so everyone sees
    // who is attacking/shooting/provoking whom!).
    const pendingReq = req || snap.pending?.request || null;
    const cons = snap.pending?.consolidated_defense || null;
    const activeDefReq = cons?.blocks_request || pendingReq;

    if (activeDefReq) {
      const f = activeDefReq.fields || {};
      const ctxStr = (activeDefReq.context || []).join(" ").toLowerCase();
      const isOA = ctxStr.includes("opportunity") || ctxStr.includes("oa");

      if (activeDefReq.kind === "blocks") {
        const pFrom = posOf(f.attacker);
        const pTo = posOf(activeDefReq.who);
        if (pFrom && pTo) {
          const isRanged = Boolean(f.ranged);
          const col = isOA ? "#ff9b54" : isRanged ? "#ffd56b" : "#ff6b6b";
          const icon = isOA ? "⚡ OA" : isRanged ? "➶" : "⚔";
          this._drawDirectedArc(ctx, pFrom, pTo, {
            color: col,
            width: 3,
            dash: isOA ? [7, 4] : null,
            curve: 16,
            alpha: pulse,
            label: `${icon} ${f.damage}`,
            badgeBg: isRanged ? "rgba(38, 28, 12, 0.94)" : "rgba(42, 14, 18, 0.94)",
          });
        }
      } else if (activeDefReq.kind === "react") {
        // DiveRequest against incoming ranged shot
        const pFrom = posOf(f.shooter);
        const pTo = posOf(activeDefReq.who);
        if (pFrom && pTo) {
          this._drawDirectedArc(ctx, pFrom, pTo, {
            color: "#ffd56b",
            width: 2.8,
            dash: [7, 4],
            curve: 14,
            alpha: pulse,
            label: `➶ ${f.damage}`,
            badgeBg: "rgba(38, 28, 12, 0.94)",
          });
        }
      } else if (activeDefReq.kind === "react_draw") {
        const pFrom = posOf(f.attacker);
        const pTo = posOf(activeDefReq.who);
        if (pFrom && pTo) {
          const isRanged = Boolean(f.ranged);
          this._drawDirectedArc(ctx, pFrom, pTo, {
            color: isRanged ? "#ffd56b" : "#ff6b6b",
            width: 2.6,
            dash: [6, 4],
            curve: 14,
            alpha: pulse,
            label: isRanged ? `➶ ${f.damage}` : `⚔ ${f.damage}`,
          });
        }
      } else if (activeDefReq.kind === "avoid") {
        // Opportunity attack avoidance: draw lines from EVERY threatening enemy -> mover!
        const pTo = posOf(activeDefReq.who);
        const enemies = f.enemies || [];
        const extras = f.extras || [];
        const basePrice = f.price ?? 1;
        const draftPaid = new Set(ui?.draftAvoid || []);
        if (pTo) {
          enemies.forEach((eid, idx) => {
            const pFrom = posOf(eid);
            if (!pFrom) return;
            const paid = draftPaid.has(eid);
            const holdExtra = extras[idx] || 0;
            const totalCost = basePrice + holdExtra;
            const side = idx % 2 === 0 ? 18 : -18;
            this._drawDirectedArc(ctx, pFrom, pTo, {
              color: paid ? "#38d9c0" : "#ff8547",
              width: paid ? 2.2 : 2.8,
              dash: [6, 4],
              curve: side,
              alpha: paid ? 0.85 : pulse,
              label: paid ? `PAID ${totalCost} ✓` : `⚠ OA · Pay ${totalCost}`,
              badgeBg: paid ? "rgba(12, 36, 34, 0.94)" : "rgba(46, 20, 10, 0.95)",
              badgeText: paid ? "#8bf3e3" : "#ffd8b8",
            });
          });
        }
      } else if (activeDefReq.kind === "take_oa") {
        const pFrom = posOf(activeDefReq.who);
        const pTo = posOf(f.target);
        if (pFrom && pTo) {
          this._drawDirectedArc(ctx, pFrom, pTo, {
            color: "#ff9b54",
            width: 3,
            dash: [6, 4],
            curve: 16,
            alpha: pulse,
            label: "⚡ OA?",
            badgeBg: "rgba(46, 22, 10, 0.94)",
          });
        }
      } else if (activeDefReq.kind === "commit") {
        const pFrom = posOf(activeDefReq.who);
        const pTo = posOf(f.target);
        if (pFrom && pTo) {
          this._drawDirectedArc(ctx, pFrom, pTo, {
            color: "#ff6b6b",
            width: 2.8,
            curve: 14,
            alpha: 0.9,
            label: "⚔ ATK",
            badgeBg: "rgba(42, 14, 18, 0.92)",
          });
        }
      } else if (activeDefReq.kind === "aim") {
        const pFrom = posOf(activeDefReq.who);
        const pTo = posOf(f.target);
        if (pFrom && pTo) {
          this._drawDirectedArc(ctx, pFrom, pTo, {
            color: "#ffd56b",
            width: 2.6,
            dash: [7, 4],
            curve: 12,
            alpha: 0.9,
            label: f.thrown ? "➶ THROW" : "➶ AIM",
            badgeBg: "rgba(38, 28, 12, 0.92)",
          });
        }
      }
    }

    // Hover target previews during TurnCommand / OffTurnMove
    if (!req || !this.hoverUnitId) return;
    const f = req.fields || {};
    const pFrom = posOf(req.who);
    const pTo = posOf(this.hoverUnitId);
    if (!pFrom || !pTo) return;
    if ((f.targets || []).includes(this.hoverUnitId) && req.kind !== "holds") {
      this._drawDirectedArc(ctx, pFrom, pTo, {
        color: "#ff6b6b",
        width: 2.4,
        curve: 12,
        alpha: 0.88,
        label: "⚔",
        badgeBg: "rgba(42, 14, 18, 0.9)",
      });
    } else if ((f.shots || []).includes(this.hoverUnitId)) {
      const sp = req.hints?.shot_previews?.[this.hoverUnitId];
      this._drawDirectedArc(ctx, pFrom, pTo, {
        color: "#ffd56b",
        width: 2.2,
        dash: [6, 4],
        alpha: 0.88,
        label: sp?.is_thrown ? "➶ THROW" : "➶",
        badgeBg: "rgba(38, 28, 12, 0.9)",
      });
    } else if ((f.help_targets || []).includes(this.hoverUnitId)) {
      this._drawDirectedArc(ctx, pFrom, pTo, {
        color: "#5ad47b",
        width: 2.2,
        dash: [5, 4],
        curve: 12,
        alpha: 0.9,
        label: "+ HELP",
        badgeBg: "rgba(14, 38, 24, 0.92)",
      });
    }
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
    const ownership = analyzeUnitOwnership(snap, ui?.playerId ?? null);
    // Draw downed bodies first so active creatures standing on them render on top (v0.12.3).
    const sorted = [...units].sort((a, b) => (a.status === "active" ? 1 : -1));
    const r = Math.max(12, Math.min(24, this.tile * 0.34));

    for (const u of sorted) {
      if (u.status === "fled") continue;
      const vp = this.visualPos.get(u.id) || this._unitPos(u);
      const c = this._cellCenterPx(vp.x, vp.y);
      const col = teamColor(u.team, teams);
      const own = ownership.byId.get(u.id);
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

      // Main token body (tinted subtly so your units feel distinct from other-controlled allies)
      ctx.beginPath();
      ctx.arc(c.x, c.y, r, 0, Math.PI * 2);
      ctx.fillStyle = active
        ? own?.kind === "mine"
          ? "#172a38"
          : own?.isOtherAlly
          ? "#141a26"
          : "#16202e"
        : u.dying
        ? "#261419"
        : "#181d22";
      ctx.fill();
      ctx.strokeStyle = active
        ? col
        : u.status === "dead"
        ? "#6b3838"
        : u.dying
        ? "#e85454"
        : "#5cb8a8";
      ctx.lineWidth = u.shield ? 3.5 : 2.2;
      ctx.stroke();

      // Inner ownership ring inside team-colored rim: solid teal for YOUR characters vs
      // dashed lavender/slate for allied characters controlled by another player or AI.
      if (active && r >= 11 && own) {
        const ir = r - (r >= 14 ? 3.2 : 2.6);
        if (own.kind === "mine") {
          ctx.beginPath();
          ctx.arc(c.x, c.y, ir, 0, Math.PI * 2);
          ctx.strokeStyle = "rgba(88, 240, 212, 0.78)";
          ctx.lineWidth = 1.4;
          ctx.stroke();
        } else if (own.isAllyTeam && own.kind === "other_human") {
          ctx.beginPath();
          ctx.arc(c.x, c.y, ir, 0, Math.PI * 2);
          ctx.setLineDash([3, 2.5]);
          ctx.strokeStyle = "rgba(182, 156, 255, 0.88)";
          ctx.lineWidth = 1.5;
          ctx.stroke();
          ctx.setLineDash([]);
        } else if (own.isAllyTeam && own.kind === "ai") {
          ctx.beginPath();
          ctx.arc(c.x, c.y, ir, 0, Math.PI * 2);
          ctx.setLineDash([2.5, 2.5]);
          ctx.strokeStyle = "rgba(155, 173, 196, 0.68)";
          ctx.lineWidth = 1.3;
          ctx.stroke();
          ctx.setLineDash([]);
        } else if (own.isAllyTeam && own.kind === "shared") {
          ctx.beginPath();
          ctx.arc(c.x, c.y, ir, 0, Math.PI * 2);
          ctx.setLineDash([2, 2]);
          ctx.strokeStyle = "rgba(114, 215, 245, 0.7)";
          ctx.lineWidth = 1.3;
          ctx.stroke();
          ctx.setLineDash([]);
        }
      }

      // Downed Dying vs Stabilized ring
      if (!active && u.status === "incapacitated") {
        ctx.beginPath();
        ctx.arc(c.x, c.y, r + 3.5, 0, Math.PI * 2);
        if (u.dying) {
          const p = 0.5 + 0.5 * Math.sin(now / 260);
          ctx.strokeStyle = `rgba(232, 84, 84, ${0.45 + 0.5 * p})`;
          ctx.lineWidth = 2.2;
          ctx.stroke();
        } else {
          ctx.strokeStyle = "rgba(92, 184, 168, 0.72)";
          ctx.lineWidth = 1.6;
          ctx.setLineDash([3, 3]);
          ctx.stroke();
          ctx.setLineDash([]);
        }
      }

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

      // Prone, active Dying/Stabilized (Last Stand/Unbroken), or Downed badge at top-left
      if (
        this.tile >= 24 &&
        ((active && (u.prone || u.dying || u.stabilized)) || u.status === "incapacitated")
      ) {
        const px = c.x - r * 0.72;
        const py = c.y - r * 0.72;
        const badgeText = u.dying
          ? "DYN"
          : active && u.prone
          ? "PRN"
          : u.hp < 0
          ? "STB"
          : "INC";
        const badgeFill = u.dying ? "#c0392b" : active && u.prone ? "#c77d1a" : "#2c7a7b";
        ctx.fillStyle = badgeFill;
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
        ctx.fillText(badgeText, px, py + 0.5);
      }

      // Off-Balance condition badge at bottom-right shoulder (non-hold OAs disabled)
      if (active && u.off_balance && this.tile >= 24) {
        const bx = c.x + r * 0.72;
        const by = c.y + r * 0.72;
        ctx.fillStyle = "#c85232";
        ctx.strokeStyle = "#0c1016";
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.roundRect(bx - 13, by - 7, 26, 14, 5);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#fff1e6";
        ctx.font = "700 8px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("O-B", bx, by + 0.5);
      }

      // Skip-recovery badge at bottom-left shoulder (Second Wind used; next recovery skipped)
      if (active && u.skip_next_recovery && this.tile >= 24) {
        const sx = c.x - r * 0.78;
        const sy = c.y + r * 0.62;
        ctx.fillStyle = "#6c48a8";
        ctx.strokeStyle = "#0c1016";
        ctx.lineWidth = 1.3;
        ctx.beginPath();
        ctx.roundRect(sx - 15, sy - 6.5, 30, 13, 5);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#efe0ff";
        ctx.font = "700 7.5px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("⏭REC", sx, sy + 0.5);
      }

      // Ownership pip at bottom-right shoulder when allies have mixed control or multiplayer
      if (active && own?.showCanvasOwnerPip && this.tile >= 18) {
        const compact = this.tile < 24;
        const ox = c.x + r * 0.74;
        const oy = c.y + r * 0.64;
        const pipTxt = own.ownerInitials;
        const pw = compact
          ? pipTxt.length >= 3
            ? 20
            : pipTxt.length === 2
            ? 16
            : 12
          : pipTxt.length >= 3
          ? 23
          : pipTxt.length === 2
          ? 19
          : 14;
        const ph = compact ? 11 : 13;
        const bg =
          own.kind === "mine"
            ? "#134e4a"
            : own.kind === "other_human"
            ? "#3b2c66"
            : own.kind === "shared"
            ? "#16465c"
            : "#2a3444";
        const border =
          own.kind === "mine"
            ? "#4de8ce"
            : own.kind === "other_human"
            ? "#b79cff"
            : own.kind === "shared"
            ? "#6ed7f5"
            : "#8fa2ba";
        const fg =
          own.kind === "mine"
            ? "#b8fff3"
            : own.kind === "other_human"
            ? "#efe8ff"
            : own.kind === "shared"
            ? "#d8f5ff"
            : "#d2deec";
        ctx.fillStyle = bg;
        ctx.strokeStyle = border;
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.roundRect(ox - pw / 2, oy - ph / 2, pw, ph, compact ? 4 : 5);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = fg;
        ctx.font = compact ? "700 7px monospace" : "700 8px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(pipTxt, ox, oy + 0.5);
      }

      // Miniature HP + 3-state Stamina bars directly below active or incapacitated tokens
      if ((active || u.status === "incapacitated") && this.tile >= 16) {
        const barH = this.tile >= 24 ? 4 : 3;
        const bw = Math.max(22, this.tile * 0.84);
        const bx = c.x - bw / 2;
        const by = c.y + r + 3;
        const hpLoss = preview && preview.who === u.id ? preview.hpLoss || 0 : 0;
        const stamSpend = preview && preview.who === u.id ? preview.stamCost || 0 : 0;
        const heldSpend = preview && preview.who === u.id ? preview.heldCost || 0 : 0;
        const pulse = 0.68 + 0.32 * Math.sin(now / 180);

        // HP bar with hover injury preview; below 0 HP climbs back up toward -Max HP (death)
        const hpMax = Math.max(1, u.hp_max);
        if (u.hp <= 0) {
          const deathAbs = Math.max(1, Math.abs(u.hp_death ?? -hpMax));
          const negNow = Math.max(0, -u.hp);
          const negW = bw * Math.max(0, Math.min(1, negNow / deathAbs));
          const negLossW =
            hpLoss > 0 ? bw * Math.max(0, Math.min(1 - negNow / deathAbs, hpLoss / deathAbs)) : 0;
          ctx.fillStyle = "rgba(44, 10, 20, 0.9)";
          ctx.fillRect(bx, by, bw, barH);
          if (negW > 0) {
            ctx.fillStyle = u.dying
              ? `rgba(232, 42, 108, ${0.72 + 0.28 * pulse})`
              : "#c9854a";
            ctx.fillRect(bx, by, negW, barH);
          }
          if (negLossW > 0) {
            ctx.fillStyle = `rgba(255, 185, 66, ${pulse})`;
            ctx.fillRect(bx + negW, by, negLossW, barH);
          }
          ctx.strokeStyle =
            hpLoss > 0
              ? `rgba(255, 185, 66, ${0.68 + 0.32 * pulse})`
              : u.dying
              ? "rgba(255, 82, 130, 0.7)"
              : "rgba(201, 133, 74, 0.55)";
          ctx.lineWidth = hpLoss > 0 ? 1.2 : 0.8;
          ctx.strokeRect(bx - (hpLoss > 0 ? 0.5 : 0), by - (hpLoss > 0 ? 0.5 : 0), bw + (hpLoss > 0 ? 1 : 0), barH + (hpLoss > 0 ? 1 : 0));
        } else {
          ctx.fillStyle = "rgba(0,0,0,0.8)";
          ctx.fillRect(bx, by, bw, barH);
          const hpRem = Math.max(0, u.hp - hpLoss);
          const hpRemW = bw * Math.max(0, Math.min(1, hpRem / hpMax));
          const hpLossW = bw * Math.max(0, Math.min(1 - hpRem / hpMax, Math.min(Math.max(0, u.hp), hpLoss) / hpMax));
          ctx.fillStyle = "#e85454";
          ctx.fillRect(bx, by, hpRemW, barH);
          if (hpLossW > 0) {
            ctx.fillStyle = `rgba(255, 185, 66, ${pulse})`;
            ctx.fillRect(bx + hpRemW, by, hpLossW, barH);
            ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
            ctx.fillRect(bx + hpRemW, by, 1, barH);
          }
          if (hpLoss > 0) {
            ctx.strokeStyle = `rgba(255, 185, 66, ${0.68 + 0.32 * pulse})`;
            ctx.lineWidth = 1.2;
            ctx.strokeRect(bx - 0.5, by - 0.5, bw + 1, barH + 1);
          }
        }

        // Stamina bar scaled to full-HP max stamina, with spend preview & injured-cap zone.
        // Active Last Stand / Unbroken combatants at <= 0 HP still show their remaining Max Stamina.
        const sy = by + barH + 1;
        ctx.fillStyle = "rgba(0,0,0,0.8)";
        ctx.fillRect(bx, sy, bw, barH);
        const sFull = Math.max(1, u.stamina_max_full || u.stamina_max);
        const sCurMax = Math.max(0, Math.min(sFull, u.stamina_max));
        const downByHp = !active || sCurMax <= 0;
        if (downByHp) {
          ctx.fillStyle = "#7a1f2b";
          ctx.fillRect(bx, sy, bw, barH);
          ctx.fillStyle = "rgba(255, 110, 110, 0.72)";
          ctx.fillRect(bx, sy, 1, barH);
        } else {
          const sustainTotal =
            u.sustain_total || (u.sustained || []).reduce((a, s) => a + (s.sustain_cost || 0), 0);
          const heldTotal =
            Object.values(u.holds || {}).reduce((a, b) => a + b, 0) +
            (u.reach_hold || 0) +
            sustainTotal;
          const retTotal = u.returning || 0;
          const readyRem = Math.max(0, u.stamina - stamSpend);
          const spendShown = Math.min(Math.max(0, u.stamina), stamSpend);
          const heldRem = Math.max(0, heldTotal - heldSpend);
          const heldSpendShown = Math.min(Math.max(0, heldTotal), heldSpend);
          const wReady = bw * Math.max(0, Math.min(1, readyRem / sFull));
          const wSpend = bw * Math.max(0, Math.min(1 - readyRem / sFull, spendShown / sFull));
          const wHeldRem = bw * Math.max(0, Math.min(1 - (readyRem + spendShown) / sFull, heldRem / sFull));
          const wHeldSpend =
            bw * Math.max(0, Math.min(1 - (readyRem + spendShown + heldRem) / sFull, heldSpendShown / sFull));
          const wRet = bw * Math.max(0, Math.min(1 - (readyRem + spendShown + heldTotal) / sFull, retTotal / sFull));

          ctx.fillStyle = "#38d9c0";
          ctx.fillRect(bx, sy, wReady, barH);
          if (wSpend > 0) {
            ctx.fillStyle = `rgba(255, 177, 66, ${pulse})`;
            ctx.fillRect(bx + wReady, sy, wSpend, barH);
            ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
            ctx.fillRect(bx + wReady, sy, 1, barH);
          }
          if (wHeldRem > 0) {
            ctx.fillStyle = "#f0b443";
            ctx.fillRect(bx + wReady + wSpend, sy, wHeldRem, barH);
          }
          if (wHeldSpend > 0) {
            ctx.fillStyle = `rgba(255, 107, 107, ${pulse})`;
            ctx.fillRect(bx + wReady + wSpend + wHeldRem, sy, wHeldSpend, barH);
            ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
            ctx.fillRect(bx + wReady + wSpend + wHeldRem, sy, 1, barH);
          }
          if (wRet > 0) {
            ctx.fillStyle = "#9580e8";
            ctx.fillRect(bx + wReady + wSpend + wHeldRem + wHeldSpend, sy, wRet, barH);
          }

          // Injured lost max-stamina capacity at the right end of the bar
          const lostCap = Math.max(0, sFull - sCurMax);
          if (lostCap > 0) {
            const wLost = bw * (lostCap / sFull);
            ctx.fillStyle = "#6c1f29";
            ctx.fillRect(bx + bw - wLost, sy, wLost, barH);
            ctx.fillStyle = "rgba(255, 110, 110, 0.7)";
            ctx.fillRect(bx + bw - wLost, sy, 1, barH);
          }

          if (stamSpend > 0 || heldSpend > 0) {
            ctx.strokeStyle = `rgba(255, 177, 66, ${0.68 + 0.32 * pulse})`;
            ctx.lineWidth = 1.2;
            ctx.strokeRect(bx - 0.5, sy - 0.5, bw + 1, barH + 1);
          }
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
      if (ef.kind === "slash" || ef.kind === "shot" || ef.kind === "oa" || ef.kind === "help") {
        const color =
          ef.kind === "shot"
            ? "#ffd56b"
            : ef.kind === "oa"
            ? "#ff9b54"
            : ef.kind === "help"
            ? "#5ad47b"
            : "#ff6b6b";
        this._drawDirectedArc(ctx, ef.from, ef.to, {
          color,
          width: ef.kind === "shot" ? 2.6 : 3.4,
          dash: ef.kind === "oa" || ef.kind === "help" ? [6, 4] : null,
          curve: ef.kind === "shot" ? 0 : 14,
          alpha: Math.max(0, 1 - p * p),
          label: ef.label || null,
        });
      } else if (ef.kind === "float") {
        const c = this._cellCenterPx(ef.pos.x, ef.pos.y);
        const fy = c.y - 24 - p * 30;
        ctx.globalAlpha = Math.max(0, 1 - p * p);
        ctx.font = "700 12px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        const tw = ctx.measureText(ef.text).width + 10;
        ctx.fillStyle = "rgba(9, 13, 20, 0.82)";
        ctx.beginPath();
        ctx.roundRect(c.x - tw / 2, fy - 9, tw, 18, 5);
        ctx.fill();
        ctx.fillStyle = ef.color;
        ctx.fillText(ef.text, c.x, fy + 0.5);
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
