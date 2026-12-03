// HUD rendering: top bar, roster/seat controls, objectives, combat log, and contextual
// command deck covering all 11 engine decision kinds + Tactical / Tabletop UI modes.

const TEAM_COLORS = ["#38b6ff", "#ef6461", "#5ad47b", "#e5a93c"];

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

export function renderTopBar(snap, ui, els) {
  const r = snap.room;
  els.roomTitle.textContent = r.title;
  els.roomBadges.innerHTML = [
    `<span class="badge">${esc(r.ruleset)}</span>`,
    `<span class="badge">R${snap.round}</span>`,
    `<span class="badge">#${esc(r.room_id)}</span>`,
  ].join("");

  // Initiative order strip
  const unitsById = new Map((snap.combatants || []).map((u) => [u.id, u]));
  const teams = [...new Set((snap.combatants || []).map((u) => u.team))];
  const pendingWho = snap.pending?.request?.who || snap.pending?.who || null;
  const order = snap.order?.length ? snap.order : (snap.combatants || []).map((u) => u.id);

  els.initiativeStrip.innerHTML = order
    .map((id) => {
      const u = unitsById.get(id);
      if (!u) return "";
      const cls = [
        "init-pill",
        snap.turn_of === id ? "is-turn" : "",
        pendingWho === id && r.phase === "active" ? "is-priority" : "",
        u.status !== "active" ? "is-down" : "",
      ]
        .filter(Boolean)
        .join(" ");
      const col = teamColor(u.team, teams);
      return `<span class="${cls}" data-unit="${esc(id)}" title="${esc(u.id)} (HP ${u.hp}, Stam ${u.stamina})">
        <span class="init-dot" style="background:${col}"></span>${esc(u.id)}
      </span>`;
    })
    .join("");

  // Timing context breadcrumb
  const ctx = snap.pending?.request?.context || snap.pending?.context || [];
  if (r.phase === "lobby") {
    els.contextBreadcrumb.textContent = `Lobby · Seed ${r.seed} · Stamina: ${r.stamina_visibility}`;
  } else if (r.phase === "over" && snap.result) {
    els.contextBreadcrumb.textContent = `Match Over · Winner: ${snap.result.winner || "Draw"} (${snap.result.reason})`;
  } else if (ctx.length) {
    els.contextBreadcrumb.textContent = ctx.join(" › ");
  } else {
    els.contextBreadcrumb.textContent = `Round ${snap.round}`;
  }

  els.modeToggleBtn.textContent = ui.mode === "tabletop" ? "Mode: Tabletop" : "Mode: Tactical";
  els.modeToggleBtn.classList.toggle("btn-active", ui.mode === "tabletop");
  els.threatsToggleBtn.classList.toggle("btn-active", ui.showThreats || ui.altHeld);
  els.undoBtn.disabled = !r.can_undo;
}

export function renderRoster(snap, ui, catalog, playerId, els, handlers) {
  // Objectives panel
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
  const playerCount = Object.keys(players).length;
  els.playersCount.textContent = `${playerCount} player${playerCount === 1 ? "" : "s"}`;

  const units = snap.combatants || [];
  const teams = [...new Set(units.map((u) => u.team))];
  const pendingWho = snap.pending?.request?.who || snap.pending?.who || null;
  const seats = snap.room.seats || {};
  const aiPresets = catalog?.ai_presets || [];

  const html = [];
  for (const team of teams) {
    const col = teamColor(team, teams);
    html.push(`<div class="team-heading"><span class="init-dot" style="background:${col}"></span>Team ${esc(team)}</div>`);
    for (const u of units.filter((x) => x.team === team)) {
      const seat = seats[u.id] || { controller: "ai" };
      const isMine =
        seat.controller === "human" && (seat.player_id === playerId || seat.player_id === null);
      const isPriority = u.id === pendingWho && snap.room.phase === "active";
      const cls = [
        "unit-card",
        isPriority ? "is-priority" : "",
        u.status !== "active" ? "is-down" : "",
      ]
        .filter(Boolean)
        .join(" ");

      const hpPct = Math.max(0, Math.min(100, (u.hp / Math.max(1, u.hp_max)) * 100));
      const sMax = Math.max(1, u.stamina_max);
      const heldTotal = Object.values(u.holds || {}).reduce((a, b) => a + b, 0);
      const retTotal = u.returning || 0;
      const readyPct = Math.max(0, Math.min(100, (u.stamina / sMax) * 100));
      const heldPct = Math.max(0, Math.min(100 - readyPct, (heldTotal / sMax) * 100));
      const retPct = Math.max(0, Math.min(100 - readyPct - heldPct, (retTotal / sMax) * 100));
      const stamText = `${u.stamina_exact ? "" : "~"}${u.stamina}/${u.stamina_max}`;

      const tags = [
        `MD ${u.melee_defense}`,
        `RD ${u.ranged_defense}`,
        `ARM ${u.armor}`,
        `MOV ${u.movement}`,
        `REC +${u.recovery}`,
      ];
      if (u.weapon) {
        tags.push(`${u.weapon}${u.weapon_reach > 1 ? ` R${u.weapon_reach}` : ""}`);
      }
      if (u.shield) tags.push(u.shield);
      if (u.counters?.actions_this_turn) tags.push(`OnTurn +${u.counters.actions_this_turn}`);
      if (u.counters?.off_turn_costs) tags.push(`OffTurn +${u.counters.off_turn_costs}`);
      if (u.shock) tags.push(`Shock ${u.shock}`);

      const holdTags = Object.entries(u.holds || {})
        .filter(([, n]) => n > 0)
        .map(([tid, n]) => `<span class="stat-tag hold-tag">Hold ${esc(tid)}:${n}</span>`)
        .join("");
      const retTag = retTotal ? `<span class="stat-tag">Ret:${retTotal}</span>` : "";

      // Seat selector value
      let seatVal = "human_open";
      if (seat.controller === "human") {
        seatVal = seat.player_id === playerId ? "human_me" : seat.player_id ? "human_other" : "human_open";
      } else {
        const match = aiPresets.find((p) => JSON.stringify(p.spec) === JSON.stringify(seat.ai_agent));
        seatVal = match ? `ai:${match.id}` : "ai:default";
      }

      const otherOwner =
        seat.controller === "human" && seat.player_id && seat.player_id !== playerId
          ? players[seat.player_id] || seat.player_id
          : null;

      const seatOptions = [
        `<option value="human_me" ${seatVal === "human_me" ? "selected" : ""}>You (${esc(players[playerId] || "Player")})</option>`,
        otherOwner
          ? `<option value="human_other" selected>Human: ${esc(otherOwner)}</option>`
          : "",
        `<option value="human_open" ${seatVal === "human_open" ? "selected" : ""}>Human (Open)</option>`,
        ...aiPresets.map(
          (p) =>
            `<option value="ai:${esc(p.id)}" ${seatVal === `ai:${p.id}` ? "selected" : ""}>AI: ${esc(p.label)}</option>`
        ),
        seatVal === "ai:default"
          ? `<option value="ai:default" selected>AI: ${esc(aiLabel(seat.ai_agent, aiPresets))}</option>`
          : "",
      ].join("");

      const statusBadge =
        u.status !== "active"
          ? `<span class="badge badge-danger">${esc(u.status)}</span>`
          : isPriority
          ? `<span class="badge badge-accent">ACTING</span>`
          : "";

      html.push(`
        <div class="${cls}" style="border-left-color:${col}" data-roster-unit="${esc(u.id)}">
          <div class="unit-top">
            <div class="unit-name">${esc(u.id)} ${statusBadge}</div>
            <span class="unit-build">${esc(u.build)}</span>
          </div>
          <div class="bars-wrap">
            <div class="bar-row">
              <span class="bar-label">HP</span>
              <div class="bar-track"><div class="bar-fill-hp" style="width:${hpPct}%"></div></div>
              <span class="bar-val">${u.hp}/${u.hp_max}</span>
            </div>
            <div class="bar-row" title="Ready ${u.stamina} | Held ${heldTotal} | Returning ${retTotal}">
              <span class="bar-label">STAM</span>
              <div class="bar-track">
                <div class="bar-fill-ready" style="width:${readyPct}%"></div>
                <div class="bar-fill-held" style="width:${heldPct}%"></div>
                <div class="bar-fill-ret" style="width:${retPct}%"></div>
              </div>
              <span class="bar-val">${esc(stamText)}</span>
            </div>
          </div>
          <div class="unit-stats">
            ${tags.map((t) => `<span class="stat-tag">${esc(t)}</span>`).join("")}
            ${holdTags}${retTag}
          </div>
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
        </div>
      `);
    }
  }

  els.rosterList.innerHTML = html.join("");

  // Wire roster events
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
      else if (e.event === "Injured" || (e.event === "AttackResolved" && e.injury > 0)) cls += " injury";
      else if (e.event === "AttackRolled") cls += " roll";
      else if (e.event.startsWith("Hold")) cls += " hold";
      else if (e.event.startsWith("Opportunity")) cls += " oa";
      else if (e.event === "Spent") cls += " spent";
      else if (e.event === "BattleEnded") cls += " end";
      return `<div class="${cls}">${esc(e.summary || e.event)}</div>`;
    })
    .join("");

  if (nearBottom) {
    logEl.scrollTop = logEl.scrollHeight;
  }
}

export function renderCommandDeck(snap, ui, els, actions) {
  const deck = els.commandDeck;
  const phase = snap.room.phase;

  if (phase === "lobby") {
    deck.innerHTML = `
      <div class="deck-header">
        <div class="deck-title">Match Lobby · ${esc(snap.room.scenario)}</div>
        <div class="deck-sub">Inspect the map, configure Human / AI seats on the left, then click Start Battle.</div>
      </div>`;
    return;
  }

  if (phase === "over") {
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
    deck.innerHTML = `<div class="deck-sub">Resolving...</div>`;
    return;
  }

  if (!pending.can_act) {
    const who = pending.request?.who || pending.who;
    const kind = pending.request?.kind || pending.kind;
    const ownerName = pending.owner ? snap.room.players?.[pending.owner] || pending.owner : null;
    const label =
      pending.controller === "ai"
        ? `AI controlling ${who} (${kind})...`
        : `Waiting for ${ownerName || "another player"} to decide for ${who} (${kind})...`;
    deck.innerHTML = `
      <div class="deck-header">
        <div class="deck-title">${esc(label)}</div>
        <div class="deck-row">
          ${
            pending.controller === "ai"
              ? `<button class="btn btn-sm" id="deck-step-ai">Step AI Now</button>
                 <button class="btn btn-sm btn-teal" id="deck-take-seat">Take Control</button>`
              : ""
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

  if (kind === "turn") {
    _renderTurnDeck(deck, req, f, hints, me, ui, actions);
  } else if (kind === "steps") {
    _renderStepsDeck(deck, req, f, actions);
  } else if (kind === "aim") {
    _renderAimDeck(deck, req, f, actions);
  } else if (kind === "blocks") {
    _renderBlocksDeck(deck, req, f, hints, ui, tactical, actions);
  } else if (kind === "off_turn") {
    _renderOffTurnDeck(deck, req, f, hints, ui, snap.room.seats[req.who], actions);
  } else if (kind === "holds") {
    _renderHoldsDeck(deck, req, f, ui, tactical, actions);
  } else if (kind === "avoid") {
    _renderAvoidDeck(deck, req, f, hints, ui, actions);
  } else if (kind === "take_oa") {
    _renderTakeOADeck(deck, req, f, actions);
  } else if (kind === "react") {
    _renderDiveDeck(deck, req, f, ui, actions);
  } else if (kind === "react_draw") {
    _renderReactDrawDeck(deck, req, f, actions);
  } else if (kind === "ability") {
    _renderAbilityDeck(deck, req, f, actions);
  } else {
    deck.innerHTML = `<div class="deck-sub">Unsupported prompt kind: ${esc(kind)}</div>`;
  }
}

function _renderTurnDeck(deck, req, f, hints, me, ui, actions) {
  const freeLeft = me.free_move_left ?? 0;
  const movesInfo = f.moves
    ? `Move up to ${f.moves.max_squares} sq (${freeLeft} free)`
    : "No movement available";

  const attackButtons = (f.targets || []).map((tid) => {
    const quotes = hints.attack_quotes?.[tid] || [];
    const pills = quotes
      .slice(0, 6)
      .map(
        (q) =>
          `<button class="step-pill" data-batch-atk="${esc(tid)}" data-steps="${q.steps}" title="${q.steps} steps: ${q.total} stam (${q.parts.join("+")})">${q.steps}<span>·${q.total}s</span></button>`
      )
      .join("");
    return `<div class="deck-group">
      <button class="btn btn-sm btn-danger" data-act="attack" data-target="${esc(tid)}">Attack ${esc(tid)} <kbd>A</kbd></button>
      ${pills ? `<div class="step-strip">${pills}</div>` : ""}
    </div>`;
  });

  const shootButtons = (f.shots || []).map((tid) => {
    const sp = hints.shot_previews?.[tid];
    const sub = sp ? ` (${sp.band}${sp.required ? `, ≥${sp.required} aim` : ""})` : "";
    const pills = (sp?.quotes || [])
      .slice(0, 5)
      .map(
        (q) =>
          `<button class="step-pill" data-batch-shot="${esc(tid)}" data-aims="${q.aims}" title="${q.aims} aims: ${q.total} stam">${q.aims}a·${q.total}s</button>`
      )
      .join("");
    return `<div class="deck-group">
      <button class="btn btn-sm btn-primary" data-act="shoot" data-target="${esc(tid)}">Shoot ${esc(tid)}${esc(sub)} <kbd>S</kbd></button>
      ${pills ? `<div class="step-strip">${pills}</div>` : ""}
    </div>`;
  });

  const drawButtons = (f.draws || []).map(
    (d) =>
      `<button class="btn btn-sm" data-act="draw" data-loadout="${esc(d.loadout)}">Draw ${esc(d.loadout)} (${d.quote.total}s) <kbd>D</kbd></button>`
  );

  const abilButtons = (f.abilities || []).map(
    (a) =>
      `<button class="btn btn-sm btn-teal" data-act="ability" data-name="${esc(a.name)}">${esc(a.name)} (${a.quote.total}s) <kbd>U</kbd></button>`
  );

  const helpButtons = (f.help_targets || []).map(
    (tid) =>
      `<button class="btn btn-sm btn-teal" data-act="help" data-target="${esc(tid)}">Help ${esc(tid)} (${hints.help_cost ?? 2}s) <kbd>H</kbd></button>`
  );

  const pathBar =
    ui.draftPath?.length > 0
      ? `<div class="deck-group">
          <span class="deck-group-label">Custom Path (${ui.draftPath.length} sq)</span>
          <button class="btn btn-sm btn-primary" id="deck-confirm-path">Move <kbd>Enter</kbd></button>
          <button class="btn btn-sm btn-ghost" id="deck-clear-path">Clear <kbd>Esc</kbd></button>
        </div>`
      : "";

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>${esc(req.who)}'s Turn</span>
        <span class="badge badge-teal">Stam ${me.stamina}/${me.stamina_max}</span>
        <span class="badge">HP ${me.hp}/${me.hp_max}</span>
      </div>
      <div class="deck-sub">${esc(movesInfo)} · Click tile to move, Shift+Click for waypoints</div>
    </div>
    <div class="deck-row">
      ${pathBar}
      ${attackButtons.join("")}
      ${shootButtons.join("")}
      ${drawButtons.join("")}
      ${abilButtons.join("")}
      ${helpButtons.join("")}
      ${f.can_flee ? `<button class="btn btn-sm btn-teal" data-act="flee">Flee Map</button>` : ""}
      ${f.can_surrender ? `<button class="btn btn-sm btn-ghost" data-act="surrender">Surrender</button>` : ""}
      <button class="btn btn-sm btn-primary" data-act="end">End Turn <kbd>E</kbd></button>
    </div>
  `;

  deck.querySelector("#deck-confirm-path")?.addEventListener("click", () => actions.confirmDraftPath());
  deck.querySelector("#deck-clear-path")?.addEventListener("click", () => actions.clearDraftPath());
  deck.querySelectorAll("[data-act]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const act = btn.dataset.act;
      if (act === "attack") actions.submit({ action: "attack", target: btn.dataset.target });
      else if (act === "shoot") actions.submit({ action: "shoot", target: btn.dataset.target });
      else if (act === "draw") actions.submit({ action: "draw", loadout: btn.dataset.loadout });
      else if (act === "ability") actions.submit({ action: "ability", name: btn.dataset.name });
      else if (act === "help") actions.submit({ action: "help", target: btn.dataset.target });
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

function _renderStepsDeck(deck, req, f, actions) {
  const quotes = f.quotes || [];
  const cards = [
    `<button class="option-card" data-steps="0"><span class="opt-main">0 · Withdraw <kbd>0</kbd></span><span class="opt-sub">0 stam</span></button>`,
    ...quotes.map(
      (q, i) =>
        `<button class="option-card" data-steps="${i + 1}">
          <span class="opt-main">${i + 1} step${i ? "s" : ""} <kbd>${i + 1}</kbd></span>
          <span class="opt-sub">${q.total} stam (${q.parts.join(" + ")})</span>
        </button>`
    ),
  ];
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">Attack Commitment · ${esc(req.who)} → ${esc(f.target)}</div>
      <div class="deck-sub">Choose attack steps (keys 0–${quotes.length})</div>
    </div>
    <div class="deck-row">${cards.join("")}</div>`;
  deck.querySelectorAll("[data-steps]").forEach((el) => {
    el.addEventListener("click", () => actions.submit({ steps: Number(el.dataset.steps) }));
  });
}

function _renderAimDeck(deck, req, f, actions) {
  const quotes = f.quotes || [];
  const cov = ["no cover", "half cover", "3/4 cover"][f.cover] || `cover ${f.cover}`;
  const pen = f.penalty ? ` · -${f.penalty} range penalty` : "";
  const cards = quotes.map((q, k) => {
    const miss = k < (f.required || 0);
    return `<button class="option-card ${miss ? "danger" : ""}" data-aims="${k}">
      <span class="opt-main">${k} aim${k === 1 ? "" : "s"} <kbd>${k}</kbd>${miss ? " (MISS)" : ""}</span>
      <span class="opt-sub">${q.total} stam (${q.parts.join(" + ")})</span>
    </button>`;
  });
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">Aim Shot · ${esc(req.who)} → ${esc(f.target)} (${esc(f.band)}, ${esc(cov)}${esc(pen)})</div>
      <div class="deck-sub">Requires ≥ ${f.required || 0} aim(s) to hit · Keys 0–${quotes.length - 1}</div>
    </div>
    <div class="deck-row">${cards.join("")}</div>`;
  deck.querySelectorAll("[data-aims]").forEach((el) => {
    el.addEventListener("click", () => actions.submit({ aims: Number(el.dataset.aims) }));
  });
}

function _renderBlocksDeck(deck, req, f, hints, ui, tactical, actions) {
  const frontier = hints.block_frontier || [];
  const manual = ui.draftBlock || { perfect: f.free_perfect || 0, grazing: 0 };
  const limitTxt = f.limit != null ? ` · Aim limit ${f.limit} HP` : "";
  const freeTxt = f.free_perfect ? ` · ${f.free_perfect} free perfect` : "";
  const critTxt = f.crit_dice ? ` · ${f.crit_dice} CRIT DICE!` : "";

  const frontierHtml =
    tactical && !ui.showManualBlocks
      ? `<div class="deck-row">
          ${frontier
            .map(
              (o, i) => `<button class="option-card ${o.down ? "danger" : ""}" data-blk-p="${o.perfect}" data-blk-g="${o.grazing}">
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
            <button class="btn btn-sm" id="blk-p-minus">−</button>
            <strong>${manual.perfect}</strong>
            <button class="btn btn-sm" id="blk-p-plus">+</button>
          </div>
          <div class="stepper-box">
            <span>Grazing:</span>
            <button class="btn btn-sm" id="blk-g-minus">−</button>
            <strong>${manual.grazing}</strong>
            <button class="btn btn-sm" id="blk-g-plus">+</button>
          </div>
          <button class="btn btn-primary btn-sm" id="blk-confirm">Confirm Blocks <kbd>Enter</kbd></button>
          ${
            tactical
              ? `<button class="btn btn-sm btn-ghost" id="toggle-manual-blk">Show Frontier</button>`
              : `<span class="deck-sub">Tabletop Mode: compute blocks from Defense ${f.defense}, Armor ${f.armor}, Prior Perfect ${f.prior_perfect}</span>`
          }
        </div>`;

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>Block ${esc(f.attacker)}'s ${f.ranged ? "Shot" : "Attack"}</span>
        <span class="badge badge-danger">${f.damage} DMG${esc(critTxt)}</span>
        <span class="badge">Def ${f.defense} · Arm ${f.armor} · Stam ${f.stamina}${esc(limitTxt)}${esc(freeTxt)}</span>
      </div>
      <div class="deck-sub">${tactical ? "Pick non-dominated option (keys 1–9)" : "Tabletop Mode: manual perfect / grazing allocation"}</div>
    </div>
    ${frontierHtml}`;

  deck.querySelectorAll("[data-blk-p]").forEach((el) => {
    el.addEventListener("click", () =>
      actions.submit({ perfect: Number(el.dataset.blkP), grazing: Number(el.dataset.blkG) })
    );
  });
  deck.querySelector("#toggle-manual-blk")?.addEventListener("click", () => actions.toggleManualBlocks());
  deck.querySelector("#blk-p-minus")?.addEventListener("click", () => actions.adjustManualBlock(-1, 0));
  deck.querySelector("#blk-p-plus")?.addEventListener("click", () => actions.adjustManualBlock(1, 0));
  deck.querySelector("#blk-g-minus")?.addEventListener("click", () => actions.adjustManualBlock(0, -1));
  deck.querySelector("#blk-g-plus")?.addEventListener("click", () => actions.adjustManualBlock(0, 1));
  deck.querySelector("#blk-confirm")?.addEventListener("click", () =>
    actions.submit({ perfect: manual.perfect, grazing: manual.grazing })
  );
}

function _renderOffTurnDeck(deck, req, f, hints, ui, seat, actions) {
  const opp = f.opportunist_budget != null ? ` · Opportunist budget ${f.opportunist_budget}s` : "";
  const pathBar =
    ui.draftPath?.length > 0
      ? `<button class="btn btn-sm btn-primary" id="deck-confirm-path">Dash Path (${ui.draftPath.length} sq) <kbd>Enter</kbd></button>
         <button class="btn btn-sm btn-ghost" id="deck-clear-path">Clear <kbd>Esc</kbd></button>`
      : "";
  const draws = (f.draws || []).map(
    (d) => `<button class="btn btn-sm" data-act="draw" data-loadout="${esc(d.loadout)}">Draw ${esc(d.loadout)} (${d.quote.total}s) <kbd>D</kbd></button>`
  );
  const abils = (f.abilities || []).map(
    (a) => `<button class="btn btn-sm btn-teal" data-act="ability" data-name="${esc(a.name)}">${esc(a.name)} (${a.quote.total}s) <kbd>U</kbd></button>`
  );
  const atks = (f.targets || []).map(
    (t) => `<button class="btn btn-sm btn-danger" data-act="attack" data-target="${esc(t)}">Opportunist Attack ${esc(t)}</button>`
  );
  const shots = (f.shots || []).map(
    (t) => `<button class="btn btn-sm btn-primary" data-act="shoot" data-target="${esc(t)}">Opportunist Shoot ${esc(t)}</button>`
  );

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">Off-Turn / Dash Phase · ${esc(req.who)} <span class="badge badge-accent">${esc(opp || "Between turns")}</span></div>
      <div class="deck-sub">${f.moves ? `Click tile to dash (up to ${f.moves.max_squares} sq) or Pass` : "Pass or react"}</div>
    </div>
    <div class="deck-row">
      ${pathBar}
      ${draws.join("")}
      ${abils.join("")}
      ${atks.join("")}
      ${shots.join("")}
      <button class="btn btn-sm btn-primary" data-act="pass">Pass <kbd>Space</kbd></button>
      <button class="btn btn-sm btn-ghost" id="deck-autopass-now" title="Pass now and auto-pass future off-turn dash phases for ${esc(req.who)}">
        Auto-Pass Future Dashes
      </button>
    </div>`;

  deck.querySelector("#deck-confirm-path")?.addEventListener("click", () => actions.confirmDraftPath());
  deck.querySelector("#deck-clear-path")?.addEventListener("click", () => actions.clearDraftPath());
  deck.querySelector("#deck-autopass-now")?.addEventListener("click", () =>
    actions.enableAutoPassAndPass(req.who)
  );
  deck.querySelectorAll("[data-act]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const act = btn.dataset.act;
      if (act === "pass") actions.submit({ action: "pass" });
      else if (act === "draw") actions.submit({ action: "draw", loadout: btn.dataset.loadout });
      else if (act === "ability") actions.submit({ action: "ability", name: btn.dataset.name });
      else if (act === "attack") actions.submit({ action: "attack", target: btn.dataset.target });
      else if (act === "shoot") actions.submit({ action: "shoot", target: btn.dataset.target });
    });
  });
}

function _renderHoldsDeck(deck, req, f, ui, tactical, actions) {
  const draft = ui.draftHolds || {};
  const maxStam = f.stamina || 0;
  const used = Object.values(draft).reduce((a, b) => a + b, 0);
  const rem = maxStam - used;
  const steppers = (f.targets || []).map((tid) => {
    const n = draft[tid] || 0;
    return `<div class="stepper-box">
      <span>${esc(tid)}:</span>
      <button class="btn btn-sm" data-hold-dec="${esc(tid)}" ${n <= 0 ? "disabled" : ""}>−</button>
      <strong>${n}</strong>
      <button class="btn btn-sm" data-hold-inc="${esc(tid)}" ${rem <= 0 ? "disabled" : ""}>+</button>
    </div>`;
  });

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>Set Holds · ${esc(req.who)}</span>
        <span class="badge badge-accent">Held ${used} / ${maxStam} (Ready left: ${rem})</span>
      </div>
      <div class="deck-sub">${tactical ? "Click enemies on board or adjust below" : "Tabletop Mode: drag Ready chips from tray onto enemy tokens on the board!"}</div>
    </div>
    <div class="deck-row">
      ${steppers.join("")}
      <button class="btn btn-sm btn-primary" id="holds-confirm">Confirm Holds <kbd>Enter</kbd></button>
      <button class="btn btn-sm btn-ghost" id="holds-none">Hold None <kbd>Space</kbd></button>
    </div>`;

  deck.querySelectorAll("[data-hold-inc]").forEach((b) =>
    b.addEventListener("click", () => actions.adjustHold(b.dataset.holdInc, 1))
  );
  deck.querySelectorAll("[data-hold-dec]").forEach((b) =>
    b.addEventListener("click", () => actions.adjustHold(b.dataset.holdDec, -1))
  );
  deck.querySelector("#holds-confirm")?.addEventListener("click", () =>
    actions.submit({ tokens: draft })
  );
  deck.querySelector("#holds-none")?.addEventListener("click", () => actions.submit({ tokens: {} }));
}

function _renderAvoidDeck(deck, req, f, hints, ui, actions) {
  const chosen = new Set(ui.draftAvoid || []);
  const per = hints.avoid_costs?.per_enemy || {};
  const chips = (f.enemies || []).map((eid) => {
    const info = per[eid];
    const costTxt = info
      ? info.held
        ? `${info.base}+${info.held}=${info.total}s`
        : `${info.total}s`
      : "";
    const sel = chosen.has(eid);
    return `<button class="option-card ${sel ? "selected" : ""}" data-avoid-toggle="${esc(eid)}">
      <span class="opt-main">${sel ? "✓ " : ""}${esc(eid)}</span>
      <span class="opt-sub">${esc(costTxt)}</span>
    </button>`;
  });

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>Avoid Opportunity Attacks · ${esc(req.who)} leaving (${f.leaving?.[0]},${f.leaving?.[1]})</span>
        <span class="badge badge-teal">Stam ${f.stamina}</span>
      </div>
      <div class="deck-sub">Toggle enemies to pay off (all: ${hints.avoid_costs?.all_total ?? "?"}s)</div>
    </div>
    <div class="deck-row">
      ${chips.join("")}
      <button class="btn btn-sm btn-primary" id="avoid-confirm">Confirm (${chosen.size}) <kbd>Enter</kbd></button>
      <button class="btn btn-sm" id="avoid-all">Pay All <kbd>A</kbd></button>
      <button class="btn btn-sm btn-ghost" id="avoid-none">Pay None <kbd>Space</kbd></button>
    </div>`;

  deck.querySelectorAll("[data-avoid-toggle]").forEach((b) =>
    b.addEventListener("click", () => actions.toggleAvoid(b.dataset.avoidToggle))
  );
  deck.querySelector("#avoid-confirm")?.addEventListener("click", () =>
    actions.submit({ enemies: [...chosen] })
  );
  deck.querySelector("#avoid-all")?.addEventListener("click", () =>
    actions.submit({ enemies: [...(f.enemies || [])] })
  );
  deck.querySelector("#avoid-none")?.addEventListener("click", () =>
    actions.submit({ enemies: [] })
  );
}

function _renderTakeOADeck(deck, req, f, actions) {
  const heldTxt = f.tokens ? ` · ${f.tokens} held token(s) spent first` : "";
  const capTxt = f.cap != null ? `cap ${f.cap}` : "no cap";
  const cards = [
    `<button class="option-card" data-oa-w="main" data-oa-k="0"><span class="opt-main">Decline <kbd>0</kbd></span><span class="opt-sub">0 stam</span></button>`,
  ];
  (f.options || []).forEach((opt, optIdx) => {
    (opt.quotes || []).forEach((q, idx) => {
      const k = idx + 1;
      const keyBadge = optIdx === 0 && k <= 9 ? `<kbd>${k}</kbd>` : "";
      cards.push(
        `<button class="option-card" data-oa-w="${esc(opt.weapon)}" data-oa-k="${k}">
          <span class="opt-main">${esc(opt.name)} · ${k} step${k > 1 ? "s" : ""} ${keyBadge}</span>
          <span class="opt-sub">${q.total} stam (${q.parts.join("+")})</span>
        </button>`
      );
    });
  });

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">Opportunity Attack · ${esc(req.who)} → ${esc(f.target)} leaving (${f.leaving?.[0]},${f.leaving?.[1]})</div>
      <div class="deck-sub">${esc(capTxt)}${esc(heldTxt)} · Keys 1–9 or Space/0 to decline</div>
    </div>
    <div class="deck-row">${cards.join("")}</div>`;

  deck.querySelectorAll("[data-oa-k]").forEach((b) =>
    b.addEventListener("click", () =>
      actions.submit({ weapon: b.dataset.oaW, steps: Number(b.dataset.oaK) })
    )
  );
}

function _renderDiveDeck(deck, req, f, ui, actions) {
  const staying =
    f.defense != null
      ? `Staying: block ${f.damage} vs Def ${f.defense}${f.armor != null ? `, Arm ${f.armor}` : ""}`
      : `Incoming: ${f.damage} damage`;
  const pathBar =
    ui.draftPath?.length > 0
      ? `<button class="btn btn-sm btn-primary" id="deck-confirm-path">Dive Path (${ui.draftPath.length} sq) <kbd>Enter</kbd></button>
         <button class="btn btn-sm btn-ghost" id="deck-clear-path">Clear <kbd>Esc</kbd></button>`
      : "";

  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">
        <span>React / Dive · ${esc(f.shooter)} rolled ${f.damage}${f.crit_dice ? ` (${f.crit_dice} crit!)` : ""}</span>
        <span class="badge">${esc(staying)}</span>
      </div>
      <div class="deck-sub">Click a highlighted tile on the map (cyan = better cover) or Stay</div>
    </div>
    <div class="deck-row">
      ${pathBar}
      <button class="btn btn-sm btn-primary" id="dive-stay">Stay <kbd>Space</kbd></button>
    </div>`;

  deck.querySelector("#deck-confirm-path")?.addEventListener("click", () => actions.confirmDraftPath());
  deck.querySelector("#deck-clear-path")?.addEventListener("click", () => actions.clearDraftPath());
  deck.querySelector("#dive-stay")?.addEventListener("click", () => actions.submit({ action: "pass" }));
}

function _renderReactDrawDeck(deck, req, f, actions) {
  const btns = (f.draws || []).map(
    (d, i) =>
      `<button class="option-card" data-draw="${esc(d.loadout)}">
        <span class="opt-main">Draw ${esc(d.loadout)} <kbd>${i + 1}</kbd></span>
        <span class="opt-sub">${d.quote.total} stam</span>
      </button>`
  );
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">Reaction Draw · ${esc(f.attacker)} rolled ${f.damage}${f.crit_dice ? ` (${f.crit_dice} crit!)` : ""}</div>
      <div class="deck-sub">Draw a weapon before blocking, or Pass</div>
    </div>
    <div class="deck-row">
      ${btns.join("")}
      <button class="btn btn-sm btn-primary" id="rdraw-pass">Pass <kbd>Space</kbd></button>
    </div>`;
  deck.querySelectorAll("[data-draw]").forEach((b) =>
    b.addEventListener("click", () => actions.submit({ action: "draw", loadout: b.dataset.draw }))
  );
  deck.querySelector("#rdraw-pass")?.addEventListener("click", () => actions.submit({ action: "pass" }));
}

function _renderAbilityDeck(deck, req, f, actions) {
  const facts = Object.entries(f.facts || {})
    .map(([k, v]) => `${k}: ${v}`)
    .join(" · ");
  const btns = (f.options || []).map(
    (o, i) =>
      `<button class="option-card" data-abil="${esc(o.name)}">
        <span class="opt-main">${esc(o.name)} <kbd>${i + 1}</kbd></span>
        <span class="opt-sub">${o.quote.total} stam${o.strain ? `, +${o.strain} strain` : ""}</span>
      </button>`
  );
  deck.innerHTML = `
    <div class="deck-header">
      <div class="deck-title">Ability Window (${esc(f.window)}) · ${esc(req.who)}</div>
      <div class="deck-sub">${esc(facts || "Use an ability or pass")}</div>
    </div>
    <div class="deck-row">
      ${btns.join("")}
      <button class="btn btn-sm btn-primary" id="abil-pass">Pass <kbd>Space</kbd></button>
    </div>`;
  deck.querySelectorAll("[data-abil]").forEach((b) =>
    b.addEventListener("click", () => actions.submit({ action: "use", name: b.dataset.abil }))
  );
  deck.querySelector("#abil-pass")?.addEventListener("click", () => actions.submit({ action: "pass" }));
}
