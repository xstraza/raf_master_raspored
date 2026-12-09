from fastapi import APIRouter

from app.api import courses, semesters, study_programs, teachers

router = APIRouter(prefix="/api")
router.include_router(teachers.router)
router.include_router(courses.router)
router.include_router(study_programs.router)
router.include_router(semesters.router)
