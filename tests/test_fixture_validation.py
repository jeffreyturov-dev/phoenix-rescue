from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from phoenix_rescue.catalog import Catalog, CatalogError
from phoenix_rescue.fixtures import run_fixture_tests


def write_fixtures(path: Path, fixtures: Any, schema_version: str = "1.0") -> Path:
    path.write_text(
        json.dumps({"schema_version": schema_version, "fixtures": fixtures}),
        encoding="utf-8",
    )
    return path


def fixture(identifier: str, runbook: str, should_match: bool = False) -> dict[str, Any]:
    return {
        "id": identifier,
        "runbook": runbook,
        "tool": "synthetic",
        "error": "An unmatched synthetic failure",
        "should_match": should_match,
    }


def test_duplicate_fixture_and_unknown_runbook_are_failures(
    tmp_path: Path, catalog: Catalog
) -> None:
    runbook = catalog.runbooks[0].id
    path = write_fixtures(
        tmp_path / "fixtures.json",
        [fixture("same", runbook), fixture("same", runbook), fixture("other", "absent")],
    )
    result = run_fixture_tests(catalog, path)
    assert any("duplicate fixture" in failure for failure in result.failures)
    assert any("unknown runbook" in failure for failure in result.failures)


def test_wrong_match_and_missing_coverage_are_failures(tmp_path: Path, catalog: Catalog) -> None:
    runbook = catalog.runbooks[0].id
    path = write_fixtures(
        tmp_path / "fixtures.json", [fixture("wrong-positive", runbook, should_match=True)]
    )
    result = run_fixture_tests(catalog, path)
    assert any("wrong-positive" in failure for failure in result.failures)
    assert any("no negative fixture" in failure for failure in result.failures)


def test_non_boolean_should_match_is_a_failure(tmp_path: Path, catalog: Catalog) -> None:
    raw = fixture("invalid-boolean", catalog.runbooks[0].id)
    raw["should_match"] = "yes"
    path = write_fixtures(tmp_path / "fixtures.json", [raw])
    result = run_fixture_tests(catalog, path)
    assert any("should_match must be a boolean" in failure for failure in result.failures)


def test_fixture_schema_and_types_are_validated(tmp_path: Path, catalog: Catalog) -> None:
    path = write_fixtures(tmp_path / "fixtures.json", [], schema_version="2.0")
    with pytest.raises(CatalogError, match="schema_version"):
        run_fixture_tests(catalog, path)

    path = write_fixtures(tmp_path / "fixtures.json", ["not-an-object"])
    with pytest.raises(CatalogError, match="must be an object"):
        run_fixture_tests(catalog, path)

    raw = fixture("invalid-id", catalog.runbooks[0].id)
    raw["id"] = None
    path = write_fixtures(tmp_path / "fixtures.json", [raw])
    with pytest.raises(CatalogError, match="non-empty string"):
        run_fixture_tests(catalog, path)


def test_missing_fixture_file_is_a_clean_error(tmp_path: Path, catalog: Catalog) -> None:
    with pytest.raises(CatalogError, match="Cannot load fixtures"):
        run_fixture_tests(catalog, tmp_path / "missing.json")
