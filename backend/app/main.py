from fastapi import Depends, FastAPI, Response, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api import router as api_router
from app.api.errors import add_error_handlers
from app.db import get_session
from app.limits import BodyLimit

app = FastAPI(title="Raspored nastave")
app.include_router(api_router)
app.add_middleware(BodyLimit)
add_error_handlers(app)


@app.get("/api/health")
def health(response: Response, session: Session = Depends(get_session)) -> dict[str, str]:
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "error", "database": "unavailable"}
    return {"status": "ok", "database": "ok"}
