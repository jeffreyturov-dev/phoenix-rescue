from __future__ import annotations

import json
from typing import Any

import pytest

from phoenix_rescue.catalog import Catalog, CatalogError
from phoenix_rescue.diagnosis import DiagnosisEngine, format_advice
from phoenix_rescue.fixtures import run_fixture_tests


def test_default_catalog_has_six_runbooks_and_valid_fixtures(catalog: Catalog) -> None:
    assert len(catalog.runbooks) == 6
    assert len({runbook.id for runbook in catalog.runbooks}) == 6
    result = run_fixture_tests(catalog)
    assert result.passed, result.failures
    assert result.total == 18
    assert result.runbooks_covered == 6


def test_no_match_is_explicit_and_conservative(catalog: Catalog) -> None:
    advice = DiagnosisEngine(catalog).diagnose("find_record", "An undocumented failure")
    assert advice.matched is False
    assert advice.runbook_id is None
    assert advice.confidence == 0.0
    assert advice.retry_safe is False
    assert "cannot infer" in advice.diagnosis
    assert "No fixture-tested runbook matched" in format_advice(advice)


def test_advice_is_json_serializable(catalog: Catalog) -> None:
    advice = DiagnosisEngine(catalog).diagnose("create_note", "Missing required property title")
    payload = advice.to_dict()
    assert json.loads(json.dumps(payload))["runbook_id"] == "schema-missing-required"
    assert payload["schema_version"] == "1.0"
    assert payload["retry"] == {"safe": False, "reason": advice.retry_reason}


def test_catalog_rejects_executable_fields(catalog_mapping: dict[str, Any]) -> None:
    catalog_mapping["runbooks"][0]["command"] = "rm -rf /"
    with pytest.raises(CatalogError, match="unexpected"):
        Catalog.from_mapping(catalog_mapping)


def test_catalog_rejects_invalid_regex(catalog_mapping: dict[str, Any]) -> None:
    catalog_mapping["runbooks"][0]["error_patterns"] = ["["]
    with pytest.raises(CatalogError, match="invalid regex"):
        Catalog.from_mapping(catalog_mapping)


def test_catalog_rejects_duplicate_identifiers(catalog_mapping: dict[str, Any]) -> None:
    catalog_mapping["runbooks"][1]["id"] = catalog_mapping["runbooks"][0]["id"]
    with pytest.raises(CatalogError, match="unique"):
        Catalog.from_mapping(catalog_mapping)


def test_catalog_requires_schema_version(catalog_mapping: dict[str, Any]) -> None:
    catalog_mapping["schema_version"] = "2.0"
    with pytest.raises(CatalogError, match="schema_version"):
        Catalog.from_mapping(catalog_mapping)


def test_empty_catalog_is_rejected() -> None:
    with pytest.raises(CatalogError, match="at least one"):
        Catalog.from_mapping({"schema_version": "1.0", "runbooks": []})


def test_tool_pattern_can_scope_a_custom_runbook(catalog_mapping: dict[str, Any]) -> None:
    raw = catalog_mapping["runbooks"][0]
    raw["id"] = "custom-tool-only"
    raw["tool_patterns"] = ["^only_this_tool$"]
    raw["error_patterns"] = ["synthetic failure"]
    custom = Catalog.from_mapping({"schema_version": "1.0", "runbooks": [raw]})
    engine = DiagnosisEngine(custom)
    assert engine.diagnose("only_this_tool", "Synthetic failure").matched
    assert not engine.diagnose("another_tool", "Synthetic failure").matched


def test_missing_catalog_file_is_a_clean_error(tmp_path: Any) -> None:
    with pytest.raises(CatalogError, match="Cannot load catalog"):
        Catalog.from_path(tmp_path / "missing.json")


def test_fixture_file_rejects_empty_fixture_list(tmp_path: Any, catalog: Catalog) -> None:
    path = tmp_path / "fixtures.json"
    path.write_text(json.dumps({"schema_version": "1.0", "fixtures": []}), encoding="utf-8")
    with pytest.raises(CatalogError, match="non-empty"):
        run_fixture_tests(catalog, path)
