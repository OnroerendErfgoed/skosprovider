"""
Create the tables of the models and fill the label, note and match types and a
few languages. Existing tables are dropped first.
"""

import argparse
import sys

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from skosprovider.sqlalchemy import models
from skosprovider.sqlalchemy.models import Initialiser
from skosprovider.sqlalchemy.scripts import load_model_classes


def main(argv=sys.argv):
    parser = argparse.ArgumentParser(
        description=__doc__, epilog='example: "%(prog)s sqlite:///skos.db"'
    )
    parser.add_argument("connect_uri")
    parser.add_argument(
        "--models",
        type=load_model_classes,
        default={},
        help="the model_classes dict of your own models, as package.module:NAME",
    )
    args = parser.parse_args(argv[1:])
    model_classes = args.models
    metadata = models.model_class(model_classes, models.Thing).metadata
    engine = create_engine(args.connect_uri)
    metadata.drop_all(engine)
    metadata.create_all(engine)
    with Session(engine) as session:
        Initialiser(session, model_classes).init_all()
        session.commit()
