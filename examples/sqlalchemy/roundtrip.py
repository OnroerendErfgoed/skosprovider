"""
This example imports a turtle file into a SQLite database and reads it back
with a SQLAlchemyProvider.
"""

from pathlib import Path

from rdflib import Graph
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from skosprovider.rdf import RDFProvider
from skosprovider.rdf import rdf_dumper
from skosprovider.sqlalchemy import SQLAlchemyProvider
from skosprovider.sqlalchemy import import_provider
from skosprovider.sqlalchemy.models import Base
from skosprovider.sqlalchemy.models import Initialiser

graph = Graph().parse(Path(__file__).parents[1] / "data" / "trees.ttl")
rdf_provider = RDFProvider({"id": "TREES"}, graph)

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)
with Session(engine) as session:
    Initialiser(session).init_all()
    conceptscheme = import_provider(rdf_provider, session)
    session.commit()

    provider = SQLAlchemyProvider(
        {"id": "TREES", "conceptscheme_id": conceptscheme.id}, session
    )
    print(rdf_dumper(provider).serialize(format="turtle"))
