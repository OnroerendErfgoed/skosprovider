"""
Loaders and dumpers for the extra_data of skos objects in a database.

The concept scheme, concept, collection, label, note and source models have
a nullable `extra_data` column. :func:`from_ntriples` reads it as N-Triples,
:func:`to_ntriples` writes it. Pass them to the
:class:`~skosprovider.sqlalchemy.provider.SQLAlchemyProvider` and to
:func:`~skosprovider.sqlalchemy.dumper.import_provider` to store extra_data in
that column. :func:`skosprovider.extra_data.ignore` remains the default.

To store extra_data some other way, eg. in models of your own, write your own
loader and dumper, see :mod:`skosprovider.sqlalchemy.models`.
"""

from rdflib import Graph

from skosprovider.extra_data import SkosObject
from skosprovider.sqlalchemy.models import ExtraDataMixin


def from_ntriples(row: ExtraDataMixin, skos_object: SkosObject) -> Graph | None:
    """
    Load the N-Triples in the `extra_data` column of a model into a
    :class:`rdflib.Graph`.

    :returns: A graph, or `None` when the column is `None`.
    """
    if row.extra_data is None:
        return None
    return Graph().parse(data=row.extra_data, format="nt")


def to_ntriples(obj: SkosObject) -> dict[str, str] | None:
    """
    Dump the extra_data of a skos object as N-Triples in the `extra_data`
    column of its model.

    :returns: A dict, or `None` when the object has no extra_data.
    """
    if obj.extra_data is None:
        return None
    return {"extra_data": obj.extra_data.serialize(format="nt")}
