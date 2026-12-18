from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from phoenix_rescue.catalog import Catalog, CatalogError
from phoenix_rescue.diagnosis import DiagnosisEngine


@dataclass(frozen=True)
class FixtureResult:
    total: int
    failures: tuple[str, ...]
    runbooks_covered: int

    @property
    def passed(self) -> bool:
        return not self.failures


def run_fixture_tests(catalog: Catalog, fixture_path: str | Path | None = None) -> FixtureResult:
    fixtures = _load_fixtures(fixture_path)
    engine = DiagnosisEngine(catalog)
    failures: list[str] = []
    covered: set[str] = set()
    positive: set[str] = set()
    negative: set[str] = set()
    seen_ids: set[str] = set()

    for fixture in fixtures:
        identifier = _required_string(fixture.get("id"), "fixture id")
        if identifier in seen_ids:
            failures.append(f"{identifier}: duplicate fixture identifier")
            continue
        seen_ids.add(identifier)
        runbook_id = _required_string(fixture.get("runbook"), f"{identifier} runbook")
        try:
            catalog.get(runbook_id)
        except KeyError:
            failures.append(f"{identifier}: unknown runbook {runbook_id}")
            continue
        tool = _required_string(fixture.get("tool"), f"{identifier} tool")
        error = _required_string(fixture.get("error"), f"{identifier} error")
        should_match = fixture.get("should_match")
        if not isinstance(should_match, bool):
            failures.append(f"{identifier}: should_match must be a boolean")
            continue

        advice = engine.diagnose(tool, error)
        actual = advice.runbook_id if advice.matched else None
        expected = runbook_id if should_match else None
        covered.add(runbook_id)
        if should_match:
            positive.add(runbook_id)
        else:
            negative.add(runbook_id)
        if actual != expected:
            failures.append(f"{identifier}: expected {expected}, got {actual}")

    for runbook in catalog.runbooks:
        if runbook.id not in positive:
            failures.append(f"{runbook.id}: no positive fixture")
        if runbook.id not in negative:
            failures.append(f"{runbook.id}: no negative fixture")

    return FixtureResult(
        total=len(fixtures), failures=tuple(failures), runbooks_covered=len(covered)
    )


def _load_fixtures(path: str | Path | None) -> list[dict[str, Any]]:
    try:
        if path is None:
            source = resources.files("phoenix_rescue").joinpath("data/fixtures.json")
            with source.open("r", encoding="utf-8") as handle:
                raw = json.load(handle)
        else:
            with Path(path).open(encoding="utf-8") as handle:
                raw = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError(f"Cannot load fixtures: {exc}") from exc

    if not isinstance(raw, dict) or raw.get("schema_version") != "1.0":
        raise CatalogError("Fixture file must use schema_version 1.0")
    fixtures = raw.get("fixtures")
    if not isinstance(fixtures, list) or not fixtures:
        raise CatalogError("Fixture file must contain a non-empty fixtures list")
    if not all(isinstance(fixture, dict) for fixture in fixtures):
        raise CatalogError("Every fixture must be an object")
    return fixtures


def _required_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CatalogError(f"{field} must be a non-empty string")
    return value
