// HUD rendering: top bar, roster/seat controls, objectives, combat log, and contextual
// command deck covering all 11 engine decision kinds + consolidated defense & dash menus.

const TEAM_COLORS = ["#38b6ff", "#ef6461", "#5ad47b", "#e5a93c"];

const ABILITY_NOTES = {
  second_wind: "recover now (0s, +1 esc), skip next turn's recovery",
  quick_throw: "free weapon draw after throwing",
  poised_guard: "hold stamina for prepaid perfect blocks",
  poised_guard_1: "1 prepaid perfect block from held stamina",
  poised_guard_2: "2 prepaid perfect blocks from held stamina",
  poised_guard_3: "3 prepaid perfect blocks from held stamina (Trained Guard)",
  press_the_wound: "recover stamina on melee wound",
  cornered: "+1 free final step vs holder (+1 esc)",
  duelist: "+1 movement & once/turn 1-sq footwork after melee attack",
  off_balance: "grazing melee blocks disable target's non-hold OAs until next turn ends",
  slip_away: "dash out of melee reach before blocking for +1 MD",
  clean_escape: "+2 MD on Slip Away; +2 RD on ranged dives",
  trained_guard: "Poised Guard & Deflect Missiles buy up to 3 blocks",
  heavy_impact: "Piercing 1 on heavy melee (3+ steps; 2+ at STR 3; 1+ & OAs at STR 5)",
  lock_down: "held movement OA >=1 HP stops mover (ends free move or 1 dash)",
  shield_wall: "hold stam on allies; spend held stam for 1–2 Step-4 shield blocks",
  shield_wall_1: "1 Step-4 shield block for ally at your Defense",
  shield_wall_2: "2 Step-4 shield blocks for ally at your Defense",
  bind_the_blade: "spend 1 held stam on melee attacker for +1 MD",
  measured_tempo: "first Duelist melee step on turn doesn't escalate",
  sand_in_the_eyes: "base-1 action on adjacent foe: +1 escalation (free hand, 1/round)",
  hit_and_run: "free dash-distance slip before/after/split around any Opportunist action",
  pinpoint_aim: "up to 1 aim die per targeted ranged attack can also crit (d6 table)",
  merciless: "follow-up OA after melee HP damage (immediately ends turn)",
  circle_the_guard: "circling a foe waives escalation on first melee step vs it",
  swift_step: "+1 dash square on turn, in dash phases, and on dives",
  fluid_reserve: "dash phase: spend 1 held stam on enemy to shift remaining hold to visible foes",
  disrupting_strike: "melee HP damage adds +1 escalation to target",
  closing_charge: "first on-turn dash ending in melee reach doesn't escalate",
  interpose: "lend shield bonus to adjacent ally",
  intercept: "dash adjacent to ally and Interpose",
  stand_your_ground: "spend 2 stam/sq to resist Forced Movement",
  drive_through: "step freely into shoved target's square",
  heavy_swing: "+1 stam/step, ignore 2 armor",
  tactical_withdrawal: "step back out of reach before blocking",
  riposte: "counter-attack after stopping with perfect blocks",
  fighter_core: "extra recovery",
  rogue_core: "act between turns",
  barbarian_core: "refund largest step",
  monk_core: "no perfect-block escalation",
  wizard_core: "INT casting STAT; 2 free Tier-1 spell categories",
  cleric_core: "WIL casting STAT; 2 free Tier-1 spell categories",
  war_caster: "cast 1H spells with weapons in hand (2H at FIN 3)",
  armored_casting: "reduce armor spellcasting tax by 1 per action",
  frontline_casting: "reduce armor spellcasting tax by 1 per action (stacks)",
  evocation_specialist: "Keystone: +INT RD & crit immunity vs your AoE spells for chosen creatures",
  abjuration_specialist: "Keystone: Elastic Arcane Ward — drain held Sustain pips for 2+even INT blocks within INT sq",
  conjuration_specialist: "Keystone: cast Conjuration spells during dash phases (2 + INT cap; req. T1 Conjuration)",
  enchantment_specialist: "Keystone: Phantasmal Echo (+2 stam at INT 1+ to echo single-target Enchantment within INT sq)",
  abjuration_ward: "drain held Sustain pips to reduce incoming damage by 2 + even INT per block",
  phase_steps: "Conjuration T1: Flicker (1 act, 2 base, teleport up to 2 sq)",
  conjured_terrain: "Conjuration T1: Stone Pillar (1 act, 3 base, Sustain 3, 12 HP / Armor 2)",
  dimensional_step: "Conjuration T2: Misty Step (1 act, 4 base, teleport up to 4 sq, +0 esc once/turn)",
  reactive_wards: "Abjuration T1: Arcane Shield (Step-4 reaction, +2 MD/RD, Self)",
  sustained_wards: "Abjuration T1: Mage Ward (1 act, 1 base, Sustain 3, Armor >= 1, Self)",
  phantasms: "Enchantment T1: Rebuke (1 act, 2 base, Mental 1/2-3/4+)",
  bindings: "Enchantment T2: Bind Person (2 act, 3 base/act, Sustain 3, progressive Bind 1-12)",
  iron_mind: "+1 Mental Armor (WIL 3)",
  clear_mind: "+1 Mental Armor (INT 3)",
  guarded_mind: "+1 Mental Armor (CUN 3)",
  arcane_shield: "+2 MD/RD vs this attack",
  spellbreak: "+2 Def to all targets (Range 6)",
  last_stand: "stay active down to −WIL + 1 HP (if Max Stamina > 0)",
  unbroken: "stay active down to −WIL + 1 HP (if Max Stamina > 0)",
  fall_incapacitated: "voluntarily fall incapacitated now (0s, not an action)",
};

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function teamColor(team, teams) {
  const idx = Math.max(0, teams.indexOf(team));
  return TEAM_COLORS[idx % TEAM_COLORS.length];
}

function aiLabel(spec, aiPresets) {
  if (typeof spec === "string") return spec;
  const match = (aiPresets || []).find((p) => JSON.stringify(p.spec) === JSON.stringify(spec));
  if (match) return match.label;
  if (spec?.kind === "npc") return `NPC (${spec.profile || "default"})`;
  if (spec?.kind === "tactical") return `Tactical (${spec.commit || "default"})`;
  return "AI";
}

function fmtDmg(d) {
  if (!d) return "";
  const crit = d.crit_pct ? ` · ${d.crit_pct}% crit` : "";
  return `avg ${d.avg} (${d.min}–${d.max})${crit}`;
}

function abilLabel(name) {
  return name.replace(/_/g, " ");
}

function formatPlayerLabel(pid, players) {
  const raw = players?.[pid] || pid || "Player";
  const dupes = Object.entries(players || {}).filter(([, n]) => n === raw).length;
  if (dupes > 1 && pid) {
    return `${raw} (#${String(pid).slice(-4)})`;
  }
  return raw;
}

function playerInitials(name) {
  const clean = String(name || "P").trim();
  const words = clean.split(/[\s_-]+/).filter(Boolean);
  if (words.length >= 2) return (words[0][0] + words[1][0]).toUpperCase();
  return clean.slice(0, 2).toUpperCase() || "P";
}

/**
 * Classify how each combatant is controlled relative to `playerId` so HUD cards,
 * initiative pills, canvas tokens, and hover tooltips consistently distinguish
 * allied characters controlled by you vs. allied characters controlled by others.
 */
export function analyzeUnitOwnership(snap, playerId) {
  const units = snap?.combatants || [];
  const seats = snap?.room?.seats || {};
  const players = snap?.room?.players || {};
  const playerCount = Object.keys(players).length;

  const strictTeams = new Set();
  const sharedTeams = new Set();
  for (const u of units) {
    const s = seats[u.id] || { controller: "ai" };
    if (s.controller === "human" && playerId && s.player_id === playerId) {
      strictTeams.add(u.team);
    } else if (s.controller === "human" && s.player_id === null) {
      sharedTeams.add(u.team);
    }
  }
  const myTeams = strictTeams.size > 0 ? strictTeams : sharedTeams;

  // Per-team mix detection: true if an allied team has both your units and other-controlled units.
  const mixedTeams = new Set();
  for (const team of myTeams) {
    let hasMine = false;
    let hasOther = false;
    for (const u of units) {
      if (u.team !== team) continue;
      const s = seats[u.id] || { controller: "ai" };
      if (s.controller === "human" && playerId && s.player_id === playerId) {
        hasMine = true;
      } else {
        hasOther = true;
      }
    }
    if (hasMine && hasOther) mixedTeams.add(team);
  }

  const byId = new Map();
  for (const u of units) {
    const s = seats[u.id] || { controller: "ai" };
    let kind = "ai";
    let ownerName = "AI";
    if (s.controller === "human") {
      if (playerId && s.player_id === playerId) {
        kind = "mine";
        ownerName = "You";
      } else if (s.player_id === null) {
        kind = "shared";
        ownerName = "Shared";
      } else {
        kind = "other_human";
        ownerName = formatPlayerLabel(s.player_id, players);
      }
    }
    const isAllyTeam = myTeams.has(u.team);
    const isOtherAlly = isAllyTeam && (kind === "other_human" || kind === "ai");
    const isSharedAlly = isAllyTeam && kind === "shared";
    const teamIsMixed = mixedTeams.has(u.team);
    const showCanvasOwnerPip =
      (isAllyTeam && (teamIsMixed || playerCount > 1)) ||
      (!isAllyTeam && kind === "other_human");
    const controlLabel =
      kind === "mine"
        ? "Controlled by You"
        : isAllyTeam && kind === "other_human"
        ? `Ally · Controlled by ${ownerName}`
        : isAllyTeam && kind === "ai"
        ? "Ally · Controlled by AI"
        : isAllyTeam && kind === "shared"
        ? "Ally · Shared (Anyone)"
        : kind === "other_human"
        ? `Controlled by ${ownerName}`
        : "Controlled by AI";

    byId.set(u.id, {
      kind,
      isAllyTeam,
      isOtherAlly,
      isSharedAlly,
      teamIsMixed,
      showCanvasOwnerPip,
      ownerName,
      ownerInitials: kind === "other_human" ? playerInitials(ownerName) : kind === "ai" ? "AI" : kind === "shared" ? "ALL" : "★",
      controlLabel,
    });
  }

  return { byId, myTeams, mixedTeams, playerCount };
}

export function renderTopBar(snap, ui, els, onHoverUnit = null, playerId = null) {
  const r = snap.room;
  els.roomTitle.textContent = r.title;
  els.roomBadges.innerHTML = [
    `<span class="badge">${esc(r.ruleset)}</span>`,
    `<span class="badge">R${snap.round}</span>`,
    `<span class="badge">#${esc(r.room_id)}</span>`,
  ].join("");

  const unitsById = new Map((snap.combatants || []).map((u) => [u.id, u]));
  const teams = [...new Set((snap.combatants || []).map((u) => u.team))];
  const ownership = analyzeUnitOwnership(snap, playerId ?? ui?.playerId ?? null);
  const dp = snap.pending?.dash_phase || null;
  const pendingWho = dp
    ? dp.active_who || null
    : snap.pending?.request?.who || snap.pending?.who || null;
  const order = snap.order?.length ? snap.order : (snap.combatants || []).map((u) => u.id);

  els.initiativeStrip.innerHTML = order
    .map((id) => {
      const u = unitsById.get(id);
      if (!u) return "";
      const own = ownership.byId.get(id);
      const isTurn = snap.turn_of === id && r.phase === "active";
      const isNext = !snap.turn_of && snap.next_turn_of === id && r.phase === "active";
      const isPriority = pendingWho === id && r.phase === "active";
      const isDashClaimed =
        Boolean(dp) &&
        (dp.all_units || []).some(
          (x) => x.id === id && (x.status === "claimed" || x.status === "ai_claim")
        );
      const cls = [
        "init-pill",
        own?.kind === "mine" ? "is-mine" : "",
        own?.isOtherAlly ? "is-ally-other" : "",
        isTurn ? "is-turn" : "",
        isNext ? "is-next" : "",
        isPriority ? "is-priority" : "",
        isDashClaimed ? "is-claimed" : "",
        u.status !== "active" ? "is-down" : "",
      ]
        .filter(Boolean)
        .join(" ");
      const col = teamColor(u.team, teams);
      const prefix = isTurn
        ? `<span class="init-flag init-flag-turn" title="Current active turn">▶</span>`
        : isNext
        ? `<span class="init-flag init-flag-next" title="Next turn after dash phase">NEXT</span>`
        : "";
      const ownMark = own?.showCanvasOwnerPip
        ? own.kind === "mine"
          ? `<span class="init-own init-own-mine" title="Controlled by You">★</span>`
          : own.kind === "other_human"
          ? `<span class="init-own init-own-other" title="${esc(own.controlLabel)}">${esc(own.ownerInitials)}</span>`
          : own.kind === "ai" && own.isAllyTeam
          ? `<span class="init-own init-own-ai" title="Ally controlled by AI">AI</span>`
          : own.kind === "shared" && own.isAllyTeam
          ? `<span class="init-own init-own-shared" title="Shared ally">◎</span>`
          : ""
        : "";
      const suffix =
        isPriority && !isTurn
          ? `<span class="init-flag init-flag-pri" title="Currently deciding">⚡</span>`
          : isDashClaimed
          ? `<span class="init-flag init-flag-pri" title="Wants to act in dash phase">✋</span>`
          : "";
      const statusIcons = [];
      const statusTitles = [];
      if (u.status === "dead") {
        statusIcons.push(`<span class="init-status" title="Dead">✕</span>`);
        statusTitles.push("DEAD");
      } else if (u.dying) {
        statusIcons.push(`<span class="init-status" title="Dying">⚠</span>`);
        statusTitles.push("DYING");
      } else if (u.status === "incapacitated") {
        statusIcons.push(`<span class="init-status" title="${u.hp < 0 ? "Downed (Stabilized)" : "Downed (0 HP)"}">✚</span>`);
        statusTitles.push(u.hp < 0 ? "DOWN (STABILIZED)" : "DOWN (0 HP)");
      }
      if (u.status === "active" && u.prone) {
        statusIcons.push(`<span class="init-status" title="Prone">⬇</span>`);
        statusTitles.push("PRONE");
      }
      if (u.status === "active" && u.skip_next_recovery) {
        statusIcons.push(`<span class="init-status" title="Skipping next recovery (Second Wind)">⏭</span>`);
        statusTitles.push("SKIP RECOVERY");
      }
      const roleNote = isTurn
        ? " · ACTIVE TURN"
        : isNext
        ? " · UP NEXT"
        : isPriority
        ? " · DECIDING"
        : "";
      const stNote = statusTitles.length ? ` · ${statusTitles.join(", ")}` : "";
      const ctrlNote = own ? ` · ${own.controlLabel}` : "";
      return `<span class="${cls}" data-unit="${esc(id)}" title="${esc(u.id)} (HP ${u.hp}, Stam ${u.stamina})${stNote}${roleNote}${ctrlNote}">
        ${prefix}<span class="init-dot" style="background:${col}"></span>${ownMark}${esc(u.id)}${statusIcons.join("")}${suffix}
      </span>`;
    })
    .join("");

  if (onHoverUnit) {
    els.initiativeStrip.querySelectorAll("[data-unit]").forEach((el) => {
      const id = el.dataset.unit;
      el.addEventListener("mouseenter", () => onHoverUnit(id));
      el.addEventListener("mouseleave", () => onHoverUnit(null));
    });
  }

  const ctx = snap.pending?.request?.context || snap.pending?.context || [];
  if (r.phase === "lobby") {
    els.contextBreadcrumb.textContent = `Lobby · Seed ${r.seed} · Stamina: ${r.stamina_visibility}`;
  } else if (r.phase === "over" && snap.result) {
    els.contextBreadcrumb.textContent = `Match Over · Winner: ${snap.result.winner || "Draw"} (${snap.result.reason})`;
  } else if (dp && snap.next_turn_of) {
    els.contextBreadcrumb.textContent = `Dash Phase · before ${snap.next_turn_of}'s turn`;
  } else if (ctx.length) {
    els.contextBreadcrumb.textContent = ctx.join(" › ");
  } else {
    els.contextBreadcrumb.textContent = `Round ${snap.round}`;
  }

  els.modeToggleBtn.textContent = ui.mode === "tabletop" ? "Assists: Minimal" : "Assists: Full";
  els.modeToggleBtn.classList.toggle("btn-active", ui.mode === "tabletop");
  els.threatsToggleBtn.classList.toggle("btn-active", ui.showThreats || ui.altHeld);
  if (els.coverToggleBtn) {
    els.coverToggleBtn.classList.toggle("btn-active", Boolean(ui.showCover));
  }
  els.undoBtn.disabled = !r.can_undo;
}

export function renderRoster(snap, ui, catalog, playerId, els, handlers) {
  const objs = snap.objectives || [];
  if (objs.length) {
    els.objectivesPanel.classList.remove("hidden");
    els.objectivesPanel.innerHTML = objs
      .map((o) => {
        const desc =
          o.kind === "hold"
            ? `${o.control} · ${o.score} (${o.progress}/${o.rounds || 1}, streak ${o.streak}) by R${o.deadline}`
            : `${o.progress}/${o.count} ${o.kind} by R${o.deadline}`;
        return `<div class="obj-title">Objective: ${esc(o.id)} (${esc(o.team)}) [${esc(o.status)}]</div>
          <div class="obj-meta">${esc(desc)}</div>`;
      })
      .join("");
  } else {
    els.objectivesPanel.classList.add("hidden");
  }

  const players = snap.room.players || {};
  const playerIds = Object.keys(players);
  const playerCount = playerIds.length;
  els.playersCount.textContent = `${playerCount} player${playerCount === 1 ? "" : "s"}`;

  const units = snap.combatants || [];
  const teams = [...new Set(units.map((u) => u.team))];
  const dp = snap.pending?.dash_phase || null;
  const pendingWho = dp
    ? dp.active_who || null
    : snap.pending?.request?.who || snap.pending?.who || null;
  const seats = snap.room.seats || {};
  const aiPresets = catalog?.ai_presets || [];
  const preview = ui.hoverPreview || null;

  if (els.playersPills) {
    const counts = {};
    for (const s of Object.values(seats)) {
      if (s.controller === "human" && s.player_id) {
        counts[s.player_id] = (counts[s.player_id] || 0) + 1;
      }
    }
    const orderedIds = [
      ...(playerId && playerId in players ? [playerId] : []),
      ...playerIds.filter((id) => id !== playerId),
    ];
    els.playersPills.innerHTML = orderedIds
      .map((pid) => {
        const isMe = pid === playerId;
        const label = formatPlayerLabel(pid, players);
        const n = counts[pid] || 0;
        return `<span class="player-pill ${isMe ? "is-me" : ""}" title="${esc(pid)}">${
          isMe ? "You: " : ""
        }${esc(label)} · ${n}</span>`;
      })
      .join("");
  }

  const html = [];
  const ownership = analyzeUnitOwnership(snap, playerId);
  for (const team of teams) {
    const col = teamColor(team, teams);
    html.push(`<div class="team-heading"><span class="init-dot" style="background:${col}"></span>Team ${esc(team)}</div>`);
    for (const u of units.filter((x) => x.team === team)) {
      const seat = seats[u.id] || { controller: "ai" };
      const own = ownership.byId.get(u.id);
      const isMine =
        seat.controller === "human" && (seat.player_id === playerId || seat.player_id === null);
      const isStrictlyMine = seat.controller === "human" && seat.player_id === playerId;
      const isPriority = u.id === pendingWho && snap.room.phase === "active";
      const cls = [
        "unit-card",
        isPriority ? "is-priority" : "",
        isStrictlyMine ? "is-mine" : "",
        own?.isOtherAlly ? "is-ally-other" : "",
        own?.isSharedAlly ? "is-shared" : "",
        u.status !== "active" ? "is-down" : "",
      ]
        .filter(Boolean)
        .join(" ");

      const hpLoss = preview && preview.who === u.id ? preview.hpLoss || 0 : 0;
      const stamSpend = preview && preview.who === u.id ? preview.stamCost || 0 : 0;
      const heldSpend = preview && preview.who === u.id ? preview.heldCost || 0 : 0;

      const hpMax = Math.max(1, u.hp_max);
      const hpNeg = u.hp <= 0;
      const deathAbs = Math.max(1, Math.abs(u.hp_death ?? -hpMax));
      let hpTrackCls = hpLoss > 0 ? "bar-track is-previewing" : "bar-track";
      let hpFillHtml = "";
      let hpText = "";
      if (hpNeg) {
        hpTrackCls = hpLoss > 0 ? "bar-track is-negative is-previewing" : "bar-track is-negative";
        const negNow = Math.max(0, -u.hp);
        const negPct = Math.max(0, Math.min(100, (negNow / deathAbs) * 100));
        const negLossPct =
          hpLoss > 0 ? Math.max(0, Math.min(100 - negPct, (hpLoss / deathAbs) * 100)) : 0;
        const negFillCls =
          u.status === "dead"
            ? "bar-fill-hp-dead"
            : u.dying
            ? "bar-fill-hp-dying"
            : "bar-fill-hp-stable";
        hpFillHtml =
          `<div class="${negFillCls}" style="width:${negPct}%"></div>` +
          (negLossPct > 0 ? `<div class="bar-fill-hp-loss" style="width:${negLossPct}%"></div>` : "");
        const deathLabel = u.hp_death ?? -u.hp_max;
        hpText = hpLoss > 0 ? `${u.hp}→${u.hp - hpLoss}` : `${u.hp}/${deathLabel}`;
      } else {
        const hpRem = Math.max(0, u.hp - hpLoss);
        const hpRemPct = Math.max(0, Math.min(100, (hpRem / hpMax) * 100));
        const hpLossPct = Math.max(
          0,
          Math.min(100 - hpRemPct, (Math.min(Math.max(0, u.hp), hpLoss) / hpMax) * 100)
        );
        hpFillHtml =
          `<div class="bar-fill-hp" style="width:${hpRemPct}%"></div>` +
          (hpLossPct > 0 ? `<div class="bar-fill-hp-loss" style="width:${hpLossPct}%"></div>` : "");
        hpText = hpLoss > 0 ? `${u.hp}→${u.hp - hpLoss}` : `${u.hp}/${u.hp_max}`;
      }

      // Scale Stamina bar against full-HP max stamina so injured capacity stays visually red-hatched!
      // When incapacitated/dead (or 0 max stamina), mark the entire stamina bar as injured capacity.
      // Active Last Stand / Unbroken combatants at <= 0 HP still show their remaining Max Stamina.
      const sFull = Math.max(1, u.stamina_max_full || u.stamina_max);
      const sCurMax = Math.max(0, Math.min(sFull, u.stamina_max));
      const downByHp = u.status !== "active" || sCurMax <= 0;
      const lostCap = downByHp ? sFull : Math.max(0, sFull - sCurMax);
      const sustainTotal = u.sustain_total || (u.sustained || []).reduce((a, s) => a + (s.sustain_cost || 0), 0);
      const heldTotal =
        Object.values(u.holds || {}).reduce((a, b) => a + b, 0) + (u.reach_hold || 0) + sustainTotal;
      const retTotal = u.returning || 0;

      const readyRem = downByHp ? 0 : Math.max(0, u.stamina - stamSpend);
      const spendShown = downByHp ? 0 : Math.min(Math.max(0, u.stamina), stamSpend);
      const heldRem = downByHp ? 0 : Math.max(0, heldTotal - heldSpend);
      const heldSpendShown = downByHp ? 0 : Math.min(Math.max(0, heldTotal), heldSpend);
      const readyPct = downByHp ? 0 : Math.max(0, Math.min(100, (readyRem / sFull) * 100));
      const spendPct = downByHp ? 0 : Math.max(0, Math.min(100 - readyPct, (spendShown / sFull) * 100));
      const heldPct = downByHp
        ? 0
        : Math.max(0, Math.min(100 - readyPct - spendPct, (heldRem / sFull) * 100));
      const heldSpendPct = downByHp
        ? 0
        : Math.max(0, Math.min(100 - readyPct - spendPct - heldPct, (heldSpendShown / sFull) * 100));
      const retPct = downByHp
        ? 0
        : Math.max(0, Math.min(100 - readyPct - spendPct - heldPct - heldSpendPct, (retTotal / sFull) * 100));
      const lostCapPct = downByHp ? 100 : Math.max(0, Math.min(100, (lostCap / sFull) * 100));
      const stamPreviewActive = stamSpend > 0 || heldSpend > 0;
      const stamTrackCls = stamPreviewActive ? "bar-track is-previewing" : "bar-track";

      const stamText =
        stamSpend > 0 && heldSpend > 0
          ? `${u.stamina}→${Math.max(0, u.stamina - stamSpend)} (-${heldSpend}h)`
          : stamSpend > 0
          ? `${u.stamina}→${Math.max(0, u.stamina - stamSpend)}`
          : heldSpend > 0
          ? `${u.stamina} (-${heldSpend}h)`
          : `${u.stamina_exact ? "" : "~"}${u.stamina}/${u.stamina_max}`;
      const stamTitle = [
        `Ready ${u.stamina}/${u.stamina_max}`,
        lostCap > 0 ? `Injured cap: -${lostCap} (full max ${sFull})` : null,
        heldTotal ? `Held ${heldTotal}` : null,
        retTotal ? `Returning ${retTotal}` : null,
        stamSpend ? `Preview spend: -${stamSpend} ready` : null,
        heldSpend ? `Preview held spend: -${heldSpend} held` : null,
      ]
        .filter(Boolean)
        .join(" · ");

      const tags = [
        { text: `MD ${u.melee_defense}`, tip: "melee_defense" },
        { text: `RD ${u.ranged_defense}${u.prone ? "+1" : ""}`, tip: "ranged_defense" },
        ...(u.mental_defense > 0
          ? [
              {
                text: `MDef ${u.mental_defense}${u.mental_armor ? `/${u.mental_armor}A` : ""}`,
                tip: "mental_defense",
              },
            ]
          : []),
        { text: `ARM ${u.armor}`, tip: "armor" },
        { text: `MOV ${u.movement}`, tip: "movement" },
        { text: `REC +${u.recovery}`, tip: "recovery" },
      ];
      if (u.weapon) {
        const wInfo = `${u.weapon}${u.weapon_reach > 1 ? ` R${u.weapon_reach}` : ""}${u.weapon_damage ? ` (${u.weapon_damage})` : ""}`;
        tags.push({ text: wInfo, tip: "weapon" });
      } else if (u.has_unarmed) {
        tags.push({
          text: `${u.main_thrown ? "hand empty · " : ""}unarmed${u.weapon_damage ? ` (${u.weapon_damage})` : ""}`,
          tip: "weapon",
        });
      }
      if (u.thrown_weapon && !u.weapon_ranged) {
        tags.push({
          text: `thrown ${u.thrown_weapon} b${u.thrown_base} · band ${u.thrown_band_width}`,
          tip: u.thrown_hand === "off" ? "off_hand" : "weapon",
        });
      }
      if (u.off_hand) tags.push({ text: `off: ${u.off_hand}`, tip: "off_hand" });
      if (u.shield) tags.push({ text: u.shield, tip: "shield" });
      if (u.prone) {
        tags.push({ text: "PRONE", tip: "prone" });
      }
      if (u.off_balance) {
        tags.push({ text: "OFF-BALANCE", tip: "off_balance" });
      }
      if (u.sand_in_the_eyes_hit) {
        tags.push({ text: "SANDED", tip: "sand_in_the_eyes" });
      }
      if (u.counters?.actions_this_turn) {
        tags.push({ text: `Escalation +${u.counters.actions_this_turn}`, tip: "escalation" });
      }
      if (u.counters?.off_turn_costs) {
        tags.push({ text: `OffTurn +${u.counters.off_turn_costs}`, tip: "escalation" });
      }
      if (u.uses_shock) {
        if (u.dying && u.shock) {
          tags.push({ text: `Shock ${u.shock} (Dying)`, tip: "hp" });
        } else if (u.shock) {
          tags.push({ text: `Shock ${u.shock}`, tip: "hp" });
        } else if (u.status === "incapacitated" && u.stabilized) {
          tags.push({ text: "Stabilized", tip: "hp" });
        }
      } else if (u.status === "incapacitated") {
        if (u.dying) {
          tags.push({ text: `Dying (dead at ${u.hp_death})`, tip: "hp" });
        } else if (u.hp < 0) {
          tags.push({ text: "Stabilized (incapacitated)", tip: "hp" });
        } else {
          tags.push({ text: "Incapacitated (0 HP, not dying)", tip: "hp" });
        }
      }

      const statusMarkers = [];
      if (u.status === "active" && u.skip_next_recovery) {
        statusMarkers.push(
          `<span class="status-pill status-skip-rec has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="skip_recovery">⏭ SKIP RECOVERY</span>`
        );
      }
      if (u.status === "active" && u.prone) {
        statusMarkers.push(
          `<span class="status-pill status-prone has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="prone">⬇ PRONE</span>`
        );
      }
      if (u.status === "active" && u.off_balance) {
        statusMarkers.push(
          `<span class="status-pill status-off-balance has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="off_balance">⚖ OFF-BALANCE</span>`
        );
      }
      if (u.status === "active" && u.sand_in_the_eyes_hit) {
        statusMarkers.push(
          `<span class="status-pill status-off-balance has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="sand_in_the_eyes">🏜 SANDED</span>`
        );
      }
      if (u.status === "active" && u.rebuke_no_free_move) {
        statusMarkers.push(
          `<span class="status-pill status-off-balance has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="rebuke_no_free_move">⛔ NO FREE MOVE</span>`
        );
      }
      if (u.dying) {
        statusMarkers.push(
          `<span class="status-pill status-dying has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="hp">⚠ DYING (dead at ${esc(u.hp_death)})</span>`
        );
      } else if (u.status === "incapacitated") {
        statusMarkers.push(
          `<span class="status-pill status-stable has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="hp">${u.hp < 0 ? "✚ DOWN · STABILIZED" : "✚ DOWN · 0 HP"}</span>`
        );
      } else if (u.status === "active" && u.stabilized) {
        statusMarkers.push(
          `<span class="status-pill status-stable has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="hp">✚ STABILIZED (ACTIVE)</span>`
        );
      }

      const abilityCards = u.ability_cards || [];
      const abilityTags = abilityCards
        .map((ab) => {
          const abCls = [
            "stat-tag",
            "ability-tag",
            "has-tip",
            ab.spent ? "is-spent" : "",
            ab.active === false ? "is-off" : "",
          ]
            .filter(Boolean)
            .join(" ");
          const note = ab.status_note ? ` (${ab.status_note})` : "";
          return `<span class="${abCls}" data-tip-unit="${esc(u.id)}" data-tip-key="ability:${esc(ab.id)}">✦ ${esc(ab.name)}${esc(note)}</span>`;
        })
        .join("");

      const sustainTags = (u.sustained || [])
        .map((s) => {
          const spLabel = abilLabel(s.spell_id);
          const sup = s.suppressed ? " [SUP]" : "";
          return `<span class="stat-tag sustain-tag has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="sustain:${esc(s.id)}">✦ ${esc(spLabel)}:${s.sustain_cost}s${sup}</span>`;
        })
        .join("");
      const spellTags = (u.spells || [])
        .map(
          (sp) =>
            `<span class="stat-tag spell-tag has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="spell:${esc(sp.id)}">✧ ${esc(sp.name)}</span>`
        )
        .join("");
      const reachHoldTag =
        (u.reach_hold || 0) > 0
          ? `<span class="stat-tag hold-tag has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="holds">Hold Reach:${u.reach_hold}</span>`
          : "";
      const holdTags =
        sustainTags +
        reachHoldTag +
        Object.entries(u.holds || {})
          .filter(([, n]) => n > 0)
          .map(
            ([tid, n]) =>
              `<span class="stat-tag hold-tag has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="holds">Hold ${esc(tid)}:${n}</span>`
          )
          .join("") +
        spellTags;
      const retTag = retTotal
        ? `<span class="stat-tag has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="stamina">Ret:${retTotal}</span>`
        : "";

      let seatVal = "human_open";
      if (seat.controller === "human") {
        seatVal = seat.player_id ? `player:${seat.player_id}` : "human_open";
      } else {
        const match = aiPresets.find((p) => JSON.stringify(p.spec) === JSON.stringify(seat.ai_agent));
        seatVal = match ? `ai:${match.id}` : "ai:default";
      }

      const otherPlayerIds = playerIds.filter((id) => id !== playerId);
      const offlineOwner =
        seat.controller === "human" &&
        seat.player_id &&
        seat.player_id !== playerId &&
        !(seat.player_id in players)
          ? seat.player_id
          : null;

      const seatOptions = [
        `<option value="player:${esc(playerId)}" ${seatVal === `player:${playerId}` ? "selected" : ""}>You (${esc(formatPlayerLabel(playerId, players))})</option>`,
        ...otherPlayerIds.map(
          (oid) =>
            `<option value="player:${esc(oid)}" ${seatVal === `player:${oid}` ? "selected" : ""}>Player: ${esc(formatPlayerLabel(oid, players))}</option>`
        ),
        offlineOwner
          ? `<option value="player:${esc(offlineOwner)}" selected>Player: ${esc(offlineOwner)}</option>`
          : "",
        `<option value="human_open" ${seatVal === "human_open" ? "selected" : ""}>Human (Shared / Anyone)</option>`,
        ...aiPresets.map(
          (p) =>
            `<option value="ai:${esc(p.id)}" ${seatVal === `ai:${p.id}` ? "selected" : ""}>AI: ${esc(p.label)}</option>`
        ),
        seatVal === "ai:default"
          ? `<option value="ai:default" selected>AI: ${esc(aiLabel(seat.ai_agent, aiPresets))}</option>`
          : "",
      ].join("");

      const isTurn = snap.turn_of === u.id && snap.room.phase === "active";
      const statusBadge =
        u.status === "dead"
          ? `<span class="badge badge-danger">DEAD</span>`
          : u.status === "incapacitated"
          ? u.dying
            ? `<span class="badge badge-danger">DYING</span>`
            : `<span class="badge badge-stable">${u.hp < 0 ? "STABILIZED" : "INCAP"}</span>`
          : u.status !== "active"
          ? `<span class="badge badge-danger">${esc(u.status)}</span>`
          : isTurn && !isPriority
          ? `<span class="badge badge-teal">TURN</span>`
          : isPriority
          ? `<span class="badge badge-accent">ACTING</span>`
          : u.dying
          ? `<span class="badge badge-danger">DYING</span>`
          : u.bind_tier
          ? `<span class="badge badge-danger has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="bind">${esc(u.bind_tier.toUpperCase())} ${u.bind_score}/12</span>`
          : "";
      const ownerBadge =
        own?.kind === "mine"
          ? `<span class="badge badge-mine" title="Controlled by you">★ YOU</span>`
          : own?.isAllyTeam && own.kind === "other_human"
          ? `<span class="badge badge-ally-other" title="${esc(own.controlLabel)}">👤 ${esc(own.ownerName)}</span>`
          : own?.isAllyTeam && own.kind === "ai"
          ? `<span class="badge badge-ally-ai" title="Allied character controlled by AI">AI ALLY</span>`
          : own?.isAllyTeam && own.kind === "shared"
          ? `<span class="badge badge-shared" title="Shared human control (anyone can act)">◎ SHARED</span>`
          : !own?.isAllyTeam && own?.kind === "other_human"
          ? `<span class="badge badge-enemy-human" title="${esc(own.controlLabel)}">👤 ${esc(own.ownerName)}</span>`
          : "";

      const isLobby = snap.room.phase === "lobby";
      const precastable = isLobby
        ? (u.spells || []).filter((sp) => sp.precast_mode && sp.precast_mode !== "none")
        : [];
      let precastBarHtml = "";
      if (precastable.length) {
        const curPrecast = snap.room.precast_spells?.[u.id] || [];
        const teammates = units.filter((t) => t.team === u.team).map((t) => t.id);
        const chipsHtml = precastable
          .map((sp) => {
            const match = curPrecast.find((e) => e === sp.id || e.startsWith(`${sp.id}:`));
            const isOn = Boolean(match);
            const curTarget =
              match && match.includes(":") ? match.slice(match.indexOf(":") + 1) : u.id;
            const tgtSel =
              isOn && sp.precast_mode === "ally" && teammates.length > 1
                ? `<select class="precast-target" data-precast-target-unit="${esc(u.id)}" data-precast-target-spell="${esc(sp.id)}" title="Pre-cast target">
                    ${teammates
                      .map(
                        (tid) =>
                          `<option value="${esc(tid)}" ${curTarget === tid ? "selected" : ""}>→ ${tid === u.id ? `Self (${esc(tid)})` : esc(tid)}</option>`
                      )
                      .join("")}
                  </select>`
                : "";
            return `<span class="precast-item">
              <button type="button" class="precast-chip ${isOn ? "is-on" : ""}" data-precast-unit="${esc(u.id)}" data-precast-spell="${esc(sp.id)}" title="Toggle pre-cast before Round 1 (${sp.sustain} held stam)">✧ ${esc(sp.name)} · ${sp.sustain}s</button>${tgtSel}
            </span>`;
          })
          .join("");
        precastBarHtml = `<div class="precast-bar">
          <span class="precast-label">Pre-cast:</span>
          <div class="precast-chips">${chipsHtml}</div>
        </div>`;
      }

      html.push(`
        <div class="${cls}" style="border-left-color:${col}" data-roster-unit="${esc(u.id)}">
          <div class="unit-top has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="build">
            <div class="unit-name">${esc(u.id)} ${ownerBadge} ${statusBadge}</div>
            <span class="unit-build">${esc(u.build)}</span>
          </div>
          <div class="bars-wrap">
            <div class="bar-row has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="hp">
              <span class="bar-label">HP</span>
              <div class="${hpTrackCls}">
                ${hpFillHtml}
              </div>
              <span class="bar-val ${hpLoss > 0 ? "bar-val-warn" : hpNeg ? "bar-val-neg" : ""}">${esc(hpText)}</span>
            </div>
            <div class="bar-row has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="stamina" title="${esc(stamTitle)}">
              <span class="bar-label">STAM</span>
              <div class="${stamTrackCls}">
                <div class="bar-fill-ready" style="width:${readyPct}%"></div>
                ${spendPct > 0 ? `<div class="bar-fill-spend" style="width:${spendPct}%"></div>` : ""}
                <div class="bar-fill-held" style="width:${heldPct}%"></div>
                ${heldSpendPct > 0 ? `<div class="bar-fill-held-spend" style="width:${heldSpendPct}%"></div>` : ""}
                <div class="bar-fill-ret" style="width:${retPct}%"></div>
                ${lostCapPct > 0 ? `<div class="bar-fill-injured-cap" style="width:${lostCapPct}%"></div>` : ""}
              </div>
              <span class="bar-val ${stamPreviewActive ? "bar-val-warn" : ""}">${esc(stamText)}</span>
            </div>
          </div>
          ${statusMarkers.length ? `<div class="status-markers">${statusMarkers.join("")}</div>` : ""}
          <div class="unit-stats">
            ${tags
              .map(
                (t) =>
                  `<span class="stat-tag has-tip" data-tip-unit="${esc(u.id)}" data-tip-key="${esc(t.tip)}">${esc(t.text)}</span>`
              )
              .join("")}
            ${holdTags}${retTag}
          </div>
          ${abilityTags ? `<div class="unit-abilities">${abilityTags}</div>` : ""}
          <div class="seat-bar">
            <select class="seat-select" data-seat-select="${esc(u.id)}">${seatOptions}</select>
            ${
              seat.controller === "human" && isMine
                ? `<label class="compact-check" title="Automatically pass off-turn dash phases for this character">
                    <input type="checkbox" data-autopass="${esc(u.id)}" ${seat.auto_pass_off_turn ? "checked" : ""} />
                    <span>Auto-pass</span>
                  </label>`
                : ""
            }
          </div>
          ${precastBarHtml}
        </div>
      `);
    }
  }

  els.rosterList.innerHTML = html.join("");

  els.rosterList.querySelectorAll("[data-roster-unit]").forEach((el) => {
    const id = el.dataset.rosterUnit;
    el.addEventListener("mouseenter", () => handlers.onHoverRoster(id));
    el.addEventListener("mouseleave", () => handlers.onHoverRoster(null));
  });
  els.rosterList.querySelectorAll("[data-seat-select]").forEach((sel) => {
    sel.addEventListener("change", (e) => {
      handlers.onSeatChange(sel.dataset.seatSelect, e.target.value);
    });
  });
  els.rosterList.querySelectorAll("[data-autopass]").forEach((cb) => {
    cb.addEventListener("change", (e) => {
      handlers.onAutoPassToggle(cb.dataset.autopass, e.target.checked);
    });
  });
  els.rosterList.querySelectorAll("[data-precast-spell]").forEach((btn) => {
    btn.addEventListener("click", () => {
      handlers.onPrecastToggle?.(btn.dataset.precastUnit, btn.dataset.precastSpell);
    });
  });
  els.rosterList.querySelectorAll("[data-precast-target-spell]").forEach((sel) => {
    sel.addEventListener("change", (e) => {
      handlers.onPrecastTarget?.(
        sel.dataset.precastTargetUnit,
        sel.dataset.precastTargetSpell,
        e.target.value
      );
    });
  });
}

export function renderCombatLog(snap, compact, logEl) {
  const events = snap.events || [];
  const hiddenCompact = new Set(["Spent", "MapLoaded", "Placed"]);
  const filtered = compact ? events.filter((e) => !hiddenCompact.has(e.event)) : events;
  const nearBottom = logEl.scrollHeight - logEl.scrollTop - logEl.clientHeight < 60;

  logEl.innerHTML = filtered
    .map((e) => {
      let cls = "log-line";
      if (e.event === "RoundStarted") cls += " round";
      else if (e.event === "TurnStarted") cls += " turn";
      else if (e.event === "Injured" || (e.event === "AttackResolved" && e.injury > 0) || e.event === "BarrierDestroyed" || e.event === "Collapsed") cls += " injury";
      else if (e.event === "AttackRolled" || e.event === "MentalRolled") cls += " roll";
      else if (e.event.startsWith("Hold") || e.event === "UnshakenPreserved") cls += " hold";
      else if (e.event.startsWith("Spell") || e.event === "MentalResolved" || e.event.startsWith("Barrier")) cls += " spell";
      else if (e.event === "OpportunityDeclined" || e.event === "OpportunityUnavailable") {
        cls += " oa oa-muted";
      } else if (
        e.event.startsWith("Opportunity") ||
        e.event === "LockedDown" ||
        e.event === "EscalationAdded"
      ) {
        cls += " oa";
      } else if (e.event === "Spent") cls += " spent";
      else if (e.event === "BattleEnded") cls += " end";
      return `<div class="${cls}">${esc(e.summary || e.event)}</div>`;
    })
    .join("");

  if (nearBottom) {
    logEl.scrollTop = logEl.scrollHeight;
  }
}

function _wirePreviewHovers(deck, who, actions) {
  const applyEl = (el) => {
    if (el.disabled) {
      actions.setHoverPreview(null, "deck");
      return;
    }
    const stamCost = Number(el.dataset.previewStam || 0);
    const heldCost = Number(el.dataset.previewHeld || 0);
    const hpLoss = Number(el.dataset.previewHp || 0);
    const targetWho = el.dataset.previewWho || who;
    if (stamCost > 0 || heldCost > 0 || hpLoss > 0) {
      actions.setHoverPreview({ who: targetWho, stamCost, heldCost, hpLoss }, "deck");
    } else {
      actions.setHoverPreview(null, "deck");
    }
  };
  deck.onmouseleave = () => actions.setHoverPreview(null, "deck");
  const selector = "[data-preview-stam], [data-preview-held], [data-preview-hp]";
  deck.querySelectorAll(selector).forEach((el) => {
    el.addEventListener("mouseenter", () => applyEl(el));
    el.addEventListener("focus", () => applyEl(el));
    el.addEventListener("mouseleave", () => actions.setHoverPreview(null, "deck"));
    el.addEventListener("blur", () => actions.setHoverPreview(null, "deck"));
  });
  const hovered = deck.querySelector(
    "[data-preview-stam]:hover, [data-preview-held]:hover, [data-preview-hp]:hover"
  );
  if (hovered) applyEl(hovered);
  else actions.setHoverPreview(null, "deck");
}

export function renderCommandDeck(snap, ui, els, actions) {
  const deck = els.commandDeck;
  const phase = snap.room.phase;

  if (phase === "lobby") {
    actions.setHoverPreview?.(null, "deck");
    deck.innerHTML = `
      <div class="deck-header">
        <div class="deck-title">Match Lobby · ${esc(snap.room.scenario)}</div>
        <div class="deck-sub">Inspect the map, configure Human / AI seats on the left, then press Space or Start Battle.</div>
      </div>`;
    return;
  }

  if (phase === "over") {
    actions.setHoverPreview?.(null, "deck");
    const res = snap.result || {};
    deck.innerHTML = `
      <div class="deck-header">
        <div class="deck-title">Battle Complete — Winner: ${esc(res.winner || "Draw")}</div>
        <div class="deck-sub">Ended on Round ${res.rounds ?? snap.round} (${esc(res.reason || "")}) · ${snap.room.answers_count} decisions logged</div>
      </div>`;
    return;
  }

  const pending = snap.pending;
  if (!pending) {
    actions.setHoverPreview?.(null, "deck");
    deck.innerHTML = `<div class="deck-sub">Resolving...</div>`;
    return;
  }

  // Freeform Initiative-Tiebroken Dash Phase (available simultaneously to all players!)
  if (pending.dash_phase) {
    _renderDashPhaseDeck(deck, snap, pending.dash_phase, ui, actions);
    if (pending.dash_phase.active_request) {
      _wirePreviewHovers(deck, pending.dash_phase.active_request.who, actions);
    } else {
      actions.setHoverPreview?.(null, "deck");
    }
    return;
  }

  if (!pending.can_act) {
    actions.setHoverPreview?.(null, "deck");
    const who = pending.request?.who || pending.who;
    const kind = pending.request?.kind || pending.kind;
    const ownerName = pending.owner ? formatPlayerLabel(pending.owner, snap.room.players) : null;
    const paused = Boolean(snap.room.ai_paused);
    const label =
      pending.controller === "ai"
        ? paused
          ? `AI paused on ${who} (${kind}) after undo`
          : `AI acting for ${who} (${kind})...`
        : `Waiting for ${ownerName || "another player"} to decide for ${who} (${kind})...`;
    deck.innerHTML = `
      <div class="deck-header">
        <div class="deck-title">${esc(label)}</div>
        <div class="deck-row">
          ${
            pending.controller === "ai"
              ? `<button class="btn btn-sm ${paused ? "btn-primary" : ""}" id="deck-step-ai">${paused ? "Resume AI <kbd>Space</kbd>" : "Step Now"}</button>
                 <button class="btn btn-sm btn-teal" id="deck-take-seat">Take Control</button>`
              : `<span class="deck-sub">Seat assigned to ${esc(ownerName || "another player")} (reassign on the left if needed)</span>`
          }
        </div>
      </div>`;
    deck.querySelector("#deck-step-ai")?.addEventListener("click", () => actions.stepAi());
    deck.querySelector("#deck-take-seat")?.addEventListener("click", () => actions.takeSeat(who));
    return;
  }

  const req = pending.request;
  const kind = req.kind;
  const f = req.fields || {};
  const hints = req.hints || {};
  const me = req.observation?.me || {};
  const tactical = ui.mode !== "tabletop";

  // Consolidated Pre-Block Defense Panel (react_draw + before_blocks abilities + blocks!)
  if (pending.consolidated_defense) {
    _renderBlocksDeck(
      deck,
      pending.consolidated_defense.blocks_request,
      pending.consolidated_defense.blocks_request.fields || {},
      pending.consolidated_defense.blocks_request.hints || {},
      ui,
      tactical,
      actions,
      pending.consolidated_defense
    );
    _wirePreviewHovers(deck, req.who, actions);
    return;
  }

  if (kind === "turn") {
    _renderTurnDeck(deck, req, f, hints, me, ui, actions, snap);
  } else if (kind === "steps") {
    _renderStepsDeck(deck, req, f, hints, ui, actions, Boolean(pending.must_commit));
  } else if (kind === "aim") {
    _renderAimDeck(deck, req, f, hints, ui, actions);
  } else if (kind === "blocks") {
    _renderBlocksDeck(deck, req, f, hints, ui, tactical, actions, null);
  } else if (kind === "off_turn") {
    _renderOffTurnDeck(deck, req, f, hints, ui, pending.off_turn_squad || [], actions);
  } else if (kind === "holds") {
    _renderHoldsDeck(deck, req, f, hints, ui, tactical, actions);
  } else if (kind === "avoid") {
    _renderAvoidDeck(deck, req, f, hints, ui, actions);
  } else if (kind === "take_oa") {
    _renderTakeOADeck(deck, req, f, hints, ui, actions);
  } else if (kind === "react") {
    _renderDiveDeck(deck, req, f, ui, actions);
  } else if (kind === "react_draw") {
    _renderReactDrawDeck(deck, req, f, actions);
  } else if (kind === "ability") {
    _renderAbilityDeck(deck, req, f, hints, actions);
  } else if (kind === "force_move") {
    _renderForceMoveDeck(deck, req, f, actions);
  } else if (kind === "sustain_keep") {
    _renderSustainKeepDeck(deck, req, f, hints, ui, actions);
  } else if (kind === "unshaken") {
    _renderUnshakenDeck(deck, req, f, hints, ui, actions);
  } else {
    deck.innerHTML = `<div class="deck-sub">Unsupported prompt kind: ${esc(kind)}</div>`;
  }

  _wirePreviewHovers(deck, req.who, actions);
}

const DIR_LABELS = {
  "0,-1": "N",
  "1,-1": "NE",
  "1,0": "E",
  "1,1": "SE",
  "0,1": "S",
  "-1,1": "SW",
  "-1,0": "W",
  "-1,-1": "NW",
};

function _renderSpellDraftBar(req, f, hints, me, ui, snap) {
  const ds = ui.draftSpell;
  if (!ds) return "";
  const opt = (f.spells || []).find((o) => o.spell === ds.spell);
  if (!opt) return "";
  const sp = hints.spell_previews?.[opt.spell] || {};
  const units = snap?.combatants || [];
  const allies = units.filter((u) => u.status === "active" && u.team === me.team);

  const evokerHtml = sp.evoker_specialist
    ? `<div class="spell-subrow">
        <span class="preblock-label">Evoker Protect (+${sp.evoker_int || 0} RD):</span>
        ${allies
          .map((a) => {
            const on = (ds.evokerProtect || []).includes(a.id);
            return `<button class="btn btn-sm ${on ? "btn-teal" : "btn-ghost"}" data-sp-evoker="${esc(a.id)}">${on ? "✓ " : ""}${esc(a.id)}</button>`;
          })
          .join("")}
      </div>`
    : "";

  let bodyHtml = "";
  const baseCost = opt.quote?.total ?? 0;
  const sustainTxt = opt.sustain ? ` + ${opt.sustain} sus` : "";

  if (sp.uses_aim && (sp.aim_quotes || []).length) {
    const curAims = Math.max(0, Math.min(opt.max_aims || 0, ds.aims || 0));
    const curQ = sp.aim_quotes.find((q) => q.aims === curAims) || sp.aim_quotes[0];
    const aimBtns = sp.aim_quotes
      .map(
        (q) =>
          `<button class="btn btn-sm ${q.aims === curAims ? "btn-teal" : "btn-ghost"}" data-sp-aims="${q.aims}" data-preview-stam="${q.total + (opt.sustain || 0)}" title="${esc(q.formula)} (limit ${esc(q.aim_limit || "")})">${q.aims} aim · ${q.total} stam (${esc(q.formula)})</button>`
      )
      .join("");
    const tgtBtns = (opt.targets || [])
      .map(
        (tid) =>
          `<button class="btn btn-sm btn-primary" data-sp-cast-tgt="${esc(tid)}" data-preview-stam="${curQ.total + (opt.sustain || 0)}">→ ${esc(tid)}</button>`
      )
      .join("");
    bodyHtml = `
      <div class="spell-subrow"><span class="preblock-label">Aim:</span>${aimBtns}</div>
      <div class="spell-subrow"><span class="preblock-label">Target (or click board):</span>${tgtBtns}</div>`;
  } else if (sp.variable_steps && (sp.step_quotes || []).length) {
    const curSteps = Math.max(1, Math.min(opt.max_steps || 1, ds.steps || 1));
    const curQ = sp.step_quotes.find((q) => q.steps === curSteps) || sp.step_quotes[0];
    const stepBtns = sp.step_quotes
      .map(
        (q) =>
          `<button class="btn btn-sm ${q.steps === curSteps ? "btn-teal" : "btn-ghost"}" data-sp-steps="${q.steps}" data-preview-stam="${q.total + (opt.sustain || 0)}" title="${esc(q.formula)}">${q.steps}s · ${q.total} stam (${esc(q.formula)})</button>`
      )
      .join("");
    const tgtBtns = (opt.targets || [])
      .map(
        (tid) =>
          `<button class="btn btn-sm btn-primary" data-sp-cast-tgt="${esc(tid)}" data-preview-stam="${curQ.total + (opt.sustain || 0)}">→ ${esc(tid)}</button>`
      )
      .join("");
    bodyHtml = `
      <div class="spell-subrow"><span class="preblock-label">Steps:</span>${stepBtns}</div>
      <div class="spell-subrow"><span class="preblock-label">Target (or click board):</span>${tgtBtns}</div>`;
  } else if (sp.split_rays > 0 && (opt.targets || []).length) {
    const isSplit = Boolean(ds.splitMode);
    const modeBtns = `
      <button class="btn btn-sm ${!isSplit ? "btn-teal" : "btn-ghost"}" data-sp-split="0" data-preview-stam="${baseCost + (opt.sustain || 0)}">Concentrated (${esc(sp.formula || "3d6+2+STAT")})</button>
      <button class="btn btn-sm ${isSplit ? "btn-teal" : "btn-ghost"}" data-sp-split="1" data-preview-stam="${baseCost + (opt.sustain || 0)}">Split 3 Rays (${esc(sp.split_formula || "3×1d6+1")})</button>`;
    if (!isSplit) {
      const tgtBtns = (opt.targets || [])
        .map(
          (tid) =>
            `<button class="btn btn-sm btn-primary" data-sp-cast-tgt="${esc(tid)}" data-preview-stam="${baseCost}">→ ${esc(tid)}</button>`
        )
        .join("");
      bodyHtml = `
        <div class="spell-subrow">${modeBtns}</div>
        <div class="spell-subrow"><span class="preblock-label">Target (or click board):</span>${tgtBtns}</div>`;
    } else {
      const rays = ds.splitTargets || [];
      const statRay = ds.statRay || 0;
      const slots = [0, 1, 2]
        .map(
          (i) =>
            `<button class="btn btn-sm ${statRay === i ? "btn-teal" : "btn-ghost"}" data-sp-stat-ray="${i}" title="Click to put +STAT bonus on Ray ${i + 1}">Ray ${i + 1}: <strong>${esc(rays[i] || "—")}</strong>${statRay === i ? " ★+STAT" : ""}</button>`
        )
        .join("");
      const addBtns = (opt.targets || [])
        .map(
          (tid) =>
            `<button class="btn btn-sm" data-sp-add-ray="${esc(tid)}" data-preview-stam="${baseCost}" ${rays.length >= 3 ? "disabled" : ""}>+ ${esc(tid)}</button>`
        )
        .join("");
      bodyHtml = `
        <div class="spell-subrow">${modeBtns}</div>
        <div class="spell-subrow">${slots}
          <button class="btn btn-sm btn-ghost" id="sp-clear-rays">Clear Rays</button>
        </div>
        <div class="spell-subrow"><span class="preblock-label">Pick 3 rays:</span>${addBtns}
          <button class="btn btn-sm btn-primary" id="sp-confirm-split" ${rays.length !== 3 ? "disabled" : ""} data-preview-stam="${baseCost}">Cast 3 Rays (${baseCost}s)</button>
        </div>`;
    }
  } else if ((opt.max_targets || 1) > 1 && (opt.targets || []).length) {
    const chosen = ds.multiTargets || [];
    const extraPer = sp.sustain_extra_per_target || 0;
    const totalSus = (opt.sustain || 0) + extraPer * Math.max(0, chosen.length - 1);
    const totalPreview = baseCost + totalSus;
    const tgtBtns = (opt.targets || [])
      .map((tid) => {
        const on = chosen.includes(tid);
        const disableAdd = !on && chosen.length >= opt.max_targets;
        const nextCount = on ? Math.max(0, chosen.length - 1) : chosen.length + 1;
        const nextSus = nextCount > 0 ? (opt.sustain || 0) + extraPer * Math.max(0, nextCount - 1) : 0;
        const nextPreview = nextCount > 0 ? baseCost + nextSus : 0;
        return `<button class="btn btn-sm ${on ? "btn-teal" : "btn-ghost"}" data-sp-multi="${esc(tid)}" data-preview-stam="${nextPreview}" ${disableAdd ? "disabled" : ""}>${on ? "✓ " : ""}${esc(tid)}</button>`;
      })
      .join("");
    bodyHtml = `
      <div class="spell-subrow">
        <span class="preblock-label">Targets (${chosen.length}/${opt.max_targets}):</span>
        ${tgtBtns}
        <button class="btn btn-sm btn-primary" id="sp-confirm-multi" ${chosen.length === 0 ? "disabled" : ""} data-preview-stam="${totalPreview}">Cast ${esc(opt.name)} (${baseCost}s${totalSus ? ` + ${totalSus} sus` : ""})</button>
      </div>`;
  } else if ((opt.targets || []).length) {
    const echoNote =
      opt.can_echo
        ? ` <span class="badge badge-teal">Phantasmal Echo +2s (within ${opt.echo_range || 0} sq${opt.echo_sustain_extra ? `, +${opt.echo_sustain_extra} sus` : ""})</span>`
        : "";
    const tgtBtns = (opt.targets || [])
      .map(
        (tid) =>
          `<button class="btn btn-sm btn-primary" data-sp-cast-tgt="${esc(tid)}" data-preview-stam="${baseCost + (opt.sustain || 0)}">→ ${esc(tid)}</button>`
      )
      .join("");
    bodyHtml = `<div class="spell-subrow"><span class="preblock-label">Target (or click board):</span>${tgtBtns}${echoNote}</div>`;
  } else if ((opt.centers || []).length) {
    const centerHint =
      sp.aoe_kind === "pillar1"
        ? `Click a highlighted square to place ${esc(opt.name)} (${sp.barrier_hp || 12} HP, Armor ${sp.barrier_armor || 2}, ${baseCost}s${sustainTxt}).`
        : sp.teleport_range > 0
        ? `Click a highlighted square to teleport ${esc(opt.name)} up to ${sp.teleport_range} sq (${baseCost}s${sp.free_escalation_once_turn ? ", +0 esc once/turn" : ""}).`
        : `Click any highlighted square on the map to place 3×3 ${esc(opt.name)} (${baseCost}s${sustainTxt}).`;
    bodyHtml = `<div class="spell-subrow"><span class="preblock-label">${centerHint}</span></div>`;
  } else if ((opt.directions || []).length) {
    const dirBtns = (opt.directions || [])
      .map((d) => {
        const dk = `${d[0]},${d[1]}`;
        const lbl = DIR_LABELS[dk] || dk;
        return `<button class="btn btn-sm btn-primary" data-sp-dir="${esc(dk)}" data-preview-stam="${baseCost + (opt.sustain || 0)}">${esc(lbl)}</button>`;
      })
      .join("");
    bodyHtml = `<div class="spell-subrow"><span class="preblock-label">Cone 3 direction (hover to preview):</span>${dirBtns}</div>`;
  } else if ((opt.line_targets || []).length) {
    bodyHtml = `<div class="spell-subrow"><span class="preblock-label">Hover &amp; click a highlighted square on the map to fire Line 6 ${esc(opt.name)} (${baseCost}s).</span></div>`;
  } else if (opt.wall_valid) {
    const cells = ds.wallCells || [];
    bodyHtml = `
      <div class="spell-subrow">
        <span class="preblock-label">Click 3 contiguous empty squares within Range 5 (${cells.length}/3):</span>
        <button class="btn btn-sm btn-ghost" id="sp-clear-wall" ${cells.length === 0 ? "disabled" : ""}>Clear</button>
        <button class="btn btn-sm btn-primary" id="sp-confirm-wall" ${cells.length !== 3 ? "disabled" : ""} data-preview-stam="${baseCost + (opt.sustain || 0)}">Raise Force Wall (${baseCost}s + ${opt.sustain} sus)</button>
      </div>`;
  } else {
    bodyHtml = `
      <div class="spell-subrow">
        <button class="btn btn-sm btn-primary" id="sp-confirm-instant" data-preview-stam="${baseCost + (opt.sustain || 0)}">Cast ${esc(opt.name)} (${baseCost}s${sustainTxt}) <kbd>Space</kbd></button>
      </div>`;
  }

  return `<div class="preblock-strip spell-draft-box">
    <div class="spell-draft-head">
      <strong>✧ Casting ${esc(opt.name)}</strong>
      <span class="deck-sub">${esc(sp.summary || "")}</span>
      <button class="btn btn-sm btn-ghost" id="sp-cancel">Cancel <kbd>Esc</kbd></button>
    </div>
    ${evokerHtml}
    ${bodyHtml}
  </div>`;
}

function _renderTurnDeck(deck, req, f, hints, me, ui, actions, snap) {
  const freeLeft = me.free_move_left ?? 0;
  const movesInfo = f.moves
    ? `Move up to ${f.moves.max_squares} sq (${freeLeft} free)`
    : "No movement available";

  const attackButtons = (f.targets || []).map((tid) => {
    const quotes = hints.attack_quotes?.[tid] || [];
    const pills = quotes
      .slice(0, 6)
      .map((q) => {
        const dmg = q.damage ? ` · ${fmtDmg(q.damage)}` : "";
        return `<button class="step-pill" data-batch-atk="${esc(tid)}" data-steps="${q.steps}" data-preview-stam="${q.total}" title="${q.steps} step${q.steps > 1 ? "s" : ""}: ${q.total} stam (${q.parts.join("+")})${dmg}">${q.steps}<span>·${q.total}s</span></button>`;
      })
      .join("");
    const minCost = quotes[0]?.total || 0;
    const minDmg = quotes[0]?.damage ? ` (${fmtDmg(quotes[0].damage)} / 1 step)` : "";
    return `<div class="deck-group">
      <button class="btn btn-sm btn-danger" data-act="attack" data-target="${esc(tid)}" data-preview-stam="${minCost}" title="Declare attack on ${esc(tid)}${esc(minDmg)}">Attack ${esc(tid)} <kbd>A</kbd></button>
      ${pills ? `<div class="step-strip">${pills}</div>` : ""}
    </div>`;
  });

  const shootButtons = (f.shots || []).map((tid) => {
    const sp = hints.shot_previews?.[tid];
    const sub = sp ? ` (${sp.band}${sp.penalty ? ` -${sp.penalty}` : ""}${sp.required ? `, ≥${sp.required}a` : ""})` : "";
    const verb = sp?.is_thrown ? `Throw ${sp.weapon_name || "weapon"} → ` : "Shoot ";
    const pills = (sp?.quotes || [])
      .slice(0, 5)
      .map((q) => {
        const dmg = q.damage ? ` · ${fmtDmg(q.damage)}` : " · MISS";
        return `<button class="step-pill" data-batch-shot="${esc(tid)}" data-aims="${q.aims}" data-preview-stam="${q.total}" title="${q.aims} aim: ${q.total} stam (${q.parts.join("+")})${dmg}">${q.aims}a·${q.total}s</button>`;
      })
      .join("");
    const firstValid = sp?.quotes?.find((x) => x.aims >= (sp.required || 0)) || sp?.quotes?.[0];
    return `<div class="deck-group">
      <button class="btn btn-sm btn-primary" data-act="shoot" data-target="${esc(tid)}" data-preview-stam="${firstValid?.total || 0}">${esc(verb)}${esc(tid)}${esc(sub)} <kbd>S</kbd></button>
      ${pills ? `<div class="step-strip">${pills}</div>` : ""}
    </div>`;
  });

  const spellButtons = (f.spells || []).map((opt) => {
    const sp = hints.spell_previews?.[opt.spell] || {};
    const selected = ui.draftSpell?.spell === opt.spell;
    const cost = opt.quote?.total ?? 0;
    const susTxt = opt.sustain ? `+${opt.sustain}sus` : "";
    return `<button class="btn btn-sm ${selected ? "btn-primary" : "btn-spell"}" data-spell-pick="${esc(opt.spell)}" data-preview-stam="${cost + (opt.sustain || 0)}" title="${esc(sp.summary || opt.name)}">✧ ${esc(opt.name)} (${cost}s${susTxt ? ` ${susTxt}` : ""})</button>`;
  });

  const dropSustainButtons = (f.sustained_ids || []).map((sid) => {
    const info = hints.sustained_info?.[sid];
    const lbl = info ? `${info.name} (${info.cost}s)` : sid;
    return `<button class="btn btn-sm btn-ghost" data-drop-sustain="${esc(sid)}" title="End sustained spell for free (stamina becomes returning)">Drop ${esc(lbl)}</button>`;
  });

  const barrierButtons = [];
  const barQuotes = hints.barrier_quotes || {};
  for (const bid of [...new Set([...(f.barrier_targets || []), ...(f.ranged_barrier_targets || [])])]) {
    const bq = barQuotes[bid];
    if (!bq) continue;
    const meleePills = (bq.melee || [])
      .slice(0, 4)
      .map(
        (q) =>
          `<button class="step-pill" data-atk-barrier="${esc(bid)}" data-b-steps="${q.steps}" data-preview-stam="${q.total}" title="Melee ${bid} (${bq.hp}/${bq.hp_max} HP, Arm ${bq.armor}): ${q.steps} step(s), ${q.total} stam">${q.steps}s·${q.total}</button>`
      )
      .join("");
    const rangedPills = (bq.ranged || [])
      .slice(0, 4)
      .map(
        (q) =>
          `<button class="step-pill" data-shoot-barrier="${esc(bid)}" data-b-aims="${q.aims}" data-b-hand="${esc(bq.ranged_hand || "")}" data-preview-stam="${q.total}" title="Shoot ${bid} (${bq.hp}/${bq.hp_max} HP, Arm ${bq.armor}): ${q.aims} aim(s), ${q.total} stam">${q.aims}a·${q.total}</button>`
      )
      .join("");
    barrierButtons.push(
      `<div class="deck-group">
        <span class="deck-group-label">Wall ${esc(bid)} (${bq.hp}/${bq.hp_max} HP)</span>
        ${meleePills ? `<div class="step-strip">${meleePills}</div>` : ""}
        ${rangedPills ? `<div class="step-strip">${rangedPills}</div>` : ""}
      </div>`
    );
  }

  const sandButtons = (f.sand_targets || []).map((tid) => {
    const cost = f.sand_cost ?? 1;
    return `<button class="btn btn-sm btn-teal" data-act="sand" data-target="${esc(tid)}" data-preview-stam="${cost}" title="Sand in the Eyes: base-1 action on adjacent foe (+1 escalation, 1/round)">Sand ${esc(tid)} (${cost}s)</button>`;
  });

  const drawButtons = (f.draws || []).map(
    (d) =>
      `<button class="btn btn-sm" data-act="draw" data-loadout="${esc(d.loadout)}" data-preview-stam="${d.quote.total}">Draw ${esc(d.loadout)} (${d.quote.total}s) <kbd>D</kbd></button>`
  );

  const abilButtons = (f.abilities || []).map((a) => {
    const note = ABILITY_NOTES[a.name] ? ` — ${ABILITY_NOTES[a.name]}` : "";
    const isCollapse = a.name === "fall_incapacitated";
    const costTxt = a.name === "second_wind" ? `${a.quote.total}s · +1 esc` : `${a.quote.total}s`;
    const cls = isCollapse ? "btn btn-sm btn-ghost" : "btn btn-sm btn-teal";
    const kbd = isCollapse ? "" : " <kbd>U</kbd>";
    return `<button class="${cls}" data-act="ability" data-name="${esc(a.name)}" data-preview-stam="${a.quote.total}" title="${esc(abilLabel(a.name) + note)}">${esc(abilLabel(a.name))} (${costTxt})${kbd}</button>`;
  });

  const helpButtons = (f.help_targets || []).map(
    (tid) =>
      `<button class="btn btn-sm btn-teal" data-act="help" data-target="${esc(tid)}" data-preview-stam="${hints.help_cost ?? 2}">Help ${esc(tid)} (${hints.help_cost ?? 2}s) <kbd>H</kbd></button>`
  );

  const stanceButtons = [];
  if (f.can_drop_prone) {
    stanceButtons.push(
      `<button class="btn btn-sm" data-act="drop_prone" data-preview-stam="0" title="Drop prone for free on your turn (+1 RD, +1 stam on attacks/blocks, 2-sq crawl)">Drop Prone (0s) <kbd>P</kbd></button>`
    );
    if (f.moves) {
      stanceButtons.push(
        `<button class="btn btn-sm ${ui.dropProneAfterMove ? "btn-teal" : "btn-ghost"}" id="deck-toggle-move-prone" title="Toggle dropping prone for free at the end of your next move">${ui.dropProneAfterMove ? "✓ End Move Prone" : "End Move Prone"}</button>`
      );
    }
  }
  if (f.stand_up_cost != null) {
    stanceButtons.push(
      `<button class="btn btn-sm btn-teal" data-act="stand_up" data-preview-stam="${f.stand_up_cost}" title="Spend 2 movement squares to stand up from Prone">Stand Up (${f.stand_up_cost}s) <kbd>G</kbd></button>`
    );
  }

  const pathCost =
    ui.draftPath?.length && f.moves?.price_by_length
      ? f.moves.price_by_length[ui.draftPath.length] ?? 0
      : 0;
  const pathBar =
    ui.draftPath?.length > 0
      ? `<div class="deck-group">
          <span class="deck-group-label">Custom Path (${ui.draftPath.length} sq · ${pathCost}s${ui.dropProneAfterMove ? " · end prone" : ""})</span>
          <button class="btn btn-sm btn-primary" id="deck-confirm-path" data-preview-stam="${pathCost}">Move <kbd>Space</kbd></button>
          <button class="btn btn-sm btn-ghost" id="deck-clear-path">Clear <kbd>Esc</kbd></button>
        </div>`
      : "";

  const spellDraftHtml = _renderSpellDraftBar(req, f, hints, me, ui, snap);

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>${esc(req.who)}'s Turn</span>
        <span class="badge badge-teal">Stam ${me.stamina}/${me.stamina_max}</span>
        <span class="badge">HP ${me.hp}/${me.hp_max}</span>
        ${me.prone ? `<span class="badge badge-danger">PRONE</span>` : ""}
      </div>
      <div class="deck-sub">${esc(movesInfo)} · Click tile to move, Shift+Click for waypoints</div>
    </div>
    ${spellDraftHtml}
    <div class="deck-row">
      ${pathBar}
      ${attackButtons.join("")}
      ${shootButtons.join("")}
      ${spellButtons.join("")}
      ${barrierButtons.join("")}
      ${sandButtons.join("")}
      ${drawButtons.join("")}
      ${abilButtons.join("")}
      ${dropSustainButtons.join("")}
      ${helpButtons.join("")}
      ${stanceButtons.join("")}
      ${f.can_flee ? `<button class="btn btn-sm btn-teal" data-act="flee">Flee Map</button>` : ""}
      ${f.can_surrender ? `<button class="btn btn-sm btn-ghost" data-act="surrender">Surrender</button>` : ""}
      <button class="btn btn-sm btn-primary" data-act="end">End Turn <kbd>Space</kbd></button>
    </div>
  `;

  deck.querySelector("#deck-confirm-path")?.addEventListener("click", () => actions.confirmDraftPath());
  deck.querySelector("#deck-clear-path")?.addEventListener("click", () => actions.clearDraftPath());
  deck
    .querySelector("#deck-toggle-move-prone")
    ?.addEventListener("click", () => actions.toggleDropProneAfterMove());

  // Spell picker & draft controls
  deck.querySelectorAll("[data-spell-pick]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const sid = btn.dataset.spellPick;
      if (ui.draftSpell?.spell === sid) {
        ui.draftSpell = null;
      } else {
        ui.draftSpell = {
          spell: sid,
          steps: 1,
          aims: 0,
          splitMode: false,
          splitTargets: [],
          statRay: 0,
          multiTargets: [],
          wallCells: [],
          evokerProtect: [],
          hoverDir: null,
        };
      }
      actions.rerender?.();
    });
  });
  deck.querySelector("#sp-cancel")?.addEventListener("click", () => {
    ui.draftSpell = null;
    actions.rerender?.();
  });
  deck.querySelectorAll("[data-sp-evoker]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!ui.draftSpell) return;
      const aid = btn.dataset.spEvoker;
      const set = new Set(ui.draftSpell.evokerProtect || []);
      if (set.has(aid)) set.delete(aid);
      else set.add(aid);
      ui.draftSpell.evokerProtect = [...set];
      actions.rerender?.();
    });
  });
  deck.querySelectorAll("[data-sp-aims]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!ui.draftSpell) return;
      ui.draftSpell.aims = Number(btn.dataset.spAims);
      actions.rerender?.();
    });
  });
  deck.querySelectorAll("[data-sp-steps]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!ui.draftSpell) return;
      ui.draftSpell.steps = Number(btn.dataset.spSteps);
      actions.rerender?.();
    });
  });
  deck.querySelectorAll("[data-sp-split]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!ui.draftSpell) return;
      ui.draftSpell.splitMode = btn.dataset.spSplit === "1";
      ui.draftSpell.splitTargets = [];
      ui.draftSpell.statRay = 0;
      actions.rerender?.();
    });
  });
  deck.querySelectorAll("[data-sp-stat-ray]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!ui.draftSpell) return;
      ui.draftSpell.statRay = Number(btn.dataset.spStatRay);
      actions.rerender?.();
    });
  });
  deck.querySelectorAll("[data-sp-add-ray]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!ui.draftSpell) return;
      const arr = [...(ui.draftSpell.splitTargets || [])];
      if (arr.length < 3) {
        arr.push(btn.dataset.spAddRay);
        ui.draftSpell.splitTargets = arr;
        actions.rerender?.();
      }
    });
  });
  deck.querySelector("#sp-clear-rays")?.addEventListener("click", () => {
    if (!ui.draftSpell) return;
    ui.draftSpell.splitTargets = [];
    actions.rerender?.();
  });
  deck.querySelector("#sp-confirm-split")?.addEventListener("click", () => {
    if (!ui.draftSpell || (ui.draftSpell.splitTargets || []).length !== 3) return;
    actions.submit({
      action: "cast_spell",
      spell: ui.draftSpell.spell,
      split_targets: ui.draftSpell.splitTargets,
      stat_ray: ui.draftSpell.statRay || 0,
    });
  });
  deck.querySelectorAll("[data-sp-multi]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!ui.draftSpell) return;
      const tid = btn.dataset.spMulti;
      const arr = [...(ui.draftSpell.multiTargets || [])];
      const idx = arr.indexOf(tid);
      if (idx >= 0) arr.splice(idx, 1);
      else arr.push(tid);
      ui.draftSpell.multiTargets = arr;
      actions.rerender?.();
    });
  });
  deck.querySelector("#sp-confirm-multi")?.addEventListener("click", () => {
    if (!ui.draftSpell || !(ui.draftSpell.multiTargets || []).length) return;
    actions.submit({
      action: "cast_spell",
      spell: ui.draftSpell.spell,
      targets: ui.draftSpell.multiTargets,
    });
  });
  deck.querySelectorAll("[data-sp-cast-tgt]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!ui.draftSpell) return;
      const payload = {
        action: "cast_spell",
        spell: ui.draftSpell.spell,
        targets: [btn.dataset.spCastTgt],
      };
      if (ui.draftSpell.steps && ui.draftSpell.steps > 1) payload.steps = ui.draftSpell.steps;
      if (ui.draftSpell.aims && ui.draftSpell.aims > 0) payload.aims = ui.draftSpell.aims;
      actions.submit(payload);
    });
  });
  deck.querySelectorAll("[data-sp-dir]").forEach((btn) => {
    btn.addEventListener("mouseenter", () => {
      if (!ui.draftSpell) return;
      ui.draftSpell.hoverDir = btn.dataset.spDir;
      actions.syncBoardOnly?.();
    });
    btn.addEventListener("mouseleave", () => {
      if (!ui.draftSpell) return;
      ui.draftSpell.hoverDir = null;
      actions.syncBoardOnly?.();
    });
    btn.addEventListener("click", () => {
      if (!ui.draftSpell) return;
      const dir = btn.dataset.spDir.split(",").map(Number);
      const payload = { action: "cast_spell", spell: ui.draftSpell.spell, direction: dir };
      if (ui.draftSpell.evokerProtect?.length) {
        payload.evoker_protect = ui.draftSpell.evokerProtect;
      }
      actions.submit(payload);
    });
  });
  deck.querySelector("#sp-clear-wall")?.addEventListener("click", () => {
    if (!ui.draftSpell) return;
    ui.draftSpell.wallCells = [];
    actions.rerender?.();
  });
  deck.querySelector("#sp-confirm-wall")?.addEventListener("click", () => {
    if (!ui.draftSpell || (ui.draftSpell.wallCells || []).length !== 3) return;
    actions.submit({
      action: "cast_spell",
      spell: ui.draftSpell.spell,
      wall_cells: ui.draftSpell.wallCells,
    });
  });
  deck.querySelector("#sp-confirm-instant")?.addEventListener("click", () => {
    if (!ui.draftSpell) return;
    const payload = { action: "cast_spell", spell: ui.draftSpell.spell };
    if (ui.draftSpell.evokerProtect?.length) {
      payload.evoker_protect = ui.draftSpell.evokerProtect;
    }
    actions.submit(payload);
  });

  // Drop sustain & Attack barrier controls
  deck.querySelectorAll("[data-drop-sustain]").forEach((btn) => {
    btn.addEventListener("click", () =>
      actions.submit({ action: "drop_sustain", sustain_id: btn.dataset.dropSustain })
    );
  });
  deck.querySelectorAll("[data-atk-barrier]").forEach((btn) => {
    btn.addEventListener("click", () =>
      actions.submit({
        action: "attack_barrier",
        barrier_id: btn.dataset.atkBarrier,
        steps: Number(btn.dataset.bSteps || 1),
        ranged: false,
      })
    );
  });
  deck.querySelectorAll("[data-shoot-barrier]").forEach((btn) => {
    btn.addEventListener("click", () =>
      actions.submit({
        action: "attack_barrier",
        barrier_id: btn.dataset.shootBarrier,
        ranged: true,
        aims: Number(btn.dataset.bAims || 0),
        hand: btn.dataset.bHand || "",
      })
    );
  });

  deck.querySelectorAll("[data-act]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const act = btn.dataset.act;
      if (act === "attack") actions.submit({ action: "attack", target: btn.dataset.target });
      else if (act === "shoot") actions.submit({ action: "shoot", target: btn.dataset.target });
      else if (act === "sand") actions.submit({ action: "sand", target: btn.dataset.target });
      else if (act === "draw") actions.submit({ action: "draw", loadout: btn.dataset.loadout });
      else if (act === "ability") actions.submit({ action: "ability", name: btn.dataset.name });
      else if (act === "help") actions.submit({ action: "help", target: btn.dataset.target });
      else if (act === "drop_prone") actions.submit({ action: "drop_prone" });
      else if (act === "stand_up") actions.submit({ action: "stand_up" });
      else if (act === "flee") actions.submit({ action: "flee" });
      else if (act === "surrender") actions.submit({ action: "surrender" });
      else if (act === "end") actions.submit({ action: "end" });
    });
  });
  deck.querySelectorAll("[data-batch-atk]").forEach((btn) => {
    btn.addEventListener("click", () => {
      actions.submitBatch([
        { who: req.who, kind: "turn", answer: { action: "attack", target: btn.dataset.batchAtk } },
        { who: req.who, kind: "steps", answer: { steps: Number(btn.dataset.steps) } },
      ]);
    });
  });
  deck.querySelectorAll("[data-batch-shot]").forEach((btn) => {
    btn.addEventListener("click", () => {
      actions.submitBatch([
        { who: req.who, kind: "turn", answer: { action: "shoot", target: btn.dataset.batchShot } },
        { who: req.who, kind: "aim", answer: { aims: Number(btn.dataset.aims) } },
      ]);
    });
  });
}

function _renderStepsDeck(deck, req, f, hints, ui, actions, mustCommit = false) {
  const noWithdraw = Boolean(mustCommit || f.allow_withdraw === false);
  const quotes = f.quotes || [];
  const stepDmg = hints.step_damage || [];
  const formula = hints.weapon_formula ? ` · ${hints.weapon_formula} / step` : "";
  const sweepArcs = f.sweep_arcs || [];
  const selSweepIdx = typeof ui.draftSweepIdx === "number" ? ui.draftSweepIdx : -1;
  const activeArc = selSweepIdx >= 0 && selSweepIdx < sweepArcs.length ? sweepArcs[selSweepIdx] : null;
  const sweepExtra = activeArc ? activeArc.extra_cost : 0;
  const maxStam = f.stamina || 0;

  let sweepHtml = "";
  if (sweepArcs.length) {
    const baseStep1 = quotes[0]?.total || 0;
    const pills = [
      `<button class="btn btn-sm ${activeArc ? "btn-ghost" : "btn-teal"}" data-sweep-idx="-1" data-preview-stam="${baseStep1}">Single Target</button>`,
      ...sweepArcs.map((arc, idx) => {
        const hitList = arc.targets?.length ? `hits ${arc.targets.join(", ")}` : "empty sq";
        const sel = idx === selSweepIdx;
        return `<button class="btn btn-sm ${sel ? "btn-teal" : "btn-ghost"}" data-sweep-idx="${idx}" data-preview-stam="${baseStep1 + arc.extra_cost}" title="Sweep ${arc.cells.map((c) => `(${c[0]},${c[1]})`).join(" -> ")}">Sweep +${arc.cells.length}sq (${hitList} · +${arc.extra_cost}s)</button>`;
      }),
    ];
    sweepHtml = `<div class="preblock-strip"><span class="preblock-label">Sweep step 1:</span>${pills.join("")}</div>`;
  }

  const cards = [
    ...(noWithdraw
      ? []
      : [
          `<button class="option-card" data-steps="0" data-preview-stam="0"><span class="opt-main">0 · Withdraw <kbd>Space</kbd></span><span class="opt-sub">0 stam</span></button>`,
        ]),
    ...quotes.map((q, i) => {
      const total = q.total + sweepExtra;
      if (activeArc && maxStam > 0 && total > maxStam) return "";
      const dmg = stepDmg[i];
      const swTxt = sweepExtra ? ` + ${sweepExtra} sweep` : "";
      return `<button class="option-card" data-steps="${i + 1}" data-preview-stam="${total}">
        <span class="opt-main">${i + 1} step${i ? "s" : ""} <kbd>${i + 1}</kbd></span>
        <span class="opt-sub">${total} stam (${q.parts.join(" + ")}${swTxt})</span>
        ${dmg ? `<span class="opt-dmg">${esc(fmtDmg(dmg))}</span>` : ""}
      </button>`;
    }),
  ].filter(Boolean);
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">Attack Commitment · ${esc(req.who)} → ${esc(f.target)}${esc(formula)}</div>
      <div class="deck-sub">${noWithdraw ? `Keys 1–${quotes.length} to commit (cannot withdraw)` : `Keys 1–${quotes.length} to commit, 0 or Space to withdraw`}</div>
    </div>
    ${sweepHtml}
    <div class="deck-row">${cards.join("")}</div>`;
  deck.querySelectorAll("[data-sweep-idx]").forEach((el) => {
    el.addEventListener("click", () => {
      ui.draftSweepIdx = Number(el.dataset.sweepIdx);
      actions.rerender?.();
    });
  });
  deck.querySelectorAll("[data-steps]").forEach((el) => {
    el.addEventListener("click", () => {
      const steps = Number(el.dataset.steps);
      if (steps > 0 && activeArc) {
        actions.submit({ steps, sweep_cells: activeArc.cells });
      } else {
        actions.submit({ steps });
      }
    });
  });
}

function _renderAimDeck(deck, req, f, hints, ui, actions) {
  const hasSteady = (f.steady_aim_quotes || []).length > 0 && (f.steady_aim_held || 0) > 0;
  const useHold = hasSteady && ui.draftSteadyAim !== false;
  const quotes = useHold ? f.steady_aim_quotes : f.quotes || [];
  const heldSpent = useHold ? f.steady_aim_held_spent || [] : [];
  const aimDmg = hints.aim_damage || [];
  const cov = ["no cover", "half cover", "3/4 cover"][f.cover] || `cover ${f.cover}`;
  const pen = f.penalty ? ` · -${f.penalty} range penalty` : "";
  const steadyHtml = hasSteady
    ? `<div class="preblock-strip">
        <span class="preblock-label">Steady Aim (${f.steady_aim_held} held · ${f.steady_aim_unit}s/aim, 0 esc):</span>
        <button class="btn btn-sm ${useHold ? "btn-teal" : "btn-ghost"}" id="toggle-steady-aim">${useHold ? "✓ Spend Held Stamina" : "Use Ready Stamina Only"}</button>
      </div>`
    : "";
  const cards = quotes.map((q, k) => {
    const miss = k < (f.required || 0);
    const dmg = aimDmg[k];
    const hs = heldSpent[k] || 0;
    const costLabel = hs > 0 ? `${q.total} ready + ${hs} held` : `${q.total} stam (${q.parts.join(" + ")})`;
    return `<button class="option-card ${miss ? "danger" : ""}" data-aims="${k}" data-preview-stam="${q.total}" data-preview-held="${hs}">
      <span class="opt-main">${k} aim${k === 1 ? "" : "s"} <kbd>${k}</kbd>${miss ? " (MISS)" : ""}</span>
      <span class="opt-sub">${esc(costLabel)}</span>
      ${dmg ? `<span class="opt-dmg">${esc(fmtDmg(dmg))}</span>` : ""}
    </button>`;
  });
  const isThrown = Boolean(f.thrown || hints.is_thrown);
  const wName = f.weapon_name || hints.weapon_name || "weapon";
  const aimTitle = isThrown
    ? `Aim Throw (${wName}) · ${req.who} → ${f.target} (${f.band}, ${cov}${pen})`
    : `Aim Shot · ${req.who} → ${f.target} (${f.band}, ${cov}${pen})`;
  const aimSub = [
    `Requires ≥ ${f.required || 0} aim(s) to hit`,
    ...(hints.precise ? ["Precise: aim limit = max(die, FIN)"] : []),
    ...(isThrown ? ["Throwing leaves that hand empty"] : []),
    `Keys 0–${quotes.length - 1}`,
  ].join(" · ");
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">${esc(aimTitle)}</div>
      <div class="deck-sub">${esc(aimSub)}</div>
    </div>
    ${steadyHtml}
    <div class="deck-row">${cards.join("")}</div>`;
  deck.querySelector("#toggle-steady-aim")?.addEventListener("click", () => {
    ui.draftSteadyAim = !useHold;
    actions.rerender?.();
  });
  deck.querySelectorAll("[data-aims]").forEach((el) => {
    el.addEventListener("click", () => {
      const payload = { aims: Number(el.dataset.aims) };
      if (useHold) payload.use_hold = true;
      actions.submit(payload);
    });
  });
}

function _renderBlocksDeck(deck, req, f, hints, ui, tactical, actions, consolidated) {
  const frontier = hints.block_frontier || [];
  const isMental = f.defense_kind === "mental" || Boolean(hints.mental);
  const manual = ui.draftBlock || { perfect: f.free_perfect || 0, grazing: 0 };
  const limitTxt = f.limit != null ? ` · Aim limit ${f.limit} HP` : "";
  const freeTxt = f.free_perfect ? ` · ${f.free_perfect} free perfect` : "";
  const critTxt = f.crit_dice ? ` · ${f.crit_dice} CRIT DICE!` : "";

  const submitBlock = (perfect, grazing) => {
    if (consolidated) {
      actions.submitBatch([
        ...consolidated.pass_prefix,
        { who: req.who, kind: "blocks", answer: { perfect, grazing } },
      ]);
    } else {
      actions.submit({ perfect, grazing });
    }
  };

  // Optional pre-block reactions bar (e.g. Draw Blade, Second Wind, Arcane Shield) consolidated right here!
  let preBlockHtml = "";
  if (consolidated && consolidated.reactions?.length) {
    const btns = [];
    consolidated.reactions.forEach((rx, rIdx) => {
      if (rx.kind === "react_draw") {
        (rx.draws || []).forEach((d) => {
          btns.push(
            `<button class="btn btn-sm" data-pre-rx="${rIdx}" data-pre-draw="${esc(d.loadout)}" data-preview-stam="${d.quote.total}" title="Draw before blocking (updates your defense & block options)">Draw ${esc(d.loadout)} (${d.quote.total}s) <kbd>D</kbd></button>`
          );
        });
      } else if (rx.kind === "ability") {
        const rxFacts = rx.facts || {};
        (rx.options || []).forEach((o) => {
          const baseName = o.name.split(":")[0];
          const note = ABILITY_NOTES[o.name] || ABILITY_NOTES[baseName] ? ` · ${ABILITY_NOTES[o.name] || ABILITY_NOTES[baseName]}` : "";
          const costLbl = _abilityCostLabel(o, rxFacts);
          const heldCost = _abilityHeldCost(o, rxFacts);
          btns.push(
            `<button class="btn btn-sm btn-teal" data-pre-rx="${rIdx}" data-pre-abil="${esc(o.name)}" data-preview-stam="${o.quote.total}" data-preview-held="${heldCost}" title="Trigger before blocking (recalculates your stamina & block options)">${esc(abilLabel(baseName))} (${esc(costLbl)}${esc(note)}) <kbd>U</kbd></button>`
          );
        });
      }
    });
    if (btns.length) {
      preBlockHtml = `<div class="preblock-strip">
        <span class="preblock-label">Before blocking (optional):</span>
        ${btns.join("")}
      </div>`;
    }
  }

  const manualPreviewAttrs = (p, g) => {
    if (!tactical) return "";
    const m = frontier.find((x) => x.perfect === p && x.grazing === g);
    return m ? ` data-preview-stam="${m.cost}" data-preview-hp="${isMental ? 0 : m.injury}"` : "";
  };
  const minP = f.free_perfect || 0;
  const frontierHtml =
    tactical && !ui.showManualBlocks
      ? `<div class="deck-row">
          ${frontier
            .map((o, i) =>
              isMental
                ? `<button class="option-card ${o.threshold >= 5 ? "danger" : ""}" data-blk-p="${o.perfect}" data-blk-g="${o.grazing}" data-preview-stam="${o.cost}" data-preview-hp="0">
                    <span class="opt-main">${o.perfect}P ${o.grazing}G <kbd>${i + 1}</kbd></span>
                    <span class="opt-sub">${o.cost} stam → ${o.unblocked ?? o.injury} force · ${esc(o.effect || "Resisted")}</span>
                  </button>`
                : `<button class="option-card ${o.down ? "danger" : ""}" data-blk-p="${o.perfect}" data-blk-g="${o.grazing}" data-preview-stam="${o.cost}" data-preview-hp="${o.injury}">
                    <span class="opt-main">${o.perfect}P ${o.grazing}G <kbd>${i + 1}</kbd></span>
                    <span class="opt-sub">${o.cost} stam → ${o.injury} HP${o.down ? " (DOWN!)" : ""}</span>
                  </button>`
            )
            .join("")}
          <button class="btn btn-sm btn-ghost" id="toggle-manual-blk">Manual...</button>
        </div>`
      : `<div class="deck-row">
          <div class="stepper-box">
            <span>Perfect:</span>
            <button class="btn btn-sm" id="blk-p-minus"${manualPreviewAttrs(Math.max(minP, manual.perfect - 1), manual.grazing)}>−</button>
            <strong>${manual.perfect}</strong>
            <button class="btn btn-sm" id="blk-p-plus"${manualPreviewAttrs(manual.perfect + 1, manual.grazing)}>+</button>
          </div>
          <div class="stepper-box">
            <span>Grazing:</span>
            <button class="btn btn-sm" id="blk-g-minus"${manualPreviewAttrs(manual.perfect, Math.max(0, manual.grazing - 1))}>−</button>
            <strong>${manual.grazing}</strong>
            <button class="btn btn-sm" id="blk-g-plus"${manualPreviewAttrs(manual.perfect, manual.grazing + 1)}>+</button>
          </div>
          <button class="btn btn-primary btn-sm" id="blk-confirm"${manualPreviewAttrs(manual.perfect, manual.grazing)}>Confirm Blocks <kbd>Space</kbd></button>
          ${
            tactical
              ? `<button class="btn btn-sm btn-ghost" id="toggle-manual-blk">Show Frontier</button>`
              : `<span class="deck-sub">Tabletop Mode: Def ${f.defense}, Arm ${f.armor}, Prior Perfect ${f.prior_perfect}</span>`
          }
        </div>`;

  const defTitle = isMental
    ? `Mental Defense (${req.who}) · ${f.attacker}'s ${hints.spell_name || abilLabel(f.spell || "mental_spell")}`
    : `Defend (${req.who}) · ${f.attacker}'s ${f.spell ? abilLabel(f.spell) : f.ranged ? "Shot" : "Attack"}`;
  const dmgBadge = isMental
    ? `<span class="badge badge-spell">${f.damage} MENTAL FORCE${esc(critTxt)}</span>`
    : `<span class="badge badge-danger">${f.damage} DMG${esc(critTxt)}</span>`;
  const statBadge = isMental
    ? `MDef ${f.defense} · MArm ${f.armor} · Stam ${f.stamina}`
    : `Def ${f.defense} · Arm ${f.armor} · Stam ${f.stamina}${limitTxt}${freeTxt}`;

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>${esc(defTitle)}</span>
        ${dmgBadge}
        <span class="badge">${esc(statBadge)}</span>
      </div>
      <div class="deck-sub">${tactical ? "Pick block directly (1–9) or trigger a pre-block reaction above" : "Tabletop Mode: manual perfect / grazing allocation"}</div>
    </div>
    ${preBlockHtml}
    ${frontierHtml}`;

  deck.querySelectorAll("[data-pre-draw]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const rx = consolidated.reactions[Number(btn.dataset.preRx)];
      actions.submitBatch([
        ...rx.pass_prefix,
        { who: req.who, kind: "react_draw", answer: { action: "draw", loadout: btn.dataset.preDraw } },
      ]);
    });
  });
  deck.querySelectorAll("[data-pre-abil]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const rx = consolidated.reactions[Number(btn.dataset.preRx)];
      actions.submitBatch([
        ...rx.pass_prefix,
        { who: req.who, kind: "ability", answer: { action: "use", name: btn.dataset.preAbil } },
      ]);
    });
  });

  deck.querySelectorAll("[data-blk-p]").forEach((el) => {
    el.addEventListener("click", () =>
      submitBlock(Number(el.dataset.blkP), Number(el.dataset.blkG))
    );
  });
  deck.querySelector("#toggle-manual-blk")?.addEventListener("click", () => actions.toggleManualBlocks());
  deck.querySelector("#blk-p-minus")?.addEventListener("click", () => actions.adjustManualBlock(-1, 0));
  deck.querySelector("#blk-p-plus")?.addEventListener("click", () => actions.adjustManualBlock(1, 0));
  deck.querySelector("#blk-g-minus")?.addEventListener("click", () => actions.adjustManualBlock(0, -1));
  deck.querySelector("#blk-g-plus")?.addEventListener("click", () => actions.adjustManualBlock(0, 1));
  deck.querySelector("#blk-confirm")?.addEventListener("click", () =>
    submitBlock(manual.perfect, manual.grazing)
  );
}

function _buildDashHoldControls(f, ui) {
  const limit = f.hold_limit || 0;
  const targets = f.hold_targets || [];
  if (limit <= 0 || (!targets.length && !f.allow_reach_hold)) return "";
  const draft = ui.draftDashHolds || {};
  const reachVal = f.allow_reach_hold ? Math.min(limit, ui.draftDashReachHold || 0) : 0;
  const indivUsed = Object.values(draft).reduce((a, b) => a + b, 0);
  const used = reachVal > 0 ? reachVal : indivUsed;
  const rem = Math.max(0, limit - used);
  const parts = [];
  if (f.allow_reach_hold) {
    parts.push(
      `<div class="stepper-box">
        <span>Reach:</span>
        <button class="btn btn-sm" id="dash-hold-reach-dec" data-preview-stam="${Math.max(0, reachVal - 1)}" ${reachVal <= 0 ? "disabled" : ""}>−</button>
        <strong>${reachVal}</strong>
        <button class="btn btn-sm" id="dash-hold-reach-inc" data-preview-stam="${Math.min(limit, reachVal + 1)}" ${reachVal >= limit ? "disabled" : ""}>+</button>
      </div>`
    );
  }
  for (const tid of targets) {
    const n = reachVal > 0 ? 0 : draft[tid] || 0;
    const decPreview = Math.max(0, indivUsed - 1);
    const incPreview = Math.min(limit, (reachVal > 0 ? 0 : indivUsed) + 1);
    parts.push(
      `<div class="stepper-box">
        <span>${esc(tid)}:</span>
        <button class="btn btn-sm" data-dh-dec="${esc(tid)}" data-preview-stam="${decPreview}" ${n <= 0 ? "disabled" : ""}>−</button>
        <strong>${n}</strong>
        <button class="btn btn-sm" data-dh-inc="${esc(tid)}" data-preview-stam="${incPreview}" ${rem <= 0 && reachVal === 0 ? "disabled" : ""}>+</button>
      </div>`
    );
  }
  const btnDisabled = used <= 0 ? "disabled" : "";
  return `<div class="preblock-strip">
    <span class="preblock-label">Dash Hold (max ${limit}):</span>
    ${parts.join("")}
    <button class="btn btn-sm btn-teal" id="dash-hold-commit" ${btnDisabled} data-preview-stam="${used}">Hold (${used}s)</button>
  </div>`;
}

function _wireDashHoldControls(deck, f, ui, actions, submitHold) {
  const limit = f.hold_limit || 0;
  if (limit <= 0) return;
  deck.querySelector("#dash-hold-reach-inc")?.addEventListener("click", () => {
    ui.draftDashHolds = {};
    ui.draftDashReachHold = Math.min(limit, (ui.draftDashReachHold || 0) + 1);
    actions.rerender?.();
  });
  deck.querySelector("#dash-hold-reach-dec")?.addEventListener("click", () => {
    ui.draftDashReachHold = Math.max(0, (ui.draftDashReachHold || 0) - 1);
    actions.rerender?.();
  });
  deck.querySelectorAll("[data-dh-inc]").forEach((b) =>
    b.addEventListener("click", () => {
      const tid = b.dataset.dhInc;
      ui.draftDashReachHold = 0;
      const draft = ui.draftDashHolds || {};
      const used = Object.values(draft).reduce((a, v) => a + v, 0);
      if (used < limit) {
        ui.draftDashHolds = { ...draft, [tid]: (draft[tid] || 0) + 1 };
        actions.rerender?.();
      }
    })
  );
  deck.querySelectorAll("[data-dh-dec]").forEach((b) =>
    b.addEventListener("click", () => {
      const tid = b.dataset.dhDec;
      const draft = { ...(ui.draftDashHolds || {}) };
      const cur = draft[tid] || 0;
      if (cur <= 1) delete draft[tid];
      else draft[tid] = cur - 1;
      ui.draftDashHolds = draft;
      actions.rerender?.();
    })
  );
  deck.querySelector("#dash-hold-commit")?.addEventListener("click", () => {
    const reachVal = f.allow_reach_hold ? Math.min(limit, ui.draftDashReachHold || 0) : 0;
    if (reachVal > 0) {
      submitHold({ action: "hold", tokens: {}, reach: reachVal });
    } else {
      const tokens = {};
      for (const [k, v] of Object.entries(ui.draftDashHolds || {})) {
        if (v > 0) tokens[k] = v;
      }
      if (Object.keys(tokens).length) submitHold({ action: "hold", tokens });
    }
  });
}

function _abilityHeldCost(opt, facts = {}) {
  if (opt.name === "bind_the_blade") return 1;
  if (opt.name === "shield_wall_1") return facts.cost_1 ?? 1;
  if (opt.name === "shield_wall_2") return facts.cost_2 ?? 3;
  if (opt.name === "poised_guard_1" && opt.quote.total === 0) return facts.unit_cost ?? 1;
  if (opt.name === "poised_guard_2" && opt.quote.total === 0) return (facts.unit_cost ?? 1) * 2;
  if (opt.name === "poised_guard_3" && opt.quote.total === 0) return (facts.unit_cost ?? 1) * 3;
  return 0;
}

function _abilityCostLabel(opt, facts = {}) {
  const held = _abilityHeldCost(opt, facts);
  if (held > 0) return `${held} held`;
  return `${opt.quote.total}s${opt.strain ? `, +${opt.strain} strain` : ""}`;
}

function _buildFluidReserveControls(f, ui) {
  const sources = f.fluid_sources || {};
  const srcIds = Object.keys(sources);
  const allTargets = f.fluid_targets || [];
  if (!srcIds.length || !allTargets.length) return "";
  const activeSrc =
    ui.draftFluidSource && sources[ui.draftFluidSource] ? ui.draftFluidSource : srcIds[0];
  const avail = sources[activeSrc] || 0;
  const maxShift = Math.max(0, avail - 1);
  if (maxShift <= 0) return "";
  const dstTargets = allTargets.filter((tid) => tid !== activeSrc);
  if (!dstTargets.length) return "";
  const transfers = ui.draftFluidTransfers || {};
  let shifted = 0;
  for (const tid of dstTargets) shifted += transfers[tid] || 0;
  const rem = Math.max(0, maxShift - shifted);
  const srcBtns =
    srcIds.length > 1
      ? srcIds
          .map(
            (sid) =>
              `<button class="btn btn-sm ${sid === activeSrc ? "btn-teal" : "btn-ghost"}" data-fluid-src="${esc(sid)}">${esc(sid)} (${sources[sid]})</button>`
          )
          .join("")
      : `<span class="badge badge-teal">${esc(activeSrc)} (${avail} held → up to ${maxShift} shiftable)</span>`;
  const steppers = dstTargets
    .map((tid) => {
      const n = transfers[tid] || 0;
      return `<div class="stepper-box">
        <span>→ ${esc(tid)}:</span>
        <button class="btn btn-sm" data-fluid-dec="${esc(tid)}" ${n <= 0 ? "disabled" : ""}>−</button>
        <strong>${n}</strong>
        <button class="btn btn-sm" data-fluid-inc="${esc(tid)}" data-preview-held="1" ${rem <= 0 ? "disabled" : ""}>+</button>
      </div>`;
    })
    .join("");
  return `<div class="preblock-strip">
    <span class="preblock-label">Fluid Reserve (spend 1 held on source):</span>
    ${srcBtns}
    ${steppers}
    <button class="btn btn-sm btn-teal" id="fluid-shift-commit" data-preview-held="1" ${shifted <= 0 ? "disabled" : ""} title="Spend 1 held stamina on ${esc(activeSrc)} to shift ${shifted} held stamina onto selected enemies (leaves ${maxShift - shifted} on ${esc(activeSrc)})">Shift ${shifted} (-1 held)</button>
  </div>`;
}

function _wireFluidReserveControls(deck, f, ui, actions, submitFn) {
  const sources = f.fluid_sources || {};
  const srcIds = Object.keys(sources);
  if (!srcIds.length) return;
  const activeSrc =
    ui.draftFluidSource && sources[ui.draftFluidSource] ? ui.draftFluidSource : srcIds[0];
  const maxShift = Math.max(0, (sources[activeSrc] || 0) - 1);
  deck.querySelectorAll("[data-fluid-src]").forEach((b) =>
    b.addEventListener("click", () => {
      ui.draftFluidSource = b.dataset.fluidSrc;
      ui.draftFluidTransfers = {};
      actions.rerender?.();
    })
  );
  deck.querySelectorAll("[data-fluid-inc]").forEach((b) =>
    b.addEventListener("click", () => {
      const tid = b.dataset.fluidInc;
      const cur = ui.draftFluidTransfers || {};
      const used = Object.values(cur).reduce((a, v) => a + v, 0);
      if (used < maxShift) {
        ui.draftFluidSource = activeSrc;
        ui.draftFluidTransfers = { ...cur, [tid]: (cur[tid] || 0) + 1 };
        actions.rerender?.();
      }
    })
  );
  deck.querySelectorAll("[data-fluid-dec]").forEach((b) =>
    b.addEventListener("click", () => {
      const tid = b.dataset.fluidDec;
      const cur = { ...(ui.draftFluidTransfers || {}) };
      const v = cur[tid] || 0;
      if (v <= 1) delete cur[tid];
      else cur[tid] = v - 1;
      ui.draftFluidTransfers = cur;
      actions.rerender?.();
    })
  );
  deck.querySelector("#fluid-shift-commit")?.addEventListener("click", () => {
    const transfers = {};
    for (const [k, v] of Object.entries(ui.draftFluidTransfers || {})) {
      if (v > 0 && k !== activeSrc) transfers[k] = v;
    }
    if (!Object.keys(transfers).length) return;
    ui.draftFluidSource = null;
    ui.draftFluidTransfers = {};
    submitFn({ action: "shift_hold", source: activeSrc, transfers });
  });
}

function _buildOpportunistSlipControls(f, hints, ui) {
  const specs = [
    {
      act: "attack",
      label: "Attack",
      cls: "btn-danger",
      byTarget: hints?.opportunist_slip_by_target || {},
    },
    {
      act: "shoot",
      label: "Shoot",
      cls: "btn-primary",
      byTarget: hints?.opportunist_shot_slip_by_target || {},
    },
    {
      act: "sand",
      label: "Sand",
      cls: "btn-teal",
      byTarget: hints?.opportunist_sand_slip_by_target || {},
    },
  ];
  const maxSq = f.opportunist_slip?.max_squares ?? 1;
  const activeAct = ui.draftSlipAction || "attack";
  const buttons = [];
  let strip = "";
  for (const sp of specs) {
    const targets = Object.keys(sp.byTarget);
    for (const tid of targets) {
      const cells = sp.byTarget[tid] || [];
      const isSel = ui.draftSlipTarget === tid && activeAct === sp.act;
      const btnCls = isSel ? "btn-teal" : sp.cls;
      const hintTxt = cells.length === 1 ? ` (${cells[0][0]},${cells[0][1]})` : ` (${cells.length} sq)`;
      let previewCost = 0;
      if (sp.act === "attack") {
        previewCost = hints?.attack_quotes?.[tid]?.[0]?.total || 0;
      } else if (sp.act === "shoot") {
        const shp = hints?.shot_previews?.[tid];
        const firstValid = shp?.quotes?.find((x) => x.aims >= (shp.required || 0)) || shp?.quotes?.[0];
        previewCost = firstValid?.total || 0;
      } else if (sp.act === "sand") {
        previewCost = f.sand_cost ?? 1;
      }
      buttons.push(
        `<button class="btn btn-sm ${btnCls}" data-opp-slip-act="${sp.act}" data-opp-slip-target="${esc(tid)}" data-preview-stam="${previewCost}" title="Opportunist free slip (up to ${maxSq} sq, no dash cost/escalation; normal OAs apply) + ${sp.label} ${esc(tid)}${previewCost ? ` (${previewCost}s+)` : ""}">Slip → ${sp.label} ${esc(tid)}${esc(hintTxt)}</button>`
      );
      if (isSel) {
        const pills = cells
          .slice(0, 12)
          .map(
            (c) =>
              `<button class="btn btn-sm ${sp.cls}" data-opp-slip-dest="${c[0]},${c[1]}" data-preview-stam="${previewCost}">(${c[0]}, ${c[1]})</button>`
          )
          .join("");
        strip = `<div class="preblock-strip">
          <span class="preblock-label">Opportunist Slip → ${sp.label} ${esc(tid)} (pick square on map or below · free):</span>
          ${pills}
          <button class="btn btn-sm btn-ghost" id="opp-slip-cancel">Cancel <kbd>Esc</kbd></button>
        </div>`;
      }
    }
  }
  return { buttons: buttons.join(""), strip };
}

function _wireOpportunistSlipControls(deck, hints, ui, actions, submitFn) {
  const mapFor = (act) =>
    act === "shoot"
      ? hints?.opportunist_shot_slip_by_target || {}
      : act === "sand"
      ? hints?.opportunist_sand_slip_by_target || {}
      : hints?.opportunist_slip_by_target || {};
  const paths = hints?.opportunist_slip_paths || {};
  const fireSlip = (act, tid, cell) => {
    const key = `${cell[0]},${cell[1]}`;
    const path = paths[key];
    ui.draftSlipTarget = null;
    ui.draftSlipAction = "attack";
    submitFn(
      path
        ? { action: act, target: tid, slip_path: path }
        : { action: act, target: tid, slip_dest: cell }
    );
  };
  deck.querySelectorAll("[data-opp-slip-target]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tid = btn.dataset.oppSlipTarget;
      const act = btn.dataset.oppSlipAct || "attack";
      const cells = mapFor(act)[tid] || [];
      if (cells.length === 1) {
        fireSlip(act, tid, cells[0]);
      } else {
        const same = ui.draftSlipTarget === tid && (ui.draftSlipAction || "attack") === act;
        ui.draftSlipTarget = same ? null : tid;
        ui.draftSlipAction = same ? "attack" : act;
        actions.rerender?.();
      }
    });
  });
  deck.querySelectorAll("[data-opp-slip-dest]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tid = ui.draftSlipTarget;
      if (!tid) return;
      const act = ui.draftSlipAction || "attack";
      const [x, y] = btn.dataset.oppSlipDest.split(",").map(Number);
      fireSlip(act, tid, [x, y]);
    });
  });
  deck.querySelector("#opp-slip-cancel")?.addEventListener("click", () => {
    ui.draftSlipTarget = null;
    ui.draftSlipAction = "attack";
    actions.rerender?.();
  });
}

function _renderDashPhaseDeck(deck, snap, dp, ui, actions) {
  const players = snap.room.players || {};
  const beforeTxt = dp.next_turn_of ? `Before ${dp.next_turn_of}'s turn` : "Between turns";
  const claimNotices = (dp.claims || []).map((c) => {
    const whoLabel =
      c.controller === "ai"
        ? `${c.who} (AI)`
        : `${c.who} (${c.owner ? formatPlayerLabel(c.owner, players) : "Human"})`;
    return `${whoLabel} wants to act`;
  });
  const claimBanner = claimNotices.length
    ? `<span class="badge badge-danger dash-claim-alert">✋ ${esc(claimNotices.join(" · "))}</span>`
    : "";

  // Compact status summary of all units in this dash sub-round (useful in multiplayer)
  const humanCount = new Set(
    (dp.all_units || [])
      .filter((u) => u.controller === "human")
      .map((u) => u.owner || "__open__")
  ).size;
  const statusChips =
    humanCount > 1
      ? `<div class="dash-status-strip">
          ${(dp.all_units || [])
            .filter((u) => u.controller === "human" || u.status === "ai_claim")
            .map((u) => {
              const stLabel =
                u.status === "active"
                  ? "acting"
                  : u.status === "claimed" || u.status === "ai_claim"
                  ? "wants to act"
                  : u.status === "passed"
                  ? "passed"
                  : "deciding";
              const stCls =
                u.status === "claimed" || u.status === "ai_claim" || u.status === "active"
                  ? "is-claimed"
                  : u.status === "passed"
                  ? "is-passed"
                  : "";
              return `<span class="dash-status-chip ${stCls}">${esc(u.id)}: ${stLabel}</span>`;
            })
            .join("")}
        </div>`
      : "";

  // Mode: ACT, ACT_SINGLE, or BUNDLE_CONTINUE
  if (
    (dp.mode === "act" || dp.mode === "act_single" || dp.mode === "bundle_continue") &&
    dp.active_request
  ) {
    const req = dp.active_request;
    const f = req.fields || {};
    const isBundled = dp.mode === "bundle_continue";
    const mustAct = Boolean(dp.must_act);
    const opp = f.opportunist_budget != null ? `Opportunist ${f.opportunist_budget}s` : beforeTxt;
    const pathCost =
      ui.draftPath?.length && f.moves?.price_by_length
        ? f.moves.price_by_length[ui.draftPath.length] ?? 0
        : 0;
    const pathBar =
      ui.draftPath?.length > 0
        ? `<button class="btn btn-sm btn-primary" id="deck-confirm-path" data-preview-stam="${pathCost}">Dash Path (${ui.draftPath.length} sq · ${pathCost}s) <kbd>Space</kbd></button>
           <button class="btn btn-sm btn-ghost" id="deck-clear-path">Clear <kbd>Esc</kbd></button>`
        : "";
    const draws = (f.draws || []).map(
      (d) =>
        `<button class="btn btn-sm" data-dash-act="draw" data-loadout="${esc(d.loadout)}" data-preview-stam="${d.quote.total}">Draw ${esc(d.loadout)} (${d.quote.total}s) <kbd>D</kbd></button>`
    );
    const abils = (f.abilities || []).map((a) => {
      const note = ABILITY_NOTES[a.name] ? ` — ${ABILITY_NOTES[a.name]}` : "";
      const isCollapse = a.name === "fall_incapacitated";
      const costTxt = a.name === "second_wind" ? `${a.quote.total}s · +1 esc` : `${a.quote.total}s`;
      const cls = isCollapse ? "btn btn-sm btn-ghost" : "btn btn-sm btn-teal";
      const kbd = isCollapse ? "" : " <kbd>U</kbd>";
      return `<button class="${cls}" data-dash-act="ability" data-name="${esc(a.name)}" data-preview-stam="${a.quote.total}" title="${esc(abilLabel(a.name) + note)}">${esc(abilLabel(a.name))} (${costTxt})${kbd}</button>`;
    });
    const dashHints = req.hints || {};
    const atks = (f.targets || []).map((t) => {
      const minCost = dashHints.attack_quotes?.[t]?.[0]?.total || 0;
      return `<button class="btn btn-sm btn-danger" data-dash-act="attack" data-target="${esc(t)}" data-preview-stam="${minCost}">Opportunist Attack ${esc(t)}</button>`;
    });
    const slipUi = _buildOpportunistSlipControls(f, dashHints, ui);
    const shots = (f.shots || []).map((t) => {
      const sp = dashHints.shot_previews?.[t];
      const firstValid = sp?.quotes?.find((x) => x.aims >= (sp.required || 0)) || sp?.quotes?.[0];
      const lbl = sp?.is_thrown
        ? `Opportunist Throw ${sp.weapon_name || "weapon"} → ${t}`
        : `Opportunist Shoot ${t}`;
      return `<button class="btn btn-sm btn-primary" data-dash-act="shoot" data-target="${esc(t)}" data-preview-stam="${firstValid?.total || 0}">${esc(lbl)}</button>`;
    });
    const sands = (f.sand_targets || []).map((t) => {
      const cost = f.sand_cost ?? 1;
      return `<button class="btn btn-sm btn-teal" data-dash-act="sand" data-target="${esc(t)}" data-preview-stam="${cost}">Opportunist Sand ${esc(t)} (${cost}s)</button>`;
    });
    const dashSpells = (f.spells || []).map((opt) => {
      const cost = opt.quote?.total ?? 0;
      const susTxt = opt.sustain ? `+${opt.sustain}sus` : "";
      const hasCenter = (opt.centers || []).length > 0;
      return `<button class="btn btn-sm btn-spell" ${hasCenter ? `data-dash-spell="${esc(opt.spell)}"` : `data-dash-spell="${esc(opt.spell)}"`} data-preview-stam="${cost + (opt.sustain || 0)}" title="${esc(opt.name)} (Conjuration Specialist)">✧ ${esc(opt.name)} (${cost}s${susTxt ? ` ${susTxt}` : ""})</button>`;
    });
    const stanceBtns = [];
    if (f.can_drop_prone) {
      const dpCost = f.drop_prone_cost ?? 0;
      stanceBtns.push(
        `<button class="btn btn-sm" data-dash-act="drop_prone" data-preview-stam="${dpCost}" title="Dash in place to drop prone (${dpCost}s)">Drop Prone (${dpCost}s) <kbd>P</kbd></button>`
      );
      if (f.moves) {
        stanceBtns.push(
          `<button class="btn btn-sm ${ui.dropProneAfterMove ? "btn-teal" : "btn-ghost"}" id="deck-toggle-move-prone" title="Drop prone at the end of your dash">${ui.dropProneAfterMove ? "✓ End Dash Prone" : "End Dash Prone"}</button>`
        );
      }
    }
    if (f.stand_up_cost != null) {
      stanceBtns.push(
        `<button class="btn btn-sm btn-teal" data-dash-act="stand_up" data-preview-stam="${f.stand_up_cost}" title="Dash 2 movement squares to stand up from Prone">Stand Up (${f.stand_up_cost}s) <kbd>G</kbd></button>`
      );
    }
    const showBack = dp.mode === "act" && !mustAct && (dp.my_units || []).length >= 1;
    const stateBadge = isBundled
      ? `<span class="badge badge-teal">Continuing activation (uninterruptible)</span>`
      : mustAct
      ? `<span class="badge badge-danger">Committed — take ≥1 action</span>`
      : dp.reopened_by
      ? `<span class="badge badge-danger dash-claim-alert">⚡ Enemy ${esc(dp.reopened_by)} declared — Preempt or Yield</span>`
      : "";
    const subTxt = isBundled
      ? "Chain another dash, draw, ability, or Opportunist action — or press Space when Done"
      : mustAct
      ? "You won dash priority — take at least one dash-phase action (click tile, Draw, Ability, or Opportunist)"
      : f.moves
      ? `Click a highlighted tile to dash (up to ${f.moves.max_squares} sq), or Space to ${dp.reopened_by ? "yield" : "pass"}`
      : `Choose an off-turn action or Space to ${dp.reopened_by ? "yield" : "pass"}`;
    const passBtn = isBundled
      ? `<button class="btn btn-sm btn-primary" id="dash-pass-one">Done <kbd>Space</kbd></button>`
      : mustAct
      ? ""
      : `<button class="btn btn-sm btn-primary" id="dash-pass-one">${dp.reopened_by ? "Yield" : `Pass ${esc(req.who)}`} <kbd>Space</kbd></button>`;

    deck.innerHTML = `
      <div class="deck-header">
        <div class="deck-title">
          <span>Dash Phase · ${esc(req.who)}</span>
          <span class="badge badge-accent">${esc(opp)}</span>
          ${stateBadge}
          ${claimBanner}
        </div>
        <div class="deck-sub">${esc(subTxt)}</div>
        ${statusChips}
      </div>
      ${_buildDashHoldControls(f, ui)}
      ${_buildFluidReserveControls(f, ui)}
      ${slipUi.strip}
      <div class="deck-row">
        ${pathBar}
        ${draws.join("")}
        ${abils.join("")}
        ${atks.join("")}
        ${sands.join("")}
        ${slipUi.buttons}
        ${shots.join("")}
        ${dashSpells.join("")}
        ${stanceBtns.join("")}
        ${passBtn}
        ${
          showBack
            ? `<button class="btn btn-sm btn-ghost" id="dash-back" title="Return to character picker without passing">Back <kbd>Esc</kbd></button>`
            : ""
        }
        ${
          !isBundled && !mustAct
            ? `<button class="btn btn-sm btn-ghost" id="deck-autopass-now" title="Pass now and auto-pass future off-turn dash phases for ${esc(req.who)}">Auto-Pass Future</button>`
            : ""
        }
      </div>`;

    deck.querySelector("#deck-confirm-path")?.addEventListener("click", () => actions.confirmDraftPath());
    deck.querySelector("#deck-clear-path")?.addEventListener("click", () => actions.clearDraftPath());
    deck
      .querySelector("#deck-toggle-move-prone")
      ?.addEventListener("click", () => actions.toggleDropProneAfterMove());
    deck.querySelector("#dash-pass-one")?.addEventListener("click", () => actions.dashPass(req.who));
    deck.querySelector("#dash-back")?.addEventListener("click", () => actions.dashUnclaim());
    deck.querySelector("#deck-autopass-now")?.addEventListener("click", () =>
      actions.enableAutoPassAndPass(req.who)
    );
    deck.querySelectorAll("[data-dash-spell]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const spId = btn.dataset.dashSpell;
        const opt = (f.spells || []).find((o) => o.spell === spId);
        if (!opt) return;
        if ((opt.centers || []).length === 1) {
          actions.dashAct(req.who, { action: "cast_spell", spell: spId, center: opt.centers[0] });
        } else if ((opt.targets || []).length === 1) {
          actions.dashAct(req.who, { action: "cast_spell", spell: spId, targets: [opt.targets[0]] });
        } else if ((opt.centers || []).length > 1) {
          actions.dashAct(req.who, { action: "cast_spell", spell: spId, center: opt.centers[0] });
        } else {
          actions.dashAct(req.who, { action: "cast_spell", spell: spId });
        }
      });
    });
    deck.querySelectorAll("[data-dash-act]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const act = btn.dataset.dashAct;
        if (act === "draw") actions.dashAct(req.who, { action: "draw", loadout: btn.dataset.loadout });
        else if (act === "ability")
          actions.dashAct(req.who, { action: "ability", name: btn.dataset.name });
        else if (act === "attack")
          actions.dashAct(req.who, { action: "attack", target: btn.dataset.target });
        else if (act === "shoot")
          actions.dashAct(req.who, { action: "shoot", target: btn.dataset.target });
        else if (act === "sand")
          actions.dashAct(req.who, { action: "sand", target: btn.dataset.target });
        else if (act === "drop_prone") actions.dashAct(req.who, { action: "drop_prone" });
        else if (act === "stand_up") actions.dashAct(req.who, { action: "stand_up" });
      });
    });
    _wireDashHoldControls(deck, f, ui, actions, (payload) => actions.dashAct(req.who, payload));
    _wireFluidReserveControls(deck, f, ui, actions, (payload) => actions.dashAct(req.who, payload));
    _wireOpportunistSlipControls(deck, dashHints, ui, actions, (payload) =>
      actions.dashAct(req.who, payload)
    );
    return;
  }

  // Mode: CHOOSE — Space passes all your characters; 1..N picks a character to dash/act!
  if (dp.mode === "choose") {
    const selectable = (dp.my_units || []).filter(
      (u) => u.status === "undecided" || u.status === "claimed"
    );
    const charButtons = selectable.map((u, i) => {
      const extras = [];
      if (u.abilities?.length) extras.push(...u.abilities.map((a) => `✦ ${abilLabel(a)}`));
      if (u.opportunist) extras.push("✦ opportunist");
      if (u.fluid_reserve) extras.push("✦ fluid reserve");
      if (u.draws?.length) extras.push(`draw`);
      const blocked = u.blocked_by?.length
        ? `waits on ${u.blocked_by.map((b) => b.who).join(", ")}`
        : "";
      const sub = [u.can_move ? `${u.max_squares} sq` : null, ...extras, blocked]
        .filter(Boolean)
        .join(" · ");
      const keyBadge = i < 9 ? `<kbd>${i + 1}</kbd>` : "";
      return `<button class="btn btn-sm dash-char-btn" data-dash-claim="${esc(u.id)}" title="${esc(sub || "Act in dash phase")}">
        <span>${esc(u.id)}</span>
        ${sub ? `<span class="dash-char-sub">${esc(sub)}</span>` : ""}
        ${keyBadge}
      </button>`;
    });
    const passLabel = dp.reopened_by
      ? `Yield to ${dp.reopened_by}`
      : selectable.length > 1
      ? `Pass All (${selectable.length})`
      : "Pass";
    const reopenBadge = dp.reopened_by
      ? `<span class="badge badge-danger dash-claim-alert">⚡ Enemy ${esc(dp.reopened_by)} declared — Preempt or Yield</span>`
      : "";

    deck.innerHTML = `
      <div class="deck-header">
        <div class="deck-title">
          <span>Dash Phase</span>
          <span class="badge badge-accent">${esc(beforeTxt)}</span>
          ${reopenBadge}
          ${claimBanner}
        </div>
        <div class="deck-sub">${dp.reopened_by ? `Enemy ${esc(dp.reopened_by)} wants to act — press Space to yield, or pick a character (1–${selectable.length}) to preempt (must take ≥1 action).` : `Press Space to pass, or pick a character (1–${selectable.length} / click unit on map) to dash or react. Highest initiative goes first on ties.`}</div>
        ${statusChips}
      </div>
      <div class="deck-row">
        <button class="btn btn-sm btn-primary" id="dash-pass-all">${esc(passLabel)} <kbd>Space</kbd></button>
        ${charButtons.join("")}
      </div>`;

    deck.querySelector("#dash-pass-all")?.addEventListener("click", () => actions.dashPass());
    deck.querySelectorAll("[data-dash-claim]").forEach((btn) => {
      const cid = btn.dataset.dashClaim;
      btn.addEventListener("click", () => actions.dashClaim(cid));
      btn.addEventListener("mouseenter", () => actions.hoverUnit?.(cid));
      btn.addEventListener("mouseleave", () => actions.hoverUnit?.(null));
    });
    return;
  }

  // Mode: WAITING_CLAIM — you raised your hand for a lower-init unit; waiting on higher init
  if (dp.mode === "waiting_claim") {
    const claimed = (dp.my_units || []).filter((u) => u.status === "claimed");
    const first = claimed[0];
    const blockers = (first?.blocked_by || [])
      .map((b) =>
        b.controller === "ai"
          ? `${b.who} (AI)`
          : `${b.who} (${b.owner ? formatPlayerLabel(b.owner, players) : "Human"})`
      )
      .join(", ");
    deck.innerHTML = `
      <div class="deck-header">
        <div class="deck-title">
          <span>Dash Phase · Raised Hand: ${esc(claimed.map((c) => c.id).join(", "))}</span>
          <span class="badge badge-accent">${esc(beforeTxt)}</span>
          ${claimBanner}
        </div>
        <div class="deck-sub">Waiting on higher initiative (${esc(blockers || "other players")}) to pass or go first...</div>
        ${statusChips}
      </div>
      <div class="deck-row">
        <button class="btn btn-sm btn-ghost" id="dash-unclaim">Cancel Claim <kbd>Esc</kbd></button>
        <button class="btn btn-sm btn-primary" id="dash-pass-instead">Pass Instead <kbd>Space</kbd></button>
      </div>`;
    deck.querySelector("#dash-unclaim")?.addEventListener("click", () => actions.dashUnclaim());
    deck.querySelector("#dash-pass-instead")?.addEventListener("click", () => actions.dashPass());
    return;
  }

  // Mode: WAITING_PASSED — you already passed, waiting on remaining players
  if (dp.mode === "waiting_passed") {
    const waitingOn = (dp.all_units || [])
      .filter((u) => u.status === "undecided" || u.status === "claimed")
      .map((u) => `${u.id} (${u.owner ? formatPlayerLabel(u.owner, players) : "Human"})`)
      .join(", ");
    deck.innerHTML = `
      <div class="deck-header">
        <div class="deck-title">
          <span>Dash Phase · You Passed</span>
          <span class="badge badge-accent">${esc(beforeTxt)}</span>
          ${claimBanner}
        </div>
        <div class="deck-sub">Waiting on: ${esc(waitingOn || "other players")}</div>
        ${statusChips}
      </div>
      <div class="deck-row">
        <button class="btn btn-sm btn-ghost" id="dash-unclaim">Undo Pass <kbd>Esc</kbd></button>
      </div>`;
    deck.querySelector("#dash-unclaim")?.addEventListener("click", () => actions.dashUnclaim());
    return;
  }

  // Mode: WAITING_OTHER — another player won priority and is executing their dash right now
  if (dp.mode === "waiting_other") {
    const ownerName = dp.active_owner ? formatPlayerLabel(dp.active_owner, players) : "another player";
    deck.innerHTML = `
      <div class="deck-header">
        <div class="deck-title">
          <span>Dash Phase · ${esc(ownerName)} acting with ${esc(dp.active_who)}...</span>
          <span class="badge badge-accent">${esc(beforeTxt)}</span>
        </div>
        <div class="deck-sub">A dash is under way (cannot interrupt). A fresh dash round opens once ${esc(dp.active_who)} finishes.</div>
        ${statusChips}
      </div>`;
    return;
  }

  // Mode: SPECTATING
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>Dash Phase · ${esc(beforeTxt)}</span>
        ${claimBanner}
      </div>
      <div class="deck-sub">Players are deciding whether to dash...</div>
      ${statusChips}
    </div>`;
}

function _renderOffTurnDeck(deck, req, f, hints, ui, squad, actions) {
  const opp = f.opportunist_budget != null ? `Opportunist budget ${f.opportunist_budget}s` : "Between turns";
  const pathCost =
    ui.draftPath?.length && f.moves?.price_by_length
      ? f.moves.price_by_length[ui.draftPath.length] ?? 0
      : 0;
  const pathBar =
    ui.draftPath?.length > 0
      ? `<button class="btn btn-sm btn-primary" id="deck-confirm-path" data-preview-stam="${pathCost}">Dash Path (${ui.draftPath.length} sq · ${pathCost}s) <kbd>Space</kbd></button>
         <button class="btn btn-sm btn-ghost" id="deck-clear-path">Clear <kbd>Esc</kbd></button>`
      : "";
  const draws = (f.draws || []).map(
    (d) => `<button class="btn btn-sm" data-act="draw" data-loadout="${esc(d.loadout)}" data-preview-stam="${d.quote.total}">Draw ${esc(d.loadout)} (${d.quote.total}s) <kbd>D</kbd></button>`
  );
  const abils = (f.abilities || []).map((a) => {
    const note = ABILITY_NOTES[a.name] ? ` — ${ABILITY_NOTES[a.name]}` : "";
    const isCollapse = a.name === "fall_incapacitated";
    const costTxt = a.name === "second_wind" ? `${a.quote.total}s · +1 esc` : `${a.quote.total}s`;
    const cls = isCollapse ? "btn btn-sm btn-ghost" : "btn btn-sm btn-teal";
    const kbd = isCollapse ? "" : " <kbd>U</kbd>";
    return `<button class="${cls}" data-act="ability" data-name="${esc(a.name)}" data-preview-stam="${a.quote.total}" title="${esc(abilLabel(a.name) + note)}">${esc(abilLabel(a.name))} (${costTxt})${kbd}</button>`;
  });
  const atks = (f.targets || []).map((t) => {
    const minCost = hints.attack_quotes?.[t]?.[0]?.total || 0;
    return `<button class="btn btn-sm btn-danger" data-act="attack" data-target="${esc(t)}" data-preview-stam="${minCost}">Opportunist Attack ${esc(t)}</button>`;
  });
  const slipUi = _buildOpportunistSlipControls(f, hints, ui);
  const shots = (f.shots || []).map((t) => {
    const sp = hints.shot_previews?.[t];
    const firstValid = sp?.quotes?.find((x) => x.aims >= (sp.required || 0)) || sp?.quotes?.[0];
    const lbl = sp?.is_thrown
      ? `Opportunist Throw ${sp.weapon_name || "weapon"} → ${t}`
      : `Opportunist Shoot ${t}`;
    return `<button class="btn btn-sm btn-primary" data-act="shoot" data-target="${esc(t)}" data-preview-stam="${firstValid?.total || 0}">${esc(lbl)}</button>`;
  });
  const sands = (f.sand_targets || []).map((t) => {
    const cost = f.sand_cost ?? 1;
    return `<button class="btn btn-sm btn-teal" data-act="sand" data-target="${esc(t)}" data-preview-stam="${cost}">Opportunist Sand ${esc(t)} (${cost}s)</button>`;
  });

  const squadHtml =
    squad.length >= 2
      ? `<div class="squad-strip" title="Click another of your characters to skip ahead to them in this dash phase">
          ${squad
            .map(
              (cid, i) =>
                `<button class="squad-pill ${i === 0 ? "active" : ""}" data-squad-jump="${i}">${esc(cid)}</button>`
            )
            .join("")}
        </div>`
      : "";

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>Off-Turn / Dash · ${esc(req.who)}</span>
        <span class="badge badge-accent">${esc(opp)}</span>
        ${squadHtml}
      </div>
      <div class="deck-sub">${f.moves ? `Click tile to dash (up to ${f.moves.max_squares} sq) or Space to pass` : "Pass or react"}</div>
    </div>
    ${_buildDashHoldControls(f, ui)}
    ${_buildFluidReserveControls(f, ui)}
    ${slipUi.strip}
    <div class="deck-row">
      ${pathBar}
      ${draws.join("")}
      ${abils.join("")}
      ${atks.join("")}
      ${sands.join("")}
      ${slipUi.buttons}
      ${shots.join("")}
      <button class="btn btn-sm btn-primary" data-act="pass">Pass ${esc(req.who)} <kbd>Space</kbd></button>
      ${
        squad.length >= 2
          ? `<button class="btn btn-sm btn-teal" id="deck-pass-all">Pass All (${squad.length}) <kbd>Shift+Space</kbd></button>`
          : ""
      }
      <button class="btn btn-sm btn-ghost" id="deck-autopass-now" title="Pass now and auto-pass future off-turn dash phases for ${esc(req.who)}">
        Auto-Pass Future
      </button>
    </div>`;

  deck.querySelector("#deck-confirm-path")?.addEventListener("click", () => actions.confirmDraftPath());
  deck.querySelector("#deck-clear-path")?.addEventListener("click", () => actions.clearDraftPath());
  deck.querySelector("#deck-autopass-now")?.addEventListener("click", () =>
    actions.enableAutoPassAndPass(req.who)
  );
  deck.querySelector("#deck-pass-all")?.addEventListener("click", () =>
    actions.submitBatch(
      squad.map((cid) => ({ who: cid, kind: "off_turn", answer: { action: "pass" } }))
    )
  );
  deck.querySelectorAll("[data-squad-jump]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.squadJump);
      if (idx <= 0) return;
      actions.submitBatch(
        squad.slice(0, idx).map((cid) => ({ who: cid, kind: "off_turn", answer: { action: "pass" } }))
      );
    });
  });
  deck.querySelectorAll("[data-act]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const act = btn.dataset.act;
      if (act === "pass") actions.submit({ action: "pass" });
      else if (act === "draw") actions.submit({ action: "draw", loadout: btn.dataset.loadout });
      else if (act === "ability") actions.submit({ action: "ability", name: btn.dataset.name });
      else if (act === "attack") actions.submit({ action: "attack", target: btn.dataset.target });
      else if (act === "shoot") actions.submit({ action: "shoot", target: btn.dataset.target });
      else if (act === "sand") actions.submit({ action: "sand", target: btn.dataset.target });
    });
  });
  _wireDashHoldControls(deck, f, ui, actions, (payload) => actions.submit(payload));
  _wireFluidReserveControls(deck, f, ui, actions, (payload) => actions.submit(payload));
  _wireOpportunistSlipControls(deck, hints, ui, actions, (payload) => actions.submit(payload));
}

function _renderHoldsDeck(deck, req, f, hints, ui, tactical, actions) {
  const draft = ui.draftHolds || {};
  const maxStam = f.stamina || 0;
  const allySet = new Set(hints?.ally_targets || []);
  const reachVal = f.allow_reach_hold ? Math.min(maxStam, ui.draftReachHold || 0) : 0;
  const indivUsed = Object.values(draft).reduce((a, b) => a + b, 0);
  const used = reachVal > 0 ? reachVal : indivUsed;
  const rem = maxStam - used;
  const reachStepper = f.allow_reach_hold
    ? `<div class="stepper-box" title="Hold the Line: cover every enemy in your entire reach instead of individual targets">
        <span><strong>Entire Reach</strong>:</span>
        <button class="btn btn-sm" id="hold-reach-dec" data-preview-stam="${Math.max(0, reachVal - 1)}" ${reachVal <= 0 ? "disabled" : ""}>−</button>
        <strong>${reachVal}</strong>
        <button class="btn btn-sm" id="hold-reach-inc" data-preview-stam="${Math.min(maxStam, reachVal + 1)}" ${reachVal >= maxStam ? "disabled" : ""}>+</button>
      </div>`
    : "";
  const steppers = (f.targets || []).map((tid) => {
    const n = reachVal > 0 ? 0 : draft[tid] || 0;
    const isAlly = allySet.has(tid);
    const lbl = isAlly ? `${esc(tid)} <small>(Ally · Shield Wall)</small>` : esc(tid);
    const decPreview = Math.max(0, indivUsed - 1);
    const incPreview = Math.min(maxStam, (reachVal > 0 ? 0 : indivUsed) + 1);
    return `<div class="stepper-box" ${isAlly ? 'title="Shield Wall: hold stamina on an ally to lend 1–2 Step-4 shield blocks"' : ""}>
      <span>${lbl}:</span>
      <button class="btn btn-sm" data-hold-dec="${esc(tid)}" data-preview-stam="${decPreview}" ${n <= 0 ? "disabled" : ""}>−</button>
      <strong>${n}</strong>
      <button class="btn btn-sm" data-hold-inc="${esc(tid)}" data-preview-stam="${incPreview}" ${rem <= 0 && reachVal === 0 ? "disabled" : ""}>+</button>
    </div>`;
  });

  const primaryLabel =
    reachVal > 0
      ? `Hold Entire Reach (${reachVal})`
      : used > 0
      ? `Confirm Holds (${used})`
      : "Hold None";
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>Set Holds · ${esc(req.who)}</span>
        <span class="badge badge-accent">Held ${used} / ${maxStam} (Ready left: ${rem})</span>
      </div>
      <div class="deck-sub">${tactical ? "Click enemies on board or adjust below, then press Space" : "Tabletop Mode: drag Ready chips onto enemy tokens, then press Space"}</div>
    </div>
    <div class="deck-row">
      ${reachStepper}
      ${steppers.join("")}
      <button class="btn btn-sm btn-primary" id="holds-confirm" data-preview-stam="${used}">${primaryLabel} <kbd>Space</kbd></button>
      ${used > 0 ? `<button class="btn btn-sm btn-ghost" id="holds-clear">Clear <kbd>Esc</kbd></button>` : ""}
    </div>`;

  deck.querySelector("#hold-reach-inc")?.addEventListener("click", () => {
    ui.draftHolds = {};
    ui.draftReachHold = Math.min(maxStam, (ui.draftReachHold || 0) + 1);
    actions.rerender?.();
  });
  deck.querySelector("#hold-reach-dec")?.addEventListener("click", () => {
    ui.draftReachHold = Math.max(0, (ui.draftReachHold || 0) - 1);
    actions.rerender?.();
  });
  deck.querySelectorAll("[data-hold-inc]").forEach((b) =>
    b.addEventListener("click", () => {
      ui.draftReachHold = 0;
      actions.adjustHold(b.dataset.holdInc, 1);
    })
  );
  deck.querySelectorAll("[data-hold-dec]").forEach((b) =>
    b.addEventListener("click", () => actions.adjustHold(b.dataset.holdDec, -1))
  );
  deck.querySelector("#holds-confirm")?.addEventListener("click", () => {
    if (reachVal > 0) actions.submit({ tokens: {}, reach: reachVal });
    else actions.submit({ tokens: draft });
  });
  deck.querySelector("#holds-clear")?.addEventListener("click", () => {
    ui.draftReachHold = 0;
    actions.clearHolds();
  });
}

function _renderAvoidDeck(deck, req, f, hints, ui, actions) {
  const chosen = new Set(ui.draftAvoid || []);
  const per = hints.avoid_costs?.per_enemy || {};
  let selectedCost = 0;
  for (const eid of chosen) selectedCost += per[eid]?.total || 0;
  const tfStr = f.tear_free_str || 0;
  const maxHp = f.max_hp_pay || 0;
  const maxUsefulHp =
    tfStr > 0 && selectedCost > 0 ? Math.min(maxHp, Math.ceil(selectedCost / tfStr)) : 0;
  const hpPay = Math.min(maxUsefulHp, ui.draftTearFreeHp || 0);
  const stamDue = Math.max(0, selectedCost - hpPay * tfStr);

  const chips = (f.enemies || []).map((eid) => {
    const info = per[eid];
    const costTxt = info
      ? info.held
        ? `${info.base}+${info.held}=${info.total}s`
        : `${info.total}s`
      : "";
    const sel = chosen.has(eid);
    const nextSelCost = Math.max(0, sel ? selectedCost - (info?.total || 0) : selectedCost + (info?.total || 0));
    const nextMaxHp = tfStr > 0 && nextSelCost > 0 ? Math.min(maxHp, Math.ceil(nextSelCost / tfStr)) : 0;
    const nextHp = Math.min(nextMaxHp, hpPay);
    const nextStam = Math.max(0, nextSelCost - nextHp * tfStr);
    return `<button class="option-card ${sel ? "selected" : ""}" data-avoid-toggle="${esc(eid)}" data-preview-stam="${nextStam}" data-preview-hp="${nextHp}">
      <span class="opt-main">${sel ? "✓ " : ""}${esc(eid)}</span>
      <span class="opt-sub">${esc(costTxt)}</span>
    </button>`;
  });

  const decHp = Math.max(0, hpPay - 1);
  const decStam = Math.max(0, selectedCost - decHp * tfStr);
  const incHp = Math.min(maxUsefulHp, hpPay + 1);
  const incStam = Math.max(0, selectedCost - incHp * tfStr);
  const tfHtml =
    tfStr > 0 && maxHp > 0
      ? `<div class="stepper-box" title="Tear Free: each 1 HP covers up to ${tfStr} stamina (ends your holds; cannot incapacitate you)">
          <span>Tear Free HP (1HP=${tfStr}s):</span>
          <button class="btn btn-sm" id="tf-hp-dec" data-preview-stam="${decStam}" data-preview-hp="${decHp}" ${hpPay <= 0 ? "disabled" : ""}>−</button>
          <strong>${hpPay}</strong>
          <button class="btn btn-sm" id="tf-hp-inc" data-preview-stam="${incStam}" data-preview-hp="${incHp}" ${hpPay >= maxUsefulHp ? "disabled" : ""}>+</button>
        </div>`
      : "";

  const primaryLabel =
    chosen.size > 0
      ? hpPay > 0
        ? `Pay Selected (${hpPay} HP + ${stamDue}s)`
        : `Pay Selected (${selectedCost}s)`
      : "Pay None";
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>Avoid Opportunity Attacks · ${esc(req.who)} leaving (${f.leaving?.[0]},${f.leaving?.[1]})</span>
        <span class="badge badge-teal">Stam ${f.stamina}</span>
      </div>
      <div class="deck-sub">Toggle enemies to pay off (all: ${hints.avoid_costs?.all_total ?? "?"}s), then press Space</div>
    </div>
    <div class="deck-row">
      ${chips.join("")}
      ${tfHtml}
      <button class="btn btn-sm btn-primary" id="avoid-confirm" data-preview-stam="${stamDue}" data-preview-hp="${hpPay}">${primaryLabel} <kbd>Space</kbd></button>
      <button class="btn btn-sm" id="avoid-all" data-preview-stam="${hints.avoid_costs?.all_total ?? 0}">Pay All (${hints.avoid_costs?.all_total ?? "?"}s) <kbd>A</kbd></button>
    </div>`;

  deck.querySelectorAll("[data-avoid-toggle]").forEach((b) =>
    b.addEventListener("click", () => actions.toggleAvoid(b.dataset.avoidToggle))
  );
  deck.querySelector("#tf-hp-inc")?.addEventListener("click", () => {
    ui.draftTearFreeHp = Math.min(maxUsefulHp, hpPay + 1);
    actions.rerender?.();
  });
  deck.querySelector("#tf-hp-dec")?.addEventListener("click", () => {
    ui.draftTearFreeHp = Math.max(0, hpPay - 1);
    actions.rerender?.();
  });
  deck.querySelector("#avoid-confirm")?.addEventListener("click", () => {
    const payload = { enemies: [...chosen] };
    if (hpPay > 0) payload.hp_pay = hpPay;
    actions.submit(payload);
  });
  deck.querySelector("#avoid-all")?.addEventListener("click", () =>
    actions.submit({ enemies: [...(f.enemies || [])] })
  );
}

export function computeOaHeldSplit(opt, q, f, ui) {
  const maxTokens = f.tokens || 0;
  if (!maxTokens) return { useHeld: 0, readySpend: q.total, isMinClamped: false };
  if (opt.held_only) return { useHeld: q.total, readySpend: 0, isMinClamped: false };
  const maxHeld = Math.min(maxTokens, q.total);
  if (!f.allow_hold_choice) {
    return { useHeld: maxHeld, readySpend: q.total - maxHeld, isMinClamped: false };
  }
  const heldCap =
    ui?.draftOaHeldCap == null
      ? maxTokens
      : Math.max(0, Math.min(maxTokens, ui.draftOaHeldCap));
  const readyStam = f.ready_stamina ?? 999;
  const maxReady = opt.ready_cap == null ? readyStam : Math.min(opt.ready_cap, readyStam);
  const minHeld = Math.max(0, q.total - maxReady);
  const useHeld = Math.min(maxHeld, Math.max(minHeld, heldCap));
  return {
    useHeld,
    readySpend: q.total - useHeld,
    isMinClamped: heldCap < minHeld,
  };
}

function _renderTakeOADeck(deck, req, f, hints, ui, actions) {
  const maxTokens = f.tokens || 0;
  const canChooseHold = Boolean(f.allow_hold_choice && maxTokens > 0);
  const heldCap = canChooseHold
    ? ui?.draftOaHeldCap == null
      ? maxTokens
      : Math.max(0, Math.min(maxTokens, ui.draftOaHeldCap))
    : maxTokens;
  const heldTxt = maxTokens
    ? canChooseHold
      ? ` · ${maxTokens} held available (choose held vs ready split)`
      : ` · ${maxTokens} held token(s) spent first`
    : "";
  const capTxt = f.cap != null ? `base cap ${f.cap}` : "no cap";
  const oaDmg = hints.oa_damage || {};

  const holdSelector = canChooseHold
    ? `<div class="oa-hold-controls">
        <div class="stepper-box" title="Maximum held stamina to spend on this OA (defaults to spending held stamina first; lower to spend ready stamina within your base OA cap and keep your hold)">
          <span>Use Held (max ${maxTokens}):</span>
          <button class="btn btn-sm" id="oa-held-dec" ${heldCap <= 0 ? "disabled" : ""}>−</button>
          <strong>${heldCap}</strong>
          <button class="btn btn-sm" id="oa-held-inc" ${heldCap >= maxTokens ? "disabled" : ""}>+</button>
        </div>
        <button class="btn btn-sm ${heldCap === maxTokens ? "btn-teal" : "btn-ghost"}" id="oa-held-all" title="Spend held stamina first (default)">Held First</button>
        <button class="btn btn-sm ${heldCap === 0 ? "btn-teal" : "btn-ghost"}" id="oa-held-keep" title="Spend ready stamina up to your base OA cap first to preserve your hold">Keep Hold (0)</button>
      </div>`
    : "";

  const cards = [
    `<button class="option-card" data-oa-w="main" data-oa-k="0" data-preview-stam="0"><span class="opt-main">Decline <kbd>Space</kbd></span><span class="opt-sub">0 stam</span></button>`,
  ];
  (f.options || []).forEach((opt, optIdx) => {
    const dmgs = oaDmg[opt.weapon] || [];
    (opt.quotes || []).forEach((q, idx) => {
      const k = idx + 1;
      const keyBadge = optIdx === 0 && k <= 9 ? `<kbd>${k}</kbd>` : "";
      const split = computeOaHeldSplit(opt, q, f, ui);
      const splitTxt = maxTokens
        ? opt.held_only
          ? ` · ${split.useHeld} held only`
          : ` · ${split.useHeld} held${split.isMinClamped ? " (min)" : ""} + ${split.readySpend} ready`
        : "";
      const dmg = dmgs[idx];
      const useHeldAttr = canChooseHold ? ` data-oa-use-held="${split.useHeld}"` : "";
      cards.push(
        `<button class="option-card" data-oa-w="${esc(opt.weapon)}" data-oa-k="${k}"${useHeldAttr} data-preview-stam="${split.readySpend}" data-preview-held="${split.useHeld}">
          <span class="opt-main">${esc(opt.name)} · ${k} step${k > 1 ? "s" : ""} ${keyBadge}</span>
          <span class="opt-sub">${q.total} stam (${q.parts.join("+")})${splitTxt}</span>
          ${dmg ? `<span class="opt-dmg">${esc(fmtDmg(dmg))}</span>` : ""}
        </button>`
      );
    });
  });

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">Opportunity Attack · ${esc(req.who)} → ${esc(f.target)} leaving (${f.leaving?.[0]},${f.leaving?.[1]})</div>
      <div class="deck-sub">${esc(capTxt)}${esc(heldTxt)} · Keys 1–9 or Space/0 to decline</div>
    </div>
    ${holdSelector}
    <div class="deck-row">${cards.join("")}</div>`;

  deck.querySelector("#oa-held-dec")?.addEventListener("click", () => {
    ui.draftOaHeldCap = Math.max(0, heldCap - 1);
    actions.rerender?.();
  });
  deck.querySelector("#oa-held-inc")?.addEventListener("click", () => {
    ui.draftOaHeldCap = Math.min(maxTokens, heldCap + 1);
    actions.rerender?.();
  });
  deck.querySelector("#oa-held-all")?.addEventListener("click", () => {
    ui.draftOaHeldCap = maxTokens;
    actions.rerender?.();
  });
  deck.querySelector("#oa-held-keep")?.addEventListener("click", () => {
    ui.draftOaHeldCap = 0;
    actions.rerender?.();
  });
  deck.querySelectorAll("[data-oa-k]").forEach((b) =>
    b.addEventListener("click", () => {
      const steps = Number(b.dataset.oaK);
      const payload = { weapon: b.dataset.oaW, steps };
      if (steps > 0 && b.dataset.oaUseHeld != null) {
        payload.use_held = Number(b.dataset.oaUseHeld);
      }
      actions.submit(payload);
    })
  );
}

function _renderDiveDeck(deck, req, f, ui, actions) {
  const staying =
    f.defense != null
      ? `Staying: block ${f.damage} vs Def ${f.defense}${f.armor != null ? `, Arm ${f.armor}` : ""}`
      : `Incoming: ${f.damage} damage`;
  const pathCost =
    ui.draftPath?.length && f.moves?.price_by_length
      ? f.moves.price_by_length[ui.draftPath.length] ?? 0
      : 0;
  const pathBar =
    ui.draftPath?.length > 0
      ? `<button class="btn btn-sm btn-primary" id="deck-confirm-path" data-preview-stam="${pathCost}">Dive Path (${ui.draftPath.length} sq · ${pathCost}s) <kbd>Space</kbd></button>
         <button class="btn btn-sm btn-ghost" id="deck-clear-path">Clear <kbd>Esc</kbd></button>`
      : "";

  const diveBtns = [];
  if (f.can_dive_prone) {
    const dpCost = f.dive_prone_cost ?? 0;
    diveBtns.push(
      `<button class="btn btn-sm btn-teal" id="dive-prone-place" data-preview-stam="${dpCost}" title="Spend 1 dash to drop prone in place (+1 RD; does not stack with dive +1 RD)">Dive Prone (${dpCost}s) <kbd>P</kbd></button>`
    );
    if (f.moves) {
      diveBtns.push(
        `<button class="btn btn-sm ${ui.dropProneAfterMove ? "btn-teal" : "btn-ghost"}" id="deck-toggle-move-prone" title="Drop prone at the end of your dive move">${ui.dropProneAfterMove ? "✓ End Dive Prone" : "End Dive Prone"}</button>`
      );
    }
  }
  if (f.stand_up_cost != null) {
    diveBtns.push(
      `<button class="btn btn-sm" id="dive-stand-up" data-preview-stam="${f.stand_up_cost}" title="Spend 2 movement squares via dashes to stand up">Stand Up (${f.stand_up_cost}s) <kbd>G</kbd></button>`
    );
  }

  const meleeBonus = f.melee_dive_bonus || 0;
  const isHitAndRun = Boolean(f.hit_and_run);
  const slipLabel = meleeBonus >= 2 ? "Clean Escape" : "Slip Away";
  const badgeTxt = isHitAndRun
    ? `Free slip · up to ${f.moves?.max_squares ?? 0} sq remaining`
    : staying;
  const titleTxt = isHitAndRun
    ? `Hit and Run · ${req.who} post-action slip`
    : f.intercept_target
    ? `Intercept for ${f.intercept_target} · ${f.shooter} rolled ${f.damage}${f.crit_dice ? ` (${f.crit_dice} crit!)` : ""}`
    : meleeBonus > 0
    ? `${slipLabel} (+${meleeBonus} MD) · ${f.shooter} rolled ${f.damage}${f.crit_dice ? ` (${f.crit_dice} crit!)` : ""}`
    : `React / Dive · ${f.shooter} rolled ${f.damage}${f.crit_dice ? ` (${f.crit_dice} crit!)` : ""}`;
  const subTxt = isHitAndRun
    ? `Click a highlighted square to use your remaining Hit and Run slip (0 stam; normal OAs apply), or Space to stay`
    : f.intercept_target
    ? `Click a highlighted square adjacent to ${f.intercept_target} to dash & lend your shield bonus, or Space to pass`
    : meleeBonus > 0
    ? `Click a highlighted out-of-reach square to dash (+${meleeBonus} MD; no OA from ${f.shooter} unless held), or Space to stay`
    : `Click a highlighted tile on the map${f.moves?.max_squares ? ` (up to ${f.moves.max_squares} sq)` : ""} (cyan = better cover)${f.can_dive_prone ? ", Dive Prone (P)," : ""} or Space to stay`;

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>${esc(titleTxt)}</span>
        <span class="badge">${esc(badgeTxt)}</span>
      </div>
      <div class="deck-sub">${esc(subTxt)}</div>
    </div>
    <div class="deck-row">
      ${pathBar}
      ${diveBtns.join("")}
      <button class="btn btn-sm btn-primary" id="dive-stay">${f.intercept_target ? "Decline Intercept" : "Stay"} <kbd>Space</kbd></button>
    </div>`;

  deck.querySelector("#deck-confirm-path")?.addEventListener("click", () => actions.confirmDraftPath());
  deck.querySelector("#deck-clear-path")?.addEventListener("click", () => actions.clearDraftPath());
  deck
    .querySelector("#deck-toggle-move-prone")
    ?.addEventListener("click", () => actions.toggleDropProneAfterMove());
  deck
    .querySelector("#dive-prone-place")
    ?.addEventListener("click", () => actions.submit({ action: "drop_prone" }));
  deck
    .querySelector("#dive-stand-up")
    ?.addEventListener("click", () => actions.submit({ action: "stand_up" }));
  deck.querySelector("#dive-stay")?.addEventListener("click", () => actions.submit({ action: "pass" }));
}

function _renderReactDrawDeck(deck, req, f, actions) {
  const isQuickThrow = f.reason === "quick_throw";
  const btns = (f.draws || []).map(
    (d, i) =>
      `<button class="option-card" data-draw="${esc(d.loadout)}" data-preview-stam="${d.quote.total}">
        <span class="opt-main">Draw ${esc(d.loadout)} <kbd>${i + 1}</kbd></span>
        <span class="opt-sub">${isQuickThrow ? "0 stam · free" : `${d.quote.total} stam`}</span>
      </button>`
  );
  const title = isQuickThrow
    ? `Quick Throw · Free Weapon Draw (${req.who})`
    : `Reaction Draw · ${f.attacker} rolled ${f.damage}${f.crit_dice ? ` (${f.crit_dice} crit!)` : ""}`;
  const sub = isQuickThrow
    ? "Draw a weapon into your free hand for 0 stamina (not an action), or Space to keep hand empty"
    : "Draw a weapon before blocking, or Space to pass";
  const passLabel = isQuickThrow ? "Keep Hand Empty" : "Pass";
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">${esc(title)}</div>
      <div class="deck-sub">${esc(sub)}</div>
    </div>
    <div class="deck-row">
      ${btns.join("")}
      <button class="btn btn-sm btn-primary" id="rdraw-pass">${esc(passLabel)} <kbd>Space</kbd></button>
    </div>`;
  deck.querySelectorAll("[data-draw]").forEach((b) =>
    b.addEventListener("click", () => actions.submit({ action: "draw", loadout: b.dataset.draw }))
  );
  deck.querySelector("#rdraw-pass")?.addEventListener("click", () => actions.submit({ action: "pass" }));
}

function _renderAbilityDeck(deck, req, f, hints, actions) {
  const fMap = f.facts || {};
  const facts = Object.entries(fMap)
    .map(([k, v]) => `${k}: ${v}`)
    .join(" · ");
  const isStayUp = f.window === "stay_up";
  const titleTxt =
    f.window === "shield_wall"
      ? `Shield Wall · ${req.who} protecting ${fMap.ally || "ally"} (Def ${fMap.defense ?? "?"}, ${fMap.damage ?? "?"} dmg)`
      : f.window === "bind_the_blade"
      ? `Bind the Blade · ${req.who} vs ${fMap.attacker || "attacker"} (+1 MD)`
      : f.window === "arcane_shield"
      ? `Arcane Shield · ${req.who} shielding ${fMap.target || req.who} (+2 ${fMap.use_melee ? "MD" : "RD"} vs ${fMap.damage ?? "?"} dmg)`
      : f.window === "spellbreak"
      ? `Spellbreak · ${req.who} countering ${fMap.caster || "caster"}'s ${hints?.spell_name || abilLabel(fMap.spell || "spell")} (+2 Def to ${fMap.target_count ?? "?"})`
      : f.window === "abjuration_ward"
      ? `Arcane Ward · ${req.who} protecting ${fMap.target || req.who} (${fMap.injury_before ?? "?"} injury, ${fMap.avail_pips ?? 0} held pips, ${fMap.block_val ?? 0} blk)`
      : isStayUp
      ? `${abilLabel(f.options?.[0]?.name || "last_stand")} · ${req.who} at ${fMap.hp ?? "?"} HP (Max Stam ${fMap.max_stamina ?? "?"}, down at ${fMap.threshold ?? "?"} HP)`
      : `Ability Window (${f.window}) · ${req.who}`;
  const btns = (f.options || []).map((o, i) => {
    const baseName = o.name.split(":")[0];
    const note = ABILITY_NOTES[o.name] || ABILITY_NOTES[baseName] ? ` · ${ABILITY_NOTES[o.name] || ABILITY_NOTES[baseName]}` : "";
    const costLbl = _abilityCostLabel(o, fMap);
    const heldCost = _abilityHeldCost(o, fMap);
    const btnMain = isStayUp ? `Stay Active (${abilLabel(baseName)})` : abilLabel(baseName);
    return `<button class="option-card ${isStayUp ? "selected" : ""}" data-abil="${esc(o.name)}" data-preview-stam="${o.quote.total}" data-preview-held="${heldCost}">
      <span class="opt-main">${esc(btnMain)} <kbd>${i + 1}</kbd></span>
      <span class="opt-sub">${esc(costLbl)}${esc(note)}</span>
    </button>`;
  });
  const subTxt = isStayUp
    ? `${fMap.dying ? "Dying (rolls each turn)" : "0 HP"} · choose to remain active or fall incapacitated`
    : facts || "Use an ability or Space to pass";
  const passBtnTxt = isStayUp ? "Fall Incapacitated" : "Pass";
  const passBtnCls = isStayUp ? "btn btn-sm btn-ghost" : "btn btn-sm btn-primary";
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">${esc(titleTxt)}</div>
      <div class="deck-sub">${esc(subTxt)}</div>
    </div>
    <div class="deck-row">
      ${btns.join("")}
      <button class="${passBtnCls}" id="abil-pass">${passBtnTxt} <kbd>Space</kbd></button>
    </div>`;
  deck.querySelectorAll("[data-abil]").forEach((b) =>
    b.addEventListener("click", () => actions.submit({ action: "use", name: b.dataset.abil }))
  );
  deck.querySelector("#abil-pass")?.addEventListener("click", () => actions.submit({ action: "pass" }));
}

function _renderForceMoveDeck(deck, req, f, actions) {
  const dests = f.destinations || [];
  const isFootwork = f.ability === "duelist_footwork";
  const allowPass = f.allow_pass !== false;
  const provokesOa = Boolean(f.provokes_oa);
  const label = isFootwork ? "Duelist Footwork" : abilLabel(f.ability || "shove");
  const verb = isFootwork ? "Step to" : "Move to";
  const btns = dests.map(
    (d, i) =>
      `<button class="option-card" data-fm-x="${d[0]}" data-fm-y="${d[1]}">
        <span class="opt-main">${verb} (${d[0]}, ${d[1]}) ${i < 9 ? `<kbd>${i + 1}</kbd>` : ""}</span>
        <span class="opt-sub">${isFootwork ? "spends remaining free move" : provokesOa ? "1 sq · provokes OAs!" : "1 square"}</span>
      </button>`
  );
  const title = isFootwork
    ? `${label} · ${req.who}`
    : `${label} · ${req.who} → move ${f.target}`;
  const sub = isFootwork
    ? "Step 1 square (spends all remaining free movement; no OA from target unless held), or Space to decline"
    : allowPass
    ? `Choose a destination square (click on board or below)${provokesOa ? " — provokes OAs!" : ""}, or Space to decline`
    : `Mandatory forced movement — choose a destination square${provokesOa ? " (provokes OAs!)" : ""}`;
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">${esc(title)}</div>
      <div class="deck-sub">${esc(sub)}</div>
    </div>
    <div class="deck-row">
      ${btns.join("")}
      ${allowPass ? `<button class="btn btn-sm btn-primary" id="fm-pass">Decline <kbd>Space</kbd></button>` : ""}
    </div>`;
  deck.querySelectorAll("[data-fm-x]").forEach((b) =>
    b.addEventListener("click", () =>
      actions.submit({
        action: "force_move",
        dest: [Number(b.dataset.fmX), Number(b.dataset.fmY)],
      })
    )
  );
  deck.querySelector("#fm-pass")?.addEventListener("click", () => actions.submit({ action: "pass" }));
}

function _renderSustainKeepDeck(deck, req, f, hints, ui, actions) {
  const list = hints.sustained_info || (f.sustained || []).map((s) => ({
    id: s.id,
    spell_id: s.spell_id,
    name: abilLabel(s.spell_id),
    cost: s.sustain_cost,
    targets: s.targets || [],
    suppressed: s.suppressed,
  }));
  const dropSet = new Set(ui.draftDropSustains || []);
  const chips = list.map((s) => {
    const dropping = dropSet.has(s.id);
    const tgtTxt = s.targets?.length ? ` (${s.targets.join(", ")})` : "";
    return `<button class="btn btn-sm ${dropping ? "btn-danger" : "btn-teal"}" data-sus-toggle="${esc(s.id)}" title="Click to toggle Keep vs Drop (dropping returns ${s.cost}s to ready before recovery)">
      ${dropping ? "✕ DROP" : "✓ KEEP"} ${esc(s.name)}${esc(tgtTxt)} · ${s.cost}s
    </button>`;
  });
  const dropCount = dropSet.size;
  const confirmLbl = dropCount === 0 ? "Keep All" : `Drop ${dropCount} & Continue`;
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">End of Turn · Sustained Spells (${esc(req.who)})</div>
      <div class="deck-sub">Toggle spells to drop (returns held stamina to ready before recovery), then press Space</div>
    </div>
    <div class="deck-row">
      ${chips.join("")}
      <button class="btn btn-sm btn-primary" id="sus-confirm">${esc(confirmLbl)} <kbd>Space</kbd></button>
    </div>`;
  deck.querySelectorAll("[data-sus-toggle]").forEach((b) =>
    b.addEventListener("click", () => {
      const sid = b.dataset.susToggle;
      const next = new Set(ui.draftDropSustains || []);
      if (next.has(sid)) next.delete(sid);
      else next.add(sid);
      ui.draftDropSustains = [...next];
      actions.rerender?.();
    })
  );
  deck.querySelector("#sus-confirm")?.addEventListener("click", () =>
    actions.submit({ drop: [...(ui.draftDropSustains || [])] })
  );
}

function _renderUnshakenDeck(deck, req, f, hints, ui, actions) {
  const budget = f.budget || 0;
  const draft = ui.draftUnshaken || { holds: {}, reach: 0, sustains: [] };
  const susInfo = hints.sustained_info || {};
  const susList = f.sustained || [];
  const susKept = new Set(draft.sustains || []);
  const susCost = susList.reduce((acc, s) => acc + (susKept.has(s.id) ? s.sustain_cost : 0), 0);
  const reachKept = Math.min(f.reach_hold || 0, draft.reach || 0);
  const holdsKept = Object.values(draft.holds || {}).reduce((a, b) => a + b, 0);
  const used = susCost + reachKept + holdsKept;
  const rem = Math.max(0, budget - used);

  const controls = [];
  for (const s of susList) {
    const info = susInfo[s.id];
    const name = info ? info.name : abilLabel(s.spell_id);
    const on = susKept.has(s.id);
    const cantAfford = !on && s.sustain_cost > rem;
    controls.push(
      `<button class="btn btn-sm ${on ? "btn-teal" : "btn-ghost"}" data-unsh-sus="${esc(s.id)}" ${cantAfford ? "disabled" : ""}>${on ? "✓ Keep" : "Keep"} ${esc(name)} (${s.sustain_cost}s)</button>`
    );
  }
  if ((f.reach_hold || 0) > 0) {
    controls.push(
      `<div class="stepper-box">
        <span>Reach (max ${f.reach_hold}):</span>
        <button class="btn btn-sm" id="unsh-reach-dec" ${reachKept <= 0 ? "disabled" : ""}>−</button>
        <strong>${reachKept}</strong>
        <button class="btn btn-sm" id="unsh-reach-inc" ${reachKept >= f.reach_hold || rem <= 0 ? "disabled" : ""}>+</button>
      </div>`
    );
  }
  for (const [tid, maxAmt] of Object.entries(f.holds || {})) {
    const cur = draft.holds?.[tid] || 0;
    controls.push(
      `<div class="stepper-box">
        <span>Hold ${esc(tid)} (max ${maxAmt}):</span>
        <button class="btn btn-sm" data-unsh-h-dec="${esc(tid)}" ${cur <= 0 ? "disabled" : ""}>−</button>
        <strong>${cur}</strong>
        <button class="btn btn-sm" data-unsh-h-inc="${esc(tid)}" ${cur >= maxAmt || rem <= 0 ? "disabled" : ""}>+</button>
      </div>`
    );
  }

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>Unshaken · ${esc(req.who)}</span>
        <span class="badge badge-teal">Keep ${used}/${budget} stam</span>
      </div>
      <div class="deck-sub">Injury exceeded hold resilience — preserve up to ${budget} (WIL) held stamina across sustained spells &amp; holds</div>
    </div>
    <div class="deck-row">
      ${controls.join("")}
      <button class="btn btn-sm btn-primary" id="unsh-confirm">Preserve ${used}s <kbd>Space</kbd></button>
    </div>`;

  const ensureDraft = () => {
    if (!ui.draftUnshaken) ui.draftUnshaken = { holds: {}, reach: 0, sustains: [] };
    return ui.draftUnshaken;
  };
  deck.querySelectorAll("[data-unsh-sus]").forEach((b) =>
    b.addEventListener("click", () => {
      const d = ensureDraft();
      const sid = b.dataset.unshSus;
      const set = new Set(d.sustains || []);
      if (set.has(sid)) set.delete(sid);
      else set.add(sid);
      d.sustains = [...set];
      actions.rerender?.();
    })
  );
  deck.querySelector("#unsh-reach-inc")?.addEventListener("click", () => {
    const d = ensureDraft();
    d.reach = Math.min(f.reach_hold || 0, (d.reach || 0) + 1);
    actions.rerender?.();
  });
  deck.querySelector("#unsh-reach-dec")?.addEventListener("click", () => {
    const d = ensureDraft();
    d.reach = Math.max(0, (d.reach || 0) - 1);
    actions.rerender?.();
  });
  deck.querySelectorAll("[data-unsh-h-inc]").forEach((b) =>
    b.addEventListener("click", () => {
      const d = ensureDraft();
      const tid = b.dataset.unshHInc;
      d.holds = { ...(d.holds || {}), [tid]: (d.holds?.[tid] || 0) + 1 };
      actions.rerender?.();
    })
  );
  deck.querySelectorAll("[data-unsh-h-dec]").forEach((b) =>
    b.addEventListener("click", () => {
      const d = ensureDraft();
      const tid = b.dataset.unshHDec;
      const next = Math.max(0, (d.holds?.[tid] || 0) - 1);
      const h = { ...(d.holds || {}) };
      if (next === 0) delete h[tid];
      else h[tid] = next;
      d.holds = h;
      actions.rerender?.();
    })
  );
  deck.querySelector("#unsh-confirm")?.addEventListener("click", () => {
    const d = ensureDraft();
    actions.submit({ holds: d.holds || {}, reach: d.reach || 0, sustains: d.sustains || [] });
  });
}
