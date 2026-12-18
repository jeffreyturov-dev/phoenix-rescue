from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path
from typing import Any

from phoenix_rescue.models import Runbook

_IDENTIFIER = re.compile(r"^[a-z][a-z0-9-]{2,63}$")


class CatalogError(ValueError):
    """Raised when a runbook catalog or fixture file is invalid."""


class Catalog:
    def __init__(self, runbooks: tuple[Runbook, ...]) -> None:
        if not runbooks:
            raise CatalogError("The catalog must contain at least one runbook")
        identifiers = [runbook.id for runbook in runbooks]
        if len(identifiers) != len(set(identifiers)):
            raise CatalogError("Runbook identifiers must be unique")
        for runbook in runbooks:
            if not _IDENTIFIER.fullmatch(runbook.id):
                raise CatalogError(f"Invalid runbook identifier: {runbook.id}")
            for pattern in (*runbook.tool_patterns, *runbook.error_patterns):
                try:
                    re.compile(pattern, re.IGNORECASE)
                except re.error as exc:
                    raise CatalogError(f"{runbook.id}: invalid regex {pattern!r}: {exc}") from exc
        self.runbooks = tuple(sorted(runbooks, key=lambda item: item.priority, reverse=True))

    @classmethod
    def from_mapping(cls, raw: dict[str, Any]) -> Catalog:
        if set(raw) != {"schema_version", "runbooks"} or raw["schema_version"] != "1.0":
            raise CatalogError("Expected schema_version 1.0 and a runbooks list")
        entries = raw["runbooks"]
        if not isinstance(entries, list) or not all(isinstance(item, dict) for item in entries):
            raise CatalogError("runbooks must be a list of objects")
        try:
            return cls(tuple(Runbook.from_mapping(item) for item in entries))
        except ValueError as exc:
            raise CatalogError(str(exc)) from exc

    @classmethod
    def from_path(cls, path: str | Path) -> Catalog:
        source = Path(path)
        try:
            with source.open(encoding="utf-8") as handle:
                raw = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise CatalogError(f"Cannot load catalog {source}: {exc}") from exc
        if not isinstance(raw, dict):
            raise CatalogError("The catalog root must be an object")
        return cls.from_mapping(raw)

    @classmethod
    def default(cls) -> Catalog:
        source = resources.files("phoenix_rescue").joinpath("data/runbooks.json")
        try:
            with source.open("r", encoding="utf-8") as handle:
                raw = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise CatalogError(f"Cannot load the embedded catalog: {exc}") from exc
        if not isinstance(raw, dict):
            raise CatalogError("The embedded catalog root must be an object")
        return cls.from_mapping(raw)

    def get(self, identifier: str) -> Runbook:
        for runbook in self.runbooks:
            if runbook.id == identifier:
                return runbook
        raise KeyError(identifier)
