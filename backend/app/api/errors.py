"""Dogovor o greškama: 404 za nepoznat id, 409 sa porukom za sukob, 422 za neispravan unos.

Greška koju niko nije predvideo vraća opštu poruku. Njeni detalji idu u zapis servera, ne u odgovor.
"""

import logging

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import DataError, IntegrityError, InterfaceError, OperationalError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


class Conflict(Exception):
    """Sukob jedinstvenosti ili podatak koji se koristi.

    `can_confirm` znači da isti zahtev prolazi kad se ponovi sa `?confirm=true`.
    """

    def __init__(self, detail: str, can_confirm: bool = False):
        self.detail = detail
        self.can_confirm = can_confirm


def conflict_handler(request: Request, error: Conflict) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": error.detail, "can_confirm": error.can_confirm})


def data_error_handler(request: Request, error: DataError) -> JSONResponse:
    """Vrednost koju baza ne može da primi, na primer NUL u tekstu ili broj van opsega.

    Poruka baze ostaje u zapisu servera i ne ide u odgovor.
    """
    logger.warning("Baza je odbila vrednost u zahtevu %s %s: %s", request.method, request.url.path, error.orig)
    return JSONResponse(status_code=422, content={"detail": "Neispravan unos."})


def integrity_error_handler(request: Request, error: IntegrityError) -> JSONResponse:
    """Baza je odbila upis koji je prošao proveru, najčešće jer je istovremeni zahtev upisao isto."""
    logger.warning("Sukob u bazi u zahtevu %s %s: %s", request.method, request.url.path, error.orig)
    detail = "Podatak je u međuvremenu promenjen ili već postoji. Osvežite stranicu i pokušajte ponovo."
    return JSONResponse(status_code=409, content={"detail": detail, "can_confirm": False})


def database_unavailable_handler(request: Request, error: Exception) -> JSONResponse:
    logger.error("Baza nije dostupna u zahtevu %s %s: %s", request.method, request.url.path, error)
    return JSONResponse(
        status_code=503,
        content={"detail": "Baza trenutno nije dostupna. Pokušajte ponovo za koji trenutak."},
        headers={"Retry-After": "5"},
    )


def unexpected_error_handler(request: Request, error: Exception) -> JSONResponse:
    logger.error("Neočekivana greška u zahtevu %s %s", request.method, request.url.path, exc_info=error)
    return JSONResponse(status_code=500, content={"detail": "Došlo je do greške na serveru. Pokušajte ponovo."})


def add_error_handlers(app) -> None:
    app.add_exception_handler(Conflict, conflict_handler)
    app.add_exception_handler(DataError, data_error_handler)
    app.add_exception_handler(IntegrityError, integrity_error_handler)
    app.add_exception_handler(OperationalError, database_unavailable_handler)
    app.add_exception_handler(InterfaceError, database_unavailable_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)


def get_or_404[T](session: Session, model: type[T], id: int, detail: str) -> T:
    found = session.get(model, id)
    if found is None:
        raise HTTPException(status_code=404, detail=detail)
    return found


def count(session: Session, table, *conditions) -> int:
    return session.scalar(select(func.count()).select_from(table).where(*conditions))
