from rdflib import BNode
from rdflib import Graph
from rdflib import Literal
from rdflib import Namespace
from rdflib import URIRef
from rdflib.compare import isomorphic

from skosprovider.provider import MemoryProvider
from skosprovider.skos import Collection
from skosprovider.skos import Concept
from skosprovider.skos import ConceptScheme
from skosprovider.skos import Label
from skosprovider.skos import Note
from skosprovider.skos import Source
from skosprovider.sqlalchemy.dumper import import_provider
from skosprovider.sqlalchemy.extra_data import from_ntriples
from skosprovider.sqlalchemy.extra_data import to_ntriples
from skosprovider.sqlalchemy.provider import SQLAlchemyProvider

DCT = Namespace("http://purl.org/dc/terms/")


def _graph(subject, value):
    graph = Graph()
    node = BNode()
    graph.add((URIRef(subject), DCT.creator, node))
    graph.add((node, DCT.title, Literal(value, lang="en")))
    return graph


def _round_trip(session, provider):
    cs = import_provider(provider, session, extra_data_dumper=to_ntriples)
    session.commit()
    conceptscheme_id = cs.id
    session.expunge_all()
    return SQLAlchemyProvider(
        {"id": "TREES", "conceptscheme_id": conceptscheme_id},
        session,
        extra_data_loader=from_ntriples,
    )


class TestNTriples:
    def test_round_trip(self, session):
        provider = MemoryProvider(
            {"id": "TREES"},
            [
                Concept(
                    "1",
                    uri="http://id.trees.org/1",
                    labels=[
                        Label(
                            "The Larch",
                            uri="http://id.trees.org/labels/1",
                            extra_data=_graph("http://id.trees.org/labels/1", "l"),
                        )
                    ],
                    notes=[
                        Note(
                            "A larch.",
                            uri="http://id.trees.org/notes/1",
                            extra_data=_graph("http://id.trees.org/notes/1", "n"),
                        )
                    ],
                    sources=[
                        Source(
                            "A book.",
                            uri="http://id.trees.org/sources/1",
                            extra_data=_graph("http://id.trees.org/sources/1", "s"),
                        )
                    ],
                    extra_data=_graph("http://id.trees.org/1", "c"),
                ),
                Collection(
                    "2",
                    uri="http://id.trees.org/2",
                    extra_data=_graph("http://id.trees.org/2", "co"),
                ),
            ],
            concept_scheme=ConceptScheme(
                "http://id.trees.org",
                extra_data=_graph("http://id.trees.org", "cs"),
            ),
        )
        sql_provider = _round_trip(session, provider)

        larch = sql_provider.get_by_id("1")
        assert isomorphic(larch.extra_data, _graph("http://id.trees.org/1", "c"))
        assert isomorphic(
            larch.labels[0].extra_data, _graph("http://id.trees.org/labels/1", "l")
        )
        assert isomorphic(
            larch.notes[0].extra_data, _graph("http://id.trees.org/notes/1", "n")
        )
        assert isomorphic(
            larch.sources[0].extra_data, _graph("http://id.trees.org/sources/1", "s")
        )
        assert isomorphic(
            sql_provider.get_by_id("2").extra_data,
            _graph("http://id.trees.org/2", "co"),
        )
        assert isomorphic(
            sql_provider.concept_scheme.extra_data,
            _graph("http://id.trees.org", "cs"),
        )

    def test_no_extra_data(self, session):
        provider = MemoryProvider(
            {"id": "TREES"},
            [Concept("1", labels=[Label("The Larch")])],
            concept_scheme=ConceptScheme("http://id.trees.org"),
        )
        sql_provider = _round_trip(session, provider)

        larch = sql_provider.get_by_id("1")
        assert larch.extra_data is None
        assert larch.labels[0].extra_data is None
        assert sql_provider.concept_scheme.extra_data is None
