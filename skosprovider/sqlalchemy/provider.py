"""
A provider that reads a SKOS vocabulary from a relational database with
SQLAlchemy.
"""

from collections.abc import Iterable
from typing import Any
from typing import ClassVar
from typing import Literal

from sqlalchemy import Exists
from sqlalchemy import Select
from sqlalchemy import exists
from sqlalchemy import select
from sqlalchemy.orm import selectin_polymorphic
from sqlalchemy.orm import selectinload

from skosprovider.exceptions import ConceptSchemeException
from skosprovider.extra_data import ExtraDataLoader
from skosprovider.extra_data import exception_context
from skosprovider.extra_data import ignore
from skosprovider.extra_data import load_extra_data
from skosprovider.provider import SkosRef
from skosprovider.provider import VocabularyProvider
from skosprovider.skos import Collection
from skosprovider.skos import Concept
from skosprovider.skos import ConceptScheme
from skosprovider.skos import Label
from skosprovider.skos import Note
from skosprovider.skos import Source
from skosprovider.sqlalchemy import models


class SQLAlchemyProvider(VocabularyProvider):
    """
    A :class:`~skosprovider.provider.VocabularyProvider` that reads one
    concept scheme from a database.

    To load relationships of your own models with the concepts and
    collections, eg. a history of each label (see
    :mod:`skosprovider.sqlalchemy.models`), override :meth:`thing_query`:

    .. code-block:: python

        class MyProvider(SQLAlchemyProvider):
            def thing_query(self):
                return super().thing_query().options(
                    selectinload(Thing.labels).selectinload(Label.update_history)
                )

    The extra_data loader then reads the relationship from the loaded model
    without querying the database again.

    To read from models of your own, set :attr:`model_classes`, eg. to the
    result of :func:`~skosprovider.sqlalchemy.models.build_models`:

    .. code-block:: python

        class MyProvider(SQLAlchemyProvider):
            model_classes = build_models(MyBase, {models.Label: Label})
    """

    model_classes: ClassVar[models.ModelClasses] = {}
    """
    The models that replace the default models, see
    :mod:`skosprovider.sqlalchemy.models`.
    """

    expand_strategy = "recurse"
    """
    Determines how the expand method will operate. Options are:

    * `recurse`: Determine all narrower concepts by recursivly querying the
      database. Can take a long time for concepts that are at the top of a
      large hierarchy.
    * `visit`: Query the database's `Visitation` table. This table contains a
      nested set representation of each conceptscheme. Actually creating the
      data in this table needs to be scheduled, see
      :class:`~skosprovider.sqlalchemy.visitation.VisitationCalculator`.
    """

    def __init__(
        self,
        metadata: dict[str, Any],
        session: Any,
        *,
        extra_data_loader: ExtraDataLoader = ignore,
        **kwargs: Any,
    ) -> None:
        """
        :param metadata: Metadata about the provider. Apart from the usual
            id, a `conceptscheme_id` can also be passed. It defaults to the id.
        :param session: The database session. This can also be a callable that
            returns a session.
        :param extra_data_loader: A callable that receives the model of the
            concept scheme, a concept or collection, or a label, note or
            source, and the skos object built from it, and returns a
            :class:`rdflib.Graph` or `None`. Relationships the loader needs
            should be loaded by :meth:`thing_query` and
            :meth:`conceptscheme_query`. Defaults to
            :func:`~skosprovider.extra_data.ignore`.
        :param expand_strategy: See :attr:`expand_strategy`.
        """
        try:
            self.session = session()
        except TypeError:
            self.session = session
        try:
            self.conceptscheme_id = int(
                metadata.get("conceptscheme_id", metadata.get("id"))
            )
        except (ValueError, TypeError):
            raise ValueError("Please provide a valid integer for the conceptscheme_id.")
        if "expand_strategy" in kwargs:
            if kwargs["expand_strategy"] not in ("recurse", "visit"):
                raise ValueError("Unknown expand strategy.")
            self.expand_strategy = kwargs["expand_strategy"]
        self.extra_data_loader = extra_data_loader
        # The concept scheme is loaded lazily. VocabularyProvider sets its
        # default language on a placeholder, _get_concept_scheme sets it again.
        self._conceptscheme = ConceptScheme("urn:x-skosprovider:placeholder")
        super().__init__(
            metadata, allowed_instance_scopes=["single", "threaded_thread"], **kwargs
        )
        self._conceptscheme = None

    @property
    def concept_scheme(self) -> ConceptScheme:
        if self._conceptscheme is None:
            self._conceptscheme = self._get_concept_scheme()
        return self._conceptscheme

    @concept_scheme.setter
    def concept_scheme(self, _: ConceptScheme) -> None:
        """Ignore the super class setting a concept_scheme."""

    def _model(self, model: type) -> Any:
        return models.model_class(self.model_classes, model)

    def conceptscheme_query(self) -> Select:
        """
        The query of the concept scheme, with everything needed to build a
        :class:`~skosprovider.skos.ConceptScheme`.

        Override it to load more, eg. relationships of your own models.
        """
        conceptscheme = self._model(models.ConceptScheme)
        return (
            select(conceptscheme)
            .where(conceptscheme.id == self.conceptscheme_id)
            .options(
                selectinload(conceptscheme.labels),
                selectinload(conceptscheme.notes),
                selectinload(conceptscheme.sources),
                selectinload(conceptscheme.languages),
            )
        )

    def thing_query(self) -> Select:
        """
        The query of the concepts and collections, with everything needed to
        build a :class:`~skosprovider.skos.Concept` or
        :class:`~skosprovider.skos.Collection`.

        Used by :meth:`get_by_id`, :meth:`get_by_uri` and :meth:`get_by_ids`.
        Every relationship is loaded with one extra query for all concepts and
        collections together. Override it to load more, eg. relationships of
        your own models.
        """
        thing = self._model(models.Thing)
        concept = self._model(models.Concept)
        collection = self._model(models.Collection)
        return (
            select(thing)
            .where(thing.conceptscheme_id == self.conceptscheme_id)
            .options(
                selectin_polymorphic(thing, [concept, collection]),
                selectinload(thing.labels),
                selectinload(thing.notes),
                selectinload(thing.sources),
                selectinload(thing.member_of),
                selectinload(concept.broader_concepts),
                selectinload(concept.narrower_concepts),
                selectinload(concept.related_concepts),
                selectinload(concept.narrower_collections),
                selectinload(concept.matches),
                selectinload(collection.members),
                selectinload(collection.broader_concepts),
            )
        )

    def ref_query(self, model: Any) -> Select:
        """
        The query of the concepts and collections returned as a
        :class:`~skosprovider.provider.SkosRef`, eg. by :meth:`find` and
        :meth:`get_all`. Only loads the labels.

        :param model: The `Thing`, `Concept` or `Collection` model to query.
        """
        return (
            select(model)
            .where(model.conceptscheme_id == self.conceptscheme_id)
            .options(selectinload(model.labels))
        )

    def _load_extra_data(self, row: models.ExtraDataMixin, skos_object: Any) -> None:
        skos_object.extra_data = load_extra_data(
            self.extra_data_loader, row, skos_object
        )

    def _labels(self, rows: Iterable[Any]) -> list[Label]:
        labels = []
        for row in rows:
            label = Label(row.label, row.labeltype_id, row.language_id, uri=row.uri)
            self._load_extra_data(row, label)
            labels.append(label)
        return labels

    def _notes(self, rows: Iterable[Any]) -> list[Note]:
        notes = []
        for row in rows:
            note = Note(
                row.note, row.notetype_id, row.language_id, row.markup, uri=row.uri
            )
            self._load_extra_data(row, note)
            notes.append(note)
        return notes

    def _sources(self, rows: Iterable[Any]) -> list[Source]:
        sources = []
        for row in rows:
            source = Source(row.citation, row.markup, uri=row.uri)
            self._load_extra_data(row, source)
            sources.append(source)
        return sources

    def _get_concept_scheme(self) -> ConceptScheme:
        """
        Load the :class:`~skosprovider.skos.ConceptScheme` of this provider.

        :raises ConceptSchemeException: If the concept scheme does not exist.
        """
        row = self.session.execute(self.conceptscheme_query()).scalar_one_or_none()
        if row is None:
            raise ConceptSchemeException(
                f"No concept scheme found with id {self.conceptscheme_id}."
            )
        with exception_context(f"concept scheme {row.uri!r}"):
            concept_scheme = ConceptScheme(
                uri=row.uri,
                labels=self._labels(row.labels),
                notes=self._notes(row.notes),
                sources=self._sources(row.sources),
                languages=[language.id for language in row.languages],
                default_language=self.metadata.get("default_language", "en"),
            )
            self._load_extra_data(row, concept_scheme)
        return concept_scheme

    def _from_thing(self, thing: Any) -> Concept | Collection:
        """
        Build a concept or collection from its model.
        """
        uri = thing.uri or self.uri_generator.generate(
            type=thing.type, id=thing.concept_id
        )
        with exception_context(f"{thing.type} {thing.concept_id!r}"):
            kwargs = {
                "id": thing.concept_id,
                "uri": uri,
                "concept_scheme": self.concept_scheme,
                "labels": self._labels(thing.labels),
                "notes": self._notes(thing.notes),
                "sources": self._sources(thing.sources),
                "member_of": [c.concept_id for c in thing.member_of],
            }
            if thing.type == "collection":
                skos_object = Collection(
                    members=[c.concept_id for c in thing.members],
                    superordinates=[c.concept_id for c in thing.broader_concepts],
                    infer_concept_relations=thing.infer_concept_relations,
                    **kwargs,
                )
            else:
                matches: dict[str, list[str]] = {}
                for match in thing.matches:
                    matches.setdefault(
                        match.matchtype_id.removesuffix("Match"), []
                    ).append(match.uri)
                skos_object = Concept(
                    broader=[c.concept_id for c in thing.broader_concepts],
                    narrower=[c.concept_id for c in thing.narrower_concepts],
                    related=[c.concept_id for c in thing.related_concepts],
                    subordinate_arrays=[
                        c.concept_id for c in thing.narrower_collections
                    ],
                    matches=matches,
                    **kwargs,
                )
            self._load_extra_data(thing, skos_object)
        return skos_object

    def _get_one(self, query: Select) -> Concept | Collection | Literal[False]:
        thing = self.session.execute(query).scalar_one_or_none()
        return False if thing is None else self._from_thing(thing)

    def get_by_id(self, id) -> Concept | Collection | Literal[False]:
        thing = self._model(models.Thing)
        return self._get_one(self.thing_query().where(thing.concept_id == str(id)))

    def get_by_uri(self, uri) -> Concept | Collection | Literal[False]:
        """Get all information on a concept or collection, based on a
        :term:`URI`.

        This method will only find concepts or collections whose :term:`URI` is
        actually stored in the database. It will not find anything that has
        no :term:`URI` in the database, but does have a matching :term:`URI`
        after generation.

        :rtype: :class:`skosprovider.skos.Concept` or
            :class:`skosprovider.skos.Collection` or `False` if the concept or
            collection is unknown to the provider.
        """
        thing = self._model(models.Thing)
        return self._get_one(self.thing_query().where(thing.uri == uri))

    def get_by_ids(self, ids: Iterable[str | int]) -> list[Concept | Collection]:
        """
        Get the concepts and collections for some ids with one
        :meth:`thing_query` per 500 ids.

        See :meth:`skosprovider.provider.VocabularyProvider.get_by_ids`.
        """
        thing = self._model(models.Thing)
        ids = [str(id_) for id_ in ids]
        by_id = {}
        # Stay well below the maximum number of parameters of a query.
        for start in range(0, len(ids), 500):
            query = self.thing_query().where(
                thing.concept_id.in_(ids[start : start + 500])
            )
            for row in self.session.execute(query).scalars():
                by_id[row.concept_id] = self._from_thing(row)
        return [by_id[id_] for id_ in ids if id_ in by_id]

    def _get_id_and_label(self, thing: Any, language: str) -> SkosRef:
        label = thing.label(language)
        return {
            "id": thing.concept_id,
            "uri": thing.uri,
            "type": thing.type,
            "label": label.label if label is not None else None,
        }

    def _refs(self, things: list[Any], **kwargs: Any) -> list[SkosRef]:
        language = self._get_language(**kwargs)
        sort = self._get_sort(**kwargs)
        reverse = self._get_sort_order(**kwargs) == "desc"
        return [
            self._get_id_and_label(thing, language)
            for thing in self._sort(things, sort, language, reverse)
        ]

    def find(self, query, **kwargs) -> list[SkosRef]:
        thing = self._model(models.Thing)
        q = self.ref_query(thing)
        if "matches" in query:
            match_uri = query["matches"].get("uri", None)
            if not match_uri:
                raise ValueError("Please provide a URI to match with.")
            match = self._model(models.Match)
            matches = select(match.concept_id).where(match.uri == match_uri)
            match_type = query["matches"].get("type")
            if match_type and match_type in Concept.matchtypes:
                match_types = [match_type + "Match"]
                if match_type == "close":
                    match_types.append("exactMatch")
                matches = matches.where(match.matchtype_id.in_(match_types))
            q = q.where(thing.id.in_(matches))
        elif "type" in query and query["type"] in ["concept", "collection"]:
            q = q.where(thing.type == query["type"])
        if "label" in query:
            label = self._model(models.Label)
            q = q.where(
                thing.labels.any(label.label.icontains(query["label"], autoescape=True))
            )
        if "collection" in query:
            coll = self.get_by_id(query["collection"]["id"])
            if not coll or not isinstance(coll, Collection):
                raise ValueError(
                    "You are searching for items in an unexisting collection."
                )
            if query["collection"].get("depth") == "all":
                members = self.expand(coll.id)
            else:
                members = coll.members
            q = q.where(thing.concept_id.in_(members))
        return self._refs(self.session.execute(q).scalars().all(), **kwargs)

    def get_all(self, **kwargs) -> list[SkosRef]:
        things = self.session.execute(self.ref_query(self._model(models.Thing)))
        return self._refs(things.scalars().all(), **kwargs)

    def get_top_concepts(self, **kwargs) -> list[SkosRef]:
        concept = self._model(models.Concept)
        # get the concepts that have no direct broader concept
        top = (
            self.session.execute(
                self.ref_query(concept).where(~self._has_broader_concept(concept))
            )
            .scalars()
            .all()
        )

        # check if they have an indirect broader concept
        def _has_higher_concept(c):
            for coll in c.member_of:
                if (
                    coll.infer_concept_relations
                    and coll.broader_concepts
                    or _has_higher_concept(coll)
                ):
                    return True
            return False

        return self._refs([c for c in top if not _has_higher_concept(c)], **kwargs)

    # Filtering on eg. `~Collection.broader_concepts.any()` would also filter
    # the outer query on the type of the related model, because both are in
    # the `concept` table. So these query the association tables directly.

    def _has_broader_concept(self, model: Any) -> Exists:
        # The association tables are those of the relationships.
        hierarchy = model.broader_concepts.property.secondary
        if model is self._model(models.Collection):
            return exists().where(hierarchy.c.collection_id_narrower == model.id)
        return exists().where(hierarchy.c.concept_id_narrower == model.id)

    def _is_member(self, model: Any) -> Exists:
        members = model.member_of.property.secondary
        return exists().where(members.c.concept_id == model.id)

    def _get_thing(self, id) -> Any:
        thing = self._model(models.Thing)
        return self.session.execute(
            select(thing).where(
                thing.concept_id == str(id),
                thing.conceptscheme_id == self.conceptscheme_id,
            )
        ).scalar_one_or_none()

    def expand(self, id) -> list[str] | Literal[False]:
        thing = self._get_thing(id)
        if thing is None:
            return False
        if self.expand_strategy == "visit":
            return self._expand_visit(thing)
        return self._expand_recurse(thing)

    def _expand_recurse(self, thing: Any) -> list[str]:
        ret = []
        if thing.type == "collection":
            for m in thing.members:
                ret += self._expand_recurse(m)
        else:
            ret.append(thing.concept_id)
            for n in thing.narrower_concepts:
                ret += self._expand_recurse(n)
            for n in thing.narrower_collections:
                if n.infer_concept_relations:
                    ret += self._expand_recurse(n)
        return list(set(ret))

    def _expand_visit(self, thing: Any) -> list[str]:
        if thing.type == "collection":
            concept_ids = []
            for m in thing.members:
                concept_ids += self._expand_visit(m)
            return list(set(concept_ids))
        visitation = self._model(models.Visitation)
        # A concept with several broader concepts has a position under each
        # of them, and every position covers the same subtree.
        position = self.session.execute(
            select(visitation.lft, visitation.rght).where(
                visitation.conceptscheme_id == self.conceptscheme_id,
                visitation.concept_id == thing.id,
            )
        ).first()
        if position is None:
            return self._expand_recurse(thing)
        model = self._model(models.Thing)
        concept_ids = self.session.execute(
            select(model.concept_id)
            .join(visitation, visitation.concept_id == model.id)
            .where(
                model.conceptscheme_id == self.conceptscheme_id,
                visitation.lft.between(position.lft, position.rght),
            )
        ).scalars()
        return list(set(concept_ids))

    def get_top_display(self, **kwargs) -> list[SkosRef]:
        """
        Returns all concepts or collections that form the top-level of a display
        hierarchy.

        As opposed to the :meth:`get_top_concepts`, this method can possibly
        return both concepts and collections.

        :rtype: Returns a list of concepts and collections. For each an
            id is present and a label. The label is determined by looking at
            the `**kwargs` parameter, the default language of the provider
            and falls back to `en` if nothing is present.
        """
        concept = self._model(models.Concept)
        collection = self._model(models.Collection)
        top_concepts = self.session.execute(
            self.ref_query(concept).where(
                ~self._has_broader_concept(concept),
                ~self._is_member(concept),
            )
        ).scalars()
        top_collections = self.session.execute(
            self.ref_query(collection).where(
                ~self._has_broader_concept(collection),
                ~self._is_member(collection),
            )
        ).scalars()
        return self._refs([*top_concepts, *top_collections], **kwargs)

    def get_children_display(self, id, **kwargs) -> list[SkosRef] | Literal[False]:
        """
        Return a list of concepts or collections that should be displayed
        under this concept or collection.

        :param id: A concept or collection id.
        :rtype: A list of concepts and collections. For each an
            id is present and a label. The label is determined by looking at
            the `**kwargs` parameter, the default language of the provider
            and falls back to `en` if nothing is present. If the id does not
            exist, return `False`.
        """
        thing = self._get_thing(id)
        if thing is None:
            return False
        children = []
        if thing.type == "concept":
            if thing.narrower_collections:
                children = list(thing.narrower_collections)
            else:
                children = list(thing.narrower_concepts)
        elif thing.type == "collection":
            children = list(thing.members)
        return self._refs(children, **kwargs)
