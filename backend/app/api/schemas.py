"""Oblik podataka koje API vraća."""

from pydantic import BaseModel, ConfigDict

from app.models import ClassType, TeacherTitle, Term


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
    mandatory: bool
    lecture_sessions: int
    exercise_sessions: int
    study_programs: list[StudyProgramOut]


class CourseRef(ApiModel):
    id: int
    name: str
    study_semester: int
    study_programs: list[StudyProgramOut]


class SemesterOut(ApiModel):
    id: int
    academic_year: str
    term: Term


class StudentGroupRef(ApiModel):
    id: int
    name: str


class ClassSessionOut(ApiModel):
    id: int
    ordinal: int
    duration_slots: int
    teacher: TeacherRef
    student_groups: list[StudentGroupRef]


class AllocationOut(ApiModel):
    id: int
    class_type: ClassType
    session_count: int
    teacher: TeacherRef
    course: CourseRef
    class_sessions: list[ClassSessionOut]
