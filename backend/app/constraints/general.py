"""Pravila za ceo raspored: pauze, nastavni dani, dnevna granica, redosled predavanja i vežbi i doba dana.

Ne unose se po osobi. Svako ima najviše jedan primerak u semestru, koji važi za sve nastavnike
i grupe, a dok ga korisnik ne unese važi sa početnom težinom. Kazne su linearne. Pravilo sa
težinom 0 se broji i prikazuje, ali ne utiče na ocenu ni na generator.
"""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.constraints.catalog import (
    GROUP,
    TEACHER,
    ConstraintType,
    DayRule,
    Finding,
    InvalidConstraint,
    PairRule,
    PlacementRule,
)
from app.models import Semester
from app.scheduling.problem import ClassSpec, ConstraintSpec, Spot

WEIGHTS = range(0, 101)

TEACHER_GAPS = "teacher_gaps"
GROUP_GAPS = "group_gaps"
TEACHING_DAY = "teaching_day"
DAILY_LIMIT = "daily_limit"
LECTURE_FIRST = "lecture_first"
TIME_OF_DAY = "time_of_day"

# Vrste prekršaja. Nastavni dan i dnevna granica nose naziv svog tipa.
TEACHER_GAP = "teacher_gap"
GROUP_GAP = "group_gap"
EXERCISE_BEFORE_LECTURE = "exercise_before_lecture"
EARLY_SLOT = "early_slot"
LATE_SLOT = "late_slot"


class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True


class LimitParameters(Parameters):
    # Najviše slotova nastave u danu bez kazne.
    group_limit: int = Field(default=8, ge=1, le=24)
    teacher_limit: int = Field(default=6, ge=1, le=24)


class TimeOfDayParameters(Parameters):
    # Slotovi pre ovog rednog broja su rani. Nula znači da nijedan nije.
    early_until: int = Field(default=0, ge=0, le=24)
    # Slotovi od ovog rednog broja su kasni. Broj slotova u danu ili veći znači da nijedan nije.
    late_from: int = Field(default=9, ge=0, le=24)


def checker(model: type[Parameters]):
    def check(session: Session, semester: Semester, parameters: dict, weight: int, is_hard: bool) -> dict:
        try:
            data = model.model_validate(parameters)
        except ValidationError as error:
            raise InvalidConstraint("Parametri pravila nisu ispravni.") from error
        if is_hard:
            raise InvalidConstraint("Pravilo za ceo raspored je uvek meko.")
        if weight not in WEIGHTS:
            raise InvalidConstraint(f"Težina je od {WEIGHTS.start} do {WEIGHTS.stop - 1}.")
        return data.model_dump(mode="json")

    return check


def active(constraints: Sequence[ConstraintSpec]) -> ConstraintSpec | None:
    """Uključen primerak pravila, ako ga ima."""
    return next((constraint for constraint in constraints if constraint.parameters.get("enabled", True)), None)


def soft(constraint: ConstraintSpec, kind: str, units: int) -> Finding:
    return Finding(
        kind=kind,
        is_hard=False,
        slots=units,
        penalty=units * constraint.weight,
        constraint_id=constraint.id,
        priority=constraint.weight,
    )


def gap_slots(occupied: int) -> int:
    """Slobodni slotovi između prvog i poslednjeg zauzetog slota u danu."""
    if not occupied:
        return 0
    first = (occupied & -occupied).bit_length()
    return occupied.bit_length() - first + 1 - occupied.bit_count()


def gaps_rule(subject: str, kind: str):
    def build(constraints: Sequence[ConstraintSpec]) -> DayRule:
        constraint = active(constraints)

        def rule(of: str, occupied: int) -> list[Finding]:
            if constraint is None or of != subject:
                return []
            gaps = gap_slots(occupied)
            return [soft(constraint, kind, gaps)] if gaps else []

        return rule

    return build


def teaching_day_rule(constraints: Sequence[ConstraintSpec]) -> DayRule:
    constraint = active(constraints)

    def rule(of: str, occupied: int) -> list[Finding]:
        return [soft(constraint, TEACHING_DAY, 1)] if constraint is not None and occupied else []

    return rule


def daily_limit_rule(constraints: Sequence[ConstraintSpec]) -> DayRule:
    constraint = active(constraints)
    limits = {} if constraint is None else LimitParameters.model_validate(dict(constraint.parameters))

    def rule(of: str, occupied: int) -> list[Finding]:
        if constraint is None:
            return []
        limit = limits.teacher_limit if of == TEACHER else limits.group_limit
        over = occupied.bit_count() - limit
        return [soft(constraint, DAILY_LIMIT, over)] if over > 0 else []

    return rule


def lecture_first_rule(constraints: Sequence[ConstraintSpec]) -> PairRule:
    constraint = active(constraints)

    def rule(lectures: Sequence[int], exercises: Sequence[int]) -> list[Finding]:
        """Krši ga par u kom neke vežbe počinju pre prvog predavanja u nedelji."""
        if constraint is None or not lectures or not exercises or min(exercises) >= min(lectures):
            return []
        return [soft(constraint, EXERCISE_BEFORE_LECTURE, 1)]

    return rule

def time_of_day_rule(constraints: Sequence[ConstraintSpec]) -> PlacementRule:
    """Svaki slot časa u ranom ili kasnom delu dana košta težinu pravila."""
    constraint = active(constraints)
    limits = None if constraint is None else TimeOfDayParameters.model_validate(dict(constraint.parameters))

    def rule(cls: ClassSpec, spot: Spot) -> list[Finding]:
        if constraint is None:
            return []
        end = spot.start_slot + cls.duration
        early = max(0, min(end, limits.early_until) - spot.start_slot)
        late = max(0, end - max(spot.start_slot, limits.late_from))
        found = [(EARLY_SLOT, early), (LATE_SLOT, late)]
        return [soft(constraint, kind, slots) for kind, slots in found if slots]

    return rule


TYPES = (
    ConstraintType(
        name=TEACHER_GAPS,
        label="Pauze nastavnika",
        check=checker(Parameters),
        reasons={TEACHER_GAP: "Nastavnik ima pauzu između časova."},
        day_rule=gaps_rule(TEACHER, TEACHER_GAP),
        default_weight=4,
        default_parameters=Parameters().model_dump(),
    ),
    ConstraintType(
        name=GROUP_GAPS,
        label="Pauze grupe",
        check=checker(Parameters),
        reasons={GROUP_GAP: "Grupa ima pauzu između časova."},
        day_rule=gaps_rule(GROUP, GROUP_GAP),
        default_weight=3,
        default_parameters=Parameters().model_dump(),
    ),
    ConstraintType(
        name=TEACHING_DAY,
        label="Nastavni dan",
        check=checker(Parameters),
        reasons={TEACHING_DAY: "Dan sa nastavom."},
        day_rule=teaching_day_rule,
        default_weight=6,
        default_parameters=Parameters().model_dump(),
    ),
    ConstraintType(
        name=DAILY_LIMIT,
        label="Dnevna granica",
        check=checker(LimitParameters),
        reasons={DAILY_LIMIT: "Nastave u danu ima više od dnevne granice."},
        day_rule=daily_limit_rule,
        default_weight=2,
        default_parameters=LimitParameters().model_dump(),
    ),
    ConstraintType(
        name=LECTURE_FIRST,
        label="Predavanje pre vežbi",
        check=checker(Parameters),
        reasons={EXERCISE_BEFORE_LECTURE: "Vežbe su u nedelji pre predavanja iz istog predmeta."},
        pair_rule=lecture_first_rule,
        default_weight=1,
        default_parameters=Parameters().model_dump(),
    ),
    ConstraintType(
        name=TIME_OF_DAY,
        label="Doba dana",
        check=checker(TimeOfDayParameters),
        reasons={EARLY_SLOT: "Čas je u ranom terminu.", LATE_SLOT: "Čas je u kasnom terminu."},
        placement_rule=time_of_day_rule,
        # Za sada se samo broji: nije odlučeno da li raspored treba da teži jutru ili večeri.
        default_weight=0,
        default_parameters=TimeOfDayParameters().model_dump(),
    ),
)
