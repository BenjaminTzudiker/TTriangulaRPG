"""An agent that answers from lists given in advance, one list per kind of decision. For
golden tests and worked examples: the fight goes exactly as written, or the broker refuses
an answer and says why.

When a list runs out the agent answers with the do-nothing choice: end the turn, block
nothing, pass, pay no one, decline the OA, aim 0, stay put. A commitment takes the next entry
of `commit`; an aim request the next entry of `aims`.
"""

from dataclasses import dataclass, field

from stamina_engine.agents.decisions import (
    AbilityRequest,
    AimAnswer,
    AimRequest,
    Avoid,
    AvoidOA,
    BlocksRequest,
    CommitAnswer,
    Commitment,
    DiveRequest,
    Draw,
    EndTurn,
    ForcedMoveAnswer,
    ForcedMoveRequest,
    ForceMove,
    HoldRequest,
    Holds,
    MoveAnswer,
    OATake,
    OffTurnMove,
    Pass,
    ReactDrawRequest,
    SustainKeep,
    SustainKeepRequest,
    TakeOA,
    TurnAnswer,
    TurnCommand,
    UnshakenKeep,
    UnshakenRequest,
    UseAbility,
)
from stamina_engine.rules.exchange import Blocks

cites = ("Packet: Commitment", "Packet: Blocking", "Packet: Making Opportunity Attacks")


@dataclass
class Listed:
    turns: list[TurnAnswer] = field(default_factory=list)
    commit: list[CommitAnswer] = field(default_factory=list)
    block_answers: list[Blocks] = field(default_factory=list)
    off_turn: list[MoveAnswer] = field(default_factory=list)
    avoids: list[Avoid] = field(default_factory=list)
    oas: list[OATake] = field(default_factory=list)
    aims: list[AimAnswer] = field(default_factory=list)
    dives: list[MoveAnswer] = field(default_factory=list)
    react_draws: list[Draw | Pass] = field(default_factory=list)
    uses: list[UseAbility | Pass] = field(default_factory=list)  # ability windows
    hold_answers: list[Holds] = field(default_factory=list)
    force_moves: list[ForcedMoveAnswer] = field(default_factory=list)
    sustain_keeps: list[SustainKeep] = field(default_factory=list)
    unshaken_keeps: list[UnshakenKeep] = field(default_factory=list)
    seen: list[str] = field(default_factory=list)  # each request's context, for tests
    requests: list[object] = field(default_factory=list)  # every request, for tests

    def turn_command(self, request: TurnCommand) -> TurnAnswer:
        self.requests.append(request)
        self.seen.append(" > ".join(request.context))
        return self.turns.pop(0) if self.turns else EndTurn()

    def commitment(self, request: Commitment) -> CommitAnswer:
        self.requests.append(request)
        return self.commit.pop(0) if self.commit else 0

    def blocks(self, request: BlocksRequest) -> Blocks:
        self.requests.append(request)
        return self.block_answers.pop(0) if self.block_answers else Blocks()

    def off_turn_move(self, request: OffTurnMove) -> MoveAnswer:
        self.requests.append(request)
        self.seen.append(" > ".join(request.context))
        return self.off_turn.pop(0) if self.off_turn else Pass()

    def avoid(self, request: AvoidOA) -> Avoid:
        self.requests.append(request)
        self.seen.append(" > ".join(request.context))
        return self.avoids.pop(0) if self.avoids else Avoid()

    def take_oa(self, request: TakeOA) -> OATake:
        self.requests.append(request)
        self.seen.append(" > ".join(request.context))
        return self.oas.pop(0) if self.oas else OATake()

    def aim(self, request: AimRequest) -> AimAnswer:
        self.requests.append(request)
        return self.aims.pop(0) if self.aims else 0

    def dive(self, request: DiveRequest) -> MoveAnswer:
        self.requests.append(request)
        self.seen.append(" > ".join(request.context))
        return self.dives.pop(0) if self.dives else Pass()

    def react_draw(self, request: ReactDrawRequest) -> Draw | Pass:
        self.requests.append(request)
        self.seen.append(" > ".join(request.context))
        return self.react_draws.pop(0) if self.react_draws else Pass()

    def ability(self, request: AbilityRequest) -> UseAbility | Pass:
        self.requests.append(request)
        return self.uses.pop(0) if self.uses else Pass()

    def holds(self, request: HoldRequest) -> Holds:
        self.requests.append(request)
        self.seen.append(" > ".join(request.context))
        return self.hold_answers.pop(0) if self.hold_answers else Holds()

    def forced_move(self, request: ForcedMoveRequest) -> ForcedMoveAnswer:
        self.requests.append(request)
        self.seen.append(" > ".join(request.context))
        if self.force_moves:
            return self.force_moves.pop(0)
        if not request.allow_pass and request.destinations:
            return ForceMove(request.destinations[0])
        return Pass()

    def sustain_keep(self, request: SustainKeepRequest) -> SustainKeep:
        self.requests.append(request)
        self.seen.append(" > ".join(request.context))
        return self.sustain_keeps.pop(0) if self.sustain_keeps else SustainKeep()

    def unshaken(self, request: UnshakenRequest) -> UnshakenKeep:
        self.requests.append(request)
        self.seen.append(" > ".join(request.context))
        if self.unshaken_keeps:
            return self.unshaken_keeps.pop(0)
        return UnshakenKeep()
