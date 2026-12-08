"""
A user extends the models with a history of every label, in a table of their
own with a relationship back from the label.
"""

from rdflib import Graph
from rdflib import Literal
from rdflib import URIRef
from rdflib.namespace import RDFS
from sqlalchemy import ForeignKey
from sqlalchemy import event
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import mapped_column
from sqlalchemy.orm import relationship
from sqlalchemy.orm import selectinload

from skosprovider.provider import MemoryProvider
from skosprovider.skos import Concept
from skosprovider.skos import ConceptScheme
from skosprovider.skos import Label
from skosprovider.sqlalchemy import models
from skosprovider.sqlalchemy.dumper import import_provider
from skosprovider.sqlalchemy.provider import SQLAlchemyProvider


class LabelHistory(models.Base):
    __tablename__ = "test_label_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    label_id: Mapped[int] = mapped_column(ForeignKey("label.id"))
    description: Mapped[str]
    label: Mapped[models.Label] = relationship(back_populates="update_history")


models.Label.update_history = relationship(
    LabelHistory, back_populates="label", cascade="all, delete-orphan"
)


class HistoryProvider(SQLAlchemyProvider):
    def thing_query(self):
        return (
            super()
            .thing_query()
            .options(
                selectinload(models.Thing.labels).selectinload(
                    models.Label.update_history
                )
            )
        )


def history_loader(row, skos_object):
    """Load the history of a label with a uri as extra_data."""
    if not isinstance(skos_object, Label) or skos_object.uri is None:
        return None
    graph = Graph()
    for history in row.update_history:
        graph.add((URIRef(skos_object.uri), RDFS.comment, Literal(history.description)))
    return graph


def history_dumper(skos_object):
    """Dump the history of a label from its extra_data."""
    if not isinstance(skos_object, Label) or skos_object.extra_data is None:
        return None
    return {
        "update_history": [
            LabelHistory(description=str(comment))
            for comment in skos_object.extra_data.objects(predicate=RDFS.comment)
        ]
    }


def _provider(count):
    concepts = []
    for i in range(count):
        label_uri = URIRef(f"http://id.trees.org/labels/{i}")
        extra_data = Graph()
        extra_data.add((label_uri, RDFS.comment, Literal("Created.")))
        extra_data.add((label_uri, RDFS.comment, Literal("Updated.")))
        label = Label(
            f"Tree {i}", "prefLabel", "en", uri=str(label_uri), extra_data=extra_data
        )
        concepts.append(Concept(str(i), labels=[label]))
    return MemoryProvider(
        {"id": "TREES"}, concepts, concept_scheme=ConceptScheme("http://id.trees.org")
    )


def _import(session, count):
    cs = import_provider(_provider(count), session, extra_data_dumper=history_dumper)
    session.commit()
    conceptscheme_id = cs.id
    session.expunge_all()
    return HistoryProvider(
        {"id": "TREES", "conceptscheme_id": conceptscheme_id},
        session,
        extra_data_loader=history_loader,
    )


class TestExtension:
    def test_round_trip(self, session):
        label = _import(session, 1).get_by_id("0").labels[0]
        subject = URIRef("http://id.trees.org/labels/0")
        assert {Literal("Created."), Literal("Updated.")} == set(
            label.extra_data.objects(subject, RDFS.comment)
        )

    def test_number_of_queries_does_not_grow(self, session, engine):
        def count_queries(provider):
            ids = [item["id"] for item in provider.get_all()]
            provider.concept_scheme
            queries = []

            def before_cursor_execute(conn, cursor, statement, *args):
                queries.append(statement)

            event.listen(engine, "before_cursor_execute", before_cursor_execute)
            try:
                provider.get_by_ids(ids)
            finally:
                event.remove(engine, "before_cursor_execute", before_cursor_execute)
            return len(queries)

        assert count_queries(_import(session, 2)) == count_queries(_import(session, 20))
