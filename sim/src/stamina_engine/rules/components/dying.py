"""System Shock (Packet: Dying and Death).

Pure transitions on a DyingState. The turn engine (M1) rolls the dice and applies the
result through StateOps. Helping someone stabilize needs a Medicine roll, which is TODO in
the packet, so stabilize() only records the outcome.
"""

from dataclasses import dataclass, replace

from stamina_engine.core.dice import Dice
from stamina_engine.rules.registry import Component, register


@dataclass(frozen=True)
class DyingState:
    hp: int
    shock: int = 0
    in_shock: bool = False
    dead: bool = False

    @property
    def incapacitated(self) -> bool:
        return self.hp <= 0


@dataclass(frozen=True)
class DyingRule(Component):
    cites = (
        "Packet: Dying and Death",
        "Packet: Helping the Dying",
        "Packet: Conditions and Control Effects",
        "Packet: Strength",
        "Packet: Will",
        "Packet: Intelligence",
        "Ledger IN-1",
    )

    def uses_shock(self) -> bool:
        """Whether this dying rule uses the 0–10 System Shock counter (v0.9–v0.12.4)."""
        return True

    def roll_dice(self) -> Dice | None:
        """The dice of the start-of-turn dying roll, or None."""
        return None

    def roll_bonus(self, strength: int, will: int) -> int:
        """What the dying roll adds to its dice."""
        return 0

    def helps_dying(self) -> bool:
        """Can an ally tend a dying creature on its turn (packet 0.11.2+)?"""
        return False

    def help_cost_base(self) -> int:
        """Base stamina cost of Helping the Dying (5 in packet 0.11.2+)."""
        return 5

    def help_dice(self) -> Dice:
        """Dice rolled to help a dying creature (2d12 in packet 0.11.2+)."""
        return Dice(2, 12)

    def tend(
        self, state: DyingState, total: int, hp_max: int = 10
    ) -> tuple[DyingState, bool]:
        """Apply a Helping the Dying roll (2d12 + INT); returns (new_state, succeeded)."""
        return state, False

    def take_damage(self, state: DyingState, damage: int, hp_max: int = 10) -> DyingState:
        raise NotImplementedError

    def dying_roll(self, state: DyingState, total: int, hp_max: int = 10) -> DyingState:
        raise NotImplementedError

    def stabilize(self, state: DyingState) -> DyingState:
        raise NotImplementedError


@register("dying", "system_shock")
@dataclass(frozen=True)
class SystemShock(DyingRule):
    """Shock from negative HP; a 2d12 + STR (v0.9) or + WIL (0.9.1) roll each turn; death at
    10 Shock or -10 HP. From 0.11.2 (help_enabled), an ally within 1 square can tend a creature
    in System Shock as a base-5 action (2d12 + INT >= 10 + Shock drops Shock by 1)."""

    # The attribute the dying roll adds: Strength (v0.9) or Will (0.9.1).
    allowed = {"roll_attribute": frozenset({"strength", "will"})}

    roll_count: int = 2
    roll_size: int = 12
    bleed_below: int = 10  # roll below 10 + Shock: +1 Shock
    stabilize_at: int = 15  # roll of 15 + Shock or more: -1 Shock
    death_shock: int = 10
    death_hp: int = -10
    roll_attribute: str = "strength"
    help_enabled: bool = False  # packet 0.11.2: Helping the Dying action

    def roll_dice(self) -> Dice | None:
        return Dice(self.roll_count, self.roll_size)

    def roll_bonus(self, strength: int, will: int) -> int:
        return will if self.roll_attribute == "will" else strength

    def helps_dying(self) -> bool:
        return self.help_enabled

    def tend(
        self, state: DyingState, total: int, hp_max: int = 10
    ) -> tuple[DyingState, bool]:
        if not state.in_shock or state.dead:
            return state, False
        if total >= self.bleed_below + state.shock:
            shock = state.shock - 1
            return replace(state, shock=shock, in_shock=shock > 0), True
        return state, False

    def _check_death(self, state: DyingState) -> DyingState:
        if state.shock >= self.death_shock or state.hp <= self.death_hp:
            return replace(state, dead=True)
        return state

    def take_damage(self, state: DyingState, damage: int, hp_max: int = 10) -> DyingState:
        if damage <= 0 or state.dead:
            return state
        hp = state.hp - damage
        if state.in_shock:
            shock = state.shock + damage
        elif state.hp <= 0:
            # At exactly 0 HP, or stabilized below 0: Shock equals the damage taken.
            shock = damage
        elif hp < 0:
            shock = -hp
        else:
            shock = 0
        return self._check_death(DyingState(hp=hp, shock=shock, in_shock=shock > 0))

    def dying_roll(self, state: DyingState, total: int, hp_max: int = 10) -> DyingState:
        """Apply a start-of-turn dying roll; total is the dice plus roll_bonus."""
        if not state.in_shock or state.dead:
            return state
        if total < self.bleed_below + state.shock:
            shock = state.shock + 1
        elif total >= self.stabilize_at + state.shock:
            shock = state.shock - 1
        else:
            shock = state.shock
        return self._check_death(replace(state, shock=shock, in_shock=shock > 0))

    def stabilize(self, state: DyingState) -> DyingState:
        """End System Shock: HP stays negative and the creature stays incapacitated."""
        if state.dead:
            return state
        return replace(state, shock=0, in_shock=False)


@register("dying", "direct_hp")
@dataclass(frozen=True)
class DirectHPDying(DyingRule):
    """Packet 0.13.0 direct-HP dying (System Shock removed):
    - At 0 HP: incapacitated, not dying.
    - Below 0 HP: dying (in_shock=True, shock=0) until stabilized or dead at -hp_max.
    - Start-of-turn dying roll: 2d12 + STR; below 10 + (-HP) loses 1 HP, 10..16 + (-HP)
      no change, 17 + (-HP) or more stabilizes immediately.
    - Helping the Dying (base-5 action, 1 sq): 2d12 + INT >= 12 + (-HP) stabilizes immediately.
    - Taking damage while stabilized below 0 HP makes you dying again (or kills at -hp_max)."""

    allowed = {"roll_attribute": frozenset({"strength", "will"})}

    roll_count: int = 2
    roll_size: int = 12
    bleed_below: int = 10
    stabilize_at: int = 17
    help_at: int = 12
    roll_attribute: str = "strength"
    help_enabled: bool = True

    def uses_shock(self) -> bool:
        return False

    def roll_dice(self) -> Dice | None:
        return Dice(self.roll_count, self.roll_size)

    def roll_bonus(self, strength: int, will: int) -> int:
        return will if self.roll_attribute == "will" else strength

    def helps_dying(self) -> bool:
        return self.help_enabled

    def take_damage(self, state: DyingState, damage: int, hp_max: int = 10) -> DyingState:
        if damage <= 0 or state.dead:
            return state
        hp = state.hp - damage
        if hp <= -hp_max:
            return DyingState(hp=hp, shock=0, in_shock=False, dead=True)
        if hp < 0:
            return DyingState(hp=hp, shock=0, in_shock=True, dead=False)
        return DyingState(hp=hp, shock=0, in_shock=False, dead=False)

    def dying_roll(self, state: DyingState, total: int, hp_max: int = 10) -> DyingState:
        if not state.in_shock or state.dead:
            return state
        depth = max(0, -state.hp)
        if total < self.bleed_below + depth:
            hp = state.hp - 1
            dead = hp <= -hp_max
            return replace(state, hp=hp, in_shock=not dead, dead=dead)
        if total >= self.stabilize_at + depth:
            return replace(state, in_shock=False)
        return state

    def tend(
        self, state: DyingState, total: int, hp_max: int = 10
    ) -> tuple[DyingState, bool]:
        if not state.in_shock or state.dead:
            return state, False
        depth = max(0, -state.hp)
        if total >= self.help_at + depth:
            return replace(state, in_shock=False), True
        return state, False

    def stabilize(self, state: DyingState) -> DyingState:
        if state.dead:
            return state
        return replace(state, shock=0, in_shock=False)


@register("dying", "none")
@dataclass(frozen=True)
class NoShock(DyingRule):
    """Parity only (review-sim): no System Shock. At 0 HP or below a creature is simply out,
    and never rolls or dies, as in the review's simulator."""

    def uses_shock(self) -> bool:
        return False

    def take_damage(self, state: DyingState, damage: int, hp_max: int = 10) -> DyingState:
        if damage <= 0:
            return state
        return replace(state, hp=state.hp - damage)

    def dying_roll(self, state: DyingState, total: int, hp_max: int = 10) -> DyingState:
        return state

    def stabilize(self, state: DyingState) -> DyingState:
        return state
