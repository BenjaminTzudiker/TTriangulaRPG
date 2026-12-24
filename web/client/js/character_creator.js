// Character Creator studio: 3-column tactical UI backed 100% by `sim/` via /api/characters/preview.

import { api } from "./api.js";

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
  }[c]));
}

function defaultDraft(ruleset = "v0.14.0") {
  return {
    id: null,
    name: "New Hero",
    notes: "",
    ruleset,
    build: {
      level: 1,
      attributes: { STR: 0, AGI: 0, FIN: 0, INT: 0, WIL: 0, CUN: 0 },
      sp_attributes: { STR: 0, AGI: 0, FIN: 0, INT: 0, WIL: 0, CUN: 0 },
      cores: [],
      abilities: [],
      spells: [],
      utility_spells: [],
      budget: "check",
      loadouts: {
        main: { weapon: "longsword", grip: "one", off_hand: "shield", armor: "light" },
      },
    },
  };
}

function deepClone(obj) {
  return JSON.parse(JSON.stringify(obj));
}

export class CharacterCreator {
  constructor(rootEl, opts = {}) {
    this.root = rootEl;
    this.onToast = opts.onToast || (() => {});
    this.onCatalogChanged = opts.onCatalogChanged || (async () => {});
    this.onOpenRoom = opts.onOpenRoom || (async () => {});
    this.onShowTooltip = opts.onShowTooltip || (() => {});
    this.onHideTooltip = opts.onHideTooltip || (() => {});
    this.getIdentity = opts.getIdentity || (() => ({ id: "p1", name: "Player" }));

    this.schema = null;
    this.catalog = null;
    this.characters = [];
    this.draft = defaultDraft();
    this.dirty = false;
    this.activeTree = "fighter";
    this.previewLoadout = "main";
    this.preview = null;
    this.previewSeq = 0;
    this.previewTimer = null;
    this.search = "";
    this.importOpen = false;
    this.duelOpen = false;
    this.duelOpponent = "l1_sample";
    this.duelMap = "duel";
    this.returnBanner = null; // { label, onReturn }
    this._mounted = false;
  }

  async open(opts = {}) {
    this.returnBanner = opts.returnBanner || null;
    const cat = await api.catalog();
    this.catalog = cat;
    const { characters } = await api.listCharacters();
    this.characters = characters || [];

    if (opts.characterId) {
      await this.loadCustom(opts.characterId);
    } else if (opts.cloneBuiltin) {
      await this.cloneBuiltin(opts.cloneBuiltin);
    } else if (!this._mounted) {
      this.draft = defaultDraft(cat.baseline_ruleset || "v0.14.0");
      this.dirty = false;
    }

    if (!this.schema || this.schema.ruleset !== this.draft.ruleset) {
      this.schema = await api.builderSchema(this.draft.ruleset || cat.baseline_ruleset);
    }

    this._mounted = true;
    this._renderShell();
    this._renderAll();
    this.schedulePreview(0);
  }

  async refreshList() {
    const [{ characters }, cat] = await Promise.all([api.listCharacters(), api.catalog()]);
    this.characters = characters || [];
    this.catalog = cat;
    this._renderLibrary();
  }

  async loadCustom(id) {
    try {
      const rec = await api.getCharacter(id);
      this.draft = {
        id: rec.id,
        name: rec.name || rec.id,
        notes: rec.notes || "",
        ruleset: rec.ruleset || this.catalog?.baseline_ruleset || "v0.14.0",
        build: {
          spells: [],
          utility_spells: [],
          sp_attributes: { STR: 0, AGI: 0, FIN: 0, INT: 0, WIL: 0, CUN: 0 },
          ...deepClone(rec.build),
        },
      };
      this.dirty = false;
      this.previewLoadout = Object.keys(this.draft.build.loadouts || {})[0] || "main";
      if (!this.schema || this.schema.ruleset !== this.draft.ruleset) {
        this.schema = await api.builderSchema(this.draft.ruleset);
      }
      if (this._mounted) {
        this._renderAll();
        this.schedulePreview(0);
      }
    } catch (err) {
      this.onToast(`Could not load character: ${err.message}`);
    }
  }

  async cloneBuiltin(name) {
    try {
      const rec = await api.getBuiltinBuild(name);
      this.draft = {
        id: null,
        name: `${rec.name} (Copy)`,
        notes: `Cloned from built-in build ${name}`,
        ruleset: this.catalog?.baseline_ruleset || "v0.14.0",
        build: {
          spells: [],
          utility_spells: [],
          sp_attributes: { STR: 0, AGI: 0, FIN: 0, INT: 0, WIL: 0, CUN: 0 },
          ...deepClone(rec.build),
        },
      };
      this.dirty = true;
      this.previewLoadout = Object.keys(this.draft.build.loadouts || {})[0] || "main";
      if (!this.schema || this.schema.ruleset !== this.draft.ruleset) {
        this.schema = await api.builderSchema(this.draft.ruleset);
      }
      if (this._mounted) {
        this._renderAll();
        this.schedulePreview(0);
      }
      this.onToast(`Cloned built-in '${name}' into draft`, "info");
    } catch (err) {
      this.onToast(`Could not clone build: ${err.message}`);
    }
  }

  async startNew() {
    this.draft = defaultDraft(this.catalog?.baseline_ruleset || "v0.14.0");
    this.dirty = false;
    this.previewLoadout = "main";
    if (!this.schema || this.schema.ruleset !== this.draft.ruleset) {
      try {
        this.schema = await api.builderSchema(this.draft.ruleset);
      } catch (err) {
        this.onToast(err.message);
      }
    }
    this._renderAll();
    this.schedulePreview(0);
  }

  markDirty() {
    this.dirty = true;
    this.schedulePreview(90);
  }

  schedulePreview(delayMs = 90) {
    clearTimeout(this.previewTimer);
    this.previewTimer = setTimeout(() => this._fetchPreview(), delayMs);
  }

  async _fetchPreview() {
    const seq = ++this.previewSeq;
    try {
      const res = await api.previewCharacter({
        name: this.draft.name || "preview",
        ruleset: this.draft.ruleset,
        build: this.draft.build,
      });
      if (seq !== this.previewSeq) return;
      this.preview = res;
      const loNames = Object.keys(res.loadouts || {});
      if (loNames.length && !res.loadouts[this.previewLoadout]) {
        this.previewLoadout = loNames[0];
      }
      this._renderBudgets();
      this._renderAttributes();
      this._renderTrees();
      this._renderSpells();
      this._renderPreviewPanel();
    } catch (err) {
      if (seq !== this.previewSeq) return;
      this.preview = { valid: false, errors: [err.message], warnings: [], loadouts: {} };
      this._renderPreviewPanel();
    }
  }

  async saveCharacter({ saveAsCopy = false } = {}) {
    try {
      const payload = {
        name: (this.draft.name || "").trim() || "Custom Hero",
        notes: this.draft.notes || "",
        ruleset: this.draft.ruleset,
        build: this.draft.build,
      };
      let saved;
      if (this.draft.id && !saveAsCopy) {
        saved = await api.updateCharacter(this.draft.id, payload);
      } else {
        if (saveAsCopy) payload.name = `${payload.name} Copy`;
        saved = await api.createCharacter(payload);
      }
      this.draft.id = saved.id;
      this.draft.name = saved.name;
      this.dirty = false;
      await this.refreshList();
      await this.onCatalogChanged();
      this._renderIdentity();
      this._renderPreviewPanel();
      this.onToast(`Saved '${saved.name}' (${saved.id})`, "info");
    } catch (err) {
      this.onToast(`Save failed: ${err.message}`);
    }
  }

  async deleteCurrent() {
    if (!this.draft.id) return;
    const id = this.draft.id;
    const name = this.draft.name;
    try {
      await api.deleteCharacter(id);
      this.draft.id = null;
      this.dirty = true;
      await this.refreshList();
      await this.onCatalogChanged();
      this._renderPreviewPanel();
      this.onToast(`Deleted '${name}'`, "info");
    } catch (err) {
      this.onToast(`Delete failed: ${err.message}`);
    }
  }

  exportDraft(format = "json") {
    if (this.draft.id && !this.dirty) {
      const a = document.createElement("a");
      a.href = api.characterExportUrl(this.draft.id, format);
      a.click();
      return;
    }
    if (format === "toml") {
      this.onToast("Save the character first to export canonical TOML", "info");
      return;
    }
    const env = {
      format: "ttriangularpg.character.v1",
      id: this.draft.id || "draft_character",
      name: this.draft.name || "Draft Character",
      notes: this.draft.notes || "",
      ruleset: this.draft.ruleset,
      build: this.draft.build,
    };
    const blob = new Blob([JSON.stringify(env, null, 2) + "\n"], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(this.draft.id || "character").replace(/[^a-z0-9_-]/gi, "_")}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async launchQuickDuel() {
    const identity = this.getIdentity();
    const myBuild =
      this.draft.id && !this.dirty
        ? `custom:${this.draft.id}`
        : { name: this.draft.id || "custom_hero", ...deepClone(this.draft.build) };
    const oppBuild = this.duelOpponent || "l1_sample";
    const mapChoice = this.duelMap || "duel";
    const payload = {
      name: `${this.draft.name || "Hero"} vs ${oppBuild.replace("custom:", "")}`,
      title: `Spar: ${this.draft.name || "Hero"}`,
      ruleset: this.draft.ruleset,
      seed: Math.floor(Math.random() * 100000) + 1,
      player_id: identity.id,
      player_name: identity.name,
      ai_delay_ms: 450,
      combatants: [
        {
          id: "hero",
          team: "party",
          build: myBuild,
          loadout: this.previewLoadout || Object.keys(this.draft.build.loadouts)[0] || "main",
          default_controller: "human",
          ...(mapChoice !== "duel" ? { spawn: [2, 3] } : {}),
        },
        {
          id: "sparring_foe",
          team: "foes",
          build: oppBuild,
          default_controller: "ai",
          agent: {
            kind: "tactical",
            commit: "chipkill",
            target: "smart",
            holds: "smart",
            dash: "proactive",
            prone: "smart",
            abilities: "use",
          },
          ...(mapChoice !== "duel" ? { spawn: [7, 3] } : {}),
        },
      ],
    };
    if (mapChoice === "duel") {
      payload.arena = "all_adjacent";
    } else if (mapChoice === "arena_cover") {
      payload.arena = "map";
      payload.map_name = "sparring_yard";
      payload.map_text = [
        "##########",
        "#........#",
        "#...==...#",
        "#........#",
        "#...oo...#",
        "#........#",
        "##########",
      ].join("\n");
    } else {
      payload.arena = "map";
      payload.map = mapChoice;
      payload.combatants[0].spawn = "S";
      payload.combatants[1].spawn = "W";
    }
    try {
      const snap = await api.createRoom(payload);
      this.duelOpen = false;
      await this.onOpenRoom(snap.room.room_id);
    } catch (err) {
      this.onToast(`Quick Duel failed: ${err.message}`);
    }
  }

  // --- Rendering ---------------------------------------------------------------------

  _renderShell() {
    this.root.innerHTML = `
      <div class="creator-shell">
        <aside class="creator-sidebar" id="cc-library"></aside>
        <main class="creator-main" id="cc-editor">
          <div id="cc-return-banner"></div>
          <section class="creator-card" id="cc-identity"></section>
          <section class="creator-card" id="cc-budgets"></section>
          <section class="creator-card" id="cc-attrs"></section>
          <section class="creator-card" id="cc-trees"></section>
          <section class="creator-card" id="cc-spells"></section>
          <section class="creator-card" id="cc-loadouts"></section>
        </main>
        <aside class="creator-preview" id="cc-preview"></aside>
      </div>
      <div id="cc-import-modal" class="modal hidden"></div>
    `;

    // Wire live sheet & concept `?` hover tooltips across the whole Character Creator
    const showTipForTarget = (target) => {
      if (!target) {
        this.onHideTooltip();
        return;
      }
      if (target.dataset.ccHelp) {
        const inPreview = Boolean(target.closest?.("#cc-preview"));
        this.onShowTooltip(
          target,
          this._helpInfo(target.dataset.ccHelp),
          inPreview ? "left" : "below"
        );
        return;
      }
      if (target.dataset.ccTip) {
        const card = this.preview?.loadouts?.[this.previewLoadout];
        if (card?.explanations?.[target.dataset.ccTip]) {
          this.onShowTooltip(target, card.explanations[target.dataset.ccTip], "left");
          return;
        }
      }
      this.onHideTooltip();
    };
    this.root.addEventListener("mousemove", (e) => {
      const target = e.target.closest?.("[data-cc-help], [data-cc-tip]");
      showTipForTarget(target);
    });
    this.root.addEventListener("focusin", (e) => {
      const target = e.target.closest?.("[data-cc-help], [data-cc-tip]");
      if (target) showTipForTarget(target);
    });
    this.root.addEventListener("focusout", (e) => {
      if (e.target.closest?.("[data-cc-help], [data-cc-tip]")) this.onHideTooltip();
    });
    this.root.addEventListener("mouseleave", () => this.onHideTooltip());
    this.root.querySelector("#cc-editor")?.addEventListener("scroll", () => this.onHideTooltip());
    this.root.querySelector("#cc-preview")?.addEventListener("scroll", () => this.onHideTooltip());
  }

  _helpInfo(key) {
    const b = this.preview?.budget || {};
    const res = this.schema?.resources || {};
    const attrs = this.draft.build.attributes || {};
    const spAttrs = this.draft.build.sp_attributes || {};
    const lvl = this.draft.build.level ?? 1;
    const card = this.preview?.loadouts?.[this.previewLoadout];
    const spEnabled = Boolean(b.sp_enabled ?? (res.sp_attr_curve && res.sp_attr_curve !== "none"));
    const spellsOn = Boolean(res.allows_spells);
    const maxTier = this.schema?.class_trees?.max_tier || 3;

    if (key === "ep") {
      const epDigs = (res.expertise_digits || "0269").split("").join(", ");
      return {
        title: "Expertise Points (EP)",
        summary: "Spent on combat attributes (STR, AGI, FIN, INT, WIL, CUN) from 0 to 6.",
        lines: [
          `Current: ${b.ep_spent ?? 0} / ${b.ep_budget ?? 0} EP (${b.ep_remaining ?? 0} left at Level ${lvl})`,
          `Budget: ${res.base_ep_l1 ?? 5} at L1, +1 at levels ending in ${epDigs} (44 at L99)`,
          "Triangular cost: raising a stat to N costs N EP (totals: 1, 3, 6, 10, 15, 21)",
          "Combat stats & prerequisites use EP attributes only; checks add EP + SP",
        ],
      };
    }
    if (key === "ap") {
      const intOdd = Math.floor(((attrs.INT || 0) + 1) / 2);
      const apDigs = (res.ability_digits || "147").split("").join(", ");
      const lines = [
        `Current: ${b.ap_spent ?? 0} / ${b.ap_budget ?? 0} AP (${b.ap_remaining ?? 0} left at Level ${lvl})`,
        `Base progression: +1 AP at levels ending in ${apDigs} (30 base at L99)`,
        spellsOn
          ? "Bonus AP from even INT: +1 at L0/30/60/90 (INT 2), L10/40/70 (INT 4), L20/50/80 (INT 6)"
          : "Bonus AP from even INT: +1 per schedule step at INT 2 / 4 / 6",
        `Keystones (Class Cores & Keystone abilities) escalate together: 1, 2, 3… AP (next Core: ${b.next_core_cost ?? 1} AP)`,
      ];
      if (spellsOn) {
        lines.push(
          `Odd INT exempts first ${intOdd} non-core Keystone(s) from escalating (next non-core KS: ${b.next_keystone_cost ?? 1} AP)`
        );
        lines.push(
          `Wizard/Cleric Cores each grant 2 free Tier-1 spell categories (${b.free_category_credit ?? 0} used)`
        );
      }
      return {
        title: "Ability Points (AP)",
        summary: "Spent on Class Cores, Tier Unlocks, class abilities, and spell categories.",
        lines,
      };
    }
    if (key === "sp") {
      const spSpells = (b.sp_extra_spell_cost || 0) + (b.sp_utility_cost || 0);
      return {
        title: "Skill Points (SP)",
        summary: "Out-of-combat attribute bonuses and extra spell versatility.",
        lines: [
          `Current: ${b.sp_spent ?? 0} / ${b.sp_budget ?? 25} SP (${b.sp_remaining ?? 0} left at Level ${lvl})`,
          `Spent breakdown: ${b.sp_attr_cost || 0} SP on attributes · ${spSpells} SP on spells`,
          "Budget: 25 SP at Level 1, +1 SP every 2 levels (55 SP at Level 60+)",
          "SP Attributes (+1 to +4): marginal cost 1 / 2 / 4 / 8 SP (totals 1, 3, 7, 15); adds to out-of-combat checks only",
          "Spells: 1st combat spell in each category is free; extra spells & utility spells cost 1 SP each",
        ],
      };
    }
    if (key === "ruleset") {
      return {
        title: `RuleSet (${this.draft.ruleset})`,
        summary: "Selects which Playtest Packet rules & equipment table validate and derive this build.",
        lines: [
          `Active preset: ${this.schema?.ruleset || this.draft.ruleset} (digest ${this.schema?.ruleset_digest || "—"})`,
          `Equipment table: ${this.schema?.equipment_table || "—"}`,
          "v0.14.0 (baseline) includes Magic, Mental Defense, 6-tier trees, Keystones, SP, and Last Stand / Unbroken",
          "Earlier presets (v0.13.5, v0.9, etc.) preserve historical rules for parity and older saved builds",
        ],
      };
    }
    if (key === "sandbox") {
      return {
        title: "Ignore Budget (Sandbox / NPC)",
        summary: "Bypass EP, AP, SP budgets and tree/attribute prerequisites.",
        lines: [
          "Still derives exact combat stats, defenses, weapons, and spells through sim/",
          "Useful for custom NPCs, bosses, or testing high-tier ability combinations freely",
        ],
      };
    }
    if (key === "attributes") {
      const lines = [
        "EP (0–6): governs combat stats, gear requirements, and ability prerequisites (Nth point costs N EP)",
        "Odd / even breakpoints matter: e.g. even STR (+2 HP), even AGI (+MD/RD), odd AGI (+Move/Dash), odd FIN (+phys crit/OA cap/band), even FIN (+MD), odd CUN (+mental crit)",
      ];
      if (spEnabled) {
        lines.push(
          "SP (+0–4): costs 1/2/4/8 SP per step and adds to out-of-combat checks (2d12 + EP + SP), not combat stats"
        );
        lines.push("At the table, EP and SP attribute points can be traded freely as long as you hold the points");
      }
      return {
        title: "Attributes (EP & SP)",
        summary: "Core character ratings split between combat Expertise (EP) and non-combat Skill (SP).",
        lines,
      };
    }
    if (key === "keystone") {
      const intOdd = Math.floor(((attrs.INT || 0) + 1) / 2);
      return {
        title: "Keystone Ability",
        summary: "Powerful defining abilities (including all Class Cores) that share an escalating AP cost.",
        lines: [
          `Keystones currently owned: ${b.keystones ?? 0} (${b.non_core_keystones ?? 0} non-core)`,
          `Cost progression: 1st = 1 AP, 2nd = 2 AP, 3rd = 3 AP… (next Core: ${b.next_core_cost ?? 1} AP)`,
          `Odd INT exemption: your first ${intOdd} non-core Keystone(s) cost 1 AP and don't raise future Keystone costs (next non-core: ${b.next_keystone_cost ?? 1} AP)`,
        ],
      };
    }
    if (key === "trees") {
      return {
        title: "Class Trees, Cores & Keystones",
        summary: `Unlock class trees (Tiers 1–${maxTier}) by taking their Class Core.`,
        lines: [
          "Class Core (Keystone): grants the class signature ability and opens Tier 1 features",
          "Tier Unlocks: taking a Tier N unlock ability opens Tier N features in that tree (in order)",
          "Keystones share an escalating AP cost (1, 2, 3…); odd INT exempts your first odd(INT) non-core Keystones",
          "Multi-tree abilities can be taken from any tree where you meet the tier and prerequisites",
        ],
      };
    }
    if (key === "spells") {
      return {
        title: "Spells & Magic",
        summary: "Known combat and utility spells unlocked via Wizard & Cleric spell categories.",
        lines: [
          "1st combat spell in each unlocked category is free; additional spells in that category cost 1 SP",
          "Utility spells cost 1 SP each and require any unlocked category in that school",
          "Casting hands: 1H/2H spells need that many free hands (War Caster waives held weapons; FIN 3 covers 2H)",
          "Armor spell tax: +1 / +2 / +3 stamina per spell action in light / medium / heavy armor",
          "Sustain: held stamina maintaining ongoing spells; multi-sustain adds +2 per extra spell (+0/+2/+6/+12); breaks on HP loss exceeding odd-WIL resilience",
        ],
      };
    }
    if (key === "loadouts") {
      return {
        title: "Loadouts & Equipment",
        summary: "Named gear sets you can switch between during combat.",
        lines: [
          "First loadout is equipped when combat begins; click Preview to inspect each set's derived stats",
          "Switching weapons: 1st draw on your turn is free (otherwise 1 stam); Quick Draw works in reactions",
          "Armor below its STR requirement adds +1 stamina per action per point short",
          "Two-handed weapons occupy the off-hand; leaving a hand free allows unarmed strikes and 1H casting",
        ],
      };
    }
    if (key === "sheet") {
      return {
        title: "Live Character Sheet",
        summary: "Every stat is derived directly by the Python rules engine (sim/).",
        lines: [
          "Hover any stat pill, gear row, ability, or spell to inspect its exact rules formula",
          "Live sheet updates even while temporarily over budget so you can plan builds freely",
        ],
      };
    }
    if (key === "init") {
      return {
        title: "Initiative Bonus",
        summary: "Determines turn order and dash-phase priority.",
        lines: [
          `Roll: 2d12 + ${card?.initiative_bonus ?? 0} (even AGI + CUN)`,
          "Higher initiative acts earlier and can preempt lower-initiative dash-phase actions",
        ],
      };
    }
    if (key === "oa_cap") {
      return {
        title: "Opportunity Attack Cap",
        summary: "Maximum ready stamina you can spend on a single melee Opportunity Attack.",
        lines: [
          `Base cap: ${card?.oa_cap != null ? `${card.oa_cap} ready stamina (1 + odd FIN)` : "Uncapped"}`,
          "Stamina held on the mover can be spent on top of (or instead of) ready stamina",
        ],
      };
    }
    if (key === "cast_hands") {
      return {
        title: "Casting Hands & Armor Tax",
        summary: "Hand availability and armor surcharge for casting spells in this loadout.",
        lines: [
          `Free casting hands: ${card?.casting_free_hands ?? 0}H (1H spells need 1H; 2H spells need 2H)`,
          `Armor spell surcharge: +${card?.spell_armor_tax ?? 0} stamina per spell action`,
          "War Caster (FIN 2) frees weapon hands; Armored / Frontline Casting each reduce armor tax by 1",
        ],
      };
    }
    if (key === "sp_checks") {
      return {
        title: "Out-of-Combat Checks (EP + SP)",
        summary: "Total attribute bonus added to 2d12 non-combat skill checks.",
        lines: ["STR", "AGI", "FIN", "INT", "WIL", "CUN"].map((k) => {
          const ep = attrs[k] || 0;
          const sp = spAttrs[k] || 0;
          return `${k}: +${ep + sp} (${ep} EP + ${sp} SP)`;
        }),
      };
    }
    return null;
  }

  _renderAll() {
    this._renderReturnBanner();
    this._renderLibrary();
    this._renderIdentity();
    this._renderBudgets();
    this._renderAttributes();
    this._renderTrees();
    this._renderSpells();
    this._renderLoadouts();
    this._renderPreviewPanel();
    this._renderImportModal();
  }

  _renderReturnBanner() {
    const el = this.root.querySelector("#cc-return-banner");
    if (!el) return;
    if (!this.returnBanner) {
      el.innerHTML = "";
      return;
    }
    el.innerHTML = `
      <div class="return-banner">
        <span>Editing character from Scenario Creator</span>
        <button class="btn btn-sm btn-teal" id="cc-return-btn">← ${esc(this.returnBanner.label || "Back to Scenario")}</button>
      </div>`;
    el.querySelector("#cc-return-btn")?.addEventListener("click", () => {
      const cb = this.returnBanner?.onReturn;
      this.returnBanner = null;
      cb?.();
    });
  }

  _renderLibrary() {
    const el = this.root.querySelector("#cc-library");
    if (!el) return;
    const q = this.search.trim().toLowerCase();
    const customList = this.characters.filter(
      (c) => !q || c.name.toLowerCase().includes(q) || c.id.toLowerCase().includes(q)
    );
    const builtinList = (this.catalog?.builds || []).filter(
      (b) => !q || b.toLowerCase().includes(q)
    );

    const customHtml = customList.length
      ? customList
          .map((c) => {
            const active = this.draft.id === c.id ? "active" : "";
            const lvl = c.build?.level ?? 1;
            const cores = (c.build?.cores || []).map((x) => x[0].toUpperCase()).join("");
            const abCount = (c.build?.abilities || []).length;
            const sub = `L${lvl}${cores ? ` · ${cores}` : ""}${abCount ? ` · ${abCount} ab` : ""}`;
            return `<div class="lib-item ${active}" data-cc-load="${esc(c.id)}">
              <div class="lib-item-main">
                <div class="lib-item-title">${esc(c.name)}</div>
                <div class="lib-item-sub">${esc(sub)}</div>
              </div>
              <button class="btn-icon" data-cc-del-id="${esc(c.id)}" title="Delete character">✕</button>
            </div>`;
          })
          .join("")
      : `<div class="lib-empty">No saved characters yet. Create one or import JSON/TOML.</div>`;

    const builtinHtml = builtinList
      .map(
        (b) => `<div class="lib-item lib-item-builtin" data-cc-clone="${esc(b)}">
          <div class="lib-item-main">
            <div class="lib-item-title">${esc(b)}</div>
            <div class="lib-item-sub">Built-in · click to clone</div>
          </div>
          <span class="badge">Clone</span>
        </div>`
      )
      .join("");

    el.innerHTML = `
      <div class="lib-head">
        <h3>Characters</h3>
        <div class="lib-head-btns">
          <button class="btn btn-sm btn-primary" id="cc-new-btn">+ New</button>
          <button class="btn btn-sm btn-ghost" id="cc-import-btn" title="Import JSON or TOML">Import</button>
        </div>
      </div>
      <input class="lib-search" id="cc-search" type="text" placeholder="Filter characters..." value="${esc(this.search)}" />
      <div class="lib-scroll">
        <div class="lib-section-label">Saved Custom (${customList.length})</div>
        <div class="lib-list">${customHtml}</div>
        <div class="lib-section-label">Built-in Library (${builtinList.length})</div>
        <div class="lib-list">${builtinHtml}</div>
      </div>
    `;

    el.querySelector("#cc-new-btn")?.addEventListener("click", () => this.startNew());
    el.querySelector("#cc-import-btn")?.addEventListener("click", () => {
      this.importOpen = true;
      this._renderImportModal();
    });
    const searchEl = el.querySelector("#cc-search");
    searchEl?.addEventListener("input", () => {
      this.search = searchEl.value;
      const caret = searchEl.selectionStart;
      this._renderLibrary();
      const again = this.root.querySelector("#cc-search");
      if (again) {
        again.focus();
        again.setSelectionRange(caret, caret);
      }
    });
    el.querySelectorAll("[data-cc-load]").forEach((row) => {
      row.addEventListener("click", (e) => {
        if (e.target.closest("[data-cc-del-id]")) return;
        this.loadCustom(row.dataset.ccLoad);
      });
    });
    el.querySelectorAll("[data-cc-del-id]").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        e.stopPropagation();
        const cid = btn.dataset.ccDelId;
        try {
          await api.deleteCharacter(cid);
          if (this.draft.id === cid) {
            this.draft.id = null;
            this.dirty = true;
          }
          await this.refreshList();
          await this.onCatalogChanged();
          this._renderPreviewPanel();
          this.onToast(`Deleted '${cid}'`, "info");
        } catch (err) {
          this.onToast(`Delete failed: ${err.message}`);
        }
      });
    });
    el.querySelectorAll("[data-cc-clone]").forEach((row) => {
      row.addEventListener("click", () => this.cloneBuiltin(row.dataset.ccClone));
    });
  }

  _renderIdentity() {
    const el = this.root.querySelector("#cc-identity");
    if (!el) return;
    const rulesets = this.schema?.rulesets || this.catalog?.rulesets || [];
    const rsOpts = rulesets
      .map(
        (r) =>
          `<option value="${esc(r.name)}" ${r.name === this.draft.ruleset ? "selected" : ""}>${esc(r.name)}${r.baseline ? " (baseline)" : ""}</option>`
      )
      .join("");
    const sandbox = this.draft.build.budget === "ignore";
    const statusPill = this.draft.id
      ? `<span class="badge badge-teal">${esc(this.draft.id)}${this.dirty ? " · unsaved" : ""}</span>`
      : `<span class="badge">Unsaved Draft</span>`;

    const baselineRs = this.catalog?.baseline_ruleset || "v0.14.0";
    const olderRsBanner =
      this.draft.ruleset && baselineRs && this.draft.ruleset !== baselineRs
        ? `<div class="return-banner" style="margin-top:8px;">
            <span>Viewing older ruleset <strong>${esc(this.draft.ruleset)}</strong> (newer classes, abilities, Spells &amp; SP live in ${esc(baselineRs)}).</span>
            <button type="button" class="btn btn-sm btn-teal" id="cc-upgrade-rs">Switch to ${esc(baselineRs)}</button>
          </div>`
        : "";
    el.innerHTML = `
      <div class="creator-card-head">
        <h2>Identity &amp; Ruleset ${statusPill}</h2>
        <label class="sandbox-toggle">
          <input type="checkbox" id="cc-sandbox" ${sandbox ? "checked" : ""} />
          <span>Ignore Budget (Sandbox / NPC)</span>
          <span class="info-dot" tabindex="0" data-cc-help="sandbox">?</span>
        </label>
      </div>
      <div class="creator-form-grid">
        <div class="field field-wide">
          <label for="cc-name">Character Name</label>
          <input id="cc-name" type="text" maxlength="48" value="${esc(this.draft.name)}" placeholder="e.g. Iron Vanguard" />
        </div>
        <div class="field field-narrow">
          <label for="cc-level">Level</label>
          <div class="num-stepper">
            <button type="button" class="btn btn-sm" id="cc-lvl-dec">−</button>
            <input id="cc-level" type="number" min="0" max="99" value="${this.draft.build.level}" />
            <button type="button" class="btn btn-sm" id="cc-lvl-inc">+</button>
          </div>
        </div>
        <div class="field">
          <label for="cc-ruleset">RuleSet <span class="info-dot" tabindex="0" data-cc-help="ruleset">?</span></label>
          <select id="cc-ruleset">${rsOpts}</select>
        </div>
      </div>
      <div class="field" style="margin-top:8px;">
        <label for="cc-notes">Notes (optional)</label>
        <input id="cc-notes" type="text" maxlength="200" value="${esc(this.draft.notes)}" placeholder="Role, tactics, or build concept..." />
      </div>
      ${olderRsBanner}
    `;

    el.querySelector("#cc-name")?.addEventListener("input", (e) => {
      this.draft.name = e.target.value;
      this.markDirty();
    });
    el.querySelector("#cc-notes")?.addEventListener("input", (e) => {
      this.draft.notes = e.target.value;
      this.dirty = true;
    });
    const setLevel = (val) => {
      this.draft.build.level = Math.max(0, Math.min(99, Math.floor(Number(val) || 0)));
      const inp = el.querySelector("#cc-level");
      if (inp) inp.value = String(this.draft.build.level);
      this.markDirty();
    };
    el.querySelector("#cc-level")?.addEventListener("change", (e) => setLevel(e.target.value));
    el.querySelector("#cc-lvl-dec")?.addEventListener("click", () => setLevel(this.draft.build.level - 1));
    el.querySelector("#cc-lvl-inc")?.addEventListener("click", () => setLevel(this.draft.build.level + 1));

    el.querySelector("#cc-sandbox")?.addEventListener("change", (e) => {
      this.draft.build.budget = e.target.checked ? "ignore" : "check";
      this.markDirty();
    });
    const applyRuleset = async (nextRs) => {
      this.draft.ruleset = nextRs;
      try {
        this.schema = await api.builderSchema(this.draft.ruleset);
        this._renderIdentity();
        this._renderAttributes();
        this._renderLoadouts();
        this._renderTrees();
        this._renderSpells();
      } catch (err) {
        this.onToast(err.message);
      }
      this.dirty = true;
      this.schedulePreview(0);
    };
    el.querySelector("#cc-ruleset")?.addEventListener("change", (e) => applyRuleset(e.target.value));
    el.querySelector("#cc-upgrade-rs")?.addEventListener("click", () => applyRuleset(baselineRs));
  }

  _renderBudgets() {
    const el = this.root.querySelector("#cc-budgets");
    if (!el) return;
    const b = this.preview?.budget;
    if (!b) {
      el.innerHTML = `<div class="muted-text">Calculating budgets from <code>sim/</code>...</div>`;
      return;
    }
    const sandbox = b.mode === "ignore";
    const epPct = b.ep_budget > 0 ? Math.min(100, Math.round((b.ep_spent / b.ep_budget) * 100)) : 100;
    const apPct = b.ap_budget > 0 ? Math.min(100, Math.round((b.ap_spent / b.ap_budget) * 100)) : 100;
    const epOver = !sandbox && b.ep_spent > b.ep_budget;
    const apOver = !sandbox && b.ap_spent > b.ap_budget;
    const spEnabled = Boolean(b.sp_enabled);
    const spPct = b.sp_budget > 0 ? Math.min(100, Math.round((b.sp_spent / b.sp_budget) * 100)) : 100;
    const spOver = spEnabled && !sandbox && b.sp_spent > b.sp_budget;
    const fmtDelta = (spent, budget, remaining, over) =>
      sandbox ? "sandbox" : over ? `+${spent - budget} over` : `${remaining} left`;
    const apSub = [
      `Core ${b.next_core_cost}`,
      b.next_keystone_cost != null && b.next_keystone_cost !== b.next_core_cost
        ? `KS ${b.next_keystone_cost}`
        : null,
      b.free_category_credit > 0 ? `${b.free_category_credit} free T1` : null,
    ]
      .filter(Boolean)
      .join(" · ");
    const spSpells = (b.sp_extra_spell_cost || 0) + (b.sp_utility_cost || 0);
    const spMeter = spEnabled
      ? `<div class="budget-meter ${spOver ? "is-over" : ""}">
          <div class="budget-row">
            <span class="budget-label"><strong>SP</strong><span class="info-dot" tabindex="0" data-cc-help="sp">?</span></span>
            <span class="budget-nums mono"><span><strong>${b.sp_spent}</strong>/${b.sp_budget}</span><span class="budget-delta">(${fmtDelta(b.sp_spent, b.sp_budget, b.sp_remaining, spOver)})</span></span>
          </div>
          <div class="meter-track"><div class="meter-fill ${spOver ? "fill-danger" : "fill-spell"}" style="width:${spPct}%"></div></div>
          <div class="budget-sub">Attrs ${b.sp_attr_cost || 0} · Spells ${spSpells}</div>
        </div>`
      : "";

    el.innerHTML = `
      <div class="budget-grid ${spEnabled ? "budget-grid-3" : ""}">
        <div class="budget-meter ${epOver ? "is-over" : ""}">
          <div class="budget-row">
            <span class="budget-label"><strong>EP</strong><span class="info-dot" tabindex="0" data-cc-help="ep">?</span></span>
            <span class="budget-nums mono"><span><strong>${b.ep_spent}</strong>/${b.ep_budget}</span><span class="budget-delta">(${fmtDelta(b.ep_spent, b.ep_budget, b.ep_remaining, epOver)})</span></span>
          </div>
          <div class="meter-track"><div class="meter-fill ${epOver ? "fill-danger" : "fill-accent"}" style="width:${epPct}%"></div></div>
          <div class="budget-sub">Attributes 0–6</div>
        </div>
        <div class="budget-meter ${apOver ? "is-over" : ""}">
          <div class="budget-row">
            <span class="budget-label"><strong>AP</strong><span class="info-dot" tabindex="0" data-cc-help="ap">?</span></span>
            <span class="budget-nums mono"><span><strong>${b.ap_spent}</strong>/${b.ap_budget}</span><span class="budget-delta">(${fmtDelta(b.ap_spent, b.ap_budget, b.ap_remaining, apOver)})</span></span>
          </div>
          <div class="meter-track"><div class="meter-fill ${apOver ? "fill-danger" : "fill-teal"}" style="width:${apPct}%"></div></div>
          <div class="budget-sub">Next: ${esc(apSub)}</div>
        </div>
        ${spMeter}
      </div>
    `;
  }

  _renderAttributes() {
    const el = this.root.querySelector("#cc-attrs");
    if (!el) return;
    const attrs = this.draft.build.attributes;
    const spAttrs = (this.draft.build.sp_attributes ||= { STR: 0, AGI: 0, FIN: 0, INT: 0, WIL: 0, CUN: 0 });
    const spEnabled = Boolean(this.schema?.resources?.sp_attr_curve && this.schema.resources.sp_attr_curve !== "none");
    const spCosts = this.schema?.resources?.sp_attr_costs || [0, 1, 3, 7, 15];
    const hints = this.preview?.attr_hints || {};
    const names = {
      STR: "Strength",
      AGI: "Agility",
      FIN: "Finesse",
      INT: "Intelligence",
      WIL: "Willpower",
      CUN: "Cunning",
    };

    const cards = ["STR", "AGI", "FIN", "INT", "WIL", "CUN"]
      .map((k) => {
        const val = attrs[k] ?? 0;
        const spVal = spAttrs[k] ?? 0;
        const spSpent = spCosts[spVal] ?? 0;
        const h = hints[k];
        const spent = h ? h.ep_spent : (val * (val + 1)) / 2;
        const nextTxt =
          h && h.next_ep != null
            ? `+${h.next_ep} EP: ${h.next_note}`
            : val >= 6
            ? "Max (6)"
            : `+${val + 1} EP`;
        const spRow = spEnabled
          ? `<div class="sp-stepper" title="Out-of-combat SP attribute bonus (1/2/4/8 SP; total check bonus = ${val + spVal})">
              <span class="sp-label">SP +${spVal} (${spSpent} SP)</span>
              <div class="sp-btns">
                <button type="button" class="btn btn-xs" data-sp-dec="${k}" ${spVal <= 0 ? "disabled" : ""}>−</button>
                <button type="button" class="btn btn-xs" data-sp-inc="${k}" ${spVal >= 4 ? "disabled" : ""}>+</button>
              </div>
            </div>`
          : "";
        return `<div class="attr-card">
          <div class="attr-card-top">
            <span class="attr-code">${k}</span>
            <span class="attr-name">${names[k]}</span>
            <span class="attr-ep">${spent} EP</span>
          </div>
          <div class="attr-stepper">
            <button type="button" class="btn btn-sm" data-attr-dec="${k}" ${val <= 0 ? "disabled" : ""}>−</button>
            <span class="attr-val">${val}</span>
            <button type="button" class="btn btn-sm" data-attr-inc="${k}" ${val >= 6 ? "disabled" : ""}>+</button>
          </div>
          ${spRow}
          <div class="attr-hint" title="${esc(nextTxt)}">${esc(nextTxt)}</div>
        </div>`;
      })
      .join("");

    el.innerHTML = `
      <div class="creator-card-head">
        <h2>Attributes <span class="info-dot" tabindex="0" data-cc-help="attributes">?</span> <span class="head-sub">0–6 EP${spEnabled ? " · +0–4 SP" : ""}</span></h2>
      </div>
      <div class="attrs-grid">${cards}</div>
    `;

    el.querySelectorAll("[data-attr-dec]").forEach((b) =>
      b.addEventListener("click", () => {
        const k = b.dataset.attrDec;
        this.draft.build.attributes[k] = Math.max(0, (this.draft.build.attributes[k] || 0) - 1);
        this._renderAttributes();
        this.markDirty();
      })
    );
    el.querySelectorAll("[data-attr-inc]").forEach((b) =>
      b.addEventListener("click", () => {
        const k = b.dataset.attrInc;
        this.draft.build.attributes[k] = Math.min(6, (this.draft.build.attributes[k] || 0) + 1);
        this._renderAttributes();
        this.markDirty();
      })
    );
    el.querySelectorAll("[data-sp-dec]").forEach((b) =>
      b.addEventListener("click", () => {
        const k = b.dataset.spDec;
        this.draft.build.sp_attributes[k] = Math.max(0, (this.draft.build.sp_attributes[k] || 0) - 1);
        this._renderAttributes();
        this.markDirty();
      })
    );
    el.querySelectorAll("[data-sp-inc]").forEach((b) =>
      b.addEventListener("click", () => {
        const k = b.dataset.spInc;
        this.draft.build.sp_attributes[k] = Math.min(4, (this.draft.build.sp_attributes[k] || 0) + 1);
        this._renderAttributes();
        this.markDirty();
      })
    );
  }

  _renderTrees() {
    const el = this.root.querySelector("#cc-trees");
    if (!el || !this.schema) return;
    const cores = this.schema.cores || [];
    const byTree = this.schema.class_trees?.by_tree || {};
    const classless = this.schema.class_trees?.classless || [];
    const maxTier = this.schema.class_trees?.max_tier || 3;
    const states = this.preview?.ability_states || {};
    const ownedCores = new Set(this.draft.build.cores || []);
    const ownedAbils = new Set(this.draft.build.abilities || []);

    const validTabs = [...cores.map((c) => c.id), ...(classless.length ? ["classless"] : [])];
    if (!validTabs.includes(this.activeTree)) {
      this.activeTree = cores[0]?.id || "fighter";
    }

    const tabsHtml = [
      ...cores.map((c) => {
        const treeData = byTree[c.id] || {};
        const allInTree = [];
        for (let t = 1; t <= maxTier; t++) {
          if (t > 1) allInTree.push(...(treeData[`tier${t}_unlock`] || []));
          allInTree.push(...(treeData[`tier${t}`] || []));
        }
        const pickedCount =
          (ownedCores.has(c.id) ? 1 : 0) + allInTree.filter((a) => ownedAbils.has(a.id)).length;
        const active = this.activeTree === c.id ? "active" : "";
        return `<button type="button" class="tree-tab ${active} ${ownedCores.has(c.id) ? "has-core" : ""}" data-tree-tab="${esc(c.id)}">
          <span>${esc(c.id[0].toUpperCase() + c.id.slice(1))}</span>
          ${pickedCount > 0 ? `<span class="tree-count">${pickedCount}</span>` : ""}
        </button>`;
      }),
      ...(classless.length
        ? [
            (() => {
              const pickedCount = classless.filter((a) => ownedAbils.has(a.id)).length;
              const active = this.activeTree === "classless" ? "active" : "";
              return `<button type="button" class="tree-tab ${active}" data-tree-tab="classless">
                <span>Classless</span>
                ${pickedCount > 0 ? `<span class="tree-count">${pickedCount}</span>` : ""}
              </button>`;
            })(),
          ]
        : []),
    ].join("");

    const activeCore =
      this.activeTree === "classless" ? null : cores.find((c) => c.id === this.activeTree) || cores[0];
    const hasCore = activeCore && ownedCores.has(activeCore.id);
    const coreCostNext = this.preview?.budget?.next_core_cost ?? ownedCores.size + 1;
    const coreCardHtml = activeCore
      ? `<div class="core-banner ${hasCore ? "is-selected" : ""}" data-toggle-core="${esc(activeCore.id)}">
          <div class="core-banner-main">
            <div class="core-banner-title">
              <span class="core-check">${hasCore ? "✓" : "+"}</span>
              <strong>${esc(activeCore.name)}</strong>
              <span class="badge ${hasCore ? "badge-teal" : "badge-accent"}">${hasCore ? "Core Owned" : `Take Core (${coreCostNext} AP · Keystone)`}</span>
            </div>
            <div class="core-banner-sum">${esc(activeCore.summary)}</div>
            <ul class="core-banner-details">
              ${(activeCore.details || []).map((d) => `<li>${esc(d)}</li>`).join("")}
            </ul>
          </div>
        </div>`
      : "";

    const renderAbilityCard = (ab) => {
      const st = states[ab.id] || { status: ownedAbils.has(ab.id) ? "selected" : "available", reason: null };
      const isSel = st.status === "selected";
      const isLocked = st.status === "locked";
      const crossTrees = (ab.trees || [])
        .filter((t) => t.tree !== this.activeTree)
        .map((t) => `${t.tree[0].toUpperCase() + t.tree.slice(1)} T${t.tier}`);
      const unlockTag = ab.unlocks_tier
        ? `<span class="badge badge-accent">Unlocks Tier ${ab.unlocks_tier}</span>`
        : "";
      const ksTag = ab.keystone
        ? `<span class="badge badge-spell has-tip" data-cc-help="keystone">Keystone</span>`
        : "";
      const spellCatTag = ab.spell_category ? `<span class="badge badge-teal">Spell Category</span>` : "";
      const crossTag = crossTrees.length
        ? `<span class="badge">Also ${esc(crossTrees.join(", "))}</span>`
        : "";
      const reqParts = [
        ...(ab.prereqs || []),
        ...(ab.any_prereqs?.length ? [`any of: ${ab.any_prereqs.join(" / ")}`] : []),
        ...(ab.attr_prereqs?.length
          ? [ab.attr_prereqs.map((p) => `${p.attr} ${p.min}`).join(" or ")]
          : []),
      ];
      const prereqTag = reqParts.length
        ? `<span class="ab-prereq">Req: ${esc(reqParts.join(", "))}</span>`
        : "";
      const apCost = st.ap_cost;
      const costTxt =
        apCost === 0 && ab.spell_category
          ? "Free (Core)"
          : apCost != null
          ? `${apCost} AP`
          : ab.keystone
          ? `${this.preview?.budget?.next_keystone_cost ?? ab.cost} AP`
          : `${ab.cost} AP`;
      return `<div class="ab-card ${isSel ? "is-selected" : ""} ${isLocked ? "is-locked" : ""}" data-toggle-ab="${esc(ab.id)}" title="${esc((ab.details || []).join("\n"))}">
        <div class="ab-card-head">
          <span class="ab-card-name">${isSel ? "✓ " : isLocked ? "🔒 " : ""}${esc(ab.name)}</span>
          <span class="ab-card-cost">${esc(costTxt)}</span>
        </div>
        <div class="ab-card-tags">${unlockTag}${ksTag}${spellCatTag}${crossTag}${prereqTag}</div>
        <div class="ab-card-sum">${esc(ab.summary)}</div>
        ${isLocked && st.reason ? `<div class="ab-lock-reason">${esc(st.reason)}</div>` : ""}
      </div>`;
    };

    const tierSection = (title, unlockList, list) => {
      if (!(unlockList?.length || list?.length)) return "";
      return `
        <div class="tier-block">
          <div class="tier-label">${esc(title)}</div>
          <div class="ab-grid">
            ${(unlockList || []).map(renderAbilityCard).join("")}
            ${(list || []).map(renderAbilityCard).join("")}
          </div>
        </div>
      `;
    };

    let tiersHtml = "";
    if (this.activeTree === "classless") {
      tiersHtml = tierSection("Classless Abilities (attribute prerequisite only)", [], classless);
    } else {
      const td = byTree[this.activeTree] || {};
      const blocks = [tierSection("Tier 1 (requires Core)", [], td.tier1)];
      for (let t = 2; t <= maxTier; t++) {
        blocks.push(
          tierSection(`Tier ${t} (requires Tier ${t} Unlock)`, td[`tier${t}_unlock`], td[`tier${t}`])
        );
      }
      tiersHtml = blocks.filter(Boolean).join("");
    }

    el.innerHTML = `
      <div class="creator-card-head">
        <h2>Class Trees &amp; Abilities <span class="info-dot" tabindex="0" data-cc-help="trees">?</span> <span class="head-sub">${cores.length} Cores · ${(this.schema.class_trees?.abilities || []).length} Abilities</span></h2>
        <div class="tree-tabs">${tabsHtml}</div>
      </div>
      ${coreCardHtml}
      <div class="tiers-stack">${tiersHtml}</div>
    `;

    el.querySelectorAll("[data-tree-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.activeTree = btn.dataset.treeTab;
        this._renderTrees();
      });
    });
    el.querySelector("[data-toggle-core]")?.addEventListener("click", () => {
      if (!activeCore) return;
      const cid = activeCore.id;
      const cur = new Set(this.draft.build.cores || []);
      if (cur.has(cid)) cur.delete(cid);
      else cur.add(cid);
      this.draft.build.cores = [...cur];
      this._renderTrees();
      this.markDirty();
    });
    el.querySelectorAll("[data-toggle-ab]").forEach((card) => {
      card.addEventListener("click", () => {
        const aid = card.dataset.toggleAb;
        const st = states[aid];
        const cur = new Set(this.draft.build.abilities || []);
        if (cur.has(aid)) {
          cur.delete(aid);
        } else {
          if (st?.status === "locked" && this.draft.build.budget !== "ignore") {
            this.onToast(st.reason || "Prerequisites not met", "info");
            return;
          }
          cur.add(aid);
        }
        this.draft.build.abilities = [...cur];
        this._renderTrees();
        this.markDirty();
      });
    });
  }

  _renderSpells() {
    const el = this.root.querySelector("#cc-spells");
    if (!el || !this.schema) return;
    if (!this.schema.spells?.enabled) {
      el.classList.add("hidden");
      el.innerHTML = "";
      return;
    }
    el.classList.remove("hidden");
    const combatSpells = this.schema.spells.combat || [];
    const utilSpells = this.schema.spells.utility || [];
    const spStates = this.preview?.spell_states || {};
    const utStates = this.preview?.utility_spell_states || {};
    const ownedSp = new Set(this.draft.build.spells || []);
    const ownedUt = new Set(this.draft.build.utility_spells || []);

    const bySchool = {};
    for (const sp of combatSpells) {
      (bySchool[sp.school] ||= []).push(sp);
    }

    const combatHtml = Object.entries(bySchool)
      .map(([school, list]) => {
        const cards = list
          .map((sp) => {
            const st = spStates[sp.id] || { status: ownedSp.has(sp.id) ? "selected" : "locked", sp_cost: 1 };
            const isSel = st.status === "selected";
            const isLocked = st.status === "locked";
            const costLbl = isSel ? "Known" : st.sp_cost === 0 ? "Free (1st in cat)" : `${st.sp_cost} SP`;
            const meta = [
              `${sp.hands}H`,
              sp.sustain ? `Sustain ${sp.sustain}` : null,
              sp.timing !== "turn" ? "Reaction" : null,
            ]
              .filter(Boolean)
              .join(" · ");
            return `<div class="ab-card ${isSel ? "is-selected" : ""} ${isLocked ? "is-locked" : ""}" data-toggle-spell="${esc(sp.id)}">
              <div class="ab-card-head">
                <span class="ab-card-name">${isSel ? "✓ " : isLocked ? "🔒 " : "✧ "}${esc(sp.name)}</span>
                <span class="ab-card-cost">${esc(costLbl)}</span>
              </div>
              <div class="ab-card-tags"><span class="badge">${esc(meta)}</span></div>
              <div class="ab-card-sum">${esc(sp.summary)}</div>
              ${isLocked && st.reason ? `<div class="ab-lock-reason">${esc(st.reason)}</div>` : ""}
            </div>`;
          })
          .join("");
        return `<div class="tier-block">
          <div class="tier-label">${esc(school[0].toUpperCase() + school.slice(1))} Combat Spells</div>
          <div class="ab-grid">${cards}</div>
        </div>`;
      })
      .join("");

    const utilCards = utilSpells
      .map((u) => {
        const st = utStates[u.id] || { status: ownedUt.has(u.id) ? "selected" : "locked", sp_cost: 1 };
        const isSel = st.status === "selected";
        const isLocked = st.status === "locked";
        const utBadge = (u.schools || []).length
        ? `${u.schools.join(" / ")} · ${u.hands}H`
        : `${u.tree ? u.tree[0].toUpperCase() + u.tree.slice(1) + " Core" : "general"} · ${u.hands}H`;
      return `<div class="ab-card ${isSel ? "is-selected" : ""} ${isLocked ? "is-locked" : ""}" data-toggle-util="${esc(u.id)}">
          <div class="ab-card-head">
            <span class="ab-card-name">${isSel ? "✓ " : isLocked ? "🔒 " : ""}${esc(u.name)}</span>
            <span class="ab-card-cost">${isSel ? "Known" : "1 SP"}</span>
          </div>
          <div class="ab-card-tags"><span class="badge">${esc(utBadge)}</span></div>
          <div class="ab-card-sum">${esc(u.summary)}</div>
          ${isLocked && st.reason ? `<div class="ab-lock-reason">${esc(st.reason)}</div>` : ""}
        </div>`;
      })
      .join("");

    el.innerHTML = `
      <div class="creator-card-head">
        <h2>Spells <span class="info-dot" tabindex="0" data-cc-help="spells">?</span> <span class="head-sub">${ownedSp.size} combat · ${ownedUt.size} utility</span></h2>
      </div>
      <div class="tiers-stack">
        ${combatHtml}
        <div class="tier-block">
          <div class="tier-label">Utility Spells (1 SP each · Core-only or Tier 1 school category)</div>
          <div class="ab-grid">${utilCards}</div>
        </div>
      </div>
    `;

    el.querySelectorAll("[data-toggle-spell]").forEach((card) => {
      card.addEventListener("click", () => {
        const sid = card.dataset.toggleSpell;
        const st = spStates[sid];
        const cur = new Set(this.draft.build.spells || []);
        if (cur.has(sid)) {
          cur.delete(sid);
        } else {
          if (st?.status === "locked" && this.draft.build.budget !== "ignore") {
            this.onToast(st.reason || "Unlock the spell category first", "info");
            return;
          }
          cur.add(sid);
        }
        this.draft.build.spells = [...cur];
        this._renderSpells();
        this.markDirty();
      });
    });
    el.querySelectorAll("[data-toggle-util]").forEach((card) => {
      card.addEventListener("click", () => {
        const uid = card.dataset.toggleUtil;
        const st = utStates[uid];
        const cur = new Set(this.draft.build.utility_spells || []);
        if (cur.has(uid)) {
          cur.delete(uid);
        } else {
          if (st?.status === "locked" && this.draft.build.budget !== "ignore") {
            this.onToast(st.reason || "Unlock any category in that school first", "info");
            return;
          }
          cur.add(uid);
        }
        this.draft.build.utility_spells = [...cur];
        this._renderSpells();
        this.markDirty();
      });
    });
  }

  _renderLoadouts() {
    const el = this.root.querySelector("#cc-loadouts");
    if (!el || !this.schema) return;
    const loadouts = this.draft.build.loadouts || {};
    const names = Object.keys(loadouts);
    const weapons = this.schema.weapons || [];
    const armors = this.schema.armors || [];
    const shields = this.schema.shields || [];
    const wByName = new Map(weapons.map((w) => [w.name, w]));
    const oneHandMelee = weapons.filter((w) => !w.ranged && w.one_hand_ok);

    const rowsHtml = names
      .map((loName, idx) => {
        const lo = loadouts[loName];
        const wSpec = lo.weapon ? wByName.get(lo.weapon) : null;
        const grips = wSpec ? Object.keys(wSpec.grips || {}) : [];
        const grip = grips.includes(lo.grip) ? lo.grip : grips[0] || "one";
        const isTwo = Boolean(wSpec && grip === "two");

        const armorOpts = armors
          .map(
            (a) =>
              `<option value="${esc(a.name)}" ${lo.armor === a.name ? "selected" : ""}>${esc(a.name)} (Arm ${a.value}, STR ${a.strength_requirement}, Dash ${a.dash_cost}s${a.spell_tax ? `, Spell +${a.spell_tax}s` : ""})</option>`
          )
          .join("");
        const weaponOpts = [
          `<option value="" ${!lo.weapon ? "selected" : ""}>(Unarmed / Free Hands)</option>`,
          ...weapons.map((w) => {
            const dmgTxt = Object.entries(w.grips || {})
              .map(([g, d]) => `${g === "two" ? "2H" : "1H"}: ${d}`)
              .join(" / ");
            const thrownTxt = w.thrown
              ? ` · Thrown b${w.thrown.base} ${w.thrown.damage}, band ${w.thrown.band_width}${w.thrown.properties?.includes("precise") ? ", precise" : ""}`
              : "";
            return `<option value="${esc(w.name)}" ${lo.weapon === w.name ? "selected" : ""}>${esc(w.name)} (b${w.base} · ${dmgTxt}${thrownTxt})</option>`;
          }),
        ].join("");
        const gripOpts = grips
          .map(
            (g) =>
              `<option value="${esc(g)}" ${grip === g ? "selected" : ""}>${g === "two" ? "Two-Handed" : "One-Handed"} (${esc(wSpec.grips[g])})</option>`
          )
          .join("");
        const offOpts = [
          `<option value="" ${!lo.off_hand ? "selected" : ""}>(Free Hand)</option>`,
          ...shields.map(
            (s) =>
              `<option value="${esc(s.name)}" ${lo.off_hand === s.name ? "selected" : ""}>Shield: ${esc(s.name)} (+${s.melee} MD / +${s.ranged} RD)</option>`
          ),
          ...oneHandMelee.map(
            (w) =>
              `<option value="${esc(w.name)}" ${lo.off_hand === w.name ? "selected" : ""}>Off-hand: ${esc(w.name)} (b${w.base}${w.thrown ? ` · thrown b${w.thrown.base}` : ""})</option>`
          ),
        ].join("");

        return `<div class="loadout-row" data-lo-idx="${idx}">
          <div class="loadout-row-head">
            <input class="loadout-name-inp" type="text" value="${esc(loName)}" data-lo-rename="${esc(loName)}" maxlength="24" />
            <div class="loadout-row-btns">
              <button type="button" class="btn btn-sm ${this.previewLoadout === loName ? "btn-teal" : "btn-ghost"}" data-lo-preview="${esc(loName)}">${this.previewLoadout === loName ? "Previewing" : "Preview"}</button>
              ${names.length > 1 ? `<button type="button" class="btn btn-sm btn-ghost" data-lo-remove="${esc(loName)}">Remove</button>` : ""}
            </div>
          </div>
          <div class="loadout-fields">
            <div class="field">
              <label>Armor</label>
              <select data-lo-field="armor" data-lo-name="${esc(loName)}">${armorOpts}</select>
            </div>
            <div class="field">
              <label>Main Weapon</label>
              <select data-lo-field="weapon" data-lo-name="${esc(loName)}">${weaponOpts}</select>
            </div>
            <div class="field">
              <label>Grip</label>
              <select data-lo-field="grip" data-lo-name="${esc(loName)}" ${!wSpec ? "disabled" : ""}>${wSpec ? gripOpts : `<option>—</option>`}</select>
            </div>
            <div class="field">
              <label>Off-Hand</label>
              <select data-lo-field="off_hand" data-lo-name="${esc(loName)}" ${isTwo ? "disabled" : ""}>${isTwo ? `<option value="">(Occupied by 2H)</option>` : offOpts}</select>
            </div>
          </div>
        </div>`;
      })
      .join("");

    el.innerHTML = `
      <div class="creator-card-head">
        <h2>Loadouts <span class="info-dot" tabindex="0" data-cc-help="loadouts">?</span> <span class="head-sub">First loadout starts equipped</span></h2>
        <button type="button" class="btn btn-sm btn-teal" id="cc-add-loadout">+ Add Loadout</button>
      </div>
      <div class="loadouts-stack">${rowsHtml}</div>
    `;

    el.querySelector("#cc-add-loadout")?.addEventListener("click", () => {
      const baseArmor = loadouts[names[0]]?.armor || "light";
      let candidate = "backup";
      let n = 2;
      while (loadouts[candidate]) {
        n += 1;
        candidate = `loadout_${n}`;
      }
      loadouts[candidate] = { weapon: "dagger", grip: "one", armor: baseArmor };
      this._renderLoadouts();
      this.markDirty();
    });

    el.querySelectorAll("[data-lo-preview]").forEach((btn) =>
      btn.addEventListener("click", () => {
        this.previewLoadout = btn.dataset.loPreview;
        this._renderLoadouts();
        this._renderPreviewPanel();
      })
    );

    el.querySelectorAll("[data-lo-remove]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const key = btn.dataset.loRemove;
        delete loadouts[key];
        if (this.previewLoadout === key) this.previewLoadout = Object.keys(loadouts)[0] || "main";
        this._renderLoadouts();
        this.markDirty();
      })
    );

    el.querySelectorAll("[data-lo-rename]").forEach((inp) =>
      inp.addEventListener("change", () => {
        const oldName = inp.dataset.loRename;
        const nextName = inp.value.trim().replace(/\s+/g, "_");
        if (!nextName || nextName === oldName || loadouts[nextName]) {
          inp.value = oldName;
          return;
        }
        const rebuilt = {};
        for (const [k, v] of Object.entries(loadouts)) {
          rebuilt[k === oldName ? nextName : k] = v;
        }
        this.draft.build.loadouts = rebuilt;
        if (this.previewLoadout === oldName) this.previewLoadout = nextName;
        this._renderLoadouts();
        this.markDirty();
      })
    );

    el.querySelectorAll("[data-lo-field]").forEach((sel) =>
      sel.addEventListener("change", () => {
        const loName = sel.dataset.loName;
        const field = sel.dataset.loField;
        const lo = this.draft.build.loadouts[loName];
        if (!lo) return;
        const val = sel.value;
        if (field === "armor") {
          lo.armor = val;
        } else if (field === "weapon") {
          if (!val) {
            delete lo.weapon;
            delete lo.grip;
          } else {
            lo.weapon = val;
            const ws = wByName.get(val);
            const validGrips = ws ? Object.keys(ws.grips || {}) : ["one"];
            if (!validGrips.includes(lo.grip)) lo.grip = validGrips[0] || "one";
            if (lo.grip === "two") delete lo.off_hand;
          }
        } else if (field === "grip") {
          lo.grip = val;
          if (val === "two") delete lo.off_hand;
        } else if (field === "off_hand") {
          if (!val) delete lo.off_hand;
          else lo.off_hand = val;
        }
        this._renderLoadouts();
        this.markDirty();
      })
    );
  }

  _renderPreviewPanel() {
    const el = this.root.querySelector("#cc-preview");
    if (!el) return;
    const p = this.preview;
    const valid = Boolean(p?.valid);
    const errors = p?.errors || [];
    const warnings = p?.warnings || [];
    const loadouts = p?.loadouts || {};
    const loNames = Object.keys(loadouts);
    const card = loadouts[this.previewLoadout] || loadouts[loNames[0]] || null;

    const statusHtml = !p
      ? `<div class="prev-status">Loading live sheet...</div>`
      : valid
      ? `<div class="prev-status is-valid">✓ ${this.draft.build.budget === "ignore" ? "Sandbox Build Ready" : "Legal Build"}</div>`
      : `<div class="prev-status is-invalid">
          <strong>Build Issues (${errors.length})</strong>
          <ul>${errors.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>
        </div>`;

    const warnHtml = warnings.length
      ? `<div class="prev-warnings">
          <strong>Tactical Notes</strong>
          <ul>${warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
        </div>`
      : "";

    const loTabs =
      loNames.length > 1
        ? `<div class="prev-lo-tabs">${loNames
            .map(
              (n) =>
                `<button type="button" class="btn btn-sm ${n === (card?.loadout || this.previewLoadout) ? "btn-teal" : "btn-ghost"}" data-prev-lo="${esc(n)}">${esc(n)}</button>`
            )
            .join("")}</div>`
        : "";

    let sheetHtml = `<div class="muted-text">Adjust gear or attributes to preview derived stats.</div>`;
    if (card) {
      const weaponDesc = card.weapon
        ? `${card.weapon}${
            card.weapon_ranged
              ? ` (band ${card.weapon_band_width || "fixed"})`
              : card.thrown_weapon && card.thrown_weapon === card.weapon
              ? ` (reach ${card.weapon_reach} · thrown band ${card.thrown_band_width})`
              : ` (reach ${card.weapon_reach})`
          }`
        : card.has_unarmed
        ? "unarmed (free hand)"
        : "unarmed";
      const abPills = (card.ability_cards || [])
        .map(
          (a) =>
            `<span class="ab-pill has-tip" data-cc-tip="ability:${esc(a.id)}">${esc(a.name)}</span>`
        )
        .join("");
      const spellPills = (card.spells || [])
        .map(
          (sp) =>
            `<span class="ab-pill spell-pill has-tip" data-cc-tip="spell:${esc(sp.id)}">✧ ${esc(sp.name)}</span>`
        )
        .join("");
      const spAttrs = this.draft.build.sp_attributes || {};
      const attrs = this.draft.build.attributes || {};
      const spEnabled = Boolean(this.preview?.budget?.sp_enabled);
      const spStrip = spEnabled
        ? `<div class="sheet-sp-strip has-tip" data-cc-help="sp_checks">
            ${["STR", "AGI", "FIN", "INT", "WIL", "CUN"]
              .map((k) => {
                const ep = attrs[k] || 0;
                const sp = spAttrs[k] || 0;
                const tot = ep + sp;
                return `<span class="sp-chip">${k} +${tot}${sp > 0 ? ` (${ep}+${sp})` : ""}</span>`;
              })
              .join("")}
          </div>`
        : "";
      sheetHtml = `
        <div class="sheet-card">
          <div class="sheet-card-head">
            <div>
              <div class="sheet-name">${esc(this.draft.name || "Hero")}</div>
              <div class="sheet-sub">Level ${card.level} · ${esc(p.ruleset)} · hover stats for formulas</div>
            </div>
            <span class="badge badge-accent">${esc(card.loadout)}</span>
          </div>
          <div class="sheet-stats-grid">
            <div class="stat-pill has-tip" data-cc-tip="hp"><span>Max HP</span><strong>${card.hp_max}</strong></div>
            <div class="stat-pill has-tip" data-cc-tip="stamina"><span>Max Stam</span><strong>${card.stamina_max_full}</strong></div>
            <div class="stat-pill has-tip" data-cc-tip="recovery"><span>Recovery</span><strong>+${card.recovery}</strong></div>
            <div class="stat-pill has-tip" data-cc-tip="melee_defense"><span>Melee Def</span><strong>${card.melee_defense}</strong></div>
            <div class="stat-pill has-tip" data-cc-tip="ranged_defense"><span>Ranged Def</span><strong>${card.ranged_defense}</strong></div>
            ${
              card.mental_defense > 0
                ? `<div class="stat-pill has-tip" data-cc-tip="mental_defense"><span>Mental Def</span><strong>${card.mental_defense}${card.mental_armor ? ` (${card.mental_armor}A)` : ""}</strong></div>`
                : ""
            }
            <div class="stat-pill has-tip" data-cc-tip="armor"><span>Armor</span><strong>${card.armor} (${esc(card.armor_name)})</strong></div>
            <div class="stat-pill has-tip" data-cc-tip="movement"><span>Move</span><strong>${card.movement} sq</strong></div>
            <div class="stat-pill has-tip" data-cc-help="init"><span>Init</span><strong>${card.initiative_bonus >= 0 ? "+" : ""}${card.initiative_bonus}</strong></div>
            <div class="stat-pill has-tip" data-cc-help="oa_cap"><span>OA Cap</span><strong>${card.oa_cap != null ? card.oa_cap : "∞"}</strong></div>
            ${
              card.spells?.length
                ? `<div class="stat-pill has-tip" data-cc-help="cast_hands"><span>Cast Hands</span><strong>${card.casting_free_hands}H${card.spell_armor_tax ? ` (+${card.spell_armor_tax}s)` : ""}</strong></div>`
                : ""
            }
          </div>
          <div class="sheet-gear">
            <div class="sheet-gear-row has-tip" data-cc-tip="weapon">
              <span class="gear-label">Weapon</span>
              <strong>${esc(weaponDesc)}</strong>
              <span class="mono">${esc(card.weapon_damage || "—")} · b${card.weapon_base}</span>
            </div>
            ${
              card.shield
                ? `<div class="sheet-gear-row has-tip" data-cc-tip="shield"><span class="gear-label">Shield</span><strong>${esc(card.shield)}</strong></div>`
                : ""
            }
            ${
              card.off_hand
                ? `<div class="sheet-gear-row has-tip" data-cc-tip="off_hand"><span class="gear-label">Off-Hand</span><strong>${esc(card.off_hand)}</strong></div>`
                : ""
            }
          </div>
          ${spStrip}
          ${abPills ? `<div class="sheet-abils">${abPills}</div>` : ""}
          ${spellPills ? `<div class="sheet-abils">${spellPills}</div>` : ""}
        </div>
      `;
    }

    const oppOptions = [
      ...(this.characters.length
        ? [
            `<optgroup label="Custom Characters">${this.characters
              .map(
                (c) =>
                  `<option value="custom:${esc(c.id)}" ${this.duelOpponent === `custom:${c.id}` ? "selected" : ""}>${esc(c.name)} (L${c.build?.level ?? 1})</option>`
              )
              .join("")}</optgroup>`,
          ]
        : []),
      `<optgroup label="Built-in Builds">${(this.catalog?.builds || [])
        .map(
          (b) =>
            `<option value="${esc(b)}" ${this.duelOpponent === b ? "selected" : ""}>${esc(b)}</option>`
        )
        .join("")}</optgroup>`,
    ].join("");

    const duelBox = this.duelOpen
      ? `<div class="quick-duel-box">
          <div class="field">
            <label>Sparring Opponent (AI)</label>
            <select id="cc-duel-opp">${oppOptions}</select>
          </div>
          <div class="field">
            <label>Arena</label>
            <select id="cc-duel-map">
              <option value="duel" ${this.duelMap === "duel" ? "selected" : ""}>All-Adjacent Duel</option>
              <option value="arena_cover" ${this.duelMap === "arena_cover" ? "selected" : ""}>10×7 Sparring Yard (Cover)</option>
              <option value="chokepoint" ${this.duelMap === "chokepoint" ? "selected" : ""}>Chokepoint Map</option>
            </select>
          </div>
          <div class="duel-box-btns">
            <button type="button" class="btn btn-sm btn-primary" id="cc-duel-go" ${!valid ? "disabled" : ""}>Launch Duel →</button>
            <button type="button" class="btn btn-sm btn-ghost" id="cc-duel-cancel">Cancel</button>
          </div>
        </div>`
      : "";

    el.innerHTML = `
      <div class="preview-sticky">
        <div class="creator-card-head">
          <h3>Live Character Sheet <span class="info-dot" tabindex="0" data-cc-help="sheet">?</span></h3>
          ${loTabs}
        </div>
        ${statusHtml}
        ${warnHtml}
        ${sheetHtml}
        <div class="preview-actions">
          <div class="action-row">
            <button type="button" class="btn btn-primary" id="cc-save-btn" ${!valid ? "disabled" : ""}>${this.draft.id ? "Save Changes" : "Save Character"}</button>
            ${this.draft.id ? `<button type="button" class="btn btn-ghost" id="cc-save-copy-btn" ${!valid ? "disabled" : ""}>Save Copy</button>` : ""}
          </div>
          <div class="action-row">
            <button type="button" class="btn btn-sm btn-ghost" id="cc-exp-json">Export JSON</button>
            <button type="button" class="btn btn-sm btn-ghost" id="cc-exp-toml" ${!this.draft.id || this.dirty ? 'title="Save first to export TOML"' : ""}>Export TOML</button>
            ${this.draft.id ? `<button type="button" class="btn btn-sm btn-danger" id="cc-del-btn">Delete</button>` : ""}
          </div>
          <button type="button" class="btn btn-teal btn-full" id="cc-duel-toggle" ${!valid ? "disabled" : ""}>⚔ Quick Test Duel →</button>
          ${duelBox}
        </div>
      </div>
    `;

    el.querySelectorAll("[data-prev-lo]").forEach((btn) =>
      btn.addEventListener("click", () => {
        this.previewLoadout = btn.dataset.prevLo;
        this._renderLoadouts();
        this._renderPreviewPanel();
      })
    );
    el.querySelector("#cc-save-btn")?.addEventListener("click", () => this.saveCharacter());
    el.querySelector("#cc-save-copy-btn")?.addEventListener("click", () =>
      this.saveCharacter({ saveAsCopy: true })
    );
    el.querySelector("#cc-del-btn")?.addEventListener("click", () => this.deleteCurrent());
    el.querySelector("#cc-exp-json")?.addEventListener("click", () => this.exportDraft("json"));
    el.querySelector("#cc-exp-toml")?.addEventListener("click", () => this.exportDraft("toml"));
    el.querySelector("#cc-duel-toggle")?.addEventListener("click", () => {
      this.duelOpen = !this.duelOpen;
      this._renderPreviewPanel();
    });
    el.querySelector("#cc-duel-opp")?.addEventListener("change", (e) => {
      this.duelOpponent = e.target.value;
    });
    el.querySelector("#cc-duel-map")?.addEventListener("change", (e) => {
      this.duelMap = e.target.value;
    });
    el.querySelector("#cc-duel-cancel")?.addEventListener("click", () => {
      this.duelOpen = false;
      this._renderPreviewPanel();
    });
    el.querySelector("#cc-duel-go")?.addEventListener("click", () => this.launchQuickDuel());
  }

  _renderImportModal() {
    const modal = this.root.querySelector("#cc-import-modal");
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
          <h2>Import Character (JSON or TOML)</h2>
          <button type="button" class="btn btn-ghost btn-sm" id="cc-imp-close">✕</button>
        </div>
        <div class="form-stack">
          <div class="field">
            <label for="cc-imp-file">Choose a .json or .toml file</label>
            <input id="cc-imp-file" type="file" accept=".json,.toml,application/json,text/plain" />
          </div>
          <div class="field">
            <label for="cc-imp-text">Or paste JSON / build TOML directly</label>
            <textarea id="cc-imp-text" rows="10" spellcheck="false" placeholder='{"name": "...", "build": {...}} or level = 1 ...'></textarea>
          </div>
          <div class="form-actions">
            <button type="button" class="btn btn-primary" id="cc-imp-go">Import &amp; Open</button>
            <span id="cc-imp-err" class="error-inline"></span>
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
    modal.querySelector("#cc-imp-close")?.addEventListener("click", close);
    modal.querySelector("#cc-imp-file")?.addEventListener("change", async (e) => {
      const f = e.target.files?.[0];
      if (!f) return;
      chosenFilename = f.name;
      const txt = await f.text();
      modal.querySelector("#cc-imp-text").value = txt;
    });
    modal.querySelector("#cc-imp-go")?.addEventListener("click", async () => {
      const text = modal.querySelector("#cc-imp-text").value;
      const errEl = modal.querySelector("#cc-imp-err");
      errEl.textContent = "";
      try {
        const saved = await api.importCharacter({
          text,
          filename: chosenFilename || undefined,
          save: true,
        });
        await this.refreshList();
        await this.onCatalogChanged();
        close();
        await this.loadCustom(saved.id);
        this.onToast(`Imported '${saved.name}'`, "info");
      } catch (err) {
        errEl.textContent = err.message;
      }
    });
  }
}
