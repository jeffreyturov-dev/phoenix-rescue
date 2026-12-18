from __future__ import annotations

import runpy
import sys

import pytest


def test_module_entrypoint(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["phoenix-rescue", "--version"])
    with pytest.raises(SystemExit) as exc_info:
        runpy.run_module("phoenix_rescue", run_name="__main__", alter_sys=True)
    assert exc_info.value.code == 0
    assert capsys.readouterr().out.strip() == "phoenix-rescue 0.1.0"
