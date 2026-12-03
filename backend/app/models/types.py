"""Zajednički delovi za definicije modela."""

import enum

from sqlalchemy import Enum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import expression

JSON_LIST_DEFAULT = expression.text("'[]'::jsonb")
JSON_OBJECT_DEFAULT = expression.text("'{}'::jsonb")

__all__ = ["JSONB", "JSON_LIST_DEFAULT", "JSON_OBJECT_DEFAULT", "enum_column"]


def enum_column(enum_class: type[enum.Enum]) -> Enum:
    """Enum koji se u bazi čuva kao tekst, da nova vrednost ne traži izmenu tipa u bazi."""
    return Enum(
        enum_class,
        native_enum=False,
        length=20,
        values_callable=lambda members: [member.value for member in members],
    )
