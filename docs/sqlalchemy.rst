.. _sqlalchemy_package:

SQLAlchemy
==========

The :mod:`skosprovider.sqlalchemy` package reads :term:`SKOS` from and writes
:term:`SKOS` to a relational database with `SQLAlchemy`_. It used to be the
separate ``skosprovider_sqlalchemy`` package. See
:ref:`sqlalchemy_migration` when upgrading from that package.

It needs the ``sqlalchemy`` extra:

.. code-block:: bash

    $ pip install skosprovider[sqlalchemy]

Because the package uses SQLAlchemy as an ORM layer, it is not tailored to any
specific database. It is tested on SQLite_. Other databases supported by
SQLAlchemy, eg. PostgreSQL_, should work.

Creating a database
-------------------

The default models live in :mod:`skosprovider.sqlalchemy.models`. Create
their tables with ``Base.metadata.create_all(engine)``, or with your own
migration tool, eg. alembic, on ``Base.metadata``. The
:class:`~skosprovider.sqlalchemy.models.Initialiser` fills the label, note and
match types and a few languages.

The ``init_skos_db`` script does both for a new database. It drops all
existing tables first.

.. code-block:: bash

   $ init_skos_db sqlite:///vocabs.db

Both scripts take a ``--models package.module:NAME`` option to use models of
your own instead, see :ref:`sqlalchemy_custom_models`.

Importing and reading a vocabulary
----------------------------------

:func:`~skosprovider.sqlalchemy.dumper.import_provider` imports any provider
into the database. A
:class:`~skosprovider.sqlalchemy.provider.SQLAlchemyProvider` reads one
concept scheme from the database.

.. literalinclude:: /../examples/sqlalchemy/roundtrip.py
    :language: python

The provider reads from the database on every call, so it suits large
vocabularies. :meth:`~skosprovider.sqlalchemy.provider.SQLAlchemyProvider.get_by_ids`
loads many concepts and collections with a fixed number of queries, one per
relationship, however many there are. The dumpers use it to dump a whole
provider.

Expanding concepts
------------------

:meth:`~skosprovider.provider.VocabularyProvider.expand` recursively queries
the narrower concepts by default. For large hierarchies, store a nested set of
every concept scheme in the visitation table with the ``calc_visitation``
script or the
:class:`~skosprovider.sqlalchemy.visitation.VisitationCalculator`, and pass
``expand_strategy="visit"`` to the provider.

.. code-block:: bash

   $ calc_visitation sqlite:///vocabs.db 1

Extending the models
--------------------

To store more about a concept, label, note or any other model, add models of
your own to the same :class:`~skosprovider.sqlalchemy.models.Base`, with a
foreign key to the table of the model, and add the relationship back to the
model, eg. a ``label_history`` table with a ``label_id``, and an
``update_history`` relationship added to
:class:`~skosprovider.sqlalchemy.models.Label`.

The provider loads concepts and collections with
:meth:`~skosprovider.sqlalchemy.provider.SQLAlchemyProvider.thing_query` and
the concept scheme with
:meth:`~skosprovider.sqlalchemy.provider.SQLAlchemyProvider.conceptscheme_query`.
Override them to load your own relationships in the same queries, so a
provider that loads all rows does not query every relationship of every row
on its own. :meth:`~skosprovider.sqlalchemy.provider.SQLAlchemyProvider.ref_query`
selects the concepts and collections that :meth:`find`, :meth:`get_all` and
the display methods return, with only their labels.

.. _sqlalchemy_custom_models:

Models of your own
------------------

To add columns or relationships to the tables, or to override a method of a
model, eg. ``set_extra_data``, build a set of models of your own on a
declarative base of your own with
:func:`~skosprovider.sqlalchemy.models.build_models`. Give it a model of your
own for every model to change, built from its mixin in
:mod:`skosprovider.sqlalchemy.models` and your base, with the class name of
the default model, or only a mixin of your own to build it from. It builds
every other model from its mixin, and returns the ``model_classes``: a dict
from each default model to the model of your own or the model built for it.
Pass it to :func:`~skosprovider.sqlalchemy.dumper.import_provider`,
:class:`~skosprovider.sqlalchemy.visitation.VisitationCalculator` and
:class:`~skosprovider.sqlalchemy.models.Initialiser`, and set it as
:attr:`~skosprovider.sqlalchemy.provider.SQLAlchemyProvider.model_classes`
on a subclass of the provider.

The models of your own are expected to have the columns and relationships of
the mixins: they are not validated. This example keeps the extra_data of the
labels in an author column and a history table of its own:

.. literalinclude:: /../examples/sqlalchemy/custom_extra_data_model.py
    :language: python

Extra data
----------

The extra_data loader of the provider receives the model of the concept
scheme, a concept or collection, or a label, note or source, and the skos
object built from it, and returns a :class:`rdflib.Graph` or `None`. The
extra_data dumper of
:func:`~skosprovider.sqlalchemy.dumper.import_provider` receives a skos object
and returns the values to set on its model, by attribute name, eg. a
relationship to a model of your own. The values are passed to the
``set_extra_data`` method of the model, which sets them as attributes. Models
of your own can override it to handle the values with the model at hand, see
:ref:`sqlalchemy_custom_models`.

The concept scheme, concept, collection, label, note and source models have a
nullable ``extra_data`` column. Pass
:func:`~skosprovider.sqlalchemy.extra_data.from_ntriples` as loader and
:func:`~skosprovider.sqlalchemy.extra_data.to_ntriples` as dumper to store
the extra_data in it as N-Triples. This example round trips the extra_data of
a turtle file through the database:

.. literalinclude:: /../examples/sqlalchemy/custom_roundtrip.py
    :language: python

Like everywhere else, extra_data is ignored by default. The column can not be
queried as RDF. To store extra_data in some other way, write your own loader
and dumper, eg. on models of your own, see :ref:`sqlalchemy_custom_models`.

.. _sqlalchemy_migration:

Migrating from skosprovider_sqlalchemy
--------------------------------------

The ``skosprovider_sqlalchemy`` package has been merged into skosprovider
2.0.0 as :mod:`skosprovider.sqlalchemy`. The ``skosprovider_sqlalchemy``
package remains usable with ``skosprovider < 2.0.0``, but is no longer
maintained.

* Install ``skosprovider[sqlalchemy]`` instead of ``skosprovider_sqlalchemy``.
* Imports move from ``skosprovider_sqlalchemy.providers`` to
  :mod:`skosprovider.sqlalchemy.provider` and from
  ``skosprovider_sqlalchemy.models`` to :mod:`skosprovider.sqlalchemy.models`.
  ``import_provider`` moves from ``skosprovider_sqlalchemy.utils`` to
  :mod:`skosprovider.sqlalchemy.dumper` and ``VisitationCalculator`` to
  :mod:`skosprovider.sqlalchemy.visitation`.
  :class:`~skosprovider.sqlalchemy.provider.SQLAlchemyProvider`,
  :func:`~skosprovider.sqlalchemy.dumper.import_provider` and
  :class:`~skosprovider.sqlalchemy.visitation.VisitationCalculator` can also
  be imported from :mod:`skosprovider.sqlalchemy` directly.
* Labels, notes and sources get a nullable ``uri`` column, so SKOS-XL labels
  and notes and sources with a uri are kept. Existing databases need it
  added, eg.:

  .. code-block:: sql

      ALTER TABLE label ADD COLUMN uri VARCHAR(512);
      ALTER TABLE note ADD COLUMN uri VARCHAR(512);
      ALTER TABLE source ADD COLUMN uri VARCHAR(512);

* The concept scheme, concept, label, note and source tables get a nullable
  ``extra_data`` column, see :mod:`skosprovider.sqlalchemy.extra_data`.
  Existing databases need it added, eg.:

  .. code-block:: sql

      ALTER TABLE conceptscheme ADD COLUMN extra_data TEXT;
      ALTER TABLE concept ADD COLUMN extra_data TEXT;
      ALTER TABLE label ADD COLUMN extra_data TEXT;
      ALTER TABLE note ADD COLUMN extra_data TEXT;
      ALTER TABLE source ADD COLUMN extra_data TEXT;
* The association tables, eg. ``concept_label``, are no longer attributes of
  :mod:`skosprovider.sqlalchemy.models`. Use eg.
  ``Base.metadata.tables["concept_label"]``.
* The deprecated ``skosprovider_sqlalchemy.models.label`` function is
  removed. Use the ``label`` method of a model or
  :func:`~skosprovider.sqlalchemy.models.best_label`. The language of
  ``label()`` defaults to `None` instead of `any`, like
  :func:`skosprovider.skos.label`.
* The ``type`` and ``language`` of a label model are plain properties instead
  of hybrid properties: they can no longer be used in queries. Use
  ``labeltype_id`` and ``language_id``.
* :func:`~skosprovider.sqlalchemy.dumper.import_provider` no longer fills the
  name of the languages it adds. It also imports the broader concepts, the
  collections a concept or collection is a member of, the superordinates and
  ``infer_concept_relations`` of a collection, which used to be lost unless
  the other side of the relation had them. An invalid language tag is
  already refused when the skos objects are built.
* :class:`~skosprovider.sqlalchemy.provider.SQLAlchemyProvider` raises a
  :class:`~skosprovider.exceptions.ConceptSchemeException` instead of an
  :class:`AttributeError` when its concept scheme does not exist.

.. _SQLAlchemy: https://www.sqlalchemy.org
.. _SQLite: https://www.sqlite.org
.. _PostgreSQL: https://www.postgresql.org
