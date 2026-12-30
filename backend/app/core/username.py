"""Username keys fold ASCII case only; callers trim input at the boundary."""

from string import ascii_lowercase, ascii_uppercase

from sqlalchemy import String, func, literal_column
from sqlalchemy.orm import Mapped
from sqlalchemy.sql.elements import ColumnElement

_TRANSLATION = str.maketrans(ascii_uppercase, ascii_lowercase)
# Keep the alphabets literal so the expression can use the index in generic plans.
_SQL_UPPER = literal_column(f"'{ascii_uppercase}'")
_SQL_LOWER = literal_column(f"'{ascii_lowercase}'")


def username_key(username: str) -> str:
    return username.translate(_TRANSLATION)


def username_key_sql(column: ColumnElement[str] | Mapped[str]) -> ColumnElement[str]:
    # Applying C to the input determines the result collation and survives index reflection.
    return func.translate(column.collate("C"), _SQL_UPPER, _SQL_LOWER, type_=String())
