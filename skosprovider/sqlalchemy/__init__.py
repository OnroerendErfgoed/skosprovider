"""
Read SKOS from and write SKOS to a relational database with SQLAlchemy.

Needs the `sqlalchemy` extra: ``pip install skosprovider[sqlalchemy]``.
"""

try:
    import sqlalchemy  # noqa: F401
except ImportError as e:
    raise ImportError(
        "skosprovider.sqlalchemy needs the sqlalchemy extra: "
        "pip install skosprovider[sqlalchemy]"
    ) from e

from skosprovider.sqlalchemy.dumper import import_provider
from skosprovider.sqlalchemy.provider import SQLAlchemyProvider
from skosprovider.sqlalchemy.visitation import VisitationCalculator

__all__ = [
    "SQLAlchemyProvider",
    "VisitationCalculator",
    "import_provider",
]
