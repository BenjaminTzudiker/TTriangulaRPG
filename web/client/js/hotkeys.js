// Starsector-inspired modal keyboard controller with unified Space completion/pass.

import { computeOaHeldSplit } from "./hud.js";

export function bindHotkeys(getContext, actions) {
  function isTypingTarget(el) {
    if (!el) return false;
    const tag = el.tagName;
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
  }

  window.addEventListener("keydown", (e) => {
    if (isTypingTarget(e.target)) return;
    if (e.metaKey || e.ctrlKey) return;

    const { inArena, snap, ui, helpOpen } = getContext();
    const key = e.key;
    const low = key.toLowerCase();

    if (key === "?") {
      e.preventDefault();
      actions.toggleHelp();
      return;
    }
    if (helpOpen && key === "Escape") {
      e.preventDefault();
      actions.toggleHelp(false);
      return;
    }
    if (!inArena || !snap) return;

    if (key === "Alt") {
      actions.setAltHeld(true);
      return;
    }

    const panStep = 48;
    if (key === "ArrowUp" || low === "w") {
      e.preventDefault();
      actions.pan(0, panStep);
      return;
    }
    if (key === "ArrowDown" || low === "s") {
      const req = snap.pending?.can_act ? snap.pending.request : null;
      if (low === "s" && req && (req.kind === "turn" || req.kind === "off_turn") && req.fields?.shots?.length) {
        e.preventDefault();
        actions.quickShoot();
        return;
      }
      e.preventDefault();
      actions.pan(0, -panStep);
      return;
    }
    if (key === "ArrowLeft") {
      e.preventDefault();
      actions.pan(panStep, 0);
      return;
    }
    if (key === "ArrowRight") {
      e.preventDefault();
      actions.pan(-panStep, 0);
      return;
    }
    if (low === "r") {
      e.preventDefault();
      actions.resetView();
      return;
    }
    if (low === "t") {
      e.preventDefault();
      actions.toggleThreats();
      return;
    }
    if (low === "c") {
      e.preventDefault();
      actions.toggleCover();
      return;
    }
    if (low === "z") {
      e.preventDefault();
      actions.undo();
      return;
    }

    // Lobby start on Space or Enter
    if (snap.room.phase === "lobby" && (key === " " || key === "Enter")) {
      e.preventDefault();
      actions.startBattle();
      return;
    }

    // Resume paused AI on Space or Enter
    if (
      snap.room.phase === "active" &&
      snap.room.ai_paused &&
      snap.pending?.controller === "ai" &&
      (key === " " || key === "Enter")
    ) {
      e.preventDefault();
      actions.stepAi();
      return;
    }

    const pending = snap.pending;
    const dp = pending?.dash_phase || null;

    // Freeform Dash Phase hotkeys (works for ALL players simultaneously, incl. lower initiative!)
    if (dp) {
      if (dp.mode === "choose") {
        const selectable = (dp.my_units || []).filter(
          (u) => u.status === "undecided" || u.status === "claimed"
        );
        if (key === " " || key === "Enter") {
          e.preventDefault();
          actions.dashPass();
          return;
        }
        if (/^[1-9]$/.test(key)) {
          const idx = Number(key) - 1;
          if (idx < selectable.length) {
            e.preventDefault();
            actions.dashClaim(selectable[idx].id);
          }
          return;
        }
        return;
      }
      if (dp.mode === "waiting_claim") {
        if (key === "Escape") {
          e.preventDefault();
          actions.dashUnclaim();
          return;
        }
        if (key === " " || key === "Enter") {
          e.preventDefault();
          actions.dashPass();
          return;
        }
        return;
      }
      if (dp.mode === "waiting_passed") {
        if (key === "Escape") {
          e.preventDefault();
          actions.dashUnclaim();
          return;
        }
        return;
      }
      if (
        (dp.mode === "act" || dp.mode === "act_single" || dp.mode === "bundle_continue") &&
        dp.active_request
      ) {
        const areq = dp.active_request;
        const af = areq.fields || {};
        if (key === "Escape") {
          e.preventDefault();
          if (ui.draftSlipTarget) {
            ui.draftSlipTarget = null;
            ui.draftSlipAction = "attack";
            actions.rerender?.();
          } else if (ui.draftPath?.length) actions.clearDraftPath();
          else if (dp.mode === "act" && !dp.must_act) actions.dashUnclaim();
          return;
        }
        if (key === " " || key === "Enter") {
          e.preventDefault();
          if (ui.draftPath?.length > 0 && af.moves) actions.confirmDraftPath();
          else if (!dp.must_act) actions.dashPass(areq.who);
          return;
        }
        if (low === "d" && af.draws?.length === 1) {
          e.preventDefault();
          actions.dashAct(areq.who, { action: "draw", loadout: af.draws[0].loadout });
          return;
        }
        const dashAbils = (af.abilities || []).filter((a) => a.name !== "fall_incapacitated");
        if (low === "u" && dashAbils.length === 1) {
          e.preventDefault();
          actions.dashAct(areq.who, { action: "ability", name: dashAbils[0].name });
          return;
        }
        if (low === "a" && af.targets?.length === 1) {
          e.preventDefault();
          actions.dashAct(areq.who, { action: "attack", target: af.targets[0] });
          return;
        }
        if (low === "s" && af.shots?.length === 1) {
          e.preventDefault();
          actions.dashAct(areq.who, { action: "shoot", target: af.shots[0] });
          return;
        }
        if (low === "p" && af.can_drop_prone) {
          e.preventDefault();
          if (ui.draftPath?.length) actions.toggleDropProneAfterMove();
          else actions.dashAct(areq.who, { action: "drop_prone" });
          return;
        }
        if (low === "g" && af.stand_up_cost != null) {
          e.preventDefault();
          actions.dashAct(areq.who, { action: "stand_up" });
          return;
        }
        return;
      }
      // waiting_other / spectating
      return;
    }

    const req = pending?.can_act ? pending.request : null;
    if (!req) return;
    const consolidated = pending.consolidated_defense || null;
    const squad = pending.off_turn_squad || [];
    const effReq = consolidated ? consolidated.blocks_request : req;
    const kind = effReq.kind;
    const f = effReq.fields || {};
    const hints = effReq.hints || {};

    if (key === "Escape") {
      e.preventDefault();
      if (ui.draftSpell) {
        ui.draftSpell = null;
        actions.rerender?.();
      } else if (ui.draftSlipTarget) {
        ui.draftSlipTarget = null;
        ui.draftSlipAction = "attack";
        actions.rerender?.();
      } else if (ui.draftPath?.length) actions.clearDraftPath();
      else if (req.kind === "holds" && Object.keys(ui.draftHolds || {}).length) actions.clearHolds();
      return;
    }

    // Consolidated pre-block shortcuts: D (draw) and U (ability like Second Wind)
    if (consolidated && (low === "d" || low === "u")) {
      for (const rx of consolidated.reactions || []) {
        if (low === "d" && rx.kind === "react_draw" && rx.draws?.length === 1) {
          e.preventDefault();
          actions.submitBatch([
            ...rx.pass_prefix,
            { who: req.who, kind: "react_draw", answer: { action: "draw", loadout: rx.draws[0].loadout } },
          ]);
          return;
        }
        if (low === "u" && rx.kind === "ability" && rx.options?.length === 1) {
          e.preventDefault();
          actions.submitBatch([
            ...rx.pass_prefix,
            { who: req.who, kind: "ability", answer: { action: "use", name: rx.options[0].name } },
          ]);
          return;
        }
      }
    }

    const submitBlock = (perfect, grazing) => {
      if (consolidated) {
        actions.submitBatch([
          ...consolidated.pass_prefix,
          { who: effReq.who, kind: "blocks", answer: { perfect, grazing } },
        ]);
      } else {
        actions.submit({ perfect, grazing });
      }
    };

    // Digit keys 0..9
    if (/^[0-9]$/.test(key)) {
      const n = Number(key);
      if (kind === "steps") {
        const noWithdraw = Boolean(pending.must_commit || f.allow_withdraw === false);
        if ((n > 0 || !noWithdraw) && n <= (f.quotes?.length || 0)) {
          e.preventDefault();
          const sweepIdx = typeof ui.draftSweepIdx === "number" ? ui.draftSweepIdx : -1;
          const arc = sweepIdx >= 0 ? f.sweep_arcs?.[sweepIdx] : null;
          if (n > 0 && arc) {
            actions.submit({ steps: n, sweep_cells: arc.cells });
          } else {
            actions.submit({ steps: n });
          }
        }
        return;
      }
      if (kind === "aim") {
        const hasSteady = (f.steady_aim_quotes || []).length > 0 && (f.steady_aim_held || 0) > 0;
        const useHold = hasSteady && ui.draftSteadyAim !== false;
        const quotes = useHold ? f.steady_aim_quotes : f.quotes || [];
        if (n < quotes.length) {
          e.preventDefault();
          const payload = { aims: n };
          if (useHold) payload.use_hold = true;
          actions.submit(payload);
        }
        return;
      }
      if (kind === "force_move") {
        const dests = f.destinations || [];
        if (n === 0 && f.allow_pass !== false) {
          e.preventDefault();
          actions.submit({ action: "pass" });
        } else if (n >= 1 && n <= dests.length) {
          e.preventDefault();
          actions.submit({ action: "force_move", dest: dests[n - 1] });
        }
        return;
      }
      if (kind === "blocks" && ui.mode !== "tabletop" && !ui.showManualBlocks) {
        const frontier = hints.block_frontier || [];
        if (n >= 1 && n <= frontier.length) {
          e.preventDefault();
          const opt = frontier[n - 1];
          submitBlock(opt.perfect, opt.grazing);
        }
        return;
      }
      if (kind === "take_oa") {
        if (n === 0) {
          e.preventDefault();
          actions.submit({ weapon: "main", steps: 0 });
        } else {
          const primary = f.options?.[0];
          if (primary && n <= (primary.quotes?.length || 0)) {
            e.preventDefault();
            const payload = { weapon: primary.weapon, steps: n };
            if (f.allow_hold_choice && (f.tokens || 0) > 0) {
              const split = computeOaHeldSplit(primary, primary.quotes[n - 1], f, ui);
              payload.use_held = split.useHeld;
            }
            actions.submit(payload);
          }
        }
        return;
      }
      if (kind === "react_draw" && n >= 1 && n <= (f.draws?.length || 0)) {
        e.preventDefault();
        actions.submit({ action: "draw", loadout: f.draws[n - 1].loadout });
        return;
      }
      if (kind === "ability" && n >= 1 && n <= (f.options?.length || 0)) {
        e.preventDefault();
        actions.submit({ action: "use", name: f.options[n - 1].name });
        return;
      }
    }

    // Unified Space (and Enter alias): Pass / End Turn / Confirm / Stay / Decline / Withdraw
    if (key === " " || key === "Enter") {
      if (ui.draftPath?.length > 0 && f.moves) {
        e.preventDefault();
        actions.confirmDraftPath();
        return;
      }
      if (kind === "turn" && ui.draftSpell) {
        const opt = (f.spells || []).find((o) => o.spell === ui.draftSpell.spell);
        if (
          opt &&
          !(opt.targets?.length || opt.centers?.length || opt.directions?.length || opt.line_targets?.length || opt.wall_valid)
        ) {
          e.preventDefault();
          const payload = { action: "cast_spell", spell: ui.draftSpell.spell };
          if (ui.draftSpell.evokerProtect?.length) {
            payload.evoker_protect = ui.draftSpell.evokerProtect;
          }
          actions.submit(payload);
          return;
        }
      }
      if (kind === "sustain_keep") {
        e.preventDefault();
        actions.submit({ drop: [...(ui.draftDropSustains || [])] });
        return;
      }
      if (kind === "unshaken") {
        e.preventDefault();
        const d = ui.draftUnshaken || { holds: {}, reach: 0, sustains: [] };
        actions.submit({ holds: d.holds || {}, reach: d.reach || 0, sustains: d.sustains || [] });
        return;
      }
      if (kind === "turn" && key === " ") {
        e.preventDefault();
        actions.submit({ action: "end" });
        return;
      }
      if (kind === "steps" && key === " ") {
        if (!pending.must_commit && f.allow_withdraw !== false) {
          e.preventDefault();
          actions.submit({ steps: 0 });
        }
        return;
      }
      if (kind === "off_turn") {
        e.preventDefault();
        if (e.shiftKey && squad.length >= 2) {
          actions.submitBatch(
            squad.map((cid) => ({ who: cid, kind: "off_turn", answer: { action: "pass" } }))
          );
        } else {
          actions.submit({ action: "pass" });
        }
        return;
      }
      if (kind === "react" || kind === "react_draw" || kind === "ability" || (kind === "force_move" && f.allow_pass !== false)) {
        e.preventDefault();
        actions.submit({ action: "pass" });
        return;
      }
      if (kind === "holds") {
        e.preventDefault();
        const reachVal = f.allow_reach_hold ? Math.min(f.stamina || 0, ui.draftReachHold || 0) : 0;
        if (reachVal > 0) actions.submit({ tokens: {}, reach: reachVal });
        else actions.submit({ tokens: ui.draftHolds || {} });
        return;
      }
      if (kind === "avoid") {
        e.preventDefault();
        const payload = { enemies: [...(ui.draftAvoid || [])] };
        if ((ui.draftTearFreeHp || 0) > 0) payload.hp_pay = ui.draftTearFreeHp;
        actions.submit(payload);
        return;
      }
      if (kind === "take_oa") {
        e.preventDefault();
        actions.submit({ weapon: "main", steps: 0 });
        return;
      }
      if (kind === "blocks" && (ui.mode === "tabletop" || ui.showManualBlocks)) {
        e.preventDefault();
        const m = ui.draftBlock || { perfect: f.free_perfect || 0, grazing: 0 };
        submitBlock(m.perfect, m.grazing);
        return;
      }
    }

    // Letter shortcuts
    if (low === "a") {
      if (kind === "avoid" && f.enemies?.length) {
        e.preventDefault();
        actions.submit({ enemies: [...f.enemies] });
        return;
      }
      if ((kind === "turn" || kind === "off_turn") && f.targets?.length) {
        e.preventDefault();
        actions.quickAttack();
        return;
      }
      e.preventDefault();
      actions.pan(panStep, 0);
      return;
    }

    if (low === "d") {
      if ((kind === "turn" || kind === "off_turn") && f.draws?.length === 1) {
        e.preventDefault();
        actions.submit({ action: "draw", loadout: f.draws[0].loadout });
        return;
      }
      e.preventDefault();
      actions.pan(-panStep, 0);
      return;
    }

    const usableAbils = (f.abilities || []).filter((a) => a.name !== "fall_incapacitated");
    if (low === "u" && (kind === "turn" || kind === "off_turn") && usableAbils.length === 1) {
      e.preventDefault();
      actions.submit({ action: "ability", name: usableAbils[0].name });
      return;
    }

    if (low === "h" && kind === "turn" && f.help_targets?.length === 1) {
      e.preventDefault();
      actions.submit({ action: "help", target: f.help_targets[0] });
      return;
    }
    if (low === "p") {
      if ((kind === "turn" || kind === "off_turn") && f.can_drop_prone) {
        e.preventDefault();
        if (ui.draftPath?.length) actions.toggleDropProneAfterMove();
        else actions.submit({ action: "drop_prone" });
        return;
      }
      if (kind === "react" && f.can_dive_prone) {
        e.preventDefault();
        if (ui.draftPath?.length) actions.toggleDropProneAfterMove();
        else actions.submit({ action: "drop_prone" });
        return;
      }
    }
    if (low === "g" && (kind === "turn" || kind === "off_turn" || kind === "react") && f.stand_up_cost != null) {
      e.preventDefault();
      actions.submit({ action: "stand_up" });
      return;
    }

    if (low === "e" && kind === "turn") {
      e.preventDefault();
      actions.submit({ action: "end" });
      return;
    }
  });

  window.addEventListener("keyup", (e) => {
    if (e.key === "Alt") {
      actions.setAltHeld(false);
    }
  });
}
