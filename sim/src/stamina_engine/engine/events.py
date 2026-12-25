"""Typed, append-only battle events. The log is the record of a fight: telemetry, replay
and determinism checks all read it."""

import hashlib
import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Event:
    def to_json(self) -> str:
        payload = {"event": type(self).__name__, **asdict(self)}
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class BattleStarted(Event):
    seed: int
    ruleset: str
    ruleset_digest: str
    combatants: tuple[str, ...]
    dice: str  # "named" or "lockstep"


@dataclass(frozen=True)
class InitiativeRolled(Event):
    rolls: tuple[tuple[str, int], ...]  # (combatant, total) in rolling order, rerolls appended
    order: tuple[str, ...]


@dataclass(frozen=True)
class RoundStarted(Event):
    round: int


@dataclass(frozen=True)
class TurnStarted(Event):
    who: str
    round: int


@dataclass(frozen=True)
class TurnEnded(Event):
    who: str


@dataclass(frozen=True)
class Spent(Event):
    who: str
    amount: int
    category: str  # attack, block, ...
    track: str  # none, on_turn, off_turn
    parts: tuple[int, ...]
    stamina_after: int


@dataclass(frozen=True)
class Indebted(Event):
    """Part of a Spent paid without stamina (only avoidance, with opportunity.avoid_debt)."""

    who: str
    owed: int
    debt_after: int


@dataclass(frozen=True)
class DebtPaid(Event):
    """Recovery that went to paying off debt before any stamina came back."""

    who: str
    amount: int
    debt_after: int


@dataclass(frozen=True)
class Recovered(Event):
    who: str
    amount: int
    wasted: int  # recovery lost at the cap
    stamina_after: int


@dataclass(frozen=True)
class Injured(Event):
    who: str
    damage: int
    hp_after: int
    shock_after: int
    stamina_after: int  # after the max-stamina clamp
    status_after: str


@dataclass(frozen=True)
class DyingRolled(Event):
    who: str
    total: int
    shock_after: int
    status_after: str


@dataclass(frozen=True)
class DyingHelped(Event):
    """Helping the Dying (packet 0.11.2): 2d12 + INT against 10 + Shock."""

    helper: str
    target: str
    total: int
    succeeded: bool
    shock_after: int
    status_after: str


@dataclass(frozen=True)
class ForcedMoved(Event):
    """Forced Movement (packet 0.11.6): 1 square, no OA, doesn't trigger or end holds."""

    who: str
    frm: tuple[int, int]
    to: tuple[int, int]
    by: str


@dataclass(frozen=True)
class RecoverySkipped(Event):
    """End-of-turn recovery skipped (0.12.0 Fighter core Second Wind)."""

    who: str
    reason: str


@dataclass(frozen=True)
class AttackDeclared(Event):
    attacker: str
    target: str
    steps: int


@dataclass(frozen=True)
class AttackRolled(Event):
    attacker: str
    faces: tuple[int, ...]
    total: int
    crit_dice: int


@dataclass(frozen=True)
class BlocksDeclared(Event):
    defender: str
    perfect: int
    grazing: int
    prior_perfect: int  # perfect blocks already counted against this attacker (reset variants)


@dataclass(frozen=True)
class AttackResolved(Event):
    attacker: str
    target: str
    damage: int
    crit_dice: int
    through_blocks: int
    leaked: int
    armor_applied: int
    injury: int


@dataclass(frozen=True)
class MapLoaded(Event):
    """Grid battles only, right after BattleStarted (so all-adjacent logs are unchanged)."""

    name: str
    width: int
    height: int
    rows_sha256: str


@dataclass(frozen=True)
class Placed(Event):
    who: str
    pos: tuple[int, int]


@dataclass(frozen=True)
class Moved(Event):
    who: str
    frm: tuple[int, int]
    to: tuple[int, int]
    how: str  # free, extra (bought on turn) or off_turn


@dataclass(frozen=True)
class OpportunityProvoked(Event):
    """The mover is leaving a square these enemies threaten (in the order they'd be asked)."""

    mover: str
    square: tuple[int, int]
    enemies: tuple[str, ...]


@dataclass(frozen=True)
class OpportunityAvoided(Event):
    mover: str
    square: tuple[int, int]
    enemies: tuple[str, ...]  # paid off for this square


@dataclass(frozen=True)
class OpportunityDeclared(Event):
    """An OA's steps, declared and paid like an attack's (AttackDeclared is on-turn only)."""

    attacker: str
    target: str
    weapon: str  # main, off_hand, or unarmed
    steps: int


@dataclass(frozen=True)
class OpportunityDeclined(Event):
    """An enemy could make an OA on this trigger and chose not to."""

    attacker: str
    target: str
    square: tuple[int, int]


@dataclass(frozen=True)
class OpportunityUnavailable(Event):
    """An enemy threatened the provoked square but could not make even 1 OA step."""

    attacker: str
    target: str
    square: tuple[int, int]
    reason: str  # no_stamina, cap_too_low, needs_hold, no_oa_after_intercept, no_weapon, ...


@dataclass(frozen=True)
class ShotDeclared(Event):
    """A ranged attack: its aim steps, range band and the target's cover when declared."""

    shooter: str
    target: str
    aims: int
    band: str
    cover: int  # 0 none, 1 half, 2 three-quarters


@dataclass(frozen=True)
class ShotCancelled(Event):
    """A declared shot the shooter didn't make, after the opportunity attacks it provoked
    (packet 0.11.4): nothing was paid for it."""

    shooter: str
    target: str
    reason: str


@dataclass(frozen=True)
class ShotMissed(Event):
    shooter: str
    target: str
    reason: str  # too few aims for the range band


@dataclass(frozen=True)
class RangePenalized(Event):
    """Linear range bands: the penalty a shot takes, from where the target is when it
    blocks (after its reaction, from 0.10.0)."""

    shooter: str
    target: str
    distance: int
    band: str
    penalty: int


@dataclass(frozen=True)
class Dived(Event):
    """The target dove for cover; cover is what the shot now faces (total counts as 3/4)."""

    target: str
    cover: int


@dataclass(frozen=True)
class Drew(Event):
    who: str
    loadout: str
    cost: int


@dataclass(frozen=True)
class WeaponThrown(Event):
    """A held Thrown weapon was thrown, leaving that hand empty (Packet 0.13.3)."""

    who: str
    weapon: str
    hand: str  # "main" or "off"


@dataclass(frozen=True)
class Surrendered(Event):
    who: str


@dataclass(frozen=True)
class Fled(Event):
    who: str
    frm: tuple[int, int]


@dataclass(frozen=True)
class AbilityUsed(Event):
    who: str
    ability: str
    window: str
    strain_after: int


@dataclass(frozen=True)
class OrderChanged(Event):
    """The initiative order changed mid-fight (the Rogue core)."""

    order: tuple[str, ...]


@dataclass(frozen=True)
class AttackAvoided(Event):
    """The target got out of the attacker's reach before blocks (Tactical Withdrawal), or an
    Opportunist slip (Packet 0.13.4) ended without the paid attack's target in reach."""

    attacker: str
    target: str


@dataclass(frozen=True)
class ControlChanged(Event):
    """A control effect's progress on a creature (the control-track stub, Ledger H-4)."""

    who: str
    effect: str
    progress: int
    by: str  # who moved it: the source, or the creature resisting


@dataclass(frozen=True)
class ProneChanged(Event):
    """A creature dropped prone or stood up (Packet 0.13.0)."""

    who: str
    prone: bool


@dataclass(frozen=True)
class ObjectiveReached(Event):
    """A creature counted toward a reach objective (stood in its zone) or an escape (fled)."""

    objective: str
    who: str
    progress: int
    round: int


@dataclass(frozen=True)
class ObjectiveProgress(Event):
    """A hold objective scored at the end of a round."""

    objective: str
    controlled: bool
    progress: int  # rounds scored
    streak: int  # rounds in a row in control
    round: int


@dataclass(frozen=True)
class ObjectiveResolved(Event):
    objective: str
    status: str  # done or failed
    team: str  # the team pursuing it
    round: int


@dataclass(frozen=True)
class HoldSet(Event):
    """Experiment (the hold rule): stamina set aside as tokens on an enemy."""

    who: str
    target: str
    tokens: int
    stamina_after: int


@dataclass(frozen=True)
class HoldEnded(Event):
    who: str
    target: str
    reason: str  # paid, triggered, spent
    tokens_left: int


@dataclass(frozen=True)
class HoldSpent(Event):
    who: str
    target: str
    tokens: int


@dataclass(frozen=True)
class HoldsReturned(Event):
    who: str
    tokens: int
    stamina_after: int


@dataclass(frozen=True)
class HoldShifted(Event):
    """Fluid Reserve (Monk T3, Packet 0.13.5): moved held stamina onto other visible enemies."""

    who: str
    source: str
    transfers: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class EscalationAdded(Event):
    """Sand in the Eyes / Disrupting Strike (Packet 0.13.5): increased target's escalation."""

    who: str
    amount: int
    source: str
    by: str
    actions_after: int


@dataclass(frozen=True)
class LockedDown(Event):
    """Lock Down (Fighter T3, Packet 0.13.5): held movement OA stopped mover in place."""

    attacker: str
    target: str
    square: tuple[int, int]
    mode: str  # "free", "dash", or "slip"


@dataclass(frozen=True)
class SpellDeclared(Event):
    """Packet 0.14.0: a creature declared a combat spell."""

    caster: str
    spell: str
    targets: tuple[str, ...]
    actions: int
    cost: int
    sustain: int = 0
    center: tuple[int, int] | None = None
    aims: int = 0


@dataclass(frozen=True)
class SpellCancelled(Event):
    """Packet 0.14.0: a declared spell was cancelled by point-blank OAs before payment."""

    caster: str
    spell: str
    reason: str


@dataclass(frozen=True)
class SpellSustained(Event):
    """Packet 0.14.0: held stamina moved into an ongoing sustained spell."""

    caster: str
    sustain_id: str
    spell: str
    cost: int
    targets: tuple[str, ...]
    stamina_after: int


@dataclass(frozen=True)
class SpellSustainEnded(Event):
    """Packet 0.14.0: a sustained spell ended (dropped, injured, shattered, or caster down)."""

    caster: str
    sustain_id: str
    spell: str
    reason: str
    returned_to_ready: bool
    stamina_after: int


@dataclass(frozen=True)
class SpellSustainSuppressed(Event):
    """Abjuration Specialist: ally self-ward toggled suppressed/active by INT-square leash."""

    caster: str
    sustain_id: str
    spell: str
    suppressed: bool


@dataclass(frozen=True)
class SpellBuffApplied(Event):
    """Packet 0.14.0: non-damage spell effect applied to a target."""

    caster: str
    spell: str
    target: str
    detail: str


@dataclass(frozen=True)
class MentalRolled(Event):
    """Packet 0.14.0: mental force roll for a Mental Defense spell (crits widened by odd CUN)."""

    caster: str
    spell: str
    target: str
    faces: tuple[int, ...]
    total: int
    crit_dice: int = 0


@dataclass(frozen=True)
class MentalResolved(Event):
    """Packet 0.14.0: Mental Defense resolution after blocks and Mental Armor."""

    caster: str
    spell: str
    target: str
    unblocked: int
    threshold: int  # 0, 1, 3, or 5
    effect: str


@dataclass(frozen=True)
class BarrierCreated(Event):
    """Force Wall (Wizard T3, Packet 0.14.0): 3-square barrier placed on the grid."""

    caster: str
    barrier_id: str
    sustain_id: str
    cells: tuple[tuple[int, int], ...]
    hp: int


@dataclass(frozen=True)
class BarrierDamaged(Event):
    """Force Wall barrier took HP damage from an attack or spell."""

    attacker: str
    barrier_id: str
    damage: int
    hp_after: int


@dataclass(frozen=True)
class BarrierDestroyed(Event):
    """Force Wall barrier shattered at 0 HP."""

    barrier_id: str
    caster: str


@dataclass(frozen=True)
class UnshakenPreserved(Event):
    """Reworked Unshaken (Fighter T3, Packet 0.14.0): kept up to WIL held stamina on injury."""

    who: str
    kept: int
    dropped: int


@dataclass(frozen=True)
class Collapsed(Event):
    """Last Stand / Unbroken (Packet 0.14.0): voluntarily fell incapacitated at <= 0 HP."""

    who: str
    hp: int
    reason: str  # "voluntary"


@dataclass(frozen=True)
class BattleEnded(Event):
    reason: str  # side_out, round_cap, objective:<id>, objective_failed:<id>
    winner: str | None  # winning team, or None for a draw
    round: int


def log_lines(events: Iterable[Event]) -> list[str]:
    return [e.to_json() for e in events]


def log_sha256(events: Iterable[Event]) -> str:
    return hashlib.sha256("\n".join(log_lines(events)).encode()).hexdigest()
