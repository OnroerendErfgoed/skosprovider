"""
The SQLAlchemy models that store SKOS vocabularies.

Every model is built from a mixin with its columns and relationships, eg.
:class:`Label` from :class:`LabelMixin`, and :class:`Base`.

To store more about a concept, label or any other model, either add models of
your own to the same :class:`Base`, with a foreign key to the table of the
model, and add the relationship back to the model:

.. code-block:: python

    from sqlalchemy import ForeignKey
    from sqlalchemy.orm import Mapped
    from sqlalchemy.orm import mapped_column
    from sqlalchemy.orm import relationship

    from skosprovider.sqlalchemy.models import Base
    from skosprovider.sqlalchemy.models import Label


    class LabelHistory(Base):
        __tablename__ = "label_history"

        id: Mapped[int] = mapped_column(primary_key=True)
        label_id: Mapped[int] = mapped_column(ForeignKey("label.id"))
        description: Mapped[str]
        label: Mapped[Label] = relationship(back_populates="update_history")


    Label.update_history = relationship(
        LabelHistory, back_populates="label", cascade="all, delete-orphan"
    )

Override :meth:`~skosprovider.sqlalchemy.provider.SQLAlchemyProvider.thing_query`
to load such a relationship with the concepts and collections.

Or build a set of models of your own on a declarative base of your own with
:func:`build_models`, eg. to add a column to the label table:

.. code-block:: python

    class MyBase(DeclarativeBase):
        pass


    class Label(LabelMixin, MyBase):
        author: Mapped[str | None] = mapped_column(String(255))


    MODEL_CLASSES = build_models(MyBase, {models.Label: Label})

It builds every model you do not give from its mixin, and returns the
`model_classes`, a dict from every default model to the model of your own or
the model built for it. Pass it to the
:class:`~skosprovider.sqlalchemy.provider.SQLAlchemyProvider`,
:func:`~skosprovider.sqlalchemy.dumper.import_provider`,
:class:`~skosprovider.sqlalchemy.visitation.VisitationCalculator`,
:class:`Initialiser` and the scripts.

The set can also be built by hand: add the association tables with
:func:`add_association_tables` and build every model from its mixin. The
relationships of the mixins refer to the other models by their class name, so
every model needs the class name of its default model. A default model
missing from the `model_classes` is used as is. The models of your own are
expected to have the columns and relationships of the mixins: they are not
validated.
"""

from collections.abc import Mapping
from typing import Any

from sqlalchemy import Column
from sqlalchemy import ForeignKey
from sqlalchemy import MetaData
from sqlalchemy import String
from sqlalchemy import Table
from sqlalchemy import Text
from sqlalchemy import UniqueConstraint
from sqlalchemy import event
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import Session
from sqlalchemy.orm import declared_attr
from sqlalchemy.orm import has_inherited_table
from sqlalchemy.orm import mapped_column
from sqlalchemy.orm import relationship

from skosprovider.skos import Label as SkosLabel
from skosprovider.skos import label as skos_label

ModelClasses = Mapping[type, type]
"""
A dict from a default model to the model of your own that replaces it, see
:mod:`skosprovider.sqlalchemy.models`.
"""


def model_class(model_classes: ModelClasses, model: type) -> Any:
    """
    :returns: The model that replaces a default model, or the default model.
    """
    return model_classes.get(model, model)


class Base(DeclarativeBase):
    pass


def add_association_tables(metadata: MetaData) -> None:
    """
    Add the association tables the relationships of the mixins use to a
    :class:`sqlalchemy.MetaData`.
    """

    def table(name: str, *columns: tuple[str, str]) -> None:
        Table(
            name,
            metadata,
            *(
                Column(column, ForeignKey(target), primary_key=True)
                for column, target in columns
            ),
        )

    table("concept_label", ("concept_id", "concept.id"), ("label_id", "label.id"))
    table(
        "conceptscheme_label",
        ("conceptscheme_id", "conceptscheme.id"),
        ("label_id", "label.id"),
    )
    table("concept_note", ("concept_id", "concept.id"), ("note_id", "note.id"))
    table("concept_source", ("concept_id", "concept.id"), ("source_id", "source.id"))
    table(
        "conceptscheme_note",
        ("conceptscheme_id", "conceptscheme.id"),
        ("note_id", "note.id"),
    )
    table(
        "conceptscheme_source",
        ("conceptscheme_id", "conceptscheme.id"),
        ("source_id", "source.id"),
    )
    table(
        "conceptscheme_language",
        ("conceptscheme_id", "conceptscheme.id"),
        ("language_id", "language.id"),
    )
    table(
        "collection_concept",
        ("collection_id", "concept.id"),
        ("concept_id", "concept.id"),
    )
    table(
        "concept_related_concept",
        ("concept_id_from", "concept.id"),
        ("concept_id_to", "concept.id"),
    )
    table(
        "concept_hierarchy_concept",
        ("concept_id_broader", "concept.id"),
        ("concept_id_narrower", "concept.id"),
    )
    table(
        "concept_hierarchy_collection",
        ("concept_id_broader", "concept.id"),
        ("collection_id_narrower", "concept.id"),
    )


add_association_tables(Base.metadata)


def best_label(
    labels: list[Any],
    language: str | list[str] | None = None,
    sort_label: bool = False,
) -> Any:
    """
    Pick the best :class:`Label` with :func:`skosprovider.skos.label`.

    The labels are compared on their `language_id`, so the language of each
    label does not have to be loaded. Labels whose `language_id` is not a
    valid IANA language tag are skipped.

    :returns: One of the labels, or `None`.
    """
    candidates = []
    for label in labels:
        try:
            skos = SkosLabel(label.label, label.labeltype_id, label.language_id)
        except ValueError:
            continue
        candidates.append((label, skos))
    best = skos_label([skos for _, skos in candidates], language, sort_label)
    return next((label for label, skos in candidates if skos is best), None)


class ExtraDataMixin:
    """
    The `extra_data` column of the models that can hold extra_data, see
    :mod:`skosprovider.sqlalchemy.extra_data`.
    """

    extra_data: Mapped[str | None] = mapped_column(Text)

    def set_extra_data(self, values: dict[str, Any]) -> None:
        """
        Set the values an extra_data dumper returned on this model, see
        :func:`~skosprovider.sqlalchemy.dumper.import_provider`.

        :param values: The values to set, by attribute name.
        """
        for key, value in values.items():
            setattr(self, key, value)


class ThingMixin(ExtraDataMixin):
    """
    Base class of :class:`ConceptMixin` and :class:`CollectionMixin`, stored in
    the `concept` table.
    """

    @declared_attr.directive
    def __tablename__(cls) -> str | None:
        return None if has_inherited_table(cls) else "concept"

    @declared_attr.directive
    def __table_args__(cls) -> tuple | None:
        if has_inherited_table(cls):
            return None
        return (UniqueConstraint("conceptscheme_id", "concept_id"),)

    __mapper_args__ = {"polymorphic_on": "type", "polymorphic_identity": "thing"}

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str | None] = mapped_column(String(30))
    concept_id: Mapped[str] = mapped_column(String, index=True)
    uri: Mapped[str | None] = mapped_column(String(512))
    conceptscheme_id: Mapped[int] = mapped_column(
        ForeignKey("conceptscheme.id"), index=True
    )

    @declared_attr
    def conceptscheme(cls) -> Mapped["ConceptSchemeMixin"]:
        return relationship("ConceptScheme", back_populates="concepts")

    @declared_attr
    def labels(cls) -> Mapped[list["LabelMixin"]]:
        return relationship(
            "Label",
            secondary="concept_label",
            back_populates="concept",
            cascade="all, delete-orphan",
            single_parent=True,
        )

    @declared_attr
    def notes(cls) -> Mapped[list["NoteMixin"]]:
        return relationship(
            "Note",
            secondary="concept_note",
            back_populates="concept",
            cascade="all, delete-orphan",
            single_parent=True,
        )

    @declared_attr
    def sources(cls) -> Mapped[list["SourceMixin"]]:
        return relationship(
            "Source",
            secondary="concept_source",
            back_populates="concept",
            cascade="all, delete-orphan",
            single_parent=True,
        )

    @declared_attr
    def member_of(cls) -> Mapped[set["CollectionMixin"]]:
        return relationship(
            "Collection",
            secondary="collection_concept",
            primaryjoin="Thing.id==collection_concept.c.concept_id",
            secondaryjoin="Collection.id==collection_concept.c.collection_id",
            back_populates="members",
            collection_class=set,
        )

    def label(self, language: str | list[str] | None = None) -> Any:
        """
        :returns: The best :class:`Label` in a language, see
            :func:`skosprovider.skos.label`, or `None`.
        """
        return best_label(self.labels, language)

    def _sortkey(self, key: str = "id", language: str | None = None) -> str:
        """
        Provide a single sortkey.

        :param key: Either `id`, `uri`, `label` or `sortlabel`.
        :param language: The preferred language to receive the label in
            if key is `label` or `sortlabel`. This should be a valid IANA
            language tag.
        """
        if key == "id":
            return self.concept_id
        if key == "uri":
            return self.uri or ""
        label = best_label(self.labels, language, key == "sortlabel")
        return label.label.lower() if label else ""

    def __str__(self) -> str:
        return f"{self.__class__.__name__}-{self.id}"


def _related_concepts_append_listener(target, value, initiator):
    """
    Listener that ensures related concepts have a bidirectional relationship.
    """
    if not hasattr(target, "__related_to__"):
        target.__related_to__ = set()
    target.__related_to__.add(value)
    if target not in getattr(value, "__related_to__", set()):
        value.related_concepts.add(target)


def _related_concepts_remove_listener(target, value, initiator):
    """
    Listener to remove a related concept from both ends of the relationship.
    """
    if value in getattr(target, "__related_to__", set()):
        target.__related_to__.remove(value)
    if not hasattr(target, "__removed_from__"):
        target.__removed_from__ = set()
    target.__removed_from__.add(value)
    if target in value.related_concepts and target not in getattr(
        value, "__removed_from__", set()
    ):
        value.related_concepts.remove(target)


class ConceptMixin:
    """
    A concept as known by :term:`SKOS`. Mix it into a subclass of a model
    built from :class:`ThingMixin`.
    """

    __mapper_args__ = {"polymorphic_identity": "concept"}

    @declared_attr
    def related_concepts(cls) -> Mapped[set["ConceptMixin"]]:
        return relationship(
            "Concept",
            secondary="concept_related_concept",
            primaryjoin="Concept.id==concept_related_concept.c.concept_id_to",
            secondaryjoin="Concept.id==concept_related_concept.c.concept_id_from",
            collection_class=set,
        )

    @declared_attr
    def narrower_concepts(cls) -> Mapped[set["ConceptMixin"]]:
        return relationship(
            "Concept",
            secondary="concept_hierarchy_concept",
            primaryjoin="Concept.id==concept_hierarchy_concept.c.concept_id_broader",
            secondaryjoin=(
                "Concept.id==concept_hierarchy_concept.c.concept_id_narrower"
            ),
            back_populates="broader_concepts",
            collection_class=set,
        )

    @declared_attr
    def broader_concepts(cls) -> Mapped[set["ConceptMixin"]]:
        return relationship(
            "Concept",
            secondary="concept_hierarchy_concept",
            primaryjoin=("Concept.id==concept_hierarchy_concept.c.concept_id_narrower"),
            secondaryjoin="Concept.id==concept_hierarchy_concept.c.concept_id_broader",
            back_populates="narrower_concepts",
            collection_class=set,
        )

    @declared_attr
    def narrower_collections(cls) -> Mapped[set["CollectionMixin"]]:
        return relationship(
            "Collection",
            secondary="concept_hierarchy_collection",
            primaryjoin=(
                "Concept.id==concept_hierarchy_collection.c.concept_id_broader"
            ),
            secondaryjoin=(
                "Collection.id==concept_hierarchy_collection.c.collection_id_narrower"
            ),
            back_populates="broader_concepts",
            collection_class=set,
        )

    @declared_attr
    def matches(cls) -> Mapped[list["MatchMixin"]]:
        return relationship(
            "Match",
            back_populates="concept",
            cascade="save-update, merge, delete, delete-orphan",
        )

    @classmethod
    def __declare_last__(cls) -> None:
        event.listen(cls.related_concepts, "append", _related_concepts_append_listener)
        event.listen(cls.related_concepts, "remove", _related_concepts_remove_listener)


class CollectionMixin:
    """
    A collection as known by :term:`SKOS`. Mix it into a subclass of a model
    built from :class:`ThingMixin`.
    """

    __mapper_args__ = {"polymorphic_identity": "collection"}

    # The column default also fills the column for concepts.
    infer_concept_relations: Mapped[bool] = mapped_column(default=True)

    @declared_attr
    def members(cls) -> Mapped[set[ThingMixin]]:
        return relationship(
            "Thing",
            secondary="collection_concept",
            primaryjoin="Collection.id==collection_concept.c.collection_id",
            secondaryjoin="Thing.id==collection_concept.c.concept_id",
            back_populates="member_of",
            collection_class=set,
        )

    @declared_attr
    def broader_concepts(cls) -> Mapped[set[ConceptMixin]]:
        return relationship(
            "Concept",
            secondary="concept_hierarchy_collection",
            primaryjoin=(
                "Collection.id==concept_hierarchy_collection.c.collection_id_narrower"
            ),
            secondaryjoin=(
                "Concept.id==concept_hierarchy_collection.c.concept_id_broader"
            ),
            back_populates="narrower_collections",
            collection_class=set,
        )


class ConceptSchemeMixin(ExtraDataMixin):
    """
    A :term:`SKOS` concept scheme.
    """

    __tablename__ = "conceptscheme"

    id: Mapped[int] = mapped_column(primary_key=True)
    uri: Mapped[str] = mapped_column(String(512))

    @declared_attr
    def concepts(cls) -> Mapped[list[ThingMixin]]:
        return relationship("Thing", back_populates="conceptscheme")

    @declared_attr
    def labels(cls) -> Mapped[list["LabelMixin"]]:
        return relationship(
            "Label", secondary="conceptscheme_label", back_populates="conceptscheme"
        )

    @declared_attr
    def notes(cls) -> Mapped[list["NoteMixin"]]:
        return relationship(
            "Note", secondary="conceptscheme_note", back_populates="conceptscheme"
        )

    @declared_attr
    def sources(cls) -> Mapped[list["SourceMixin"]]:
        return relationship(
            "Source",
            secondary="conceptscheme_source",
            back_populates="conceptscheme",
            cascade="all, delete-orphan",
            single_parent=True,
        )

    @declared_attr
    def languages(cls) -> Mapped[list["LanguageMixin"]]:
        return relationship("Language", secondary="conceptscheme_language")

    def label(self, language: str | list[str] | None = None) -> Any:
        """
        :returns: The best :class:`Label` in a language, see
            :func:`skosprovider.skos.label`, or `None`.
        """
        return best_label(self.labels, language)

    def __str__(self) -> str:
        return f"{self.__class__.__name__}-{self.id}"


class LanguageMixin:
    """
    A language, identified by its IANA language tag.
    """

    __tablename__ = "language"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(255))

    def __init__(self, id: str, name: str | None = None, **kwargs: Any) -> None:
        super().__init__(id=id, name=name, **kwargs)

    def __str__(self) -> str:
        return self.id


class _TypeMixin:
    """A type of label, note or match."""

    name: Mapped[str] = mapped_column(String(20), primary_key=True)
    description: Mapped[str | None] = mapped_column(Text)

    def __init__(
        self, name: str, description: str | None = None, **kwargs: Any
    ) -> None:
        super().__init__(name=name, description=description, **kwargs)

    def __str__(self) -> str:
        return self.name


class LabelTypeMixin(_TypeMixin):
    """
    A label type according to :term:`SKOS`, eg. `prefLabel`.
    """

    __tablename__ = "labeltype"


class NoteTypeMixin(_TypeMixin):
    """
    A note type according to :term:`SKOS`, eg. `definition`.
    """

    __tablename__ = "notetype"


class MatchTypeMixin(_TypeMixin):
    """
    A match type according to :term:`SKOS`, eg. `closeMatch`.
    """

    __tablename__ = "matchtype"


class LabelMixin(ExtraDataMixin):
    """
    A label of a concept, collection or concept scheme.
    """

    __tablename__ = "label"

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(512))
    uri: Mapped[str | None] = mapped_column(String(512))
    labeltype_id: Mapped[str] = mapped_column(ForeignKey("labeltype.name"), index=True)
    language_id: Mapped[str | None] = mapped_column(
        ForeignKey("language.id"), index=True
    )

    @declared_attr
    def labeltype(cls) -> Mapped[LabelTypeMixin]:
        return relationship("LabelType")

    @declared_attr
    def _language(cls) -> Mapped[LanguageMixin | None]:
        return relationship("Language")

    @declared_attr
    def concept(cls) -> Mapped[ThingMixin | None]:
        return relationship("Thing", secondary="concept_label", back_populates="labels")

    @declared_attr
    def conceptscheme(cls) -> Mapped[ConceptSchemeMixin | None]:
        return relationship(
            "ConceptScheme", secondary="conceptscheme_label", back_populates="labels"
        )

    def __init__(
        self,
        label: str,
        labeltype_id: str = "prefLabel",
        language_id: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            label=label, labeltype_id=labeltype_id, language_id=language_id, **kwargs
        )

    @property
    def type(self) -> str:
        return self.labeltype_id

    @property
    def language(self) -> Any:
        """The language model, or the language id if it is not loaded."""
        return self._language or self.language_id

    def __str__(self) -> str:
        return self.label


class NoteMixin(ExtraDataMixin):
    """
    A note of a concept, collection or concept scheme.
    """

    __tablename__ = "note"

    id: Mapped[int] = mapped_column(primary_key=True)
    note: Mapped[str] = mapped_column(Text)
    uri: Mapped[str | None] = mapped_column(String(512))
    notetype_id: Mapped[str] = mapped_column(ForeignKey("notetype.name"), index=True)
    language_id: Mapped[str | None] = mapped_column(
        ForeignKey("language.id"), index=True
    )
    markup: Mapped[str | None] = mapped_column(String(20))

    @declared_attr
    def notetype(cls) -> Mapped[NoteTypeMixin]:
        return relationship("NoteType")

    @declared_attr
    def language(cls) -> Mapped[LanguageMixin | None]:
        return relationship("Language")

    @declared_attr
    def concept(cls) -> Mapped[ThingMixin | None]:
        return relationship("Thing", secondary="concept_note", back_populates="notes")

    @declared_attr
    def conceptscheme(cls) -> Mapped[ConceptSchemeMixin | None]:
        return relationship(
            "ConceptScheme", secondary="conceptscheme_note", back_populates="notes"
        )

    def __init__(
        self,
        note: str,
        notetype_id: str = "note",
        language_id: str | None = None,
        markup: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            note=note,
            notetype_id=notetype_id,
            language_id=language_id,
            markup=markup,
            **kwargs,
        )

    def __str__(self) -> str:
        return self.note


class SourceMixin(ExtraDataMixin):
    """
    The source where a certain piece of information came from.
    """

    __tablename__ = "source"

    id: Mapped[int] = mapped_column(primary_key=True)
    citation: Mapped[str] = mapped_column(Text)
    uri: Mapped[str | None] = mapped_column(String(512))
    markup: Mapped[str | None] = mapped_column(String(20))

    @declared_attr
    def concept(cls) -> Mapped[ThingMixin | None]:
        return relationship(
            "Thing", secondary="concept_source", back_populates="sources"
        )

    @declared_attr
    def conceptscheme(cls) -> Mapped[ConceptSchemeMixin | None]:
        return relationship(
            "ConceptScheme", secondary="conceptscheme_source", back_populates="sources"
        )

    def __init__(self, citation: str, markup: str | None = None, **kwargs: Any) -> None:
        super().__init__(citation=citation, markup=markup, **kwargs)

    def __str__(self) -> str:
        return self.citation


class MatchMixin:
    """
    A match between a concept in one concept scheme and one in another.
    """

    __tablename__ = "match"

    concept_id: Mapped[int] = mapped_column(ForeignKey("concept.id"), primary_key=True)
    matchtype_id: Mapped[str] = mapped_column(
        ForeignKey("matchtype.name"), primary_key=True
    )
    uri: Mapped[str] = mapped_column(String(512), primary_key=True)

    @declared_attr
    def concept(cls) -> Mapped[ConceptMixin]:
        return relationship("Concept", back_populates="matches")

    @declared_attr
    def matchtype(cls) -> Mapped[MatchTypeMixin]:
        return relationship("MatchType")

    def __str__(self) -> str:
        return self.uri


class VisitationMixin:
    """
    The position of a concept in the nested set of its concept scheme.

    Each concept scheme gets its own nested set, see
    :class:`~skosprovider.sqlalchemy.visitation.VisitationCalculator`.
    """

    __tablename__ = "visitation"

    id: Mapped[int] = mapped_column(primary_key=True)
    lft: Mapped[int] = mapped_column(index=True)
    rght: Mapped[int] = mapped_column(index=True)
    depth: Mapped[int] = mapped_column(index=True)
    conceptscheme_id: Mapped[int] = mapped_column(
        ForeignKey("conceptscheme.id"), index=True
    )
    concept_id: Mapped[int] = mapped_column(ForeignKey("concept.id"), index=True)

    @declared_attr
    def conceptscheme(cls) -> Mapped[ConceptSchemeMixin]:
        return relationship("ConceptScheme")

    @declared_attr
    def concept(cls) -> Mapped[ConceptMixin]:
        return relationship("Concept")

    def __str__(self) -> str:
        return f"{self.__class__.__name__}-{self.id}"


class Thing(ThingMixin, Base):
    """
    Base class of :class:`Concept` and :class:`Collection`, stored in the
    `concept` table.
    """


class Concept(ConceptMixin, Thing):
    """
    A concept as known by :term:`SKOS`.
    """


class Collection(CollectionMixin, Thing):
    """
    A collection as known by :term:`SKOS`.
    """


class ConceptScheme(ConceptSchemeMixin, Base):
    """
    A :term:`SKOS` concept scheme.
    """


class Language(LanguageMixin, Base):
    """
    A language, identified by its IANA language tag.
    """


class LabelType(LabelTypeMixin, Base):
    """
    A label type according to :term:`SKOS`, eg. `prefLabel`.
    """


class NoteType(NoteTypeMixin, Base):
    """
    A note type according to :term:`SKOS`, eg. `definition`.
    """


class MatchType(MatchTypeMixin, Base):
    """
    A match type according to :term:`SKOS`, eg. `closeMatch`.
    """


class Label(LabelMixin, Base):
    """
    A label of a :class:`Concept`, :class:`Collection` or :class:`ConceptScheme`.
    """


class Note(NoteMixin, Base):
    """
    A note of a :class:`Concept`, :class:`Collection` or :class:`ConceptScheme`.
    """


class Source(SourceMixin, Base):
    """
    The source where a certain piece of information came from.
    """


class Match(MatchMixin, Base):
    """
    A match between a :class:`Concept` in one concept scheme and one in another.
    """


class Visitation(VisitationMixin, Base):
    """
    The position of a concept in the nested set of its concept scheme.
    """


def build_models(
    base: type[DeclarativeBase], classes: Mapping[type, type] | None = None
) -> dict[type, Any]:
    """
    Build a set of models of your own on a declarative base of your own, and
    add the association tables to its metadata.

    For every default model, `classes` can give a model of your own, mapped on
    `base`, that is used as is, or a mixin to build it from. Every other model
    is built from the mixin of its default model. A built model gets the class
    name of its default model, and so must a model of your own.

    .. code-block:: python

        class Label(LabelMixin, MyBase):
            author: Mapped[str | None] = mapped_column(String(255))


        MODEL_CLASSES = build_models(MyBase, {models.Label: Label})

    A concept or collection of your own has to subclass the thing it is
    built on, so give a thing of your own as well, or a mixin for it.

    :param base: The declarative base of your own.
    :param classes: A dict from a default model to a model of your own, or
        to a mixin to build it from, eg. a subclass of its mixin.
    :returns: The `model_classes`: a dict from every default model to the
        model of your own or the model built for it.
    """
    classes = classes or {}
    add_association_tables(base.metadata)
    built: dict[type, Any] = {Base: base}
    for default in (
        Thing,
        Concept,
        Collection,
        ConceptScheme,
        Language,
        LabelType,
        NoteType,
        MatchType,
        Label,
        Note,
        Source,
        Match,
        Visitation,
    ):
        # A default model is (its mixin, its parent): Base or Thing.
        mixin, parent = default.__bases__
        given = classes.get(default, mixin)
        if issubclass(given, base):
            built[default] = given
        else:
            built[default] = type(
                default.__name__,
                (given, built[parent]),
                {"__module__": base.__module__},
            )
    del built[Base]
    return built


class Initialiser:
    """
    Initialises a database.

    Adds the label types, note types, match types and a few languages.

    The list of languages added by default is very small and will probably need
    to be expanded for your local needs.
    """

    def __init__(
        self, session: Session, model_classes: ModelClasses | None = None
    ) -> None:
        """
        :param session: The database session.
        :param model_classes: The models that replace the default models, see
            :mod:`skosprovider.sqlalchemy.models`.
        """
        self.session = session
        self.model_classes = model_classes or {}

    def init_all(self) -> None:
        """
        Initialise all objects (labeltype, notetype, matchtype, language).
        """
        self.init_labeltype()
        self.init_notetype()
        self.init_matchtypes()
        self.init_languages()

    def init_notetype(self) -> None:
        """
        Initialise the notetypes.
        """
        notetypes = [
            ("changeNote", "A change note."),
            ("definition", "A definition."),
            ("editorialNote", "An editorial note."),
            ("example", "An example."),
            ("historyNote", "A historynote."),
            ("scopeNote", "A scopenote."),
            ("note", "A note."),
        ]
        model = model_class(self.model_classes, NoteType)
        for name, description in notetypes:
            self.session.add(model(name, description))

    def init_labeltype(self) -> None:
        """
        Initialise the labeltypes.
        """
        labeltypes = [
            ("hiddenLabel", "A hidden label."),
            ("altLabel", "An alternative label."),
            ("prefLabel", "A preferred label."),
            ("sortLabel", "A label exclusively used for sorting."),
        ]
        model = model_class(self.model_classes, LabelType)
        for name, description in labeltypes:
            self.session.add(model(name, description))

    def init_matchtypes(self) -> None:
        """
        Initialise the matchtypes.
        """
        matchtypes = [
            (
                "closeMatch",
                "Indicates that two concepts are sufficiently similar that they "
                + "can be used interchangeably in some information retrieval "
                + "applications.",
            ),
            (
                "exactMatch",
                "Indicates that there is a high degree of confidence that two "
                + "concepts can be used interchangeably across a wide range of "
                + "information retrieval applications.",
            ),
            (
                "broadMatch",
                "Indicates that one concept has a broader match with another one.",
            ),
            (
                "narrowMatch",
                "Indicates that one concept has a narrower match with another one.",
            ),
            (
                "relatedMatch",
                "Indicates that there is an associative mapping between two concepts.",
            ),
        ]
        model = model_class(self.model_classes, MatchType)
        for name, description in matchtypes:
            self.session.add(model(name, description))

    def init_languages(self) -> None:
        """
        Initialise the languages.

        Only adds a small set of languages. Will probably not be sufficient
        for most use cases.
        """
        languages = [
            ("la", "Latin"),
            ("nl", "Dutch"),
            ("vls", "(West) Flemish"),
            ("en", "English"),
            ("fr", "French"),
            ("de", "German"),
        ]
        model = model_class(self.model_classes, Language)
        for id_, name in languages:
            self.session.add(model(id_, name))
