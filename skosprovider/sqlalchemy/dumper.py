"""
Dump a provider into a database with SQLAlchemy.
"""

import logging
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from skosprovider.exceptions import ExtraDataException
from skosprovider.extra_data import SkosObject
from skosprovider.extra_data import exception_context
from skosprovider.extra_data import ignore
from skosprovider.provider import VocabularyProvider
from skosprovider.skos import Collection
from skosprovider.skos import Concept
from skosprovider.skos import Label
from skosprovider.skos import Note
from skosprovider.skos import Source
from skosprovider.sqlalchemy import models

log = logging.getLogger(__name__)

SqlExtraDataDumper = Callable[[SkosObject], dict[str, Any] | None]
"""
Receives a skos object and returns the values to set on its model, by
attribute name, or `None`. The values can be relationships to your own models,
see :mod:`skosprovider.sqlalchemy.models`.
"""


def import_provider(
    provider: VocabularyProvider,
    session: Session,
    conceptscheme: Any = None,
    *,
    extra_data_dumper: SqlExtraDataDumper = ignore,
    model_classes: models.ModelClasses | None = None,
) -> Any:
    """
    Import a provider into a database.

    :param provider: The :class:`~skosprovider.provider.VocabularyProvider`
        to import.
    :param session: A :class:`sqlalchemy.orm.Session`.
    :param conceptscheme: A `ConceptScheme` model to import the provider into.
        This should be an empty scheme so that there are no possible id
        clashes. If no conceptscheme is provided, one will be created.
    :param extra_data_dumper: A callable that receives the concept scheme, a
        concept or collection, or a label, note or source, and returns the
        values to set on its model, by attribute name, or `None`. The values
        are passed to the `set_extra_data` method of the model, which sets
        them as attributes. Defaults to
        :func:`~skosprovider.extra_data.ignore`.
    :param model_classes: The models that replace the default models, see
        :mod:`skosprovider.sqlalchemy.models`.
    :returns: The `ConceptScheme` model that holds the concepts and
        collections. Either the one that was passed, or the one that was
        created.
    """
    importer = _Importer(session, extra_data_dumper, model_classes or {})
    return importer.run(provider, conceptscheme)


class _Importer:
    def __init__(
        self,
        session: Session,
        extra_data_dumper: SqlExtraDataDumper,
        model_classes: models.ModelClasses,
    ) -> None:
        self.session = session
        self.extra_data_dumper = extra_data_dumper
        self.model_classes = model_classes
        self.languages: dict[str, Any] = {}

    def run(self, provider: VocabularyProvider, conceptscheme: Any) -> Any:
        cs = provider.concept_scheme
        if conceptscheme is None:
            conceptscheme = self._model(models.ConceptScheme)(uri=cs.uri)
            self.session.add(conceptscheme)
        if conceptscheme.uri != cs.uri:
            log.warning(
                "Conceptscheme model has different URI than conceptscheme "
                "attached to provider."
            )
        with exception_context(f"concept scheme {cs.uri!r}"):
            self._add_labels_notes_sources(conceptscheme, cs)
            for language in cs.languages:
                language_model = self._language(language)
                if language_model not in conceptscheme.languages:
                    conceptscheme.languages.append(language_model)
            self._set_extra_data(conceptscheme, cs)

        concepts_and_collections = provider.get_by_ids(
            [item["id"] for item in provider.get_all()]
        )
        # First pass: create all concepts and collections.
        things = {}
        for c in concepts_and_collections:
            with exception_context(f"{c.type} {c.id!r}"):
                model = self._model(
                    models.Collection if isinstance(c, Collection) else models.Concept
                )
                thing = model(concept_id=str(c.id), uri=c.uri)
                thing.conceptscheme = conceptscheme
                self.session.add(thing)
                self._add_labels_notes_sources(thing, c)
                if isinstance(c, Concept):
                    for match_type, uris in c.matches.items():
                        # Matches are keyed on concept, type and uri.
                        for uri in dict.fromkeys(uris):
                            thing.matches.append(
                                self._model(models.Match)(
                                    matchtype_id=match_type + "Match", uri=uri
                                )
                            )
                if isinstance(c, Collection):
                    thing.infer_concept_relations = c.infer_concept_relations
                self._set_extra_data(thing, c)
                things[str(c.id)] = thing

        # Second pass: link them.
        for c in concepts_and_collections:
            thing = things[str(c.id)]
            # Relations are sets, so a relation given from both ends is
            # only added once.
            relations = [(thing.member_of, "member of", c.member_of, "collection")]
            if isinstance(c, Concept):
                relations += [
                    (thing.broader_concepts, "broader", c.broader, "concept"),
                    (thing.narrower_concepts, "narrower", c.narrower, "concept"),
                    (thing.related_concepts, "related", c.related, "concept"),
                    (
                        thing.narrower_collections,
                        "subordinate array",
                        c.subordinate_arrays,
                        "collection",
                    ),
                ]
            else:
                relations += [
                    (thing.members, "member", c.members, None),
                    (
                        thing.broader_concepts,
                        "superordinate",
                        c.superordinates,
                        "concept",
                    ),
                ]
            for collection, relation, ids, type_ in relations:
                for id_ in ids:
                    target = things.get(str(id_))
                    if target is None:
                        log.warning(
                            "Tried to add a relation %s %s %s, but target does "
                            "not exist. Relation will be lost.",
                            c.id,
                            relation,
                            id_,
                        )
                        continue
                    if type_ and target.type != type_:
                        log.warning(
                            "Tried to add a relation %s %s %s, but target is a "
                            "%s, not a %s. Relation will be lost.",
                            c.id,
                            relation,
                            id_,
                            target.type,
                            type_,
                        )
                        continue
                    collection.add(target)
        self.session.flush()
        return conceptscheme

    def _set_extra_data(
        self, model: models.ExtraDataMixin, skos_object: SkosObject
    ) -> None:
        """Pass the values the extra_data dumper returns to the model."""
        try:
            values = self.extra_data_dumper(skos_object)
        except Exception as err:
            raise ExtraDataException(f"Failed to dump extra_data: {err}") from err
        model.set_extra_data(values or {})

    def _model(self, model: type) -> Any:
        return models.model_class(self.model_classes, model)

    def _add_labels_notes_sources(self, target: Any, skos_object: Any) -> None:
        for label in skos_object.labels:
            self._language(label.language)
            target.labels.append(self._label(label))
        for note in skos_object.notes:
            self._language(note.language)
            target.notes.append(self._note(note))
        for source in skos_object.sources:
            target.sources.append(self._source(source))

    def _label(self, label: Label) -> Any:
        model = self._model(models.Label)(
            label.label, label.type, label.language, uri=label.uri
        )
        self._set_extra_data(model, label)
        return model

    def _note(self, note: Note) -> Any:
        model = self._model(models.Note)(
            note.note, note.type, note.language, note.markup, uri=note.uri
        )
        self._set_extra_data(model, note)
        return model

    def _source(self, source: Source) -> Any:
        model = self._model(models.Source)(
            source.citation, source.markup, uri=source.uri
        )
        self._set_extra_data(model, source)
        return model

    def _language(self, language_tag: str | None) -> Any:
        """
        Get the language model of a tag, creating it if needed.

        The skos objects already validated the tag.
        """
        language_tag = language_tag or "und"
        if language_tag in self.languages:
            return self.languages[language_tag]
        language_model = self._model(models.Language)
        language = self.session.get(language_model, language_tag)
        if language is None:
            language = language_model(language_tag)
            self.session.add(language)
        self.languages[language_tag] = language
        return language
