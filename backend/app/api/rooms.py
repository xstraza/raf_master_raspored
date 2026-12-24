from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.api.errors import Conflict, count, get_or_404
from app.api.schemas import RoomCreate, RoomOut, RoomUpdate
from app.db import get_session
from app.models import Placement, Room

router = APIRouter(tags=["učionice"])

NOT_FOUND = "Učionica ne postoji."


def logged(room: Room) -> dict:
    return {"name": room.name, "capacity": room.capacity, "room_type": room.room_type, "equipment": list(room.equipment)}


def check_name_is_free(session: Session, name: str, except_id: int | None = None) -> None:
    query = select(Room.id).where(Room.name == name)
    if except_id is not None:
        query = query.where(Room.id != except_id)
    if session.scalars(query).first() is not None:
        raise Conflict("Učionica sa ovim nazivom već postoji.")


@router.get("/rooms", response_model=list[RoomOut])
def list_rooms(session: Session = Depends(get_session)):
    return session.scalars(select(Room).order_by(Room.name, Room.id)).all()


@router.post("/rooms", response_model=RoomOut, status_code=status.HTTP_201_CREATED)
def create_room(data: RoomCreate, session: Session = Depends(get_session)):
    check_name_is_free(session, data.name)
    room = Room(**data.model_dump())
    session.add(room)
    session.flush()
    audit.record(session, "room", room.id, "create", logged(room), subject=room.name)
    session.commit()
    return room


@router.patch("/rooms/{room_id}", response_model=RoomOut)
def update_room(room_id: int, data: RoomUpdate, session: Session = Depends(get_session)):
    room = get_or_404(session, Room, room_id, NOT_FOUND)
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes:
        check_name_is_free(session, changes["name"], except_id=room.id)
    before = logged(room)
    for field, value in changes.items():
        setattr(room, field, value)
    details = audit.difference(before, logged(room))
    if details:
        audit.record(session, "room", room.id, "update", details, subject=room.name)
    session.commit()
    return room


@router.delete("/rooms/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_room(room_id: int, session: Session = Depends(get_session)):
    room = get_or_404(session, Room, room_id, NOT_FOUND)
    placements = count(session, Placement, Placement.room_id == room.id)
    if placements:
        raise Conflict(f"Učionica ne može da se obriše jer ima smeštaje. Broj smeštaja: {placements}.")
    audit.record(session, "room", room.id, "delete", logged(room), subject=room.name)
    session.delete(room)
    session.commit()
