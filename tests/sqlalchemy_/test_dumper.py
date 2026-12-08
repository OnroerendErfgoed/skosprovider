import csv
import json
import os

import pytest
from sqlalchemy import select

from skosprovider.csv.provider import SimpleCsvProvider
from skosprovider.dictionary.dumper import dict_dumper
from skosprovider.dictionary.provider import DictionaryProvider
from skosprovider.exceptions import ExtraDataException
from skosprovider.skos import ConceptScheme
from skosprovider.sqlalchemy.dumper import import_provider
from skosprovider.sqlalchemy.models import Collection as CollectionModel
from skosprovider.sqlalchemy.models import Concept as ConceptModel
from skosprovider.sqlalchemy.models import ConceptScheme as ConceptSchemeModel
from skosprovider.sqlalchemy.models import Label as LabelModel
from skosprovider.sqlalchemy.models import Language as LanguageModel
from skosprovider.sqlalchemy.models import Thing as ThingModel
from skosprovider.sqlalchemy.provider import SQLAlchemyProvider
from skosprovider.uri import UriPatternGenerator

DATA_DIR = os.path.join(os.path.dirname(__file__), os.pardir, "data")


def _get_menu():
    with open(os.path.join(DATA_DIR, "menu.csv")) as ifile:
        return SimpleCsvProvider({"id": "MENU"}, csv.reader(ifile))


def _get_geo():
    def concept(id_, label, **kwargs):
        return {
            "id": id_,
            "labels": [{"type": "prefLabel", "language": "en", "label": label}],
            **kwargs,
        }

    return DictionaryProvider(
        {"id": "GEOGRAPHY"},
        [
            concept("1", "World", narrower=[2, 3]),
            concept(2, "Europe", narrower=[4, 5, 10], broader=[1]),
            concept(3, "North-America", narrower=[6], broader=[1]),
            concept(4, "Belgium", narrower=[7, 8, 9], broader=[2], related=[10]),
            concept(5, "United Kingdom", broader=[2]),
            concept(6, "United States of America", broader=[3]),
            {
                "id": 7,
                "labels": [
                    {"type": "prefLabel", "language": "en", "label": "Flanders"},
                    {"type": "prefLabel", "language": "nl-BE", "label": "Vlaanderen"},
                ],
                "broader": [4],
            },
            concept(8, "Brussels", broader=[4]),
            concept(9, "Wallonie", broader=[4]),
            {
                "id": 10,
                "labels": [
                    {"type": "prefLabel", "language": "nl", "label": "Nederland"}
                ],
                "related": [4],
            },
            {
                "id": "333",
                "type": "collection",
                "labels": [
                    {
                        "type": "prefLabel",
                        "language": "en",
                        "label": "Places where dutch is spoken",
                    }
                ],
                "members": ["4", "7", 8, 10],
            },
        ],
    )


def _get_buildings():
    return DictionaryProvider(
        {"id": "BUILDINGS"},
        [
            {
                "id": "1",
                "labels": [
                    {"type": "prefLabel", "language": "en", "label": "Fortifications"}
                ],
                "narrower": [2],
                "matches": {"exact": ["http://vocab.getty.edu/aat/300006888"]},
            },
            {
                "id": "2",
                "labels": [{"type": "prefLabel", "language": "en", "label": "Castle"}],
                "broader": [1, 3],
                "matches": {"broad": ["http://vocab.getty.edu/aat/300006888"]},
            },
            {
                "id": "3",
                "labels": [
                    {"type": "prefLabel", "language": "en", "label": "Habitations"}
                ],
                "narrower": [2, 4],
                "matches": {"close": ["http://vocab.getty.edu/aat/300005425"]},
            },
            {
                "id": "4",
                "labels": [
                    {"type": "prefLabel", "language": "en", "label": "Huts"},
                    {"type": "prefLabel", "language": None, "label": "Hutten"},
                ],
                "broader": [3],
                "matches": {"exact": ["http://vocab.getty.edu/aat/300004824"]},
            },
        ],
        concept_scheme=ConceptScheme(uri="https://id.buildings.org"),
        uri_generator=UriPatternGenerator("https://id.buildings.org/%s"),
    )


def _get_materials():
    return DictionaryProvider(
        {"id": "MATERIALS"},
        [
            {
                "id": "1",
                "labels": [
                    {"type": "prefLabel", "language": "en", "label": "Cardboard"}
                ],
                "narrower": [2],
                "related": [3],
                "subordinate_arrays": [56],
            },
            {
                "id": "789",
                "type": "collection",
                "labels": [
                    {"type": "prefLabel", "language": "en", "label": "Wood by Tree"}
                ],
                "members": [654],
            },
        ],
        concept_scheme=ConceptScheme(uri="https://id.materials.org"),
        uri_generator=UriPatternGenerator("https://id.materials.org/%s"),
    )


def _get_heritage_types():
    with open(os.path.join(DATA_DIR, "typologie.js")) as f:
        typology_data = json.load(f)["typologie"]
    return DictionaryProvider(
        {"id": "HERITAGE_TYPES"},
        typology_data,
        uri_generator=UriPatternGenerator(
            "https://id.erfgoed.net/thesauri/erfgoedtypes/%s"
        ),
        concept_scheme=ConceptScheme(
            uri="https://id.erfgoed.net/thesauri/erfgoedtypes",
            labels=[
                {"label": "Erfgoedtypes", "type": "prefLabel", "language": "nl-BE"},
                {"label": "Heritagetypes", "type": "prefLabel", "language": "en"},
            ],
            notes=[
                {
                    "note": "Different types of heritage.",
                    "type": "definition",
                    "language": "en",
                },
                {
                    "note": "Verschillende types van erfgoed.",
                    "type": "definition",
                    "language": "nl",
                },
            ],
            languages=["nl", "en"],
        ),
    )


def _get_event_types():
    with open(os.path.join(DATA_DIR, "gebeurtenis.js")) as f:
        event_data = json.load(f)["gebeurtenis"]
    return DictionaryProvider(
        {"id": "EVENT_TYPES"},
        event_data,
        uri_generator=UriPatternGenerator(
            "https://id.erfgoed.net/thesauri/gebeurtenistypes/%s"
        ),
    )


def _get_concept(session, cs, concept_id, model=ConceptModel):
    return session.execute(
        select(model).where(model.conceptscheme == cs, model.concept_id == concept_id)
    ).scalar_one()


@pytest.fixture
def cs(session):
    cs = ConceptSchemeModel(id=68, uri="urn:x-skosprovider:cs:68")
    session.add(cs)
    return cs


class TestImportProvider:
    def test_empty_provider(self, session, cs):
        import_provider(DictionaryProvider({"id": "EMPTY"}, []), session, cs)
        assert cs == session.get(ConceptSchemeModel, 68)

    def test_string_concept_id_provider(self, session, cs):
        provider = DictionaryProvider(
            {"id": "EMPTY"},
            [{"id": "manual-1", "uri": "urn:x-skosprovider:manual/manual-1"}],
        )
        import_provider(provider, session, cs)
        assert ["manual-1"] == [c.concept_id for c in cs.concepts]

    def test_menu(self, session, cs):
        import_provider(_get_menu(), session, cs)
        lobster = _get_concept(session, cs, "11")
        assert "urn:x-skosprovider:menu:11" == lobster.uri
        assert "Lobster Thermidor" == str(lobster.label())
        assert 1 == len(lobster.notes)

    def test_geo(self, session, cs):
        import_provider(_get_geo(), session, cs)
        session.expire_all()
        world = _get_concept(session, cs, "1")
        assert "urn:x-skosprovider:geography:1" == world.uri
        assert "World" == str(world.label("en"))
        assert 1 == len(world.labels)
        assert 2 == len(world.narrower_concepts)

        dutch = _get_concept(session, cs, "333", CollectionModel)
        assert "urn:x-skosprovider:geography:333" == dutch.uri
        assert "collection" == dutch.type
        assert 1 == len(dutch.labels)
        assert 4 == len(dutch.members)

        netherlands = _get_concept(session, cs, "10")
        assert "concept" == netherlands.type
        assert "2" == netherlands.broader_concepts.pop().concept_id
        assert 1 == len(netherlands.related_concepts)

    def test_buildings(self, session, cs):
        import_provider(_get_buildings(), session, cs)
        castle = _get_concept(session, cs, "2")
        assert 2 == len(castle.broader_concepts)
        hut = _get_concept(session, cs, "4")
        assert 1 == len(hut.broader_concepts)
        assert 1 == len(hut.matches)
        assert "exactMatch" == hut.matches[0].matchtype_id
        assert "http://vocab.getty.edu/aat/300004824" == hut.matches[0].uri

    def test_duplicate_match(self, session, cs):
        uri = "http://vocab.getty.edu/aat/300004824"
        provider = DictionaryProvider(
            {"id": "MATCHES"}, [{"id": "1", "matches": {"close": [uri, uri]}}]
        )
        import_provider(provider, session, cs)
        session.flush()
        assert [uri] == [m.uri for m in _get_concept(session, cs, "1").matches]

    def test_conceptscheme_has_language(self, session, cs):
        cs.languages.append(session.get(LanguageModel, "nl"))
        provider = DictionaryProvider(
            {"id": "LANGUAGES"},
            [],
            concept_scheme=ConceptScheme("urn:x-skosprovider:cs:68", languages=["nl"]),
        )
        import_provider(provider, session, cs)
        session.flush()
        assert ["nl"] == [language.id for language in cs.languages]

    def test_conceptscheme_is_optional(self, session):
        cs = import_provider(_get_buildings(), session)
        assert "https://id.buildings.org" == cs.uri
        assert 2 == len(_get_concept(session, cs, "2").broader_concepts)

    def test_heritage_types(self, session, cs):
        import_provider(_get_heritage_types(), session, cs)
        bomen = _get_concept(session, cs, "72")
        assert 2 == len(bomen.narrower_collections)
        assert 2 == len(cs.labels)
        assert "Erfgoedtypes" == cs.label("nl").label
        assert 2 == len(cs.notes)
        assert 2 == len(cs.languages)

    def test_event_types(self, session, cs):
        import_provider(_get_event_types(), session, cs)
        opgravingen = _get_concept(session, cs, "38")
        assert 3 == len(opgravingen.narrower_collections)

    def test_materials(self, session, cs):
        import_provider(_get_materials(), session, cs)
        materials = session.execute(
            select(ThingModel).where(ThingModel.conceptscheme == cs)
        ).scalars()
        assert 2 == len(materials.all())

    def test_materials_cs_is_created(self, session, cs):
        cs = import_provider(_get_materials(), session, cs)
        cs_from_provider = import_provider(_get_materials(), session)
        assert cs_from_provider.id != cs.id

    def test_collection_without_inference(self, session, cs):
        provider = DictionaryProvider(
            {"id": "C"},
            [{"id": "1", "type": "collection", "infer_concept_relations": False}],
        )
        import_provider(provider, session, cs)
        assert (
            _get_concept(session, cs, "1", CollectionModel).infer_concept_relations
            is False
        )

    def test_relation_to_unexisting_target(self, session, cs, caplog):
        provider = DictionaryProvider({"id": "C"}, [{"id": "1", "member_of": ["2"]}])
        import_provider(provider, session, cs)
        assert "target does not exist" in caplog.text
        assert not _get_concept(session, cs, "1").member_of

    def test_relation_to_target_of_wrong_type(self, session, cs, caplog):
        provider = DictionaryProvider(
            {"id": "C"}, [{"id": "1", "member_of": ["2"]}, {"id": "2"}]
        )
        import_provider(provider, session, cs)
        assert "target is a concept, not a collection" in caplog.text
        assert not _get_concept(session, cs, "1").member_of

    def test_round_trip(self, session, cs):
        provider = DictionaryProvider(
            {"id": "TREES"},
            [
                {
                    "id": "1",
                    "uri": "http://id.trees.org/1",
                    "labels": [
                        {
                            "uri": "http://id.trees.org/labels/1",
                            "type": "prefLabel",
                            "language": "nl",
                            "label": "De Lariks",
                        },
                        {"type": "altLabel", "language": "en", "label": "Larch"},
                    ],
                    "notes": [
                        {
                            "uri": "http://id.trees.org/notes/1",
                            "type": "definition",
                            "language": "en",
                            "note": "A <em>tree</em>.",
                            "markup": "HTML",
                        }
                    ],
                    "sources": [
                        {"uri": "http://id.trees.org/sources/1", "citation": "Me."}
                    ],
                    "narrower": ["2"],
                    "subordinate_arrays": ["3"],
                    "member_of": ["3"],
                    "matches": {"close": ["http://vocab.getty.edu/aat/1"]},
                },
                {
                    "id": "2",
                    "uri": "http://id.trees.org/2",
                    "broader": ["1"],
                    "member_of": ["3"],
                },
                {
                    "id": "3",
                    "uri": "http://id.trees.org/3",
                    "type": "collection",
                    "members": ["1", "2"],
                    "superordinates": ["1"],
                },
            ],
            concept_scheme=ConceptScheme("http://id.trees.org"),
        )
        import_provider(provider, session, cs)
        sql_provider = SQLAlchemyProvider(
            {"id": "TREES", "conceptscheme_id": 68}, session
        )

        def normalise(dump):
            for item in dump:
                for key in ("broader", "narrower", "related", "member_of", "members"):
                    if key in item:
                        item[key] = sorted(item[key])
            return sorted(dump, key=lambda item: item["id"])

        assert normalise(dict_dumper(provider)) == normalise(dict_dumper(sql_provider))


class TestImportProviderExtraData:
    def test_dumper_sets_values(self, session, cs):
        provider = DictionaryProvider(
            {"id": "MENU"},
            [{"id": "1", "labels": [{"label": "Spam", "language": "en"}]}],
        )

        def dumper(skos_object):
            if skos_object.__class__.__name__ == "Concept":
                return {"uri": "urn:x-skosprovider:spam"}
            if skos_object.__class__.__name__ == "Label":
                return {"label": skos_object.label.upper()}
            return None

        import_provider(provider, session, cs, extra_data_dumper=dumper)
        spam = _get_concept(session, cs, "1")
        assert "urn:x-skosprovider:spam" == spam.uri
        assert "SPAM" == spam.labels[0].label

    def test_model_sets_values(self, session, cs, monkeypatch):
        def set_extra_data(self, values):
            self.label = values["label"] + " (" + self.language_id + ")"

        monkeypatch.setattr(LabelModel, "set_extra_data", set_extra_data)
        provider = DictionaryProvider(
            {"id": "MENU"},
            [{"id": "1", "labels": [{"label": "Spam", "language": "en"}]}],
        )

        def dumper(skos_object):
            if skos_object.__class__.__name__ == "Label":
                return {"label": skos_object.label.upper()}
            return None

        import_provider(provider, session, cs, extra_data_dumper=dumper)
        assert "SPAM (en)" == _get_concept(session, cs, "1").labels[0].label

    def test_dumper_error(self, session, cs):
        def dumper(skos_object):
            raise RuntimeError("boom")

        provider = DictionaryProvider({"id": "MENU"}, [{"id": "1"}])
        with pytest.raises(ExtraDataException) as excinfo:
            import_provider(provider, session, cs, extra_data_dumper=dumper)
        assert "while processing concept scheme" in excinfo.value.__notes__[0]
