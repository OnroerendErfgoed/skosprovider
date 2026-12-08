import pytest
from rdflib import Graph
from rdflib import Literal
from rdflib import URIRef
from rdflib.namespace import SKOS
from sqlalchemy import event

from skosprovider.csv.dumper import csv_dumper
from skosprovider.dictionary.dumper import dict_dumper
from skosprovider.exceptions import ConceptSchemeException
from skosprovider.exceptions import ExtraDataException
from skosprovider.jsonld.dumper import to_jsonld
from skosprovider.rdf.dumper import rdf_dumper
from skosprovider.skos import Collection
from skosprovider.skos import Concept
from skosprovider.skos import ConceptScheme
from skosprovider.skos import Note
from skosprovider.sqlalchemy import models
from skosprovider.sqlalchemy.provider import SQLAlchemyProvider
from skosprovider.uri import UriPatternGenerator
from .conftest import create_visitation


def _ref(id_, label, type_="concept"):
    return {
        "id": id_,
        "uri": f"urn:x-skosprovider:test:{id_}",
        "type": type_,
        "label": label,
    }


@pytest.fixture
def provider(data_session):
    return SQLAlchemyProvider(
        {"id": "SOORTEN", "conceptscheme_id": 1},
        data_session,
        uri_generator=UriPatternGenerator("urn:x-skosprovider-sa:test:%s"),
    )


@pytest.fixture
def count_queries(engine):
    """Count the queries sent to the database."""
    queries = []

    def before_cursor_execute(conn, cursor, statement, *args):
        queries.append(statement)

    event.listen(engine, "before_cursor_execute", before_cursor_execute)
    yield queries
    event.remove(engine, "before_cursor_execute", before_cursor_execute)


class TestSQLAlchemyProvider:
    def test_session_maker(self, data_session, session_maker):
        provider = SQLAlchemyProvider(
            {"id": "SOORTEN", "conceptscheme_id": 1}, session_maker
        )
        cs = provider.concept_scheme
        assert "urn:x-skosprovider:test" == cs.uri
        assert "en" in cs.languages
        assert "nl" in cs.languages

    def test_default_recurse_strategy(self, provider):
        assert "recurse" == provider.expand_strategy

    def test_instance_scopes(self, provider):
        assert "single" in provider.allowed_instance_scopes
        assert "threaded_thread" in provider.allowed_instance_scopes

    def test_override_expand_strategy(self, data_session):
        provider = SQLAlchemyProvider(
            {"id": "SOORTEN", "conceptscheme_id": 1},
            data_session,
            expand_strategy="visit",
        )
        assert "visit" == provider.expand_strategy

    def test_set_invalid_expand_strategy(self, data_session):
        with pytest.raises(ValueError):
            SQLAlchemyProvider(
                {"id": "SOORTEN", "conceptscheme_id": 1},
                data_session,
                expand_strategy="invalid",
            )

    def test_provider_without_cs_id(self, data_session):
        with pytest.raises(ValueError):
            SQLAlchemyProvider({"id": "SOORTEN"}, data_session)

    def test_get_vocabulary_id(self, provider):
        assert "SOORTEN" == provider.get_vocabulary_id()

    def test_set_uri_generator(self, data_session):
        provider = SQLAlchemyProvider(
            {"id": "SOORTEN", "conceptscheme_id": 1},
            data_session,
            uri_generator=UriPatternGenerator("http://id.example.com/trees/%s"),
        )
        assert "http://id.example.com/trees/1" == provider.uri_generator.generate(id=1)

    def test_gen_uri(self, data_session):
        provider = SQLAlchemyProvider(
            {"id": "SOORTEN", "conceptscheme_id": 99},
            data_session,
            uri_generator=UriPatternGenerator("http://id.example.com/trees/%s"),
        )
        c1 = models.Concept(
            concept_id="1",
            conceptscheme=models.ConceptScheme(
                id=99, uri="http://id.example.com/trees"
            ),
        )
        data_session.add(c1)
        data_session.commit()
        assert c1.uri is None
        c2 = provider.get_by_id(1)
        assert c2.uri == "http://id.example.com/trees/1"

    def test_concept_scheme(self, provider):
        cs = provider.concept_scheme
        assert isinstance(cs, ConceptScheme)
        assert "urn:x-skosprovider:test" == cs.uri
        assert 2 == len(cs.languages)
        assert "en" in cs.languages

    def test_concept_scheme_is_cached(self, provider):
        assert provider._conceptscheme is None
        cs = provider.concept_scheme
        assert provider._conceptscheme == cs

    def test_concept_scheme_default_language(self, data_session):
        provider = SQLAlchemyProvider(
            {"id": "SOORTEN", "conceptscheme_id": 1, "default_language": "nl"},
            data_session,
        )
        assert provider._conceptscheme is None
        assert "nl" == provider.concept_scheme.default_language

    def test_concept_scheme_unexisting(self, data_session):
        provider = SQLAlchemyProvider(
            {"id": "SOORTEN", "conceptscheme_id": 404}, data_session
        )
        with pytest.raises(ConceptSchemeException):
            provider.concept_scheme

    def test_get_concept_by_id(self, provider):
        con = provider.get_by_id(1)
        assert isinstance(con, Concept)
        assert "1" == con.id
        assert ["3"] == con.related
        assert ["2", "8"] == sorted(con.subordinate_arrays)

    def test_concept_has_concept_scheme(self, provider):
        con = provider.get_by_id(1)
        assert isinstance(con.concept_scheme, ConceptScheme)
        assert "urn:x-skosprovider:test" == con.concept_scheme.uri

    def test_get_concept_by_id_string(self, provider):
        con = provider.get_by_id("1")
        assert isinstance(con, Concept)
        assert "1" == con.id
        assert ["3"] == con.related
        assert ["2", "8"] == sorted(con.subordinate_arrays)

    def test_get_unexisting_by_id(self, provider):
        assert provider.get_by_id(404) is False

    def test_get_concept_by_uri(self, provider):
        cona = provider.get_by_id(1)
        conb = provider.get_by_uri("urn:x-skosprovider:test:1")
        assert cona.id == conb.id
        assert cona.uri == conb.uri

    def test_get_unexisting_by_uri(self, provider):
        assert provider.get_by_uri("urn:x-skosprovider:test:404") is False

    def test_concept_has_correct_note(self, provider):
        cath = provider.get_by_id(4)
        assert len(cath.notes) == 1
        assert isinstance(cath.notes[0], Note)

    def test_concept_has_matches(self, provider):
        cath = provider.get_by_id(4)
        assert len(cath.matches.keys()) == 5
        assert len(cath.matches["close"]) == 1
        assert cath.matches["close"][0] == "http://vocab.getty.edu/aat/300007501"

    def test_get_collection_by_id(self, provider):
        col = provider.get_by_id(2)
        assert isinstance(col, Collection)
        assert "2" == col.id
        assert ["4", "6"] == sorted(col.members)
        assert ["1"] == col.superordinates
        assert col.infer_concept_relations is True

    def test_collection_without_inference(self, provider):
        assert provider.get_by_id(8).infer_concept_relations is False

    def test_collection_has_no_matches(self, provider):
        col = provider.get_by_id(2)
        assert not hasattr(col, "matches")

    def test_get_collection_by_uri(self, provider):
        cola = provider.get_by_id(2)
        colb = provider.get_by_uri("urn:x-skosprovider:test:2")
        assert isinstance(colb, Collection)
        assert cola.id == colb.id
        assert cola.uri == colb.uri

    def test_get_by_ids(self, provider):
        result = provider.get_by_ids([4, "2", 404, "1"])
        assert ["4", "2", "1"] == [c.id for c in result]
        assert isinstance(result[1], Collection)
        assert ["3"] == result[2].related

    def test_get_by_ids_number_of_queries(self, provider, count_queries):
        provider.concept_scheme
        count_queries.clear()
        ids = [c["id"] for c in provider.get_all()]
        count_queries.clear()
        assert 9 == len(provider.get_by_ids(ids))
        # One query for the concepts and collections, one per subclass and one
        # per relationship in thing_query, however many there are.
        assert 14 == len(count_queries)

    def test_get_all(self, provider):
        all = provider.get_all()
        assert len(all) == 9
        assert _ref("1", "Churches") in all
        assert _ref("2", "Churches by function", "collection") in all
        assert _ref("3", "Chapels") in all
        assert _ref("4", "Cathedrals") in all
        assert _ref("5", "Boomkapellen") in all
        assert _ref("6", "Parochiekerken") in all
        assert _ref("7", "Hulpkerken") in all

    def test_get_all_label_in_language(self, provider):
        all = provider.get_all(language="nl")
        assert _ref("1", "Kerken") in all

    def test_get_all_sorted_id_desc(self, provider):
        all = provider.get_all(sort="id", sort_order="desc")
        assert len(all) == 9
        assert ["9", "8", "7", "6", "5", "4", "3", "2", "1"] == [c["id"] for c in all]

    def test_get_all_sorted_label(self, provider):
        all = provider.get_all(sort="label")
        assert [
            "Boomkapellen",
            "Cathedrals",
            "Chapels",
            "Churches",
            "Churches by function",
            "Churchtowers",
            "Hulpkerken",
            "Parochiekerken",
            "Parts of churches",
        ] == [c["label"] for c in all]

    def test_get_all_sorted_sortlabel_desc(self, provider):
        all = provider.get_all(sort="sortlabel", sort_order="desc")
        assert [
            "Parts of churches",
            "Parochiekerken",
            "Hulpkerken",
            "Churchtowers",
            "Churches",
            "Chapels",
            "Cathedrals",
            "Boomkapellen",
            "Churches by function",
        ] == [c["label"] for c in all]

    def test_get_top_concepts(self, provider):
        all = provider.get_top_concepts()
        assert len(all) == 3
        assert _ref("1", "Churches") in all
        assert _ref("3", "Chapels") in all
        assert _ref("9", "Churchtowers") in all

    def test_get_top_concepts_sort_uri_desc(self, provider):
        all = provider.get_top_concepts(sort="uri", sort_order="desc")
        assert [
            "urn:x-skosprovider:test:9",
            "urn:x-skosprovider:test:3",
            "urn:x-skosprovider:test:1",
        ] == [c["uri"] for c in all]

    def test_get_top_display(self, provider):
        all = provider.get_top_display()
        assert len(all) == 2
        assert _ref("3", "Chapels") in all
        assert _ref("1", "Churches") in all

    def test_get_top_display_british_sort_label_desc(self, provider):
        all = provider.get_top_display(
            language="en-GB", sort="label", sort_order="desc"
        )
        assert ["Churches", "Chapels"] == [c["label"] for c in all]

    def test_get_children_display_unexisting(self, provider):
        assert provider.get_children_display(700) is False

    def test_get_children_display_collection(self, provider):
        children = provider.get_children_display(2)
        assert len(children) == 2
        assert _ref("4", "Cathedrals") in children

    def test_get_children_display_collection_sort_id(self, provider):
        children = provider.get_children_display(2, sort="id")
        assert ["4", "6"] == [c["id"] for c in children]

    def test_get_children_display_concept_with_narrower_collection(self, provider):
        children = provider.get_children_display(1)
        assert len(children) == 2
        assert _ref("2", "Churches by function", "collection") in children

    def test_get_children_display_concept_with_narrower_concept(self, provider):
        children = provider.get_children_display(3)
        assert [_ref("5", "Boomkapellen")] == children

    def test_get_children_display_concept_with_no_narrower(self, provider):
        assert [] == provider.get_children_display(4)

    def test_find_all(self, provider):
        assert len(provider.find({})) == 9

    def test_find_type_all(self, provider):
        assert len(provider.find({"type": "all"})) == 9

    def test_find_type_concept(self, provider):
        all = provider.find({"type": "concept"})
        assert len(all) == 7
        assert _ref("2", "Churches by function", "collection") not in all

    def test_find_type_concept_sorted_uri_desc(self, provider):
        all = provider.find({"type": "concept"}, sort="uri", sort_order="desc")
        assert ["9", "7", "6", "5", "4", "3", "1"] == [c["id"] for c in all]

    def test_find_type_collection(self, provider):
        all = provider.find({"type": "collection"})
        assert len(all) == 2
        assert _ref("2", "Churches by function", "collection") in all
        assert _ref("8", "Parts of churches", "collection") in all

    def test_find_label_kerken(self, provider):
        all = provider.find({"label": "kerken"})
        assert len(all) == 3
        assert _ref("1", "Churches") in all
        assert _ref("6", "Parochiekerken") in all
        assert _ref("7", "Hulpkerken") in all

    def test_find_label_wildcards_are_literal(self, provider):
        assert [] == provider.find({"label": "_"})
        assert [] == provider.find({"label": "%"})

    def test_find_label_churches_type_concept(self, provider):
        all = provider.find({"label": "churches", "type": "concept"})
        assert [_ref("1", "Churches")] == all

    def test_find_collection_unexisting(self, provider):
        with pytest.raises(ValueError):
            provider.find({"collection": {"id": 404}})

    def test_find_collection_2_depth_default_members(self, provider):
        nodepth = provider.find({"collection": {"id": 2}})
        depth = provider.find({"collection": {"id": "2", "depth": "members"}})
        assert len(depth) == len(nodepth)

    def test_find_collection_2_depth_all(self, provider):
        all = provider.find({"collection": {"id": "2", "depth": "all"}})
        assert len(all) == 3
        assert _ref("4", "Cathedrals") in all
        assert _ref("6", "Parochiekerken") in all
        assert _ref("7", "Hulpkerken") in all

    def test_find_collection_2_depth_members(self, provider):
        all = provider.find({"collection": {"id": "2", "depth": "members"}})
        assert len(all) == 2
        assert _ref("4", "Cathedrals") in all
        assert _ref("6", "Parochiekerken") in all

    def test_find_matches_no_uri(self, provider):
        with pytest.raises(ValueError):
            provider.find({"matches": {}})

    def test_find_matches_none(self, provider):
        all = provider.find(
            {"matches": {"uri": "http://vocab.getty.edu/aat/notpresent"}}
        )
        assert len(all) == 0

    def test_find_matches_one(self, provider):
        all = provider.find(
            {"matches": {"uri": "http://vocab.getty.edu/aat/300007501"}}
        )
        assert [_ref("4", "Cathedrals")] == all

    def test_find_matches_one_close(self, provider):
        all = provider.find(
            {
                "matches": {
                    "type": "close",
                    "uri": "http://vocab.getty.edu/aat/300007501",
                }
            }
        )
        assert [_ref("4", "Cathedrals")] == all

    def test_find_matches_one_close_inherits_exact(self, provider):
        all = provider.find(
            {
                "matches": {
                    "type": "close",
                    "uri": "http://vocab.getty.edu/aat/300003625",
                }
            }
        )
        assert [_ref("9", "Churchtowers")] == all

    def test_expand_concept(self, provider):
        assert {"1", "4", "6", "7"} == set(provider.expand(1))

    def test_expand_collection(self, provider):
        assert {"4", "6", "7"} == set(provider.expand(2))

    def test_expand_collection_without_inference(self, provider):
        assert ["9"] == provider.expand(8)

    def test_expand_concept_without_narrower(self, provider):
        assert ["5"] == provider.expand(5)

    def test_expand_unexisting(self, provider):
        assert provider.expand(404) is False


class TestSQLAlchemyProviderExtraData:
    def test_loader_receives_models(self, data_session):
        calls = []

        def loader(row, skos_object):
            calls.append((type(row).__name__, type(skos_object).__name__))
            if isinstance(skos_object, Concept):
                graph = Graph()
                graph.add(
                    (URIRef(skos_object.uri), SKOS.notation, Literal(row.concept_id))
                )
                return graph
            return None

        provider = SQLAlchemyProvider(
            {"id": "SOORTEN", "conceptscheme_id": 1},
            data_session,
            extra_data_loader=loader,
        )
        cathedrals = provider.get_by_id(4)
        assert ("Concept", "Concept") in calls
        assert ("Label", "Label") in calls
        assert ("Note", "Note") in calls
        assert ("ConceptScheme", "ConceptScheme") in calls
        assert (
            URIRef("urn:x-skosprovider:test:4"),
            SKOS.notation,
            Literal("4"),
        ) in cathedrals.extra_data
        assert provider.get_by_id(2).extra_data is None

    def test_loader_error(self, data_session):
        def loader(row, skos_object):
            raise RuntimeError("boom")

        provider = SQLAlchemyProvider(
            {"id": "SOORTEN", "conceptscheme_id": 1},
            data_session,
            extra_data_loader=loader,
        )
        with pytest.raises(ExtraDataException):
            provider.get_by_id(4)


class TestSQLAlchemyProviderExpandVisit:
    @pytest.fixture
    def provider(self, data_session):
        create_visitation(data_session)
        return SQLAlchemyProvider(
            {"id": "SOORTEN", "conceptscheme_id": 1},
            data_session,
            expand_strategy="visit",
        )

    def test_expand_concept_visit(self, provider):
        assert {"1", "4", "6", "7"} == set(provider.expand(1))

    def test_expand_collection_visit(self, provider):
        assert {"4", "6", "7"} == set(provider.expand(2))

    def test_expand_collection_without_inference_visit(self, provider):
        assert ["9"] == provider.expand(8)

    def test_expand_concept_without_narrower_visit(self, provider):
        assert ["4"] == provider.expand(4)

    def test_expand_unexisting_visit(self, provider):
        assert provider.expand(404) is False


class TestSQLAlchemyProviderExpandVisitSeveralBroaders:
    @pytest.fixture
    def provider(self, data_session):
        hulpkerken = data_session.get(models.Concept, 70)
        hulpkerken.broader_concepts.add(data_session.get(models.Concept, 30))
        data_session.commit()
        create_visitation(data_session)
        return SQLAlchemyProvider(
            {"id": "SOORTEN", "conceptscheme_id": 1},
            data_session,
            expand_strategy="visit",
        )

    def test_expand_concept(self, provider):
        assert ["7"] == provider.expand(7)

    def test_expand_broader_concept(self, provider):
        assert {"3", "5", "7"} == set(provider.expand(3))

    def test_find_in_collection(self, provider):
        found = provider.find({"collection": {"id": 2, "depth": "all"}})
        assert {"4", "6", "7"} == {c["id"] for c in found}


class TestSQLAlchemyProviderExpandVisitNoVisitation:
    @pytest.fixture
    def provider(self, session):
        return SQLAlchemyProvider(
            {"id": "SOORTEN", "conceptscheme_id": 1},
            session,
            expand_strategy="visit",
        )

    def test_expand_concept(self, provider):
        assert not provider.expand(1)

    def test_expand_collection_visit(self, provider):
        assert not provider.expand(2)

    def test_expand_unexisting_visit(self, provider):
        assert not provider.expand(404)


class TestDumpSQLAlchemyProvider:
    """The dumpers load a whole provider with a fixed number of queries."""

    @staticmethod
    def _provider(session, count):
        from skosprovider.dictionary.provider import DictionaryProvider
        from skosprovider.sqlalchemy.dumper import import_provider

        concepts = [
            {
                "id": str(i),
                "labels": [{"label": f"Tree {i}", "language": "en"}],
                "notes": [{"note": "A tree.", "language": "en"}],
                "broader": [] if i == 0 else ["0"],
                "narrower": [str(j) for j in range(1, count)] if i == 0 else [],
                "related": [] if i < 2 else [str(i - 1)],
                "member_of": ["c"],
            }
            for i in range(count)
        ]
        collection = {
            "id": "c",
            "type": "collection",
            "members": [str(i) for i in range(count)],
        }
        cs = import_provider(
            DictionaryProvider(
                {"id": "TREES"},
                concepts + [collection],
                concept_scheme=ConceptScheme("http://id.trees.org"),
            ),
            session,
        )
        session.commit()
        conceptscheme_id = cs.id
        session.expunge_all()
        return SQLAlchemyProvider(
            {"id": "TREES", "conceptscheme_id": conceptscheme_id}, session
        )

    @pytest.mark.parametrize("dump", [rdf_dumper, to_jsonld, dict_dumper, csv_dumper])
    def test_number_of_queries_does_not_grow(self, session, count_queries, dump):
        def queries_to_dump(provider):
            count_queries.clear()
            dump(provider)
            return len(count_queries)

        few = queries_to_dump(self._provider(session, 3))
        many = queries_to_dump(self._provider(session, 30))
        assert few == many
