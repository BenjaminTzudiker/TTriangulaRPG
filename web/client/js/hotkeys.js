// Starsector-inspired modal keyboard controller. Ignores events inside text fields.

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

    // Hold Alt to show enemy threat zones
    if (key === "Alt") {
      actions.setAltHeld(true);
      return;
    }

    // Camera controls
    const panStep = 48;
    if (key === "ArrowUp" || low === "w") {
      e.preventDefault();
      actions.pan(0, panStep);
      return;
    }
    if (key === "ArrowDown" || low === "s") {
      // 's' shoots on own turn when shots exist; otherwise pans down!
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
    if (low === "z") {
      e.preventDefault();
      actions.undo();
      return;
    }

    // Lobby start on Enter
    if (snap.room.phase === "lobby" && key === "Enter") {
      e.preventDefault();
      actions.startBattle();
      return;
    }

    const req = snap.pending?.can_act ? snap.pending.request : null;
    if (!req) return;
    const kind = req.kind;
    const f = req.fields || {};
    const hints = req.hints || {};

    if (key === "Escape") {
      e.preventDefault();
      actions.clearDraftPath();
      return;
    }

    // Digit keys 0..9
    if (/^[0-9]$/.test(key)) {
      const n = Number(key);
      if (kind === "steps") {
        if (n <= (f.quotes?.length || 0)) {
          e.preventDefault();
          actions.submit({ steps: n });
        }
        return;
      }
      if (kind === "aim") {
        if (n < (f.quotes?.length || 0)) {
          e.preventDefault();
          actions.submit({ aims: n });
        }
        return;
      }
      if (kind === "blocks" && ui.mode !== "tabletop" && !ui.showManualBlocks) {
        const frontier = hints.block_frontier || [];
        if (n >= 1 && n <= frontier.length) {
          e.preventDefault();
          const opt = frontier[n - 1];
          actions.submit({ perfect: opt.perfect, grazing: opt.grazing });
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
            actions.submit({ weapon: primary.weapon, steps: n });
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

    // Enter confirms draft paths, holds, avoid, manual blocks
    if (key === "Enter") {
      if (ui.draftPath?.length > 0 && f.moves) {
        e.preventDefault();
        actions.confirmDraftPath();
        return;
      }
      if (kind === "holds") {
        e.preventDefault();
        actions.submit({ tokens: ui.draftHolds || {} });
        return;
      }
      if (kind === "avoid") {
        e.preventDefault();
        actions.submit({ enemies: [...(ui.draftAvoid || [])] });
        return;
      }
      if (kind === "blocks" && (ui.mode === "tabletop" || ui.showManualBlocks)) {
        e.preventDefault();
        const m = ui.draftBlock || { perfect: f.free_perfect || 0, grazing: 0 };
        actions.submit({ perfect: m.perfect, grazing: m.grazing });
        return;
      }
    }

    // Space: Pass / Stay / Decline / Hold None
    if (key === " ") {
      if (kind === "off_turn" || kind === "react" || kind === "react_draw" || kind === "ability") {
        e.preventDefault();
        actions.submit({ action: "pass" });
        return;
      }
      if (kind === "holds") {
        e.preventDefault();
        actions.submit({ tokens: {} });
        return;
      }
      if (kind === "avoid") {
        e.preventDefault();
        actions.submit({ enemies: [] });
        return;
      }
      if (kind === "take_oa") {
        e.preventDefault();
        actions.submit({ weapon: "main", steps: 0 });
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
      // Otherwise pan left (WASD)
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

    if (low === "u" && (kind === "turn" || kind === "off_turn") && f.abilities?.length === 1) {
      e.preventDefault();
      actions.submit({ action: "ability", name: f.abilities[0].name });
      return;
    }

    if (low === "h" && kind === "turn" && f.help_targets?.length === 1) {
      e.preventDefault();
      actions.submit({ action: "help", target: f.help_targets[0] });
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
