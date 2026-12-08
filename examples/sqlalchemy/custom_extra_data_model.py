"""
This example builds a set of models of its own, with a label model of its own,
and keeps the extra_data of the labels in them: the dct:creator of a label in an author
column on the label table, and its rdfs:comments in a label_history table of
its own.
"""

from rdflib import Graph
from rdflib import Literal
from rdflib import URIRef
from rdflib.namespace import DCTERMS
from rdflib.namespace import RDFS
from sqlalchemy import ForeignKey
from sqlalchemy import String
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import Session
from sqlalchemy.orm import mapped_column
from sqlalchemy.orm import relationship
from sqlalchemy.orm import selectinload

from skosprovider import skos
from skosprovider.extra_data import SkosObject
from skosprovider.provider import MemoryProvider
from skosprovider.rdf import rdf_dumper
from skosprovider.rdf.extra_data import to_graph
from skosprovider.sqlalchemy import SQLAlchemyProvider
from skosprovider.sqlalchemy import import_provider
from skosprovider.sqlalchemy import models


class Base(DeclarativeBase):
    pass


class LabelHistory(Base):
    """A table of your own, with a foreign key to the label."""

    __tablename__ = "label_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    label_id: Mapped[int] = mapped_column(ForeignKey("label.id"))
    description: Mapped[str]


class Label(models.LabelMixin, Base):
    """A label with an author column and a history."""

    author: Mapped[str | None] = mapped_column(String(255))
    update_history: Mapped[list[LabelHistory]] = relationship(
        cascade="all, delete-orphan"
    )


# Uses Label and builds every other model on Base.
MODEL_CLASSES = models.build_models(Base, {models.Label: Label})


class CustomProvider(SQLAlchemyProvider):
    """Reads the custom models and loads the history with the labels."""

    model_classes = MODEL_CLASSES

    def thing_query(self):
        thing = MODEL_CLASSES[models.Thing]
        return (
            super()
            .thing_query()
            .options(selectinload(thing.labels).selectinload(Label.update_history))
        )


def label_loader(row: models.ExtraDataMixin, skos_object: SkosObject) -> Graph | None:
    """Load the author and the history of a label with a uri as extra_data."""
    if not isinstance(row, Label) or row.uri is None:
        return None
    graph = Graph()
    subject = URIRef(row.uri)
    if row.author is not None:
        graph.add((subject, DCTERMS.creator, Literal(row.author)))
    for history in row.update_history:
        graph.add((subject, RDFS.comment, Literal(history.description)))
    return graph if len(graph) else None


def label_dumper(skos_object: SkosObject) -> dict | None:
    """Write the author and the history in the extra_data of a label to its model."""
    if not isinstance(skos_object, skos.Label) or skos_object.extra_data is None:
        return None
    subject = URIRef(skos_object.uri)
    graph = skos_object.extra_data
    if any(
        s != subject or p not in (DCTERMS.creator, RDFS.comment) for s, p, _ in graph
    ):
        raise ValueError(
            "The extra_data of a label can only hold its author and history."
        )
    authors = list(graph.objects(subject, DCTERMS.creator))
    if len(authors) > 1:
        raise ValueError("A label can only have one author.")
    return {
        "author": str(authors[0]) if authors else None,
        "update_history": [
            LabelHistory(description=str(comment))
            for comment in graph.objects(subject, RDFS.comment)
        ],
    }


label_uri = URIRef("http://id.trees.org/labels/larch-en")
extra_data = Graph()
extra_data.add((label_uri, DCTERMS.creator, Literal("Jane Doe")))
extra_data.add((label_uri, RDFS.comment, Literal("Created.")))
larch = skos.Concept(
    "1",
    uri="http://id.trees.org/1",
    labels=[
        skos.Label(
            "The Larch", "prefLabel", "en", uri=str(label_uri), extra_data=extra_data
        )
    ],
)
memory_provider = MemoryProvider(
    {"id": "TREES"}, [larch], concept_scheme=skos.ConceptScheme("http://id.trees.org")
)

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)
with Session(engine) as session:
    models.Initialiser(session, MODEL_CLASSES).init_all()
    conceptscheme = import_provider(
        memory_provider,
        session,
        extra_data_dumper=label_dumper,
        model_classes=MODEL_CLASSES,
    )
    session.commit()

    provider = CustomProvider(
        {"id": "TREES", "conceptscheme_id": conceptscheme.id},
        session,
        extra_data_loader=label_loader,
    )
    dump = rdf_dumper(provider, extra_data_dumper=to_graph)
    print(dump.serialize(format="turtle"))
