from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from phoenix_rescue import __version__
from phoenix_rescue.catalog import Catalog, CatalogError
from phoenix_rescue.diagnosis import DiagnosisEngine, format_advice
from phoenix_rescue.fixtures import run_fixture_tests
from phoenix_rescue.proxy import StdioProxy
from phoenix_rescue.redaction import MAX_ERROR_CHARS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="phoenix-rescue",
        description="Fixture-tested recovery guidance for MCP tool failures.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--catalog", type=Path, help="Path to a custom runbook catalog JSON")
    commands = parser.add_subparsers(dest="command", required=True)

    diagnose = commands.add_parser("diagnose", help="Diagnose one error read from stdin or a file")
    diagnose.add_argument("--tool", default="unknown", help="Name of the failed tool")
    diagnose.add_argument(
        "--file", type=Path, help="Read the error from this file instead of stdin"
    )
    diagnose.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON")

    runbooks = commands.add_parser("runbooks", help="Inspect and test the runbook catalog")
    runbook_commands = runbooks.add_subparsers(dest="runbook_command", required=True)
    list_parser = runbook_commands.add_parser("list", help="List available runbooks")
    list_parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON")
    test_parser = runbook_commands.add_parser(
        "test", help="Replay all positive and negative fixtures"
    )
    test_parser.add_argument("--fixtures", type=Path, help="Path to custom fixture JSON")

    wrap = commands.add_parser("wrap", help="Wrap one upstream MCP stdio server")
    wrap.add_argument(
        "--dlp",
        choices=("redact", "strict"),
        default="redact",
        help=(
            "Error redaction policy; strict suppresses all upstream tools/call result content "
            "and stderr (default: redact)"
        ),
    )
    wrap.add_argument(
        "upstream",
        nargs=argparse.REMAINDER,
        help="Upstream command, normally preceded by --",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        catalog = Catalog.from_path(args.catalog) if args.catalog else Catalog.default()
        if args.command == "diagnose":
            return _diagnose(args, catalog)
        if args.command == "runbooks":
            return _runbooks(args, catalog)
        if args.command == "wrap":
            command = list(args.upstream)
            if command and command[0] == "--":
                command.pop(0)
            if not command:
                parser.error("wrap requires an upstream command after --")
            return asyncio.run(StdioProxy(command, catalog, dlp_mode=args.dlp).run())
    except (CatalogError, OSError) as exc:
        print(f"phoenix-rescue: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 2


def _diagnose(args: argparse.Namespace, catalog: Catalog) -> int:
    if args.file:
        error = args.file.read_text(encoding="utf-8", errors="replace")[:MAX_ERROR_CHARS]
    else:
        error = sys.stdin.read(MAX_ERROR_CHARS + 1)[:MAX_ERROR_CHARS]
    if not error.strip():
        print("phoenix-rescue: provide an error on stdin or with --file", file=sys.stderr)
        return 2
    advice = DiagnosisEngine(catalog).diagnose(args.tool, error)
    if args.as_json:
        print(json.dumps(advice.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(format_advice(advice))
    return 0


def _runbooks(args: argparse.Namespace, catalog: Catalog) -> int:
    if args.runbook_command == "list":
        if args.as_json:
            payload = [
                {
                    "id": runbook.id,
                    "title": runbook.title,
                    "category": runbook.category,
                    "retry_safe": runbook.retry_safe,
                }
                for runbook in catalog.runbooks
            ]
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            for runbook in catalog.runbooks:
                print(f"{runbook.id}\t{runbook.category}\t{runbook.title}")
        return 0

    result = run_fixture_tests(catalog, args.fixtures)
    if result.passed:
        print(f"{result.total} fixtures passed across {result.runbooks_covered} runbooks")
        return 0
    for failure in result.failures:
        print(f"FAIL {failure}", file=sys.stderr)
    print(f"{result.total} fixtures replayed; {len(result.failures)} failure(s)", file=sys.stderr)
    return 1


def entrypoint() -> None:
    raise SystemExit(main())
