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
  mandatory: boolean;
  lecture_sessions: number;
  exercise_sessions: number;
  study_programs: StudyProgram[];
};

export type CourseRef = Pick<Course, "id" | "name" | "study_semester" | "study_programs">;

export type Semester = { id: number; academic_year: string; term: Term };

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

export const api = {
  health: () => fetch("/api/health").then((response) => response.json() as Promise<Health>),
  teachers: (params: { q?: string; title?: TeacherTitle | "" } = {}) => get<Teacher[]>("/api/teachers", params),
  studyPrograms: () => get<StudyProgram[]>("/api/study-programs"),
  courses: (params: { q?: string; study_program_id?: number | null; study_semester?: number | null } = {}) =>
    get<Course[]>("/api/courses", params),
  semesters: () => get<Semester[]>("/api/semesters"),
  allocations: (semesterId: number, params: { teacher_id?: number | null; course_id?: number | null } = {}) =>
    get<Allocation[]>(`/api/semesters/${semesterId}/allocations`, params),
};
