from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from phoenix_rescue.catalog import Catalog
from phoenix_rescue.cli import main


def test_runbook_test_and_list_commands(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["runbooks", "test"]) == 0
    assert "18 fixtures passed across 6 runbooks" in capsys.readouterr().out

    assert main(["runbooks", "list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed) == 6
    assert {item["retry_safe"] for item in listed} == {False}


def test_diagnose_stdin_text_and_json(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        "sys.stdin", io.StringIO("Additional property 'legacy_body' is not allowed")
    )
    assert main(["diagnose", "--tool", "create_note"]) == 0
    assert "schema-unknown-field" in capsys.readouterr().out

    monkeypatch.setattr("sys.stdin", io.StringIO("Missing required property 'title'"))
    assert main(["diagnose", "--tool", "create_note", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["runbook_id"] == "schema-missing-required"


def test_diagnose_file_and_empty_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    error_file = tmp_path / "error.txt"
    error_file.write_text("HTTP 429 Too Many Requests", encoding="utf-8")
    assert main(["diagnose", "--file", str(error_file), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["runbook_id"] == "upstream-rate-limit"

    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert main(["diagnose"]) == 2
    assert "provide an error" in capsys.readouterr().err


def test_invalid_catalog_path_is_a_clean_cli_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "missing.json"
    assert main(["--catalog", str(missing), "runbooks", "list"]) == 2
    assert "Cannot load catalog" in capsys.readouterr().err


def test_wrap_requires_a_command(catalog: Catalog) -> None:
    assert catalog.runbooks
    with pytest.raises(SystemExit) as exc_info:
        main(["wrap", "--"])
    assert exc_info.value.code == 2


def test_wrap_missing_executable_is_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["wrap", "--", str(tmp_path / "missing-server")]) == 2
    assert "phoenix-rescue:" in capsys.readouterr().err


def test_runbook_text_listing_and_fixture_failure_exit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["runbooks", "list"]) == 0
    assert "schema-unknown-field" in capsys.readouterr().out

    fixtures = tmp_path / "fixtures.json"
    fixtures.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "fixtures": [
                    {
                        "id": "intentional-mismatch",
                        "runbook": "schema-unknown-field",
                        "tool": "create_note",
                        "error": "An unmatched synthetic failure",
                        "should_match": True,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    assert main(["runbooks", "test", "--fixtures", str(fixtures)]) == 1
    captured = capsys.readouterr()
    assert "FAIL" in captured.err
    assert "failure(s)" in captured.err
