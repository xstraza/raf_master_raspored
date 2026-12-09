"""Dogovor o greškama: 404 za nepoznat id, 409 sa porukom za sukob, 422 za neispravan unos."""

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session


class Conflict(Exception):
    """Sukob jedinstvenosti ili podatak koji se koristi.

    `can_confirm` znači da isti zahtev prolazi kad se ponovi sa `?confirm=true`.
    """

    def __init__(self, detail: str, can_confirm: bool = False):
        self.detail = detail
        self.can_confirm = can_confirm


def conflict_handler(request: Request, error: Conflict) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": error.detail, "can_confirm": error.can_confirm})


def get_or_404[T](session: Session, model: type[T], id: int, detail: str) -> T:
    found = session.get(model, id)
    if found is None:
        raise HTTPException(status_code=404, detail=detail)
    return found


def count(session: Session, table, *conditions) -> int:
    return session.scalar(select(func.count()).select_from(table).where(*conditions))
