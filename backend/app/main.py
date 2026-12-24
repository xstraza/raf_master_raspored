from fastapi import Depends, FastAPI, Response, status
from sqlalchemy import text
from sqlalchemy.exc import DataError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api import router as api_router
from app.api.errors import Conflict, conflict_handler, data_error_handler
from app.db import get_session

app = FastAPI(title="Raspored nastave")
app.include_router(api_router)
app.add_exception_handler(Conflict, conflict_handler)
app.add_exception_handler(DataError, data_error_handler)


@app.get("/api/health")
def health(response: Response, session: Session = Depends(get_session)) -> dict[str, str]:
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "error", "database": "unavailable"}
    return {"status": "ok", "database": "ok"}
