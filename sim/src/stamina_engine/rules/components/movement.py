"""On-turn and off-turn movement (Packet: Free Movement, Dash)."""

from dataclasses import dataclass

from stamina_engine.core.mathx import odd_count
from stamina_engine.rules.registry import Component, register


@dataclass(frozen=True)
class MovementRule(Component):
    cites = (
        "Packet: Free Movement",
        "Packet: Dash",
        "Packet: Conditions and Control Effects",
        "Ledger MV-1",
        "Ledger MV-2",
        "Review F10",
    )
    allowed = {
        # Squares per extra on-turn purchase: 1 + odd AGI (v0.9), or 1 (F10 option 1).
        "extra_squares": frozenset({"agility", "one"}),
        # Purchased on-turn squares per turn: unlimited (v0.9), or at most your Movement, the
        # last purchase cut short (F10 option 2).
        "extra_cap": frozenset({"none", "free_movement"}),
        # Unused squares of an on-turn purchase: kept for the rest of the turn, or lost when
        # that move ends. Off-turn squares always last only for their move.
        "leftover": frozenset({"turn", "move"}),
    }

    def free_movement(self, agility: int) -> int:
        raise NotImplementedError

    def squares_per_purchase(self, agility: int) -> int:
        """Squares per off-turn purchase."""
        raise NotImplementedError

    def extra_squares_per_purchase(self, agility: int) -> int:
        """Squares per extra on-turn purchase."""
        raise NotImplementedError

    def extra_cap_squares(self, movement: int) -> int | None:
        """The most squares you can buy on one turn, or None for no cap."""
        raise NotImplementedError

    def extra_movement_cost(self) -> int:
        raise NotImplementedError

    def keeps_leftover(self) -> bool:
        raise NotImplementedError

    def extra_is_action(self) -> bool:
        """Packet 0.11.0: movement bought on your turn is a dash, an action."""
        return False

    def allows_prone(self) -> bool:
        """Packet 0.13.0: Prone condition (drop prone free on turn or via a dash off-turn,
        stand up for 2 movement squares, 2x movement cost crawling, +1 stamina on attacks/OAs/
        shots/aims/blocks, +1 Ranged Defense)."""
        return False

    def prone_stand_squares(self) -> int:
        return 2

    def prone_move_multiplier(self) -> int:
        return 2

    def prone_stamina_extra(self) -> int:
        return 1

    def prone_ranged_defense(self) -> int:
        return 1


@register("movement", "v0_9")
@dataclass(frozen=True)
class V09Movement(MovementRule):
    """Free movement 5 + odd AGI; each purchase (extra or off-turn) moves 1 + odd AGI."""

    free_base: int = 5
    purchase_base_squares: int = 1
    extra_cost: int = 1
    extra_squares: str = "agility"
    extra_cap: str = "none"
    leftover: str = "turn"
    extra_action: bool = False  # experiment (packet 0.11.0; exp/holds)
    prone_enabled: bool = False  # Packet 0.13.0 Prone condition

    def free_movement(self, agility: int) -> int:
        return self.free_base + odd_count(agility)

    def squares_per_purchase(self, agility: int) -> int:
        return self.purchase_base_squares + odd_count(agility)

    def extra_squares_per_purchase(self, agility: int) -> int:
        if self.extra_squares == "one":
            return 1
        return self.squares_per_purchase(agility)

    def extra_cap_squares(self, movement: int) -> int | None:
        return movement if self.extra_cap == "free_movement" else None

    def extra_movement_cost(self) -> int:
        return self.extra_cost

    def keeps_leftover(self) -> bool:
        return self.leftover == "turn"

    def extra_is_action(self) -> bool:
        return self.extra_action

    def allows_prone(self) -> bool:
        return self.prone_enabled
