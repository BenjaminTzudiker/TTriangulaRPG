// Printed-style Prefilled Character Sheet reference for Tabletop Sandbox.
// Zero rules math in JS: every defense block amount, attack roll expression, crit range,
// range band, quick-action cost, attribute count, and ability description comes directly
// from `sim/` via `combatant.sheet`.

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
  }[c]));
}

function signed(n) {
  const v = Number(n || 0);
  return v > 0 ? `+${v}` : String(v);
}

export class TabletopSheetView {
  constructor(onStageDice) {
    this.onStageDice = onStageDice || (() => {});
    this.activeTab = localStorage.getItem("tt_sheet_tab") || "blocks";
    this.slot = null;
    this.lastUnit = null;
    this._lastSig = "";
  }

  render(slot, unit) {
    this.slot = slot;
    this.lastUnit = unit;
    if (!unit?.sheet) {
      slot.innerHTML = `<div class="empty-state">No sheet data available.</div>`;
      return;
    }

    const sig = `${unit.id}:${unit.active_loadout}:${this.activeTab}:${unit.sheet.ruleset}`;
    if (sig === this._lastSig && slot.firstElementChild) {
      return;
    }
    this._lastSig = sig;

    const sheet = unit.sheet;
    const lo = sheet.loadouts?.[unit.active_loadout] || Object.values(sheet.loadouts || {})[0];
    if (!lo) {
      slot.innerHTML = `<div class="empty-state">Loadout not found.</div>`;
      return;
    }

    const tabs = [
      { id: "blocks", label: "Blocks" },
      { id: "attacks", label: "Attacks (Esc 0)" },
      ...((sheet.spells || []).length ? [{ id: "spells", label: `Spells (${sheet.spells.length})` }] : []),
      { id: "costs", label: "Costs & Stats" },
      { id: "abilities", label: `Abilities (${(sheet.abilities || []).length})` },
    ];
    if (this.activeTab === "spells" && !(sheet.spells || []).length) {
      this.activeTab = "blocks";
    }

    let bodyHtml = "";
    if (this.activeTab === "blocks") {
      bodyHtml = this._renderBlocks(lo);
    } else if (this.activeTab === "attacks") {
      bodyHtml = this._renderAttacks(lo);
    } else if (this.activeTab === "spells") {
      bodyHtml = this._renderSpells(sheet);
    } else if (this.activeTab === "costs") {
      bodyHtml = this._renderCosts(sheet, lo);
    } else {
      bodyHtml = this._renderAbilities(sheet);
    }

    const armorExtra = lo.armor_action_extra > 0 ? ` · +${lo.armor_action_extra}s armor pen` : "";
    const gearLine = [
      lo.armor_name || "No Armor",
      lo.off_hand_name ? `+ ${lo.off_hand_name}` : null,
    ]
      .filter(Boolean)
      .join(" ");

    slot.innerHTML = `
      <div class="sh-wrap">
        <div class="sh-tabbar">
          <div class="sh-tabs">
            ${tabs
              .map(
                (t) =>
                  `<button type="button" class="sh-tab ${t.id === this.activeTab ? "active" : ""}" data-sh-tab="${t.id}">${esc(t.label)}</button>`
              )
              .join("")}
          </div>
          <span class="sh-build-pill" title="Build & Level">${esc(sheet.build)} · L${sheet.level}</span>
        </div>

        <div class="sh-summary-strip">
          <span><strong>MD</strong> ${lo.melee_defense}</span>
          <span><strong>RD</strong> ${lo.ranged_defense}</span>
          ${lo.mental_defense > 0 ? `<span><strong>MDef</strong> ${lo.mental_defense}${lo.mental_armor ? `/${lo.mental_armor}A` : ""}</span>` : ""}
          <span><strong>DR</strong> ${lo.armor_dr}</span>
          <span><strong>Move</strong> ${lo.movement_free} / Dash ${lo.dash_squares} (${lo.dash_cost}s)</span>
          <span class="sh-gear-note" title="${esc(gearLine + armorExtra)}">${esc(gearLine + armorExtra)}</span>
        </div>

        <div class="sh-scroll">
          ${bodyHtml}
        </div>
      </div>
    `;

    slot.querySelectorAll("[data-sh-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.activeTab = btn.dataset.shTab;
        localStorage.setItem("tt_sheet_tab", this.activeTab);
        this._lastSig = "";
        this.render(this.slot, this.lastUnit);
      });
    });

    slot.querySelectorAll("[data-stage-dice]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sides = btn.dataset.stageDice
          .split(",")
          .map((x) => Number(x))
          .filter((x) => x > 0);
        const lbl = btn.dataset.stageLabel || "";
        if (sides.length) {
          this.onStageDice(sides, lbl);
        }
      });
    });
  }

  _renderBlocks(lo) {
    const b = lo.blocks;
    if (!b) return "";
    const showProne = (b.prone_extra || 0) > 0;
    const showMental = (b.mental_defense || 0) > 0;
    const rows = (b.perfect || [])
      .map(
        (r) => `<tr>
          <td class="sh-mono sh-center"><strong>${r.n}</strong></td>
          <td class="sh-mono sh-center">${r.step_cost}s</td>
          <td class="sh-mono sh-center"><strong>${r.total_cost}s</strong></td>
          <td class="sh-mono sh-center sh-val-melee">${r.melee_blocked}</td>
          <td class="sh-mono sh-center sh-val-ranged">${r.ranged_blocked}</td>
          ${showMental ? `<td class="sh-mono sh-center">${r.mental_blocked ?? 0}</td>` : ""}
          ${showProne ? `<td class="sh-mono sh-center sh-muted">${r.prone_total_cost}s</td>` : ""}
        </tr>`
      )
      .join("");

    const g = b.grazing;
    const grazingCard = g
      ? `<div class="sh-callout">
          <div class="sh-callout-title">Grazing Block</div>
          <div class="sh-callout-body">
            <span><strong>${g.cost}s</strong>${showProne ? ` (${g.prone_cost}s prone)` : ""}</span>
            <span>Blocks <strong>${g.melee_blocked}</strong> melee / <strong>${g.ranged_blocked}</strong> ranged</span>
            <span><strong>${g.leak}</strong> leak dmg · Armor DR <strong>${g.armor_soak}</strong></span>
          </div>
        </div>`
      : "";

    const poisedCard =
      b.poised_guard_cost != null
        ? `<div class="sh-callout sh-callout-teal">
            <div class="sh-callout-title">Poised Guard (Monk)</div>
            <div class="sh-callout-body">
              <span>Hold <strong>${b.poised_guard_cost}s</strong> per prepaid Perfect Block in this armor/shield loadout.</span>
            </div>
          </div>`
        : "";

    return `
      <div class="sh-section">
        <div class="sh-sec-head">
          <span>Perfect Blocks</span>
          <span class="sh-sec-sub">MD ${b.melee_defense} · RD ${b.ranged_defense} · Armor DR ${b.armor_dr}</span>
        </div>
        <table class="sh-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Step</th>
              <th>Total</th>
              <th>Melee</th>
              <th>Ranged</th>
              ${showMental ? `<th>Mental</th>` : ""}
              ${showProne ? `<th>Prone</th>` : ""}
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
      ${grazingCard}
      ${poisedCard}
    `;
  }

  _renderAttacks(lo) {
    const melee = lo.melee_attacks || [];
    const ranged = lo.ranged_attacks || [];

    const meleeHtml = melee
      .map((wp) => {
        const tags = [
          wp.slot !== "main" ? wp.slot.replace("_", " ") : null,
          wp.grip ? `${wp.grip}` : null,
          wp.reach > 1 ? `reach ${wp.reach}` : `reach 1`,
          wp.crit_range ? `crit ${wp.crit_range}` : null,
          wp.piercing > 0 ? `pierce ${wp.piercing}` : null,
          wp.light ? "light" : null,
          wp.quick_draw ? "quick draw" : null,
        ].filter(Boolean);

        const rows = (wp.steps || [])
          .map((st) => {
            const staged = [];
            for (let i = 0; i < st.steps; i++) {
              staged.push(...(wp.dice_sides || []));
            }
            const diceBtn = staged.length
              ? `<button type="button" class="sh-dice-btn" data-stage-dice="${staged.join(",")}" data-stage-label="${esc(`${wp.name} ${st.steps}s`)}" title="Stage ${staged.length} dice into Manual Dice Tray">🎲</button>`
              : "";
            return `<tr>
              <td class="sh-mono sh-center"><strong>${st.steps}</strong></td>
              <td class="sh-mono"><strong>${esc(st.roll_expr)}</strong></td>
              <td class="sh-mono sh-center">${st.step_cost}s</td>
              <td class="sh-mono sh-center"><strong>${st.total_cost}s</strong></td>
              <td class="sh-center">${diceBtn}</td>
            </tr>`;
          })
          .join("");

        const oa = wp.oa;
        let oaLine = "";
        if (oa) {
          const oaStepsTxt = (oa.steps || [])
            .map((o) => `${o.steps}s:${o.total_cost}`)
            .join(" · ");
          oaLine = oa.held_only
            ? `<div class="sh-oa-strip">OA: <strong>Held stamina only</strong> (${oaStepsTxt})</div>`
            : `<div class="sh-oa-strip">OA Cap: <strong>${oa.cap}s</strong> · Steps: ${oaStepsTxt}</div>`;
        }

        return `<div class="sh-card">
          <div class="sh-card-head">
            <strong>${esc(wp.name)}</strong>
            <div class="sh-tags">${tags.map((t) => `<span class="sh-tag">${esc(t)}</span>`).join("")}</div>
          </div>
          <table class="sh-table">
            <thead>
              <tr>
                <th>Steps</th>
                <th>Roll (Esc 0)</th>
                <th>Step</th>
                <th>Total</th>
                <th></th>
              </tr>
            </thead>
            <tbody>${rows}</tbody>
          </table>
          ${oaLine}
        </div>`;
      })
      .join("");

    const rangedHtml = ranged
      .map((wp) => {
        const tags = [
          wp.is_thrown ? "thrown" : "ranged",
          wp.crit_range ? `crit ${wp.crit_range}` : null,
          wp.piercing > 0 ? `pierce ${wp.piercing}` : null,
          wp.precise ? `precise (min ${wp.precise_min})` : null,
        ].filter(Boolean);

        const rows = (wp.aims || [])
          .map((a) => {
            const staged = [...(wp.dice_sides || [])];
            for (let i = 0; i < (a.total_aim_dice || 0); i++) {
              staged.push(wp.aim_die_size || 4);
            }
            const diceBtn = staged.length
              ? `<button type="button" class="sh-dice-btn" data-stage-dice="${staged.join(",")}" data-stage-label="${esc(`${wp.name} ${a.aims}a`)}" title="Stage weapon + aim dice into Manual Dice Tray">🎲</button>`
              : "";
            return `<tr>
              <td class="sh-mono sh-center"><strong>${a.aims}</strong></td>
              <td class="sh-mono"><strong>${esc(a.roll_expr)}</strong></td>
              <td class="sh-mono sh-center">${a.step_cost}s</td>
              <td class="sh-mono sh-center"><strong>${a.total_cost}s</strong></td>
              <td class="sh-center">${diceBtn}</td>
            </tr>`;
          })
          .join("");

        const bandsHtml = (wp.bands || []).length
          ? `<div class="sh-bands">${wp.bands
              .map(
                (bd) =>
                  `<span class="sh-band-pill"><strong>${esc(bd.band)}</strong> ${esc(bd.range)} (${signed(bd.penalty)})</span>`
              )
              .join("")}</div>`
          : "";

        return `<div class="sh-card">
          <div class="sh-card-head">
            <strong>${esc(wp.name)}</strong>
            <div class="sh-tags">${tags.map((t) => `<span class="sh-tag">${esc(t)}</span>`).join("")}</div>
          </div>
          <table class="sh-table">
            <thead>
              <tr>
                <th>Aims</th>
                <th>Roll (Esc 0)</th>
                <th>Step</th>
                <th>Total</th>
                <th></th>
              </tr>
            </thead>
            <tbody>${rows}</tbody>
          </table>
          ${bandsHtml}
        </div>`;
      })
      .join("");

    return `
      <div class="sh-note-banner">Escalation 0 prices &amp; precomputed modifiers. Click 🎲 to stage raw dice into the Dice Tray.</div>
      ${meleeHtml}
      ${rangedHtml}
    `;
  }

  _renderCosts(sheet, lo) {
    const qa = lo.quick_actions || {};
    const vitals = [
      ["Max HP", sheet.hp_death != null ? `${sheet.hp_max} (Death ${sheet.hp_death})` : `${sheet.hp_max} (System Shock)`],
      ["Max Stamina", `${sheet.stamina_max_full} (${sheet.stamina_formula})`],
      ["Recovery", `${sheet.recovery} stam / turn`],
      ["Initiative", `${signed(sheet.initiative_mod)} (tiebreak ${sheet.initiative_tiebreak})`],
      ["Dying Roll", sheet.dying_roll],
      ["Help Dying", `${sheet.help_dying_roll} (${qa.help_dying_cost ?? "—"}s)`],
    ];

    const quick = [
      ["Free Move", `${lo.movement_free} sq`],
      ["Dash", `${qa.dash_cost}s → +${qa.dash_squares} sq`],
      ["Quick Draw", `${qa.draw_quick_cost}s`],
      ["Avoid OA", `${qa.avoid_oa_base}s / enemy`],
      ["Equip Shield", `${qa.equip_shield_cost}s`],
      ["Remove Shield", `${qa.remove_shield_cost}s`],
    ];

    const attrOrder = ["STR", "FIN", "AGI", "INT", "WIL", "CUN"];
    const attrRows = attrOrder
      .map((k) => {
        const a = sheet.attributes?.[k];
        if (!a) return "";
        return `<tr>
          <td><strong>${k}</strong></td>
          <td class="sh-mono sh-center"><strong>${a.value}</strong></td>
          <td class="sh-mono sh-center">${a.odd}</td>
          <td class="sh-mono sh-center">${a.even}</td>
        </tr>`;
      })
      .join("");

    return `
      <div class="sh-kv-grid">
        ${vitals
          .map(
            ([k, v]) => `<div class="sh-kv">
              <span class="sh-kv-k">${esc(k)}</span>
              <strong class="sh-kv-v">${esc(v)}</strong>
            </div>`
          )
          .join("")}
      </div>

      <div class="sh-section">
        <div class="sh-sec-head"><span>Quick Action Costs</span></div>
        <div class="sh-kv-grid sh-kv-grid-3">
          ${quick
            .map(
              ([k, v]) => `<div class="sh-kv">
                <span class="sh-kv-k">${esc(k)}</span>
                <strong class="sh-kv-v sh-mono">${esc(v)}</strong>
              </div>`
            )
            .join("")}
        </div>
      </div>

      <div class="sh-section">
        <div class="sh-sec-head"><span>Attributes (Odd / Even Counts)</span></div>
        <table class="sh-table">
          <thead>
            <tr>
              <th>Attr</th>
              <th>Score</th>
              <th>Odd</th>
              <th>Even</th>
            </tr>
          </thead>
          <tbody>${attrRows}</tbody>
        </table>
      </div>
    `;
  }

  _renderSpells(sheet) {
    const spells = sheet.spells || [];
    if (!spells.length) {
      return `<div class="empty-state">No combat spells on this build.</div>`;
    }
    return spells
      .map((sp) => {
        const diceBtn = (sp.dice_sides || []).length
          ? `<button type="button" class="sh-dice-btn" data-stage-dice="${sp.dice_sides.join(",")}" data-stage-label="${esc(sp.name)}" title="Stage spell dice into Manual Dice Tray">🎲</button>`
          : "";
        const tags = [
          sp.school,
          `${sp.hands}H`,
          sp.uses_aim
            ? `${sp.actions} act + Aim`
            : sp.variable_steps
              ? "1+ steps"
              : `${sp.actions} act`,
          `${sp.cost_esc0}s (esc 0)`,
          sp.sustain ? `Sustain ${sp.sustain}` : null,
        ].filter(Boolean);
        return `<div class="sh-card sh-abil-card">
          <div class="sh-card-head">
            <strong>✧ ${esc(sp.name)}</strong>
            <div class="sh-tags">${tags.map((t) => `<span class="sh-tag">${esc(t)}</span>`).join("")}${diceBtn}</div>
          </div>
          ${sp.formula && sp.formula !== "—" ? `<div class="sh-mono" style="margin-bottom:4px;">Roll: <strong>${esc(sp.formula)}</strong> · vs ${esc(sp.defense)}</div>` : ""}
          <div class="sh-abil-sum">${esc(sp.summary)}</div>
        </div>`;
      })
      .join("");
  }

  _renderAbilities(sheet) {
    const abils = sheet.abilities || [];
    if (!abils.length) {
      return `<div class="empty-state">No class cores or abilities on this build.</div>`;
    }
    return abils
      .map((ab) => {
        const lines = (ab.lines || []).map((l) => `<li>${esc(l)}</li>`).join("");
        const cat = ab.category === "core" ? "Core" : "Ability";
        return `<div class="sh-card sh-abil-card">
          <div class="sh-card-head">
            <strong>${esc(ab.title || ab.name)}</strong>
            <span class="sh-tag ${ab.category === "core" ? "sh-tag-accent" : ""}">${cat}</span>
          </div>
          ${ab.summary ? `<div class="sh-abil-sum">${esc(ab.summary)}</div>` : ""}
          ${lines ? `<ul class="sh-abil-lines">${lines}</ul>` : ""}
        </div>`;
      })
      .join("");
  }
}
