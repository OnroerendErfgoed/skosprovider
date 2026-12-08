"""
Calculate the nested set of a concept scheme and store it in the visitation
table.
"""

import argparse
import sys

from sqlalchemy import create_engine
from sqlalchemy import delete
from sqlalchemy.orm import Session

from skosprovider.sqlalchemy import models
from skosprovider.sqlalchemy.scripts import load_model_classes
from skosprovider.sqlalchemy.visitation import VisitationCalculator


def main(argv=sys.argv):
    parser = argparse.ArgumentParser(
        description=__doc__, epilog='example: "%(prog)s sqlite:///skos.db 1"'
    )
    parser.add_argument("connect_uri")
    parser.add_argument("concept_scheme_id", type=int)
    parser.add_argument(
        "--models",
        type=load_model_classes,
        default={},
        help="the model_classes dict of your own models, as package.module:NAME",
    )
    args = parser.parse_args(argv[1:])
    model_classes = args.models
    conceptscheme_model = models.model_class(model_classes, models.ConceptScheme)
    visitation_model = models.model_class(model_classes, models.Visitation)
    engine = create_engine(args.connect_uri)
    with Session(engine) as session:
        conceptscheme = session.get(conceptscheme_model, args.concept_scheme_id)
        if conceptscheme is None:
            parser.error(f"concept scheme {args.concept_scheme_id} does not exist")
        session.execute(
            delete(visitation_model).where(
                visitation_model.conceptscheme_id == conceptscheme.id
            )
        )
        for v in VisitationCalculator(session, model_classes).visit(conceptscheme):
            session.add(
                visitation_model(
                    conceptscheme=conceptscheme,
                    concept_id=v["id"],
                    lft=v["lft"],
                    rght=v["rght"],
                    depth=v["depth"],
                )
            )
        session.commit()
