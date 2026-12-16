"""SQLAlchemy models. Alembic reads Base.metadata to find the tables.

There are no tables yet: they start in M1.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Parent class for every table model."""
