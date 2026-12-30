export type TeacherTitle = "teacher" | "assistant";
export type Term = "winter" | "summer";
export type ClassType = "lecture" | "exercise";

export type Teacher = {
  id: number;
  first_name: string;
  last_name: string;
  email: string | null;
  title: TeacherTitle;
};

export type TeacherRef = Pick<Teacher, "id" | "first_name" | "last_name">;

export type StudyProgram = { id: number; code: string; name: string | null };

export type Course = {
  id: number;
  name: string;
  study_semester: number;
  lecture_hours: number;
  exercise_hours: number;
  practicum_hours: number | null;
  /** Prazno kad izvor podataka ne kaže da li je predmet obavezan. */
  mandatory: boolean | null;
  lecture_sessions: number;
  exercise_sessions: number;
  study_programs: StudyProgram[];
};

export type TeacherInput = Omit<Teacher, "id">;
export type StudyProgramInput = Omit<StudyProgram, "id">;
export type CourseInput = Omit<Course, "id" | "study_programs"> & { study_program_ids: number[] };

export type Room = {
  id: number;
  name: string;
  capacity: number | null;
  room_type: string | null;
  equipment: string[];
};
export type RoomInput = Omit<Room, "id">;

export type StudentGroup = {
  id: number;
  semester_id: number;
  name: string;
  study_program: StudyProgram | null;
  study_year: number | null;
  size: number | null;
};
export type StudentGroupInput = {
  name: string;
  study_program_id: number | null;
  study_year: number | null;
  size: number | null;
};

export type CourseRef = Pick<Course, "id" | "name" | "study_semester" | "study_programs">;

export type Semester = {
  id: number;
  academic_year: string;
  term: Term;
  /** Prvi i poslednji dan nastave, na primer "2026-10-05". Prazno dok semestar nije pokrenut. */
  start_date: string | null;
  end_date: string | null;
};

export type ClassSession = {
  id: number;
  ordinal: number;
  duration_slots: number;
  teacher: TeacherRef;
  student_groups: { id: number; name: string }[];
};

export type Allocation = {
  id: number;
  class_type: ClassType;
  session_count: number;
  teacher: TeacherRef;
  course: CourseRef;
  class_sessions: ClassSession[];
};

/** Grupa na času. Ponovci nemaju ni program ni godinu. */
export type PlacementGroup = Pick<StudentGroup, "id" | "name" | "study_program" | "study_year">;

export type Placement = {
  /** Nadoknada nema svoj smeštaj, pa nosi negativan id izmene termina. */
  id: number;
  class_session_id: number;
  /** Za nadoknadu: izmena termina i datum otkazanog termina. Prazno za redovan termin. */
  change_id: number | null;
  original_date: string | null;
  /** 0 je ponedeljak. */
  day: number;
  /** 0 je prvi slot u danu. */
  start_slot: number;
  duration_slots: number;
  /** Datum termina u izabranoj nedelji. Prazno u tipskoj nedelji. */
  date: string | null;
  class_type: ClassType;
  course: CourseRef;
  teacher: TeacherRef;
  room: { id: number; name: string };
  student_groups: PlacementGroup[];
  /** Zaključan smeštaj ostaje gde jeste: generator ga ne pomera, a ručno pomeranje traži otključavanje. */
  locked: boolean;
};

/**
 * Radni dan izabrane nedelje. Dan pre prvog ili posle poslednjeg dana nastave nije u semestru.
 * `non_teaching` je naziv neradnog perioda u kom je dan, i tada nema redovnih časova.
 */
export type WeekDay = { day: number; date: string; in_semester: boolean; non_teaching: string | null };

/** Neradni period semestra: opseg datuma u kom se tipska nedelja ne izvodi. */
export type NonTeachingPeriod = { id: number; semester_id: number; from_date: string; to_date: string; label: string };
export type NonTeachingPeriodInput = Omit<NonTeachingPeriod, "id" | "semester_id">;

/** Izmena termina: otkazan termin časa, sa prvobitnim datumom, slotom i učionicom. */
/** Čeka nadoknadu, nadoknada je zakazana, nadoknada je prošla, ili je neće biti. */
export type ChangeStatus = "pending" | "scheduled" | "made_up" | "no_makeup";

export type OccurrenceChange = {
  id: number;
  reason: string | null;
  original: Placement;
  makeup: Placement | null;
  no_makeup: boolean;
  status: ChangeStatus;
};

/** Trajno pomeranje: od nedelje `week_start` čas je tamo gde ga `placement` prikazuje, sa datumom u toj nedelji. */
export type PlacementChange = { id: number; week_start: string; placement: Placement };

export type PlacementChangeInput = {
  class_session_id: number;
  /** Bilo koji dan nedelje od koje pomeranje važi. */
  date: string;
  day: number;
  start_slot: number;
  room_id: number;
};

/** Kada i gde se otkazan termin nadoknađuje. */
export type Makeup = { date: string; start_slot: number; room_id: number };

/** Događaj: jednokratno zauzeće učionice na određeni datum. Ne zauzima nastavnike ni grupe. */
export type Event = {
  id: number;
  title: string;
  date: string;
  /** Dan u nedelji, 0 je ponedeljak. */
  day: number;
  start_slot: number;
  duration_slots: number;
  room: { id: number; name: string };
};
export type EventInput = Pick<Event, "title" | "date" | "start_slot" | "duration_slots"> & { room_id: number };

/** Verzija u spisku verzija semestra. */
export type ScheduleVersion = {
  id: number;
  name: string;
  status: "draft" | "final";
  origin: "generated" | "manual" | "copy";
  created_at: string;
  /** Broj raspoređenih časova. */
  placements: number;
};

/**
 * Verzija rasporeda semestra i mreža termina u kojoj se prikazuje. Bez izbora je to konačna verzija.
 * Bez nedelje je to tipska nedelja, a uz nedelju termini koji se te nedelje održavaju.
 */
/** Čas semestra koji u verziji nema smeštaj. */
export type Unplaced = {
  class_session_id: number;
  duration_slots: number;
  class_type: ClassType;
  course: CourseRef;
  teacher: TeacherRef;
  student_groups: PlacementGroup[];
  /** Tip učionice koji čas traži. Učionice tog tipa se nude prve. */
  required_room_type: string | null;
  /** Šta je sprečilo generator da ga smesti. Prazno kad verziju nije napravio generator. */
  reason: string | null;
};

export type Schedule = {
  days: number[];
  /** Na primer "09:15:00". */
  first_slot_start: string;
  slots_per_day: number;
  slot_minutes: number;
  version: { id: number; name: string; status: "draft" | "final" } | null;
  /** Izabrana nedelja: ponedeljak kojim počinje i datumi radnih dana. */
  week: { start: string; days: WeekDay[] } | null;
  placements: Placement[];
  /** Časovi semestra koji u ovoj verziji nemaju smeštaj. Samo u tipskoj nedelji. */
  unplaced: Unplaced[];
  /** Događaji izabrane nedelje. U tipskoj nedelji ih nema. */
  events: Event[];
  /** Otkazani termini semestra koji još nemaju nadoknadu, iz svih nedelja. */
  pending: OccurrenceChange[];
  /** Trajna pomeranja semestra. */
  permanent: PlacementChange[];
};

/** Ćelija mreže termina: dan (0 je ponedeljak) i slot (0 je prvi u danu). */
export type Cell = [day: number, slot: number];

/** Dostupnost nastavnika u semestru. Ćelije koje nisu navedene su slobodne. */
export type Availability = {
  teacher_id: number;
  /** Netačno dok za nastavnika ništa nije uneto. */
  entered: boolean;
  unavailable: Cell[];
  avoid: Cell[];
  prefer: Cell[];
  /** Prioriteti 1 do 5, jedan za sve ćelije „radije ne” i jedan za sve „želi”. */
  avoid_priority: number;
  prefer_priority: number;
  /** Izvorni odgovor nastavnika. */
  note: string;
  no_restrictions: boolean;
  /** Unos je preuzet iz drugog semestra i još nije potvrđen. Čuvanje ga potvrđuje. */
  unconfirmed: boolean;
};
export type AvailabilityInput = Omit<Availability, "teacher_id" | "entered" | "unconfirmed">;

export type AvailabilityFinding = { level: "error" | "warning"; message: string };

export type TeacherAvailability = {
  teacher: TeacherRef;
  /** Zbir trajanja časova nastavnika, u slotovima. */
  load_slots: number;
  classes: { id: number; course: string; class_type: ClassType; duration_slots: number }[];
  availability: Availability;
  findings: AvailabilityFinding[];
};

/** Mreža termina semestra i dostupnost nastavnika koji u njemu imaju čas. Nastavnici sa nalazima su prvi. */
export type AvailabilityOverview = {
  days: number[];
  first_slot_start: string;
  slots_per_day: number;
  slot_minutes: number;
  teachers: TeacherAvailability[];
};

/** Pravilo za ceo raspored, kakvo važi u semestru. */
export type Rule = {
  type: string;
  label: string;
  enabled: boolean;
  weight: number;
  default_weight: number;
  /** Ostali parametri pravila, na primer dnevne granice. */
  parameters: Record<string, number>;
};
export type RuleInput = Pick<Rule, "enabled" | "weight" | "parameters">;

/** Vrste prekršaja vremenskog prozora. Ostale vrste su osnovna pravila, na primer preklapanje. */
export type WindowKind = "unavailable" | "avoid" | "prefer";

/** Ocena verzije rasporeda. Manja je bolja, a tvrdi prekršaji se broje posebno. */
export type Evaluation = {
  score: number;
  hard_violations: number;
  /** Ocena po vrsti prekršaja: prvo tvrdi, pa meki od najveće kazne. Vrste bez prekršaja nisu navedene. */
  rules: { kind: string; is_hard: boolean; violations: number; units: number; penalty: number }[];
  violations: {
    /** Primerak iz kataloga. Osnovna pravila ga nemaju. */
    constraint_id: number | null;
    /** Pravilo nad smeštajem navodi čas i nastavnika, nad danom nastavnika ili grupu i dan, a nad parom grupu i predmet. */
    placement_id: number | null;
    class_session_id: number | null;
    teacher_id: number | null;
    group_id: number | null;
    day: number | null;
    course_id: number | null;
    kind: WindowKind | string;
    reason: string;
    is_hard: boolean;
    priority: number | null;
    slots: number;
    penalty: number;
  }[];
  /** Samo nastavnici sa bar jednim prekršajem. */
  teachers: { teacher_id: number; score: number; hard_violations: number }[];
};

/** Jedno pokretanje generisanja i njegov ishod. */
export type GenerationRun = {
  id: number;
  semester_id: number;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  settings: {
    time_limit_seconds: number;
    seed: number;
    max_steps: number | null;
    mode: GenerationMode;
    base_version_id: number | null;
    /** Naziv polazne verzije u trenutku zahteva. Starija pokretanja ga nemaju. */
    base_version_name?: string | null;
  };
  /** Poruka za korisnika kad pokretanje nije uspelo. */
  error_message: string | null;
  /** Ishod završenog pokretanja. Ocena je ona u trenutku upisa verzije. */
  result: {
    outcome: "complete" | "partial";
    placed: number;
    unplaced: { class_session_id: number; name: string; reason: string }[];
    score: number;
    hard_violations: number;
    /** Po vrsti prekršaja: zbir kazne i broj jedinica koje pravilo broji. */
    rules: Record<string, { penalty: number; units: number }>;
    /** Koliko smeštaja je ostalo zaključano na mestu iz polazne verzije. Starija pokretanja ga nemaju. */
    locked?: number;
    /** Polazna verzija, ocenjena kad i ishod. Nema je bez polazne verzije. */
    base?: { placed: number; score: number; hard_violations: number } | null;
  } | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  /** Verzija koju je pokretanje napravilo. Nema je ni kad je kasnije obrisana. */
  schedule_version: { id: number; name: string; status: "draft" | "final" } | null;
};

/** Pokretanja semestra, najnovija prva, i vreme servera u trenutku odgovora. */
export type GenerationRuns = { now: string; runs: GenerationRun[] };

/** „Ispočetka” raspoređuje nezaključane časove iznova, a „doradi” kreće od smeštaja polazne verzije. */
export type GenerationMode = "scratch" | "improve";

export type GenerationInput = {
  time_limit_seconds: number;
  seed?: number;
  /** Verzija čiji zaključani smeštaji ostaju na mestu. Bez nje se raspoređuju svi časovi. */
  base_version_id?: number;
  mode?: GenerationMode;
};

/** Zapis evidencije izmena. `details` zavisi od vrste podatka i izmene. */
export type ChangeLog = {
  id: number;
  at: string;
  /** Ime korisnika, ili ništa za izmene iz komandne linije i one pre uvođenja prijave. */
  user: string | null;
  entity: string;
  action: string;
  /** Naziv izmenjenog podatka u trenutku izmene. */
  subject: string | null;
  academic_year: string | null;
  term: Term | null;
  details: Record<string, unknown>;
};

export type Health = { status: string; database: string };

type Params = Record<string, string | number | null | undefined>;

async function get<T>(path: string, params: Params = {}): Promise<T> {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "") query.set(key, String(value));
  }
  const url = query.size > 0 ? `${path}?${query}` : path;
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status} ${url}`);
  return response.json() as Promise<T>;
}

/** Odbijen zahtev. Poruka je sa servera, na srpskom, ili prazna ako je server nije poslao. */
export class ApiError extends Error {
  status: number;
  /** Isti zahtev prolazi kad se ponovi sa potvrdom. */
  canConfirm: boolean;

  constructor(status: number, message: string, canConfirm: boolean) {
    super(message);
    this.status = status;
    this.canConfirm = canConfirm;
  }
}

async function send<T>(method: "POST" | "PATCH" | "PUT" | "DELETE", path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    throw new ApiError(response.status, typeof detail === "string" ? detail : "", payload?.can_confirm === true);
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

const post = <T>(path: string, body: unknown) => send<T>("POST", path, body);
const patch = <T>(path: string, body: unknown) => send<T>("PATCH", path, body);
const remove = (path: string, confirm = false) => send<void>("DELETE", confirm ? `${path}?confirm=true` : path);

export const api = {
  health: () => fetch("/api/health").then((response) => response.json() as Promise<Health>),
  teachers: (params: { q?: string; title?: TeacherTitle | "" } = {}) => get<Teacher[]>("/api/teachers", params),
  studyPrograms: () => get<StudyProgram[]>("/api/study-programs"),
  courses: (params: { q?: string; study_program_id?: number | null; study_semester?: number | null } = {}) =>
    get<Course[]>("/api/courses", params),
  semesters: () => get<Semester[]>("/api/semesters"),
  /** Najnoviji prvi. `before` je id poslednjeg prikazanog zapisa. */
  changeLogs: (params: { semester_id?: number | null; entity?: string; before?: number | null; limit?: number } = {}) =>
    get<ChangeLog[]>("/api/change-logs", params),
  startSemester: (id: number, start_date: string, end_date: string) =>
    post<Semester>(`/api/semesters/${id}/start`, { start_date, end_date }),
  stopSemester: (id: number) => send<Semester>("DELETE", `/api/semesters/${id}/start`),
  allocations: (semesterId: number, params: { teacher_id?: number | null; course_id?: number | null } = {}) =>
    get<Allocation[]>(`/api/semesters/${semesterId}/allocations`, params),
  /** Bez nedelje vraća tipsku nedelju. Nedelja je ponedeljak, a traži se samo za pokrenut semestar. */
  schedule: (semesterId: number, week: string | null = null, versionId: number | null = null) =>
    get<Schedule>(`/api/semesters/${semesterId}/schedule`, { week, version_id: versionId }),
  updateScheduleVersion: (versionId: number, change: { name?: string; status?: "draft" | "final" }) =>
    patch<ScheduleVersion>(`/api/schedule-versions/${versionId}`, change),
  copyScheduleVersion: (versionId: number, name: string) =>
    post<ScheduleVersion>(`/api/schedule-versions/${versionId}/copy`, { name }),
  deleteScheduleVersion: (versionId: number) => send<void>("DELETE", `/api/schedule-versions/${versionId}`),
  setPlacementLock: (placementId: number, locked: boolean) =>
    patch<Placement>(`/api/placements/${placementId}/lock`, { locked }),
  /** Konačna verzija je prva, a zatim najnovije. */
  scheduleVersions: (semesterId: number) => get<ScheduleVersion[]>(`/api/semesters/${semesterId}/schedule-versions`),
  generationRuns: (semesterId: number) => get<GenerationRuns>(`/api/semesters/${semesterId}/generation-runs`),
  requestGeneration: (semesterId: number, input: GenerationInput) =>
    post<GenerationRun>(`/api/semesters/${semesterId}/generation-runs`, input),
  cancelGeneration: (runId: number) => send<GenerationRun>("POST", `/api/generation-runs/${runId}/cancel`),
  nonTeachingPeriods: (semesterId: number) =>
    get<NonTeachingPeriod[]>(`/api/semesters/${semesterId}/non-teaching-periods`),
  createNonTeachingPeriod: (semesterId: number, input: NonTeachingPeriodInput) =>
    post<NonTeachingPeriod>(`/api/semesters/${semesterId}/non-teaching-periods`, input),
  updateNonTeachingPeriod: (id: number, input: NonTeachingPeriodInput) =>
    patch<NonTeachingPeriod>(`/api/non-teaching-periods/${id}`, input),
  deleteNonTeachingPeriod: (id: number) => remove(`/api/non-teaching-periods/${id}`),
  /** Svi događaji semestra, po datumu. */
  events: (semesterId: number) => get<Event[]>(`/api/semesters/${semesterId}/events`),
  createEvent: (semesterId: number, input: EventInput) => post<Event>(`/api/semesters/${semesterId}/events`, input),
  updateEvent: (id: number, input: EventInput) => patch<Event>(`/api/events/${id}`, input),
  deleteEvent: (id: number) => remove(`/api/events/${id}`),
  /** Uz nadoknadu je to pomeranje termina u jednom koraku. */
  cancelOccurrence: (
    semesterId: number,
    class_session_id: number,
    date: string,
    reason: string,
    makeup: Makeup | null = null,
  ) =>
    post<OccurrenceChange>(`/api/semesters/${semesterId}/occurrence-changes`, {
      class_session_id,
      date,
      reason,
      makeup,
    }),
  setMakeup: (changeId: number, makeup: Makeup) =>
    send<OccurrenceChange>("PUT", `/api/occurrence-changes/${changeId}/makeup`, makeup),
  removeMakeup: (changeId: number) => send<OccurrenceChange>("DELETE", `/api/occurrence-changes/${changeId}/makeup`),
  restoreOccurrence: (id: number) => remove(`/api/occurrence-changes/${id}`),
  movePermanently: (semesterId: number, input: PlacementChangeInput) =>
    post<PlacementChange>(`/api/semesters/${semesterId}/placement-changes`, input),
  deletePlacementChange: (id: number) => remove(`/api/placement-changes/${id}`),
  occurrenceChanges: (semesterId: number) => get<OccurrenceChange[]>(`/api/semesters/${semesterId}/occurrence-changes`),
  setNoMakeup: (changeId: number, no_makeup: boolean) =>
    patch<OccurrenceChange>(`/api/occurrence-changes/${changeId}`, { no_makeup }),
  availability: (semesterId: number) => get<AvailabilityOverview>(`/api/semesters/${semesterId}/availability`),
  /** Bez nastavnika preuzima za sve koji nisu uneti. Sa nastavnikom zamenjuje njegov unos. */
  copyAvailability: (semesterId: number, from_semester_id: number, teacher_id: number | null = null) =>
    post<{ copied: number; skipped: number }>(`/api/semesters/${semesterId}/availability/copy`, {
      from_semester_id,
      teacher_id,
    }),
  evaluation: (versionId: number) => get<Evaluation>(`/api/schedule-versions/${versionId}/evaluation`),
  rules: (semesterId: number) => get<Rule[]>(`/api/semesters/${semesterId}/rules`),
  setRule: (semesterId: number, type: string, input: RuleInput) =>
    send<Rule>("PUT", `/api/semesters/${semesterId}/rules/${type}`, input),
  setAvailability: (semesterId: number, teacherId: number, input: AvailabilityInput) =>
    send<Availability>("PUT", `/api/semesters/${semesterId}/teachers/${teacherId}/availability`, input),
  /** Smešta čas koji u verziji još nije raspoređen. */
  placeClass: (versionId: number, class_session_id: number, day: number, start_slot: number, room_id: number) =>
    post<Placement>(`/api/schedule-versions/${versionId}/placements`, { class_session_id, day, start_slot, room_id }),
  movePlacement: (id: number, day: number, start_slot: number, room_id: number) =>
    patch<Placement>(`/api/placements/${id}`, { day, start_slot, room_id }),

  createTeacher: (input: TeacherInput) => post<Teacher>("/api/teachers", input),
  updateTeacher: (id: number, input: TeacherInput) => patch<Teacher>(`/api/teachers/${id}`, input),
  deleteTeacher: (id: number) => remove(`/api/teachers/${id}`),

  createStudyProgram: (input: StudyProgramInput) => post<StudyProgram>("/api/study-programs", input),
  updateStudyProgram: (id: number, input: StudyProgramInput) =>
    patch<StudyProgram>(`/api/study-programs/${id}`, input),
  deleteStudyProgram: (id: number, confirm: boolean) => remove(`/api/study-programs/${id}`, confirm),

  rooms: () => get<Room[]>("/api/rooms"),
  createRoom: (input: RoomInput) => post<Room>("/api/rooms", input),
  updateRoom: (id: number, input: RoomInput) => patch<Room>(`/api/rooms/${id}`, input),
  deleteRoom: (id: number) => remove(`/api/rooms/${id}`),

  createCourse: (input: CourseInput) => post<Course>("/api/courses", input),
  updateCourse: (id: number, input: CourseInput) => patch<Course>(`/api/courses/${id}`, input),
  deleteCourse: (id: number) => remove(`/api/courses/${id}`),

  studentGroups: (semesterId: number) => get<StudentGroup[]>(`/api/semesters/${semesterId}/student-groups`),
  createStudentGroup: (semesterId: number, input: StudentGroupInput) =>
    post<StudentGroup>(`/api/semesters/${semesterId}/student-groups`, input),
  updateStudentGroup: (id: number, input: StudentGroupInput) =>
    patch<StudentGroup>(`/api/student-groups/${id}`, input),
  deleteStudentGroup: (id: number, confirm: boolean) => remove(`/api/student-groups/${id}`, confirm),
};
