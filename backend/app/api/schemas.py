"""Oblik podataka koje API vraća i prima."""

import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.constraints.time_window import DEFAULT_PRIORITY, NOTE_LENGTH, Cell
from app.models import ClassType, GenerationStatus, ScheduleOrigin, ScheduleStatus, TeacherTitle, Term


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TeacherOut(ApiModel):
    id: int
    first_name: str
    last_name: str
    email: str | None
    title: TeacherTitle


class TeacherRef(ApiModel):
    id: int
    first_name: str
    last_name: str


class StudyProgramOut(ApiModel):
    id: int
    code: str
    name: str | None


class CourseOut(ApiModel):
    id: int
    name: str
    study_semester: int
    lecture_hours: int
    exercise_hours: int
    practicum_hours: int | None
    mandatory: bool | None
    lecture_sessions: int
    exercise_sessions: int
    study_programs: list[StudyProgramOut]


class CourseRef(ApiModel):
    id: int
    name: str
    study_semester: int
    study_programs: list[StudyProgramOut]


class RoomOut(ApiModel):
    id: int
    name: str
    capacity: int | None
    room_type: str | None
    equipment: list[str]


class SemesterOut(ApiModel):
    id: int
    academic_year: str
    term: Term
    # Prvi i poslednji dan nastave. Prazno dok semestar nije pokrenut.
    start_date: datetime.date | None
    end_date: datetime.date | None


class ChangeLogOut(ApiModel):
    """Jedan zapis evidencije izmena."""

    id: int
    at: datetime.datetime
    # Ime korisnika. Prazno za izmene iz komandne linije i one pre uvođenja prijave.
    user: str | None
    entity: str
    action: str
    subject: str | None
    academic_year: str | None
    term: Term | None
    details: dict


class SemesterStart(BaseModel):
    """Prvi i poslednji dan nastave semestra koji se pokreće."""

    start_date: datetime.date
    end_date: datetime.date


class StudentGroupRef(ApiModel):
    id: int
    name: str


class StudentGroupOut(ApiModel):
    id: int
    semester_id: int
    name: str
    study_program: StudyProgramOut | None
    study_year: int | None
    size: int | None


class ClassSessionOut(ApiModel):
    id: int
    ordinal: int
    duration_slots: int
    teacher: TeacherRef
    student_groups: list[StudentGroupRef]


class RoomRef(ApiModel):
    id: int
    name: str


class PlacementGroup(ApiModel):
    """Grupa na času, sa programom i godinom po kojima se čas boji."""

    id: int
    name: str
    study_program: StudyProgramOut | None
    study_year: int | None


class PlacementOut(ApiModel):
    """Smeštaj sa svim što mreža rasporeda prikazuje za jedan čas."""

    id: int
    class_session_id: int
    # Za nadoknadu: izmena termina i datum otkazanog termina. Prazno za redovan termin.
    change_id: int | None = None
    original_date: datetime.date | None = None
    day: int
    start_slot: int
    duration_slots: int
    # Datum termina u izabranoj nedelji. Prazno u tipskoj nedelji.
    date: datetime.date | None = None
    class_type: ClassType
    # Program i semestar predmeta određuju boju časa samo ponovaca.
    course: CourseRef
    teacher: TeacherRef
    room: RoomRef
    student_groups: list[PlacementGroup]
    # Zaključan smeštaj ostaje gde jeste: generator ga ne pomera, a ručno pomeranje traži otključavanje.
    locked: bool = False


class UnplacedOut(ApiModel):
    """Čas semestra koji u verziji nema smeštaj."""

    class_session_id: int
    duration_slots: int
    class_type: ClassType
    course: CourseRef
    teacher: TeacherRef
    student_groups: list[PlacementGroup]
    # Tip učionice koji čas traži. Učionice tog tipa se nude prve.
    required_room_type: str | None
    # Šta je sprečilo generator da ga smesti. Prazno kad verziju nije napravio generator.
    reason: str | None


class PlacementCreate(BaseModel):
    """Smeštaj časa koji u verziji još nije raspoređen."""

    model_config = ConfigDict(extra="forbid")

    class_session_id: int
    day: Annotated[int, Field(ge=0, le=6)]
    start_slot: Annotated[int, Field(ge=0)]
    room_id: int


class PlacementLock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locked: bool


class PlacementMove(BaseModel):
    """Novi termin časa i, po želji, nova učionica. Da li je dan radni i da li čas staje u dan, proverava se uz semestar."""

    day: Annotated[int, Field(ge=0, le=6)]
    start_slot: Annotated[int, Field(ge=0)]
    # Bez učionice čas ostaje u svojoj.
    room_id: int | None = None


class ScheduleVersionOut(ApiModel):
    id: int
    name: str
    status: ScheduleStatus


class ScheduleVersionRow(ScheduleVersionOut):
    """Verzija u spisku verzija semestra."""

    origin: ScheduleOrigin
    created_at: datetime.datetime
    # Broj raspoređenih časova.
    placements: int


class EventOut(ApiModel):
    """Događaj: jednokratno zauzeće učionice na određeni datum."""

    id: int
    title: str
    date: datetime.date
    # Dan u nedelji, 0 je ponedeljak. Izveden iz datuma.
    day: int
    start_slot: int
    duration_slots: int
    room: RoomRef


# Stanje izmene termina: čeka nadoknadu, nadoknada je zakazana, nadoknada je prošla, ili je neće biti.
ChangeStatus = Literal["pending", "scheduled", "made_up", "no_makeup"]


class OccurrenceChangeOut(ApiModel):
    """Izmena termina: otkazan termin časa, kakav je bio u svojoj nedelji."""

    id: int
    reason: str | None
    # Otkazan termin: čas sa prvobitnim datumom, slotom i učionicom.
    original: PlacementOut
    # Nadoknada, ili prazno dok nije zakazana.
    makeup: PlacementOut | None = None
    no_makeup: bool = False
    status: ChangeStatus


class WeekDayOut(ApiModel):
    """Jedan radni dan izabrane nedelje."""

    day: int
    date: datetime.date
    # Dan pre prvog ili posle poslednjeg dana nastave nije u semestru.
    in_semester: bool
    # Naziv neradnog perioda u kom je dan, ili prazno. Tog dana nema redovnih časova.
    non_teaching: str | None


class WeekOut(ApiModel):
    """Izabrana nedelja: ponedeljak kojim počinje i datumi radnih dana."""

    start: datetime.date
    days: list[WeekDayOut]


class PlacementChangeOut(ApiModel):
    """Trajno pomeranje: od nedelje `week_start` čas je u danu, slotu i učionici iz `placement`."""

    id: int
    week_start: datetime.date
    # Čas na novom mestu, sa datumom u prvoj nedelji u kojoj pomeranje važi.
    placement: PlacementOut


class PlacementChangeCreate(BaseModel):
    class_session_id: int
    # Bilo koji dan nedelje od koje pomeranje važi.
    date: datetime.date
    day: Annotated[int, Field(ge=0, le=6)]
    start_slot: Annotated[int, Field(ge=0)]
    room_id: int


class ScheduleOut(ApiModel):
    """Verzija rasporeda semestra i mreža termina u kojoj se prikazuje. Bez izbora je to konačna verzija.

    Bez nedelje je to tipska nedelja. Uz nedelju su to termini koji se te nedelje održavaju.
    """

    days: list[int]
    first_slot_start: datetime.time
    slots_per_day: int
    slot_minutes: int
    version: ScheduleVersionOut | None
    week: WeekOut | None = None
    placements: list[PlacementOut]
    # Časovi semestra koji u ovoj verziji nemaju smeštaj. Samo u tipskoj nedelji.
    unplaced: list[UnplacedOut] = []
    # Događaji izabrane nedelje. U tipskoj nedelji ih nema.
    events: list[EventOut] = []
    # Otkazani termini semestra koji još nemaju nadoknadu, iz svih nedelja.
    pending: list[OccurrenceChangeOut] = []
    # Trajna pomeranja semestra.
    permanent: list[PlacementChangeOut] = []


class AllocationOut(ApiModel):
    id: int
    class_type: ClassType
    session_count: int
    teacher: TeacherRef
    course: CourseRef
    class_sessions: list[ClassSessionOut]


# Unos. Za svaki entitet postoje dva oblika: Create za POST i Update za PATCH.
# U Update obliku nijedno polje nije obavezno, a menjaju se samo poslata polja.
# Polje koje ne sme biti prazno tamo ima tip bez None i podrazumevanu vrednost None:
# izostavljeno polje se preskače, a poslat null se odbija.


def blank_to_none(value):
    return None if isinstance(value, str) and not value.strip() else value


def text(max_length: int):
    """Obavezan tekst. Razmaci na krajevima se uklanjaju."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


def optional_text(max_length: int, pattern: str | None = None):
    """Tekst koji sme da izostane. Prazan tekst se čuva kao prazna vrednost."""
    constraints = StringConstraints(strip_whitespace=True, max_length=max_length, pattern=pattern)
    return Annotated[Annotated[str, constraints] | None, BeforeValidator(blank_to_none)]


Email = optional_text(255, pattern=r"^[^@\s]+@[^@\s]+$")
Count = Annotated[int, Field(ge=0)]
Positive = Annotated[int, Field(ge=1)]
StudySemester = Annotated[int, Field(ge=1, le=8)]
StudyYear = Annotated[int, Field(ge=1, le=4)]


class TeacherCreate(BaseModel):
    first_name: text(100)
    last_name: text(100)
    email: Email = None
    title: TeacherTitle


class TeacherUpdate(BaseModel):
    first_name: text(100) = None
    last_name: text(100) = None
    email: Email = None
    title: TeacherTitle = None


class StudyProgramCreate(BaseModel):
    code: text(20)
    name: optional_text(255) = None


class StudyProgramUpdate(BaseModel):
    code: text(20) = None
    name: optional_text(255) = None


class RoomFields(BaseModel):
    capacity: Positive | None = None
    room_type: optional_text(50) = None

    @field_validator("equipment", check_fields=False)
    @classmethod
    def clean_equipment(cls, equipment: list[str]) -> list[str]:
        """Bez razmaka na krajevima, praznih stavki i ponavljanja."""
        return list(dict.fromkeys(item.strip() for item in equipment if item.strip()))


class RoomCreate(RoomFields):
    name: text(100)
    equipment: list[str] = []


class RoomUpdate(RoomFields):
    name: text(100) = None
    equipment: list[str] = None


class CourseCreate(BaseModel):
    name: text(255)
    study_semester: StudySemester
    lecture_hours: Count = 0
    exercise_hours: Count = 0
    practicum_hours: Count | None = None
    mandatory: bool
    lecture_sessions: Count = 0
    exercise_sessions: Count = 0
    study_program_ids: list[int] = []


class CourseUpdate(BaseModel):
    name: text(255) = None
    study_semester: StudySemester = None
    lecture_hours: Count = None
    exercise_hours: Count = None
    practicum_hours: Count | None = None
    mandatory: bool = None
    lecture_sessions: Count = None
    exercise_sessions: Count = None
    study_program_ids: list[int] = None


class StudentGroupCreate(BaseModel):
    name: text(300)
    study_program_id: int | None = None
    study_year: StudyYear | None = None
    size: Positive | None = None


class StudentGroupUpdate(BaseModel):
    name: text(300) = None
    study_program_id: int | None = None
    study_year: StudyYear | None = None
    size: Positive | None = None


class NonTeachingPeriodOut(ApiModel):
    id: int
    semester_id: int
    from_date: datetime.date
    to_date: datetime.date
    label: str


class NonTeachingPeriodCreate(BaseModel):
    from_date: datetime.date
    to_date: datetime.date
    label: text(255)


class NonTeachingPeriodUpdate(BaseModel):
    from_date: datetime.date = None
    to_date: datetime.date = None
    label: text(255) = None


class EventCreate(BaseModel):
    """Da li je datum u semestru i da li događaj staje u dan, proverava se uz semestar."""

    title: text(255)
    date: datetime.date
    start_slot: Annotated[int, Field(ge=0)]
    duration_slots: Positive
    room_id: int


class EventUpdate(BaseModel):
    title: text(255) = None
    date: datetime.date = None
    start_slot: Annotated[int, Field(ge=0)] = None
    duration_slots: Positive = None
    room_id: int = None


class OccurrenceChangeUpdate(BaseModel):
    no_makeup: bool


class Makeup(BaseModel):
    """Kada i gde se otkazan termin nadoknađuje. Trajanje, nastavnik i grupe su od časa."""

    date: datetime.date
    start_slot: Annotated[int, Field(ge=0)]
    room_id: int


class OccurrenceCancel(BaseModel):
    """Termin koji se otkazuje: čas i datum na koji se održava."""

    class_session_id: int
    date: datetime.date
    reason: optional_text(255) = None
    # Pomeranje termina u jednom koraku: otkazivanje sa nadoknadom.
    makeup: Makeup | None = None


class ConstraintOut(ApiModel):
    id: int
    semester_id: int
    type: str
    parameters: dict
    # Kod mekog ograničenja prioritet 1 do 5. Kod tvrdog nema značenje.
    weight: int
    is_hard: bool


class RuleOut(BaseModel):
    """Pravilo za ceo raspored, kakvo važi u semestru."""

    type: str
    label: str
    enabled: bool
    weight: int
    default_weight: int
    # Ostali parametri pravila, na primer dnevne granice.
    parameters: dict[str, int]


class RuleIn(BaseModel):
    enabled: bool
    # Sa težinom 0 se pravilo broji, ali ne utiče na ocenu.
    weight: int = Field(ge=0, le=100)
    parameters: dict[str, int] = Field(default_factory=dict, max_length=10)


# Mreža nema više ćelija od ovoga ni sa sedam dana i slotovima od pola sata.
Cells = Annotated[list[Cell], Field(max_length=1000)]
Priority = Annotated[int, Field(ge=1, le=5)]


class AvailabilityOut(BaseModel):
    """Dostupnost nastavnika u semestru: ćelije `[dan, slot]` po stanju. Ostale ćelije su slobodne."""

    teacher_id: int
    # Netačno dok za nastavnika ništa nije uneto.
    entered: bool
    unavailable: list[Cell]  # ne može
    avoid: list[Cell]  # radije ne
    prefer: list[Cell]  # želi
    avoid_priority: int
    prefer_priority: int
    # Izvorni odgovor nastavnika, slobodan tekst.
    note: str
    # Nastavnik je obrađen i nema ograničenja, za razliku od nastavnika koji još nije unet.
    no_restrictions: bool
    # Unos je preuzet iz drugog semestra i još nije potvrđen. Čuvanje mreže ga potvrđuje.
    unconfirmed: bool


class AvailabilityIn(BaseModel):
    unavailable: Cells = []
    avoid: Cells = []
    prefer: Cells = []
    avoid_priority: Priority = DEFAULT_PRIORITY
    prefer_priority: Priority = DEFAULT_PRIORITY
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=NOTE_LENGTH)] = ""
    no_restrictions: bool = False

    @model_validator(mode="after")
    def one_state_per_cell(self):
        cells = self.unavailable + self.avoid + self.prefer
        if len(set(cells)) != len(cells):
            raise ValueError("Ćelija može da ima samo jedno stanje.")
        if self.no_restrictions and cells:
            raise ValueError("Nastavnik bez ograničenja nema označene ćelije.")
        return self


class AvailabilityClass(BaseModel):
    """Čas nastavnika u semestru, za prikaz opterećenja uz mrežu."""

    id: int
    course: str
    class_type: ClassType
    duration_slots: int


class AvailabilityFinding(BaseModel):
    level: Literal["error", "warning"]
    message: str


class TeacherAvailabilityOut(BaseModel):
    teacher: TeacherRef
    # Zbir trajanja časova nastavnika, u slotovima.
    load_slots: int
    classes: list[AvailabilityClass]
    availability: AvailabilityOut
    # Nalazi provere izvodljivosti, greške pre upozorenja.
    findings: list[AvailabilityFinding]


class AvailabilityOverviewOut(BaseModel):
    """Mreža termina semestra i dostupnost svakog nastavnika koji u njemu ima čas."""

    days: list[int]
    first_slot_start: datetime.time
    slots_per_day: int
    slot_minutes: int
    teachers: list[TeacherAvailabilityOut]


class ViolationOut(ApiModel):
    # Primerak iz kataloga. Osnovna pravila, na primer preklapanje, ga nemaju.
    constraint_id: int | None
    # Pravilo nad smeštajem navodi čas i nastavnika, pravilo nad danom nastavnika ili grupu i dan,
    # a pravilo nad parom grupu i predmet.
    placement_id: int | None
    class_session_id: int | None
    teacher_id: int | None
    group_id: int | None
    day: int | None
    course_id: int | None
    # Šta je prekršeno: vrsta prozora (unavailable, avoid, prefer) ili osnovno pravilo
    # (teacher_overlap, group_overlap, room_overlap, capacity, room_type, equipment, outside_grid)
    # ili pravilo za ceo raspored (teacher_gap, group_gap, teaching_day, daily_limit, exercise_before_lecture).
    kind: str
    # Razlog, za korisnika.
    reason: str
    is_hard: bool
    # Prioritet mekog ograničenja. Tvrdo ga nema.
    priority: int | None
    # Koliko slotova časa krši ograničenje.
    slots: int
    penalty: int


class TeacherScoreOut(BaseModel):
    teacher_id: int
    score: int
    hard_violations: int


class RuleScoreOut(ApiModel):
    """Zbir prekršaja jedne vrste."""

    kind: str
    is_hard: bool
    # Koliko puta je pravilo prekršeno.
    violations: int
    # Koliko jedinica pravilo broji: slotova, dana ili parova grupe i predmeta.
    units: int
    penalty: int


class EvaluationOut(BaseModel):
    """Ocena verzije rasporeda. Manja je bolja, a tvrdi prekršaji se broje posebno."""

    score: int
    hard_violations: int
    # Ocena po vrsti prekršaja: prvo tvrdi, pa meki od najveće kazne. Vrste bez prekršaja nisu navedene.
    rules: list[RuleScoreOut]
    violations: list[ViolationOut]
    # Samo nastavnici koji imaju bar jedan prekršaj.
    teachers: list[TeacherScoreOut]


class AvailabilityCopy(BaseModel):
    from_semester_id: int
    # Bez nastavnika se preuzima za sve koji još nisu uneti. Sa nastavnikom se njegov unos zamenjuje.
    teacher_id: int | None = None


class AvailabilityCopyOut(BaseModel):
    copied: int
    # Nastavnici koji su već uneti, pa nisu dirani.
    skipped: int


class GenerationRunIn(BaseModel):
    """Zahtev za generisanje. Sve je neobavezno."""

    model_config = ConfigDict(extra="forbid")

    # Posle ovoliko sekundi ishod je najbolji ispravan raspored koji je generator našao.
    time_limit_seconds: int = Field(default=60, ge=10, le=600)
    # Bez semena ga bira server.
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    # Najveći broj koraka pretrage. Uz njega isti ulaz i isto seme daju isti raspored.
    max_steps: int | None = Field(default=None, ge=1, le=100_000_000)
    # Verzija čiji zaključani smeštaji ostaju na mestu. Bez nje se raspoređuju svi časovi.
    base_version_id: int | None = None
    # „Ispočetka” raspoređuje nezaključane časove iznova, a „doradi” kreće od smeštaja polazne verzije.
    mode: Literal["scratch", "improve"] = "scratch"

    @model_validator(mode="after")
    def improve_needs_a_base_version(self):
        if self.mode == "improve" and self.base_version_id is None:
            raise ValueError("Režim „doradi” traži polaznu verziju.")
        return self


class GenerationRunOut(ApiModel):
    id: int
    semester_id: int
    status: GenerationStatus
    # Vremensko ograničenje, seme, najveći broj koraka, režim i polazna verzija sa nazivom u trenutku zahteva.
    settings: dict
    error_message: str | None
    # Ishod završenog pokretanja: potpun ili delimičan, neraspoređeni časovi i ocena pri upisu.
    result: dict | None
    created_at: datetime.datetime
    started_at: datetime.datetime | None
    finished_at: datetime.datetime | None
    # Verzija koju je pokretanje napravilo. Nema je ni kad je kasnije obrisana.
    schedule_version: ScheduleVersionOut | None


class GenerationRunsOut(BaseModel):
    # Vreme servera, da proteklo vreme ne zavisi od sata korisnika.
    now: datetime.datetime
    runs: list[GenerationRunOut]


class ScheduleVersionPatch(BaseModel):
    """Izmena verzije: novi naziv, novo stanje ili oba. Šalje se samo ono što se menja."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)] | None = None
    status: ScheduleStatus | None = None


class ScheduleVersionCopy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Bez naziva kopija nosi naziv izvorne verzije sa dodatkom „(kopija)”.
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)] | None = None
