"""Ono što u pokrenutom semestru odstupa od tipske nedelje, vezano za datume."""

import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.semester import Semester


class NonTeachingPeriod(Base):
    """Neradni period: opseg datuma u kom se tipska nedelja ne izvodi, na primer praznik."""

    __tablename__ = "non_teaching_periods"
    __table_args__ = (CheckConstraint("from_date <= to_date", name="from_before_to"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id", ondelete="CASCADE"))
    from_date: Mapped[datetime.date]
    to_date: Mapped[datetime.date]
    label: Mapped[str] = mapped_column(String(255))

    semester: Mapped[Semester] = relationship(back_populates="non_teaching_periods")
