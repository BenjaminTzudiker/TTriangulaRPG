"""Decision requests, their answers, and what a creature can observe when it decides.

Agents see the battle only through these: an Observation filtered by the information rule,
the legal options with their Pricing quotes, and the timing context.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from stamina_engine.grid.battlefield import Battlefield, Cell
from stamina_engine.model.derive import CombatProfile, LoadoutProfile
from stamina_engine.rules.exchange import Blocks
from stamina_engine.rules.pricing import Quote, Trackers

cites = (
    "Packet: Commitment",
    "Packet: Attack Procedure",
    "Packet: Blocking",
    "Packet: Free Movement",
    "Packet: Dash",
    "Packet: Avoiding Opportunity Attacks",
    "Packet: Making Opportunity Attacks",
    "Packet: Ranged Attacks",
    "Packet: Cover",
    "Packet: Drawing Weapons",
    "Packet: Magic",
    "Packet: Spells",
    "Packet: Mental Defense",
    "Review F11",
)


@dataclass(frozen=True)
class SustainedView:
    """Public view of an active sustained spell."""

    id: str
    spell_id: str
    caster_id: str
    sustain_cost: int
    targets: tuple[str, ...] = ()
    stat_value: int = 0
    barrier_id: str | None = None
    suppressed: bool = False
    held: int = -1  # Held Sustain stamina (equals sustain_cost)

    def __post_init__(self) -> None:
        if self.held < 0:
            object.__setattr__(self, "held", self.sustain_cost)


@dataclass(frozen=True)
class BarrierView:
    """Public view of an active Force Wall barrier on the grid."""

    id: str
    caster_id: str
    cells: tuple[Cell, ...]
    hp: int
    hp_max: int = 24
    armor: int = 3


@dataclass(frozen=True)
class CombatantView:
    id: str
    team: str
    profile: CombatProfile
    gear: LoadoutProfile
    hp: int
    max_stamina: int
    stamina: int  # the true value, or the observer's estimate when stamina is hidden
    stamina_exact: bool  # False when stamina is an estimate
    status: str
    trackers: Trackers | None  # only for the observer itself
    pos: Cell | None = None  # positions are public; None in the all-adjacent arena
    holds: Mapping[str, int] = field(default_factory=dict)  # tokens on enemies (public)
    reach_hold: int = 0  # Hold the Line: stamina held across entire melee reach (public)
    parked: int = 0  # tokens whose hold has ended (public)
    free_move_left: int | None = None  # only for the observer itself
    banked: int | None = None  # only for the observer itself
    prone: bool = False  # public condition (Packet 0.13.0)
    off_balance: bool = False  # public status: ready-stamina OAs disabled (Packet 0.13.4)
    sand_in_the_eyes_hit: bool = False  # public status: already hit by Sand in the Eyes (0.13.5)
    sustained: tuple[SustainedView, ...] = ()  # public active sustained spells (0.14.0)
    guiding_ward: bool = False
    bolster_resolve: bool = False
    guiding_bolt_marked: bool = False
    dazzling_rebuke: bool = False
    rebuke_no_free_move: bool = False
    sustain_surcharge: int = 0
    bind_score: int = 0
    bind_caster: str | None = None
    abj_free_esc_used: int = 0

    @property
    def is_restrained(self) -> bool:
        return self.bind_score >= 5

    @property
    def is_paralyzed(self) -> bool:
        return self.bind_score >= 10

    @property
    def bind_action_extra(self) -> int:
        """Restrained (Bind 5-9): +1 stamina on every action, Melee/Ranged block, and OA step."""
        return 1 if 5 <= self.bind_score <= 9 else 0


@dataclass(frozen=True)
class ObjectiveView:
    """A scenario objective and its progress: public information (Assumptions register)."""

    id: str
    kind: str  # reach, escape, hold
    team: str  # the side pursuing it
    who: tuple[str, ...]  # the creatures who count
    deadline: int
    cells: tuple[Cell, ...]  # its zone's squares (reach, hold); () for escape
    count: int  # reach, escape: how many must make it
    control: str  # hold: present, uncontested, majority
    score: str  # hold: consecutive, cumulative, final
    rounds: int  # hold: rounds of control needed
    progress: int
    streak: int
    reached: frozenset[str]
    status: str  # open, done, failed


@dataclass(frozen=True)
class Observation:
    me: CombatantView
    others: tuple[CombatantView, ...]
    round: int
    field: Battlefield | None = None  # the map; None in the all-adjacent arena
    order: tuple[str, ...] = ()  # initiative order
    objectives: tuple[ObjectiveView, ...] = ()  # the scenario's objectives, if any
    barriers: tuple[BarrierView, ...] = ()  # active Force Wall barriers (Packet 0.14.0)

    def barrier_cells(self) -> frozenset[Cell]:
        if not self.barriers:
            return frozenset()
        return frozenset(cell for b in self.barriers if b.hp > 0 for cell in b.cells)

    def view(self, cid: str) -> CombatantView:
        if cid == self.me.id:
            return self.me
        for v in self.others:
            if v.id == cid:
                return v
        raise KeyError(cid)

    def enemies(self) -> tuple[CombatantView, ...]:
        return tuple(v for v in self.others if v.team != self.me.team)


# --- requests ------------------------------------------------------------------------


@dataclass(frozen=True)
class MoveOptions:
    """Where a creature can move right now. A path is any sequence of legal steps that ends
    on one of the destinations, at most max_squares long; it costs price_by_length[len]."""

    start: Cell
    on_turn: bool
    max_squares: int
    price_by_length: tuple[int, ...]  # [n] = stamina for n squares, n = 0..max_squares
    destinations: Mapping[Cell, int]  # squares it could end on -> fewest squares to get there
    no_entry: frozenset[Cell]  # squares it can't enter (enemies, as the rules have it)
    no_stop: frozenset[Cell]  # squares it can pass but not end on (occupied)

    @property
    def option_count(self) -> int:
        return len(self.destinations)


@dataclass(frozen=True)
class DrawOption:
    loadout: str
    quote: Quote


@dataclass(frozen=True)
class AbilityOption:
    """An ability usable now: its stamina quote (cost plus strain overage) and strain."""

    name: str
    quote: Quote
    strain: int


@dataclass(frozen=True)
class UseAbility:
    name: str


@dataclass(frozen=True)
class SpellOption:
    """One legal on-turn combat spell available right now (Packet 0.14.0)."""

    spell: str
    name: str
    school: str
    quote: Quote  # spent stamina quote for 1 step (variable_steps) or fixed actions
    sustain: int = 0  # minimum Sustain held stamina required (0 for instant)
    max_steps: int = 1  # max affordable steps for variable-step spells (Fire Bolt / Acid Bolt)
    targets: tuple[str, ...] = ()  # legal single/multi creature targets
    centers: tuple[Cell, ...] = ()  # legal 3x3 center squares (Fireball, Shatterburst, Flashfire)
    directions: tuple[Cell, ...] = ()  # legal Cone 3 directions (Burning Hands)
    line_targets: tuple[Cell, ...] = ()  # legal Line 6 aim squares (Lightning Line)
    wall_valid: bool = False  # Force Wall can be placed on 3 contiguous empty squares within 5
    max_targets: int = 1  # >1 for Bless (1 + odd STAT) or Scorching Ray (up to 3 rays)
    can_echo: bool = False  # Enchantment Specialist: +2 stamina for a 2nd target within INT sq
    echo_range: int = 0  # INT squares from first target
    echo_sustain_extra: int = 0  # Extra held stamina required to echo a sustained spell
    max_aims: int = 0  # Max affordable aim steps for Aim-based spells (Fire Bolt)


@dataclass(frozen=True)
class CastSpell:
    """Cast a known combat spell on your turn (Packet 0.14.0)."""

    spell: str
    targets: tuple[str, ...] = ()
    center: Cell | None = None
    direction: Cell | None = None
    line_target: Cell | None = None
    wall_cells: tuple[Cell, ...] = ()
    steps: int = 1
    split_targets: tuple[str, ...] = ()  # Scorching Ray: 3 ray targets (may repeat)
    stat_ray: int = 0  # Scorching Ray split: index 0..2 receiving +STAT
    evoker_protect: tuple[str, ...] = ()  # Evocation Specialist: creatures given +INT RD
    echo_target: str | None = None  # Enchantment Specialist: optional 2nd target (+2 stam)
    aims: int = 0  # Standard Aim steps bought on an Aim-based spell (Fire Bolt)


@dataclass(frozen=True)
class DropSustain:
    """End one of your active sustained spells voluntarily during your turn (becomes returning)."""

    sustain_id: str


@dataclass(frozen=True)
class AttackBarrier:
    """Attack a Force Wall barrier with a melee or ranged weapon (12 HP, Armor 1, 0 Def)."""

    barrier_id: str
    steps: int = 1
    ranged: bool = False
    aims: int = 0
    hand: str = ""


@dataclass(frozen=True)
class TurnCommand:
    """Each loop of a creature's own turn: move, attack a target in reach, shoot, cast a spell,
    draw, help a dying creature, or end the turn."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    targets: tuple[str, ...]  # active enemies it can attack, with at least one step affordable
    moves: MoveOptions | None = None  # None when it can't move (or there's no map)
    shots: tuple[str, ...] = ()  # enemies its ranged weapon can target, shot affordable
    draws: tuple[DrawOption, ...] = ()  # loadouts it can switch to now
    can_flee: bool = False  # standing on an exit square (M4)
    can_surrender: bool = False  # on a map, any active creature may (M4)
    abilities: tuple[AbilityOption, ...] = ()  # usable on its turn now (M5)
    help_targets: tuple[str, ...] = ()  # dying creatures within 1 sq (0.11.2+)
    can_drop_prone: bool = False  # free drop prone (Packet 0.13.0)
    stand_up_cost: int | None = None  # stamina to spend 2 movement squares to stand up (0.13.0)
    sand_targets: tuple[str, ...] = ()  # Sand in the Eyes (Rogue T1, 0.13.5): adjacent enemies
    sand_cost: int | None = None  # stamina cost of Sand in the Eyes action
    spells: tuple[SpellOption, ...] = ()  # Packet 0.14.0: castable combat spells
    sustained_ids: tuple[str, ...] = ()  # Packet 0.14.0: active sustains droppable for free
    barrier_targets: tuple[str, ...] = ()  # Force Wall barriers in melee reach
    ranged_barrier_targets: tuple[str, ...] = ()  # Force Wall barriers shootable at range

    @property
    def option_count(self) -> int:
        moves = self.moves.option_count if self.moves else 0
        extra = (
            int(self.can_flee)
            + int(self.can_surrender)
            + len(self.abilities)
            + len(self.help_targets)
            + int(self.can_drop_prone)
            + int(self.stand_up_cost is not None)
            + len(self.sand_targets)
            + len(self.spells)
            + len(self.sustained_ids)
            + len(self.barrier_targets)
            + len(self.ranged_barrier_targets)
        )
        return len(self.targets) + 1 + moves + len(self.shots) + len(self.draws) + extra


@dataclass(frozen=True)
class Attack:
    target: str
    slip_path: tuple[Cell, ...] = ()  # 0.13.4 Opportunist free melee slip path before attacking


@dataclass(frozen=True)
class SandInTheEyes:
    """Sand in the Eyes (Rogue T1, 0.13.5): base-1 action on adjacent foe (+1 escalation)."""

    target: str
    slip_path: tuple[Cell, ...] = ()  # Opportunist free slip path before Sand in the Eyes


@dataclass(frozen=True)
class ShiftHold:
    """Fluid Reserve (Monk T3, 0.13.5): spend 1 held stam on `source` to move remaining hold."""

    source: str
    transfers: Mapping[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class HelpDying:
    """Helping the Dying (packet 0.11.2): tend a creature in System Shock within 1 square."""

    target: str


@dataclass(frozen=True)
class EndTurn:
    pass


@dataclass(frozen=True)
class Move:
    path: tuple[Cell, ...]  # the squares entered, in order
    drop_prone: bool = False  # Packet 0.13.0: drop prone for free at the end of the move


@dataclass(frozen=True)
class DropProne:
    """Drop prone (free on your turn; 1 dash in place during a dash phase or ranged dive)."""


@dataclass(frozen=True)
class StandUp:
    """Stand up from Prone by spending 2 squares of movement (not doubled)."""


@dataclass(frozen=True)
class Pass:
    pass


@dataclass(frozen=True)
class Shoot:
    target: str
    hand: str = ""  # "" = default (bow/main/off), or explicit "main" / "off" for thrown weapons
    slip_path: tuple[Cell, ...] = ()  # 0.13.5 Hit and Run pre-shot Opportunist slip path


@dataclass(frozen=True)
class Draw:
    loadout: str


@dataclass(frozen=True)
class Flee:
    pass


@dataclass(frozen=True)
class Surrender:
    pass


@dataclass(frozen=True)
class Holds:
    tokens: Mapping[str, int] = field(default_factory=dict)
    reach: int = 0  # Hold the Line: stamina held across entire reach (instead of individual)


TurnAnswer = (
    Attack
    | Move
    | Shoot
    | SandInTheEyes
    | CastSpell
    | DropSustain
    | AttackBarrier
    | Draw
    | Flee
    | Surrender
    | UseAbility
    | HelpDying
    | DropProne
    | StandUp
    | EndTurn
)
MoveAnswer = (
    Move
    | Draw
    | UseAbility
    | Attack
    | Shoot
    | SandInTheEyes
    | CastSpell
    | ShiftHold
    | DropProne
    | StandUp
    | Holds
    | Pass
)


@dataclass(frozen=True)
class OffTurnMove:
    """In an off-turn window / dash phase: move (dash), draw another loadout, use an
    off-turn ability, make an Opportunist attack/shot (0.12.0 Rogue core), set dash-phase
    holds (Ready Poise / Patient Opportunist), drop prone / stand up (0.13.0), or pass."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    moves: MoveOptions | None
    draws: tuple[DrawOption, ...] = ()
    abilities: tuple[AbilityOption, ...] = ()  # usable between turns (M5)
    targets: tuple[str, ...] = ()  # Opportunist (0.12.0 Rogue core): melee targets in reach
    shots: tuple[str, ...] = ()  # Opportunist (0.12.0 Rogue core): ranged targets
    opportunist_budget: int | None = None  # 1 + Cunning total spend cap
    can_drop_prone: bool = False  # can dash to drop prone in place or during a dash (0.13.0)
    stand_up_cost: int | None = None  # dash stamina to spend 2 mov squares to stand up (0.13.0)
    drop_prone_cost: int | None = None  # 1-dash stamina cost to drop prone in place (0.13.0)
    bundled: bool = False  # True when continuing an uninterrupted dash-phase activation (0.13.1)
    hold_targets: tuple[str, ...] = ()  # Ready Poise / Patient Opportunist hold targets
    hold_limit: int = 0  # max ready stamina that can be held in this dash phase
    allow_reach_hold: bool = False  # Hold the Line (Fighter T3) in dash phases
    opportunist_slip: MoveOptions | None = None  # 0.13.4 free dash-distance melee slip options
    opportunist_slip_targets: Mapping[Cell, tuple[str, ...]] = field(default_factory=dict)
    sand_targets: tuple[str, ...] = ()  # 0.13.5 Sand in the Eyes (Opportunist) adjacent enemies
    sand_cost: int | None = None  # 0.13.5 Sand in the Eyes stamina cost
    opportunist_sand_slip_targets: Mapping[Cell, tuple[str, ...]] = field(default_factory=dict)
    opportunist_shot_slip_targets: Mapping[Cell, tuple[str, ...]] = field(default_factory=dict)
    fluid_sources: Mapping[str, int] = field(default_factory=dict)  # Fluid Reserve enemy holds >=2
    fluid_targets: tuple[str, ...] = ()  # Fluid Reserve visible active enemies
    spells: tuple[SpellOption, ...] = ()  # Conjuration Specialist (0.14.0): dash-phase spells

    @property
    def option_count(self) -> int:
        moves = self.moves.option_count if self.moves else 0
        hold_opts = (
            self.hold_limit * (len(self.hold_targets) + int(self.allow_reach_hold))
            if self.hold_limit > 0
            else 0
        )
        fluid_opts = sum(
            (amt - 1) * sum(1 for t in self.fluid_targets if t != src)
            for src, amt in self.fluid_sources.items()
        )
        return (
            moves
            + len(self.draws)
            + len(self.abilities)
            + len(self.targets)
            + len(self.shots)
            + len(self.sand_targets)
            + len(self.spells)
            + hold_opts
            + fluid_opts
            + int(self.can_drop_prone)
            + int(self.stand_up_cost is not None)
            + 1
        )


@dataclass(frozen=True)
class AbilityRequest:
    """A timing window where abilities can fire (before blocks, between turns, ...): use
    one, or pass. `facts` describes the moment (the incoming roll before blocks, say)."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    window: str
    options: tuple[AbilityOption, ...]
    facts: Mapping[str, int | str] = field(default_factory=dict)

    @property
    def option_count(self) -> int:
        return len(self.options) + 1


@dataclass(frozen=True)
class AimChoice:
    """Explicit aim answer (supports Steady Aim spending held stamina for non-escalating aims)."""

    aims: int
    use_hold: bool = False


AimAnswer = int | AimChoice


@dataclass(frozen=True)
class AimRequest:
    """After declaring a shot: how many aim steps. quotes[k] is the price of the shot with k
    aims (from 0); fewer than `required` aims miss at this range. penalty is what linear
    range bands take off the total at the target's square now (its reaction may change
    it). With Steady Aim against a held target, steady_aim_quotes[k] gives the ready-stamina
    quote when spending steady_aim_held_spent[k] held stamina on non-escalating aims first."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    target: str
    band: str
    cover: int  # the target's cover now (0 none, 1 half, 2 three-quarters)
    required: int
    quotes: tuple[Quote, ...]
    penalty: int = 0
    steady_aim_held: int = 0
    steady_aim_unit: int = 0
    steady_aim_quotes: tuple[Quote, ...] = ()
    steady_aim_held_spent: tuple[int, ...] = ()
    hand: str = ""  # "bow", "main", or "off" (Packet 0.13.3 thrown weapons)
    thrown: bool = False  # True when throwing a weapon rather than firing a bow
    weapon_name: str = ""  # Weapon being shot or thrown

    @property
    def max_aims(self) -> int:
        return len(self.quotes) - 1

    @property
    def max_steady_aims(self) -> int:
        return len(self.steady_aim_quotes) - 1 if self.steady_aim_quotes else self.max_aims

    @property
    def option_count(self) -> int:
        return len(self.steady_aim_quotes) if self.steady_aim_quotes else len(self.quotes)


@dataclass(frozen=True)
class DiveRequest:
    """A shot at you has been rolled: react with off-turn movement (dive for cover, close
    in, back away), or don't. cover_after says the cover the shot would then face from each
    destination. Where the rules make moving pay for more than cover (0.10.0: range measured
    after the reaction, Ranged Defense for moving), the engine also says what you'd block
    from each destination: the total (damage_after) and your defense with cover
    (defense_after), and the same if you stay (damage, defense). armor is what the shot
    faces after Piercing, and limit its aim limit. Melee's Tactical Withdrawal uses this
    request too, with only the moves."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    shooter: str
    damage: int  # the total to block if it stays
    crit_dice: int
    cover: int  # if it stays
    moves: MoveOptions
    cover_after: Mapping[Cell, int]
    defense: int | None = None  # if it stays (with cover); None if not given
    damage_after: Mapping[Cell, int] = field(default_factory=dict)
    defense_after: Mapping[Cell, int] = field(default_factory=dict)
    armor: int | None = None
    limit: int | None = None
    can_dive_prone: bool = False  # 0.13.0: spend 1 dash to drop prone in place (+1 dive +1 prone)
    dive_prone_cost: int | None = None
    stand_up_cost: int | None = None  # 0.13.0: spend 2 movement squares via dashes to stand up
    intercept_target: str | None = None  # Intercept (Fighter T2): ally id being intercepted for
    melee_dive_bonus: int = 0  # Slip Away (+1) / Clean Escape (+2) Step-4 melee dive bonus (0.13.4)
    hit_and_run: bool = False  # Hit and Run (Rogue T3, 0.13.5): free post-action Opportunist slip

    @property
    def option_count(self) -> int:
        return (
            self.moves.option_count
            + int(self.can_dive_prone)
            + int(self.stand_up_cost is not None)
            + 1
        )


@dataclass(frozen=True)
class ReactDrawRequest:
    """Step 4 (Reactions) of an attack against you (packet 0.12.1): draw a weapon after
    seeing the roll and before blocking, or pass. Also used by Quick Throw (reason='quick_throw')
    for its free post-throw weapon draw."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    attacker: str
    damage: int
    crit_dice: int
    ranged: bool
    draws: tuple[DrawOption, ...]
    reason: str = "reaction"  # "reaction" (pre-block) or "quick_throw" (free post-throw draw)

    @property
    def option_count(self) -> int:
        return len(self.draws) + 1


@dataclass(frozen=True)
class AvoidOA:
    """Leaving a threatened square: which threatening enemies to pay off for this square.
    The mover decides before any of them says whether it would attack."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    leaving: Cell
    enemies: tuple[str, ...]  # threatening enemies, in the order they would be asked
    caps: tuple[int | None, ...]  # each enemy's OA cap here (None: no cap); prices variants
    on_turn: bool
    trackers: Trackers
    stamina: int
    affordable: int  # how many subsets of enemies it can pay for (F11)
    extras: tuple[int, ...] = ()  # the hold rule: tokens each enemy holds on the mover
    tear_free_str: int = 0  # Tear Free (Barbarian T3): each 1 HP covers up to STR stamina
    max_hp_pay: int = 0  # max HP spendable without incapacitating yourself
    hold_only: bool = False  # Teleport (0.14.0): pay held stamina only, no +1 base cost

    @property
    def option_count(self) -> int:
        return self.affordable


@dataclass(frozen=True)
class Avoid:
    enemies: tuple[str, ...] = ()  # the enemies paid off, in the request's order
    hp_pay: int = 0  # Tear Free: HP paid toward avoidance (0 = all stamina)


@dataclass(frozen=True)
class OAOption:
    weapon: str  # "main", "off_hand", or "unarmed"
    name: str
    quotes: tuple[Quote, ...]  # quotes[k - 1] is the price of k steps, all within the cap
    ready_cap: int | None = None  # max ready stamina usable with this weapon (0 if held_only)
    held_only: bool = False  # True for ordinary unarmed OAs (paid solely from held stamina)


@dataclass(frozen=True)
class TakeOA:
    """An enemy left a square you threaten: attack it with steps within your cap, or not."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    target: str
    leaving: Cell
    cap: int | None  # None: no cap (0.9.1), only stamina and the off-turn escalation
    options: tuple[OAOption, ...]  # one per ready melee weapon that reaches the square
    tokens: int = 0  # held stamina available on this target (adds to cap)
    allow_hold_choice: bool = False  # 0.13.3: may split cost between held and ready stamina
    ready_stamina: int = 0  # attacker's ready stamina available for this OA

    @property
    def option_count(self) -> int:
        return 1 + sum(len(o.quotes) for o in self.options)


@dataclass(frozen=True)
class OATake:
    weapon: str = "main"
    steps: int = 0  # 0 declines
    use_held: int | None = None  # None: default held-first (min(tokens, total)); int: exact held


@dataclass(frozen=True)
class HoldRequest:
    """Experiment (the hold rule): at the end of your turn, set any of your ready stamina
    aside as tokens on the enemies in targets (within your reach, or any enemy: a switch).
    With Hold the Line (Fighter T3), allow_reach_hold lets you hold your entire reach instead."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    targets: tuple[str, ...]
    stamina: int
    allow_reach_hold: bool = False

    @property
    def option_count(self) -> int:
        reach_opts = self.stamina if self.allow_reach_hold else 0
        return 1 + self.stamina * len(self.targets) + reach_opts


@dataclass(frozen=True)
class SweepArc:
    """One legal Sweep arc (Fighter T2 / Barbarian T1): extra squares beyond primary target."""

    cells: tuple[Cell, ...]
    extra_cost: int  # +2 stamina per extra square (not an action)
    targets: tuple[str, ...]  # active creatures standing in `cells` (enemies and allies alike)


@dataclass(frozen=True)
class CommitChoice:
    """Explicit melee commitment answer, optionally choosing a Sweep arc for step 1."""

    steps: int
    sweep_cells: tuple[Cell, ...] = ()


CommitAnswer = int | CommitChoice


@dataclass(frozen=True)
class Commitment:
    """After declaring an attack: how many steps. quotes[k - 1] is the price of k steps;
    0 withdraws the declaration at no cost. With Sweep on a heavy weapon, sweep_arcs lists
    legal step-1 sweep arcs."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    target: str
    quotes: tuple[Quote, ...]
    sweep_arcs: tuple[SweepArc, ...] = ()
    stamina: int = 0  # available spend limit when sweep_arcs is non-empty
    allow_withdraw: bool = True  # False for an Opportunist attack with a slip (0.13.4)

    @property
    def max_steps(self) -> int:
        return len(self.quotes)

    @property
    def option_count(self) -> int:
        return len(self.quotes) + 1 + len(self.sweep_arcs)


@dataclass(frozen=True)
class ForceMove:
    """Choose a 1-square destination for Forced Movement (e.g. Shove)."""

    dest: Cell


ForcedMoveAnswer = ForceMove | Pass


@dataclass(frozen=True)
class ForcedMoveRequest:
    """A forced-movement trigger (Shove, Thunderwave, Shatterburst, Compel Step): pick one legal
    destination square, or Pass (when allowed)."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    target: str
    origin: Cell
    destinations: tuple[Cell, ...]
    ability: str = "shove"
    allow_pass: bool = True
    provokes_oa: bool = False  # Compel Step 5+: forced step provokes OAs

    @property
    def option_count(self) -> int:
        return len(self.destinations) + int(self.allow_pass)


@dataclass(frozen=True)
class SustainKeepRequest:
    """End-of-turn Step 1 (Packet 0.14.0): choose sustained spells to drop (returning held
    stamina directly to ready before recovery). Unchosen sustained spells stay active."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    sustained: tuple[SustainedView, ...]

    @property
    def option_count(self) -> int:
        return 1 << len(self.sustained)


@dataclass(frozen=True)
class SustainKeep:
    """IDs of sustained spells to drop at End of Turn Step 1 (empty = keep all)."""

    drop: tuple[str, ...] = ()


@dataclass(frozen=True)
class UnshakenRequest:
    """Reworked Unshaken (Fighter T3, Packet 0.14.0): when attack HP loss exceeds hold resilience,
    choose up to `budget` (Will) held stamina to preserve across active holds & sustained spells."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    budget: int
    holds: Mapping[str, int]
    reach_hold: int
    sustained: tuple[SustainedView, ...]

    @property
    def option_count(self) -> int:
        return 1 + len(self.holds) + int(self.reach_hold > 0) + len(self.sustained)


@dataclass(frozen=True)
class UnshakenKeep:
    """Held stamina preserved via Unshaken (total <= budget; sustained spells kept whole)."""

    holds: Mapping[str, int] = field(default_factory=dict)
    reach: int = 0
    sustains: tuple[str, ...] = ()


@dataclass(frozen=True)
class BlocksRequest:
    """After the roll: the defender sees the total and the critical dice, then blocks."""

    who: str
    observation: Observation
    context: tuple[str, ...]
    attacker: str
    damage: int
    crit_dice: int
    defense: int
    armor: int
    stamina: int
    prior_perfect: int
    affordable: int  # option counts (F11)
    nondominated: int
    ranged: bool = False  # against a ranged attack (prices perfect blocks: blocks.ranged_flat)
    cover: int = 0  # the cover bonus included in defense
    flat_perfect: bool = False  # perfect blocks don't escalate for this attack (legacy Monk core)
    limit: int | None = None  # a shot's aim limit: the most HP it can take before crits
    free_perfect: int = 0  # perfect blocks already paid by held stamina (0.12.0 Poised Guard)
    block_extra: int = 0  # extra stamina per paid block (0.13.0 Prone +1)
    defense_kind: str = "melee"  # "melee", "ranged", or "mental" (Packet 0.14.0)
    mental_thresholds: tuple[tuple[int, str], ...] = ()  # Mental spell thresholds (1, 3, 5)
    spell: str | None = None  # spell ID if defending against a spell

    @property
    def option_count(self) -> int:
        return self.affordable


class Agent(Protocol):
    def turn_command(self, request: TurnCommand) -> TurnAnswer: ...

    def commitment(self, request: Commitment) -> CommitAnswer: ...

    def blocks(self, request: BlocksRequest) -> Blocks: ...

    def off_turn_move(self, request: OffTurnMove) -> MoveAnswer: ...

    def avoid(self, request: AvoidOA) -> Avoid: ...

    def take_oa(self, request: TakeOA) -> OATake: ...

    def aim(self, request: AimRequest) -> AimAnswer: ...

    def dive(self, request: DiveRequest) -> MoveAnswer: ...

    def ability(self, request: AbilityRequest) -> "UseAbility | Pass": ...


@runtime_checkable
class Timed(Protocol):
    """An agent that times its answers (a person): the broker logs the seconds."""

    def take_seconds(self) -> float | None: ...


@dataclass(frozen=True)
class DecisionRecord:
    """One logged decision: the F11 measurement."""

    round: int
    who: str
    # turn_command, commitment, blocks, off_turn_move, avoid, take_oa, aim, dive, react_draw, ...
    kind: str
    option_count: int
    nondominated: int | None
    answer: str
    acted: bool  # differed from passing (attacked, committed steps, blocked)
    context: tuple[str, ...]
    seconds: float | None = None  # how long a human took to answer (human agents only)
