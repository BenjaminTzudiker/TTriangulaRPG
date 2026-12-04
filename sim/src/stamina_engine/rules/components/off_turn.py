"""Off-turn escalation (Packet: Actions and Escalation)."""

from dataclasses import dataclass

from stamina_engine.rules.registry import Component, register


@dataclass(frozen=True)
class OffTurnRule(Component):
    cites = (
        "Packet: Actions and Escalation",
        "Packet: Dash",
        "Ledger MV-2",
        "Ledger MV-4",
    )
    allowed = {
        "order": frozenset({"ascending_initiative", "descending_initiative"}),
        "track": frozenset({"own", "unified"}),
    }

    def cost(self, base: int, earlier_costs: int) -> int:
        raise NotImplementedError

    def purchase_base(self) -> int:
        raise NotImplementedError

    def max_purchases(self) -> int:
        """Most purchases in one off-turn move; 0 for no cap."""
        raise NotImplementedError

    def windows_open(self) -> bool:
        """False reproduces the review's duels, which had no off-turn movement."""
        raise NotImplementedError

    def order_mode(self) -> str:
        raise NotImplementedError

    def repeats(self) -> bool:
        raise NotImplementedError

    def unified(self) -> bool:
        """Packet 0.11.0: off-turn purchases (dashes) are actions on the one escalation, which
        resets when your turn ends."""
        return False

    def restarts(self) -> bool:
        """After any move, ask again from the top of the order (the 0.11.0 dash phase)."""
        return False

    def opens_fight(self) -> bool:
        """A window before the first turn of the fight (0.11.0)."""
        return False

    def bundles_actions(self) -> bool:
        """Winning a dash phase lets the acting creature combine any number of dash-phase
        actions (dashes, draws, Second Wind, Opportunist) in one uninterrupted activation
        before anyone else's dash-phase activation can interrupt."""
        return False


@register("off_turn", "escalation")
@dataclass(frozen=True)
class Escalation(OffTurnRule):
    """Each off-turn cost is its base + slope per earlier off-turn cost since your turn began.

    enabled = false reproduces the review's duels, which had no off-turn movement.
    """

    slope: int = 1
    movement_base: int = 1
    order: str = "ascending_initiative"
    repeat_until_all_pass: bool = True
    enabled: bool = True
    purchase_cap: int = 0  # most purchases in one off-turn move; 0 means no cap (as written)
    # Experiment (packet 0.11.0; exp/holds): one escalation, the dash phase's order, and a
    # dash phase before the first turn.
    track: str = "own"
    restart: bool = False
    opening: bool = False
    bundle_actions: bool = False

    def cost(self, base: int, earlier_costs: int) -> int:
        return base + self.slope * earlier_costs

    def purchase_base(self) -> int:
        return self.movement_base

    def max_purchases(self) -> int:
        return self.purchase_cap

    def windows_open(self) -> bool:
        return self.enabled

    def order_mode(self) -> str:
        return self.order

    def repeats(self) -> bool:
        return self.repeat_until_all_pass

    def unified(self) -> bool:
        return self.track == "unified"

    def restarts(self) -> bool:
        return self.restart

    def opens_fight(self) -> bool:
        return self.opening

    def bundles_actions(self) -> bool:
        return self.bundle_actions
