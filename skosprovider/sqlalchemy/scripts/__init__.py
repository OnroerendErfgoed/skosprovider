import argparse
import importlib

from skosprovider.sqlalchemy.models import ModelClasses


def load_model_classes(spec: str) -> ModelClasses:
    """
    Load the `model_classes` dict a `--models` option names, used as the
    `type` of that option.

    :param spec: `package.module:NAME`.
    """
    module, _, name = spec.partition(":")
    if not module or not name:
        raise argparse.ArgumentTypeError(
            f"{spec!r} is not of the form package.module:NAME"
        )
    return getattr(importlib.import_module(module), name)
