from fastapi import APIRouter

from app.api import courses, semesters, teachers

router = APIRouter(prefix="/api")
router.include_router(teachers.router)
router.include_router(courses.router)
router.include_router(semesters.router)
