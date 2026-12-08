import pytest

from skosprovider.dictionary.provider import DictionaryProvider
from skosprovider.sqlalchemy.dumper import import_provider
from skosprovider.sqlalchemy.models import Concept as ConceptModel
from skosprovider.sqlalchemy.models import ConceptScheme as ConceptSchemeModel
from skosprovider.sqlalchemy.visitation import VisitationCalculator
from .test_dumper import _get_buildings
from .test_dumper import _get_geo
from .test_dumper import _get_menu


@pytest.fixture
def cs(session):
    cs = ConceptSchemeModel(id=1, uri="urn:x-skosprovider:cs:1")
    session.add(cs)
    return cs


def _visit(session, cs, provider):
    import_provider(provider, session, cs)
    return VisitationCalculator(session).visit(cs)


class TestVisitationCalculator:
    def test_empty_provider(self, session, cs):
        assert [] == _visit(session, cs, DictionaryProvider({"id": "EMPTY"}, []))

    def test_menu(self, session, cs):
        visit = _visit(session, cs, _get_menu())
        assert 11 == len(visit)
        for v in visit:
            assert v["lft"] + 1 == v["rght"]
            assert 1 == v["depth"]

    def test_menu_sorted(self, session, cs):
        visit = _visit(session, cs, _get_menu())
        assert list(range(1, 23, 2)) == [v["lft"] for v in visit]

    def test_geo(self, session, cs):
        visit = _visit(session, cs, _get_geo())
        assert 10 == len(visit)
        world = visit[0]
        assert "1" == session.get(ConceptModel, world["id"]).concept_id
        assert 1 == world["lft"]
        assert 20 == world["rght"]
        assert 1 == world["depth"]

    def test_buildings(self, session, cs):
        visit = _visit(session, cs, _get_buildings())
        assert len(visit) == 5
        # The castle is present twice, under both its broader concepts.
        ids = [session.get(ConceptModel, v["id"]).concept_id for v in visit]
        assert 2 == ids.count("2")
