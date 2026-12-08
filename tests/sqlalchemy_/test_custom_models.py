"""
A user replaces the default models with a set of their own, built from the
mixins, with an author on every label.
"""

import pytest
from rdflib import Graph
from rdflib import Literal
from rdflib import URIRef
from rdflib.namespace import DCTERMS
from sqlalchemy import create_engine
from sqlalchemy import select
from sqlalchemy.orm import Session

from skosprovider.provider import MemoryProvider
from skosprovider.skos import Collection
from skosprovider.skos import Concept
from skosprovider.skos import ConceptScheme
from skosprovider.skos import Label
from skosprovider.sqlalchemy import models
from skosprovider.sqlalchemy.dumper import import_provider
from skosprovider.sqlalchemy.models import Initialiser
from skosprovider.sqlalchemy.provider import SQLAlchemyProvider
from skosprovider.sqlalchemy.scripts import calc_visitation
from skosprovider.sqlalchemy.scripts import init_skos_db
from skosprovider.sqlalchemy.visitation import VisitationCalculator
from . import custom_models

LABEL_URI = "http://id.trees.org/labels/1"


class AuthorProvider(SQLAlchemyProvider):
    model_classes = custom_models.MODEL_CLASSES


def author_loader(row, skos_object):
    if not isinstance(row, custom_models.Label) or row.author is None:
        return None
    graph = Graph()
    graph.add((URIRef(row.uri), DCTERMS.creator, Literal(row.author)))
    return graph


def author_dumper(skos_object):
    if not isinstance(skos_object, Label) or skos_object.extra_data is None:
        return None
    author = skos_object.extra_data.value(URIRef(skos_object.uri), DCTERMS.creator)
    return {"author": str(author)}


def _provider():
    extra_data = Graph()
    extra_data.add((URIRef(LABEL_URI), DCTERMS.creator, Literal("Jane Doe")))
    return MemoryProvider(
        {"id": "TREES"},
        [
            Concept(
                "1",
                labels=[Label("Trees", uri=LABEL_URI, extra_data=extra_data)],
                narrower=["2"],
            ),
            Concept(
                "2",
                labels=[Label("Larch")],
                broader=["1"],
                member_of=["3"],
                matches={"close": ["http://vocab.getty.edu/aat/300343604"]},
            ),
            Collection("3", labels=[Label("Conifers")], members=["2"]),
        ],
        concept_scheme=ConceptScheme("http://id.trees.org"),
    )


@pytest.fixture
def custom_engine(request):
    engine = create_engine(request.config.getoption("--sqlalchemy_url"))
    custom_models.Base.metadata.create_all(engine)
    yield engine
    custom_models.Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def custom_session(custom_engine):
    with Session(custom_engine) as session:
        Initialiser(session, custom_models.MODEL_CLASSES).init_all()
        yield session
        session.rollback()


@pytest.fixture
def provider(custom_session):
    cs = import_provider(
        _provider(),
        custom_session,
        extra_data_dumper=author_dumper,
        model_classes=custom_models.MODEL_CLASSES,
    )
    custom_session.commit()
    conceptscheme_id = cs.id
    custom_session.expunge_all()
    return AuthorProvider(
        {"id": "TREES", "conceptscheme_id": conceptscheme_id},
        custom_session,
        extra_data_loader=author_loader,
    )


class TestBuildModels:
    def test_builds_every_model(self):
        classes = custom_models.MODEL_CLASSES
        assert 13 == len(classes)
        for default, model in classes.items():
            assert default.__name__ == model.__name__
            assert default is not model
            assert issubclass(model, custom_models.Base)
        assert issubclass(classes[models.Concept], classes[models.Thing])
        assert issubclass(classes[models.Collection], classes[models.Thing])

    def test_uses_given_model(self):
        assert custom_models.Label is custom_models.MODEL_CLASSES[models.Label]
        assert "author" in custom_models.Label.__table__.columns
        assert "author" not in models.Label.__table__.columns

    def test_builds_from_given_mixin(self):
        conceptscheme = custom_models.MODEL_CLASSES[models.ConceptScheme]
        assert issubclass(conceptscheme, custom_models.PublisherConceptSchemeMixin)
        assert "publisher" in conceptscheme.__table__.columns
        assert "publisher" not in models.ConceptScheme.__table__.columns


class TestCustomModels:
    def test_import_uses_custom_models(self, provider, custom_session):
        label = custom_session.execute(
            select(custom_models.Label).where(custom_models.Label.uri == LABEL_URI)
        ).scalar_one()
        assert "Jane Doe" == label.author

    def test_round_trip(self, provider):
        label = provider.get_by_id("1").labels[0]
        assert Literal("Jane Doe") == label.extra_data.value(
            URIRef(LABEL_URI), DCTERMS.creator
        )
        assert provider.get_by_id("2").labels[0].extra_data is None

    def test_relations(self, provider):
        larch = provider.get_by_id("2")
        assert ["1"] == larch.broader
        assert ["3"] == larch.member_of
        assert ["http://vocab.getty.edu/aat/300343604"] == larch.matches["close"]
        assert ["2"] == provider.get_by_id("3").members

    def test_top_and_find(self, provider):
        assert ["1"] == [c["id"] for c in provider.get_top_concepts()]
        assert {"1", "3"} == {c["id"] for c in provider.get_top_display()}
        assert ["2"] == [
            c["id"]
            for c in provider.find(
                {"matches": {"uri": "http://vocab.getty.edu/aat/300343604"}}
            )
        ]

    def test_expand_visit(self, provider, custom_session):
        conceptscheme = custom_session.get(
            custom_models.ConceptScheme, provider.conceptscheme_id
        )
        calculator = VisitationCalculator(custom_session, custom_models.MODEL_CLASSES)
        for v in calculator.visit(conceptscheme):
            custom_session.add(
                custom_models.Visitation(
                    conceptscheme=conceptscheme,
                    concept_id=v["id"],
                    lft=v["lft"],
                    rght=v["rght"],
                    depth=v["depth"],
                )
            )
        custom_session.commit()
        provider.expand_strategy = "visit"
        assert {"1", "2"} == set(provider.expand("1"))


class TestScripts:
    def test_init_and_calc_visitation(self, tmp_path):
        url = f"sqlite:///{tmp_path / 'skos.db'}"
        option = ["--models", f"{custom_models.__name__}:MODEL_CLASSES"]
        init_skos_db.main(["init_skos_db", url, *option])
        engine = create_engine(url)
        with Session(engine) as session:
            assert session.get(custom_models.LabelType, "prefLabel") is not None
            cs = import_provider(
                _provider(), session, model_classes=custom_models.MODEL_CLASSES
            )
            session.commit()
            conceptscheme_id = cs.id
        calc_visitation.main(["calc_visitation", url, str(conceptscheme_id), *option])
        # A second run replaces the visitation of the first.
        calc_visitation.main(["calc_visitation", url, str(conceptscheme_id), *option])
        with Session(engine) as session:
            depths = session.execute(
                select(custom_models.Visitation.depth).order_by(
                    custom_models.Visitation.lft
                )
            ).scalars()
            assert [1, 2] == list(depths)
        engine.dispose()

    def test_models_without_name(self, tmp_path, capsys):
        url = f"sqlite:///{tmp_path / 'skos.db'}"
        with pytest.raises(SystemExit):
            init_skos_db.main(["init_skos_db", url, "--models", "mypkg.models"])
        assert "is not of the form package.module:NAME" in capsys.readouterr().err

    def test_calc_visitation_unexisting_conceptscheme(self, tmp_path):
        url = f"sqlite:///{tmp_path / 'skos.db'}"
        init_skos_db.main(["init_skos_db", url])
        with pytest.raises(SystemExit):
            calc_visitation.main(["calc_visitation", url, "404"])
