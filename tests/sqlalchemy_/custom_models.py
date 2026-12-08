"""
A set of models of your own, with an author on every label, and an extra
column on the concept scheme built from a mixin.
"""

from sqlalchemy import String
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import mapped_column

from skosprovider.sqlalchemy import models


class Base(DeclarativeBase):
    pass


class Label(models.LabelMixin, Base):
    author: Mapped[str | None] = mapped_column(String(255))


class PublisherConceptSchemeMixin(models.ConceptSchemeMixin):
    publisher: Mapped[str | None] = mapped_column(String(255))


MODEL_CLASSES = models.build_models(
    Base,
    {models.Label: Label, models.ConceptScheme: PublisherConceptSchemeMixin},
)
LabelType = MODEL_CLASSES[models.LabelType]
ConceptScheme = MODEL_CLASSES[models.ConceptScheme]
Visitation = MODEL_CLASSES[models.Visitation]
