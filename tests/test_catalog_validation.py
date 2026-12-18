from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from phoenix_rescue.catalog import Catalog, CatalogError


def test_invalid_identifier_and_runbook_list_are_rejected(catalog_mapping: dict[str, Any]) -> None:
    catalog_mapping["runbooks"][0]["id"] = "INVALID"
    with pytest.raises(CatalogError, match="Invalid runbook identifier"):
        Catalog.from_mapping(catalog_mapping)

    with pytest.raises(CatalogError, match="list of objects"):
        Catalog.from_mapping({"schema_version": "1.0", "runbooks": "invalid"})


def test_non_object_catalog_root_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps([]), encoding="utf-8")
    with pytest.raises(CatalogError, match="root must be an object"):
        Catalog.from_path(path)


def test_invalid_runbook_scalar_fields_are_rejected(catalog_mapping: dict[str, Any]) -> None:
    for field, value, message in (
        ("priority", True, "priority"),
        ("confidence", 2.0, "confidence"),
        ("retry_safe", "false", "retry_safe"),
        ("title", "", "non-empty string"),
        ("error_patterns", [], "non-empty list"),
        ("next_steps", [""], "non-empty strings"),
    ):
        raw = json.loads(json.dumps(catalog_mapping))
        raw["runbooks"][0][field] = value
        with pytest.raises(CatalogError, match=message):
            Catalog.from_mapping(raw)


def test_get_unknown_runbook_raises_key_error(catalog: Catalog) -> None:
    with pytest.raises(KeyError):
        catalog.get("does-not-exist")
