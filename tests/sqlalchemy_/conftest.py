import pytest
from sqlalchemy import create_engine
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm import sessionmaker

from skosprovider.sqlalchemy import models
from skosprovider.sqlalchemy.models import Initialiser
from skosprovider.sqlalchemy.visitation import VisitationCalculator


@pytest.fixture
def engine(request):
    engine = create_engine(request.config.getoption("--sqlalchemy_url"))
    models.Base.metadata.create_all(engine)
    yield engine
    models.Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def session_maker(engine):
    return sessionmaker(bind=engine)


@pytest.fixture
def session(session_maker):
    session = session_maker()
    Initialiser(session).init_all()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def data_session(session):
    """A session with the churches test data."""
    create_data(session)
    return session


def create_data(session: Session) -> None:
    from skosprovider.sqlalchemy.models import Collection
    from skosprovider.sqlalchemy.models import Concept
    from skosprovider.sqlalchemy.models import ConceptScheme
    from skosprovider.sqlalchemy.models import Label
    from skosprovider.sqlalchemy.models import Language
    from skosprovider.sqlalchemy.models import Match
    from skosprovider.sqlalchemy.models import Note

    en = session.get(Language, "en")
    nl = session.get(Language, "nl")
    cs = ConceptScheme(id=1, uri="urn:x-skosprovider:test", languages=[en, nl])
    session.add(cs)
    con = Concept(
        id=10, uri="urn:x-skosprovider:test:1", concept_id="1", conceptscheme=cs
    )
    session.add(con)
    con.labels.append(Label("Churches", "prefLabel", "en"))
    con.labels.append(Label("Kerken", "prefLabel", "nl"))
    col = Collection(
        id=20, uri="urn:x-skosprovider:test:2", concept_id="2", conceptscheme=cs
    )
    col.broader_concepts.add(con)
    col.notes.append(
        Note(
            "Churches organised by function, as opposed to by shape or religion.",
            "scopeNote",
            "en",
        )
    )
    col.labels.append(Label("Churches by function", "prefLabel", "en"))
    col.labels.append(Label("111sortmefirst", "sortLabel", "en"))
    session.add(col)
    chap = Concept(
        id=30, uri="urn:x-skosprovider:test:3", concept_id="3", conceptscheme=cs
    )
    chap.labels.append(Label("Chapels", "prefLabel", "en"))
    session.add(chap)
    chap.related_concepts.add(con)
    tchap = Concept(
        id=50, uri="urn:x-skosprovider:test:5", concept_id="5", conceptscheme=cs
    )
    tchap.labels.append(Label("Boomkapellen", "prefLabel", "nl"))
    session.add(tchap)
    tchap.broader_concepts.add(chap)
    cath = Concept(
        id=40, uri="urn:x-skosprovider:test:4", concept_id="4", conceptscheme=cs
    )
    cath.labels.append(Label("Cathedrals", "prefLabel", "en"))
    cath.notes.append(
        Note(
            "A cathedral is a church which contains the seat of a bishop.",
            "definition",
            "en",
        )
    )
    cath.matches.append(
        Match(matchtype_id="closeMatch", uri="http://vocab.getty.edu/aat/300007501")
    )
    session.add(cath)
    cath.member_of.add(col)
    pchurch = Concept(
        id=60, uri="urn:x-skosprovider:test:6", concept_id="6", conceptscheme=cs
    )
    pchurch.labels.append(Label("Parochiekerken", "prefLabel", "nl"))
    session.add(pchurch)
    pchurch.member_of.add(col)
    hkerk = Concept(
        id=70, uri="urn:x-skosprovider:test:7", concept_id="7", conceptscheme=cs
    )
    hkerk.labels.append(Label("Hulpkerken", "prefLabel", "nl"))
    session.add(hkerk)
    hkerk.broader_concepts.add(pchurch)
    chparts = Collection(
        id=80,
        uri="urn:x-skosprovider:test:8",
        concept_id="8",
        conceptscheme=cs,
        infer_concept_relations=False,
    )
    chparts.labels.append(Label("Parts of churches", "prefLabel", "en"))
    session.add(chparts)
    chparts.broader_concepts.add(con)
    chtow = Concept(
        id=90, uri="urn:x-skosprovider:test:9", concept_id="9", conceptscheme=cs
    )
    chtow.labels.append(Label("Churchtowers", "prefLabel", "en"))
    chtow.matches.append(
        Match(matchtype_id="exactMatch", uri="http://vocab.getty.edu/aat/300003625")
    )
    session.add(chtow)
    chtow.member_of.add(chparts)
    session.commit()


def create_visitation(session: Session) -> None:
    calculator = VisitationCalculator(session)
    for cs in session.execute(select(models.ConceptScheme)).scalars():
        for v in calculator.visit(cs):
            session.add(
                models.Visitation(
                    conceptscheme=cs,
                    concept_id=v["id"],
                    lft=v["lft"],
                    rght=v["rght"],
                    depth=v["depth"],
                )
            )
    session.commit()
