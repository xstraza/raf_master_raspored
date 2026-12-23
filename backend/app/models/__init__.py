"""Modeli baze. Nazivi prate rečnik iz docs/specifikacija.md."""

from app.models.dated import Event, NonTeachingPeriod, OccurrenceChange, PlacementChange
from app.models.master import Course, Room, StudyProgram, Teacher, TeacherTitle, User
from app.models.schedule import (
    ChangeLog,
    FinalVersionLocked,
    GenerationRun,
    GenerationStatus,
    Placement,
    ScheduleOrigin,
    ScheduleStatus,
    ScheduleVersion,
)
from app.models.semester import (
    Allocation,
    ClassSession,
    ClassType,
    Constraint,
    Semester,
    StudentGroup,
    Term,
)

__all__ = [
    "Allocation",
    "ChangeLog",
    "ClassSession",
    "ClassType",
    "Constraint",
    "Course",
    "Event",
    "FinalVersionLocked",
    "GenerationRun",
    "GenerationStatus",
    "NonTeachingPeriod",
    "OccurrenceChange",
    "Placement",
    "PlacementChange",
    "Room",
    "ScheduleOrigin",
    "ScheduleStatus",
    "ScheduleVersion",
    "Semester",
    "StudentGroup",
    "StudyProgram",
    "Teacher",
    "TeacherTitle",
    "Term",
    "User",
]
