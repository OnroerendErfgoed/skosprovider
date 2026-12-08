import importlib
import sys

import pytest


def test_missing_extra(monkeypatch):
    monkeypatch.setitem(sys.modules, "sqlalchemy", None)
    monkeypatch.delitem(sys.modules, "skosprovider.sqlalchemy")
    with pytest.raises(ImportError, match=r"pip install skosprovider\[sqlalchemy\]"):
        importlib.import_module("skosprovider.sqlalchemy")
