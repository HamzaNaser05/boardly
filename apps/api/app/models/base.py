"""The parent class of every table model, and pieces shared by many tables."""

from datetime import datetime

from sqlalchemy import DateTime, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# How PostgreSQL names our constraints and indexes, e.g. "uq_users_email".
# Without this, some names are chosen by PostgreSQL and differ between databases,
# so a later migration could not refer to them by name.
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "ix": "ix_%(column_0_label)s",
}


class Base(DeclarativeBase):
    """Parent class for every table model. Alembic reads Base.metadata to find the tables."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    # Every `datetime` column is a timestamptz (a moment in time, stored in UTC).
    type_annotation_map = {datetime: DateTime(timezone=True)}


class TimestampMixin:
    """Adds created_at and updated_at. PostgreSQL fills them in, not Python.

    now() is the start time of the current transaction.
    updated_at changes on every update made through SQLAlchemy.
    """

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
