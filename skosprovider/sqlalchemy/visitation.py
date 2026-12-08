"""
Calculate the nested set of a concept scheme, used by the `visit` expand
strategy of :class:`~skosprovider.sqlalchemy.provider.SQLAlchemyProvider`.
"""

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from skosprovider.sqlalchemy import models

log = logging.getLogger(__name__)


class VisitationCalculator:
    """
    Generates a nested set for a conceptscheme.
    """

    def __init__(
        self, session: Session, model_classes: models.ModelClasses | None = None
    ) -> None:
        """
        :param session: A database session.
        :param model_classes: The models that replace the default models, see
            :mod:`skosprovider.sqlalchemy.models`.
        """
        self.session = session
        self.model_classes = model_classes or {}
        self.count = 0
        self.depth = 0
        self.visitation: list[dict[str, int]] = []

    def visit(self, conceptscheme: Any) -> list[dict[str, int]]:
        """
        Calculate a nested set representation of a concept scheme.

        :param conceptscheme: The `ConceptScheme` model for which the nested
            set will be calculated.
        :returns: A dict with the `id`, `lft`, `rght` and `depth` of every
            position of a concept, sorted on `lft`.
        """
        self.count = 0
        self.depth = 0
        self.visitation = []
        concept = models.model_class(self.model_classes, models.Concept)
        # get all possible top concepts
        top = (
            self.session.execute(
                select(concept).where(
                    concept.conceptscheme == conceptscheme,
                    ~concept.broader_concepts.any(),
                )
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

        for c in top:
            if not _has_higher_concept(c):
                self._visit_concept(c)
        self.visitation.sort(key=lambda v: v["lft"])
        return self.visitation

    def _visit_concept(self, concept: Any) -> None:
        if concept.type == "concept":
            log.debug("Visiting concept %s.", concept.id)
            self.depth += 1
            self.count += 1
            v = {"id": concept.id, "lft": self.count, "depth": self.depth}
            for nc in concept.narrower_concepts:
                self._visit_concept(nc)
            for ncol in concept.narrower_collections:
                if ncol.infer_concept_relations:
                    self._visit_concept(ncol)
            self.count += 1
            v["rght"] = self.count
            self.visitation.append(v)
            self.depth -= 1
        elif concept.type == "collection":
            log.debug("Visiting collection %s.", concept.id)
            for m in concept.members:
                self._visit_concept(m)
