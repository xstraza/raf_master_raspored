from fastapi import APIRouter

from app.api import availability, change_logs, courses, events, generation, non_teaching, occurrence_changes, placement_changes, placements, rooms, rules, schedule_versions, semesters, student_groups, study_programs, teachers

router = APIRouter(prefix="/api")
router.include_router(teachers.router)
router.include_router(courses.router)
router.include_router(study_programs.router)
router.include_router(rooms.router)
router.include_router(semesters.router)
router.include_router(placements.router)
router.include_router(student_groups.router)
router.include_router(non_teaching.router)
router.include_router(events.router)
router.include_router(occurrence_changes.router)
router.include_router(placement_changes.router)
router.include_router(availability.router)
router.include_router(rules.router)
router.include_router(change_logs.router)
router.include_router(generation.router)
router.include_router(schedule_versions.router)
