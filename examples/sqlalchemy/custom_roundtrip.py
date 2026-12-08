"""
This example round trips the extra_data of a turtle file through a SQLite
database, stored as N-Triples in the extra_data column of the default models.

The RDFProvider loads the triples it does not turn into attributes as
extra_data, eg. the dct:creator of a SKOS-XL label. import_provider writes
them to the extra_data column, the SQLAlchemyProvider reads them back, and the
rdf_dumper writes them to the dump.
"""

from pathlib import Path

from rdflib import Graph
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from skosprovider.rdf import RDFProvider
from skosprovider.rdf import rdf_dumper
from skosprovider.rdf.extra_data import from_unmapped
from skosprovider.rdf.extra_data import to_graph
from skosprovider.sqlalchemy import SQLAlchemyProvider
from skosprovider.sqlalchemy import import_provider
from skosprovider.sqlalchemy.extra_data import from_ntriples
from skosprovider.sqlalchemy.extra_data import to_ntriples
from skosprovider.sqlalchemy.models import Base
from skosprovider.sqlalchemy.models import Initialiser

graph = Graph().parse(Path(__file__).parents[1] / "data" / "trees.ttl")
rdf_provider = RDFProvider(
    {"id": "TREES"},
    graph,
    concept_scheme_uri="http://id.trees.org",
    extra_data_loader=from_unmapped,
)

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)
with Session(engine) as session:
    Initialiser(session).init_all()
    conceptscheme = import_provider(
        rdf_provider, session, extra_data_dumper=to_ntriples
    )
    session.commit()

    provider = SQLAlchemyProvider(
        {"id": "TREES", "conceptscheme_id": conceptscheme.id},
        session,
        extra_data_loader=from_ntriples,
    )
    dump = rdf_dumper(provider, extra_data_dumper=to_graph)
    print(dump.serialize(format="turtle"))
