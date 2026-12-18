from __future__ import annotations

import json
from copy import deepcopy
from importlib import resources
from pathlib import Path
from typing import Any

import pytest

from phoenix_rescue.catalog import Catalog

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def catalog() -> Catalog:
    return Catalog.default()


@pytest.fixture()
def catalog_mapping() -> dict[str, Any]:
    source = resources.files("phoenix_rescue").joinpath("data/runbooks.json")
    with source.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)
    assert isinstance(raw, dict)
    return deepcopy(raw)
