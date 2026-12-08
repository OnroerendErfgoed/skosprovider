from skosprovider.sqlalchemy.models import Collection
from skosprovider.sqlalchemy.models import Concept
from skosprovider.sqlalchemy.models import ConceptScheme
from skosprovider.sqlalchemy.models import Label
from skosprovider.sqlalchemy.models import LabelType
from skosprovider.sqlalchemy.models import Language
from skosprovider.sqlalchemy.models import Match
from skosprovider.sqlalchemy.models import MatchType
from skosprovider.sqlalchemy.models import Note
from skosprovider.sqlalchemy.models import NoteType
from skosprovider.sqlalchemy.models import Source
from skosprovider.sqlalchemy.models import Visitation
from skosprovider.sqlalchemy.models import best_label


class TestConcept:
    def test_simple(self):
        label = Label("Churches", "prefLabel", "en")
        source = Source("Carlisle, P. 2014.")
        c = Concept(id=1, concept_id="1", labels=[label], sources=[source])
        assert 1 == c.id
        assert label == c.label()
        assert source in c.sources
        assert "Concept-1" == str(c)

    def test_related(self):
        c1 = Concept(id=1, concept_id="1")
        c2 = Concept(id=2, concept_id="2")
        c1.related_concepts.add(c2)
        assert {c2} == c1.related_concepts
        assert {c1} == c2.related_concepts
        c2.related_concepts.remove(c1)
        assert 0 == len(c1.related_concepts)
        assert 0 == len(c2.related_concepts)

    def test_related_no_duplicates(self):
        c1 = Concept(id=1)
        c2 = Concept(id=2)
        c1.related_concepts.add(c2)
        c2.related_concepts.add(c1)
        assert {c2} == c1.related_concepts
        assert {c1} == c2.related_concepts

    def test_broader_narrower(self):
        c1 = Concept(id=1, concept_id="1")
        c2 = Concept(id=2, concept_id="2")
        c1.narrower_concepts.add(c2)
        assert 1 == len(c1.narrower_concepts)
        assert 1 == len(c2.broader_concepts)
        c2.broader_concepts.remove(c1)
        assert 0 == len(c1.narrower_concepts)
        assert 0 == len(c2.broader_concepts)

    def test_broader_narrower_duplicate(self):
        c1 = Concept(id=1, concept_id="2")
        c2 = Concept(id=2, concept_id="3")
        c1.narrower_concepts.add(c2)
        c2.broader_concepts.add(c1)
        assert 1 == len(c1.narrower_concepts)
        assert 1 == len(c2.broader_concepts)

    def test_broader_narrower_collection(self):
        c2 = Concept(id=7, concept_id="253")
        c3 = Collection(id=2, concept_id="3")
        c2.narrower_collections.add(c3)
        assert 1 == len(c2.narrower_collections)
        assert 1 == len(c3.broader_concepts)


class TestConceptScheme:
    def test_simple(self):
        label = Label("Heritage types", "prefLabel", "en")
        en = Language("en", "English")
        source = Source("Carlisle, P. 2014.")
        c = ConceptScheme(id=1, labels=[label], languages=[en], sources=[source])
        assert 1 == c.id
        assert label == c.label()
        assert [en] == c.languages
        assert source in c.sources
        assert "ConceptScheme-1" == str(c)


class TestCollection:
    def test_simple(self):
        label = Label("Churches by function", "prefLabel", "en")
        c = Collection(
            id=1, concept_id="253", labels=[label], infer_concept_relations=True
        )
        assert 1 == c.id
        assert label == c.label()
        assert c.infer_concept_relations

    def test_members(self):
        col = Collection(id=1, concept_id="1")
        c = Concept(id=2, concept_id="456")
        col.members.add(c)
        col.members.add(c)
        assert {col} == c.member_of


class TestLabel:
    def test_simple(self):
        label = Label("Kerken", "prefLabel", "nl")
        assert "nl" == label.language_id
        assert "prefLabel" == label.labeltype_id
        assert "prefLabel" == label.type
        assert "Kerken" == str(label)
        assert "nl" == label.language
        assert label.uri is None

    def test_uri(self):
        label = Label("Kerken", "prefLabel", "nl", uri="urn:x-skosprovider:label:1")
        assert "urn:x-skosprovider:label:1" == label.uri

    def test_load_objects(self, session):
        label = Label("Kerken", "prefLabel", "nl")
        session.add(label)
        session.flush()
        assert "Dutch" == label.language.name
        assert "prefLabel" == label.labeltype.name

    def test_no_language(self, session):
        label = Label("Kerken", "prefLabel")
        assert label.language_id is None
        session.add(label)
        session.flush()
        assert label.language_id is None
        assert "prefLabel" == label.labeltype.name


class TestNote:
    def test_simple(self):
        n = Note("Een kerk is een religieus gebouw.", "definition", "nl", "HTML")
        assert "nl" == n.language_id
        assert "definition" == n.notetype_id
        assert "Een kerk is een religieus gebouw." == str(n)
        assert "HTML" == n.markup
        assert n.uri is None

    def test_load_objects(self, session):
        n = Note("Een kerk is een religieus gebouw.", "definition", "nl")
        session.add(n)
        session.flush()
        assert "Dutch" == n.language.name
        assert "definition" == n.notetype.name
        assert n.markup is None

    def test_no_language(self, session):
        n = Note("Een kerk is een religieus gebouw.", "definition", None)
        session.add(n)
        session.flush()
        assert n.language is None
        assert "definition" == n.notetype.name


class TestSource:
    def test_simple(self):
        s = Source("Van Daele, K; Meganck M. & Mortier S 2014.")
        assert "Van Daele, K; Meganck M. & Mortier S 2014." == s.citation
        assert str(s) == s.citation
        assert s.markup is None
        assert s.uri is None

    def test_markup_and_uri(self):
        s = Source("<em>Data Driven Systems.</em>", "HTML", uri="urn:x-source:1")
        assert "HTML" == s.markup
        assert "urn:x-source:1" == s.uri


class TestTypes:
    def test_language(self):
        language = Language("nl", "Dutch")
        assert "nl" == language.id
        assert "Dutch" == language.name
        assert "nl" == str(language)

    def test_labeltype(self):
        labeltype = LabelType("prefLabel", "Preferred label")
        assert "prefLabel" == labeltype.name
        assert "Preferred label" == labeltype.description
        assert "prefLabel" == str(labeltype)

    def test_notetype(self):
        notetype = NoteType("definition", "A definition.")
        assert "definition" == str(notetype)

    def test_matchtype(self):
        matchtype = MatchType("closeMatch", "Quite a close call.")
        assert "closeMatch" == matchtype.name
        assert "Quite a close call." == matchtype.description
        assert "closeMatch" == str(matchtype)


class TestMatch:
    def test_simple(self):
        m = Match(
            concept=Concept(id=1, concept_id="1", uri="urn:x-skosprovider:birds:8300"),
            matchtype_id="closeMatch",
            uri="urn:x-skosprovider:heron:grey",
        )
        assert "closeMatch" == m.matchtype_id
        assert "urn:x-skosprovider:birds:8300" == m.concept.uri
        assert "urn:x-skosprovider:heron:grey" == str(m)


class TestVisitation:
    def test_simple(self):
        v = Visitation(id=0, lft=1, rght=2, depth=3, conceptscheme_id=4, concept_id=5)
        assert (1, 2, 3, 4, 5) == (
            v.lft,
            v.rght,
            v.depth,
            v.conceptscheme_id,
            v.concept_id,
        )
        assert "Visitation-0" == str(v)


class TestBestLabel:
    def test_empty(self):
        assert best_label([]) is None
        assert best_label([], "nl") is None

    def test_language(self):
        nl = Label("Knokke-Heist", "prefLabel", "nl-BE")
        en = Label("Knocke-Heyst", "prefLabel", "en-GB")
        assert nl is best_label([nl, en], "nl")
        assert en is best_label([nl, en], "en")

    def test_pref_precedes_alt(self):
        pref = Label("Knokke-Heist", "prefLabel", "nl")
        alt = Label("Cnock-Heyst", "altLabel", "nl")
        assert pref is best_label([alt, pref], "nl")

    def test_sort_label(self):
        pref = Label("Knocke-Heyst", "prefLabel", "en")
        sort = Label("123MeFirst", "sortLabel", "en")
        assert sort is best_label([pref, sort], "en-GB", sort_label=True)
        assert pref is best_label([pref, sort], "en")

    def test_skips_invalid_language(self):
        invalid = Label("Knokke-Heist", "prefLabel", "vlaams")
        valid = Label("Knocke-Heyst", "prefLabel", "en")
        assert valid is best_label([invalid, valid], "nl")
        assert best_label([invalid], "nl") is None


class TestSortkey:
    def test_id_is_concept_id(self):
        c = Concept(id=30, concept_id="1")
        assert "1" == c._sortkey("id")
