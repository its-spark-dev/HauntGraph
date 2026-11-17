"""Developer_CLI entry point: ``python -m hauntgraph.cli`` / ``hauntgraph``.

Exit codes
    0  a verdict was produced and printed (VERIFIED, VIOLATION, PENDING or INCONCLUSIVE).
       The CLI reports a verification result; it does not pass/fail the target.
    1  unexpected internal error (never prints a verdict)
    2  usage error or unsupported sample (names it; no verdict)
    3  missing, unknown or invalid contract (names it; no verdict)
    4  environment unavailable: isolated report DB cannot be created, or the evidence DB
       path is unwritable or already exists without --overwrite (no verdict)

With ``--format json`` errors are also JSON on stderr and stdout stays empty.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

from hauntgraph.api.schemas import MAX_SEED
from hauntgraph.cli.errors import (
    EXIT_INTERNAL,
    EXIT_OK,
    EXIT_USAGE,
    CliError,
    environment_unavailable,
)
from hauntgraph.cli.evaluate import EvaluateRequest, evaluate_sample, render_text
from hauntgraph.cli.samples import SAMPLES, SUPPORTED_CONTRACTS

EPILOG = """\
exit codes:
  0  a verdict was produced and printed (VERIFIED, VIOLATION, PENDING or INCONCLUSIVE);
     the CLI reports a verification result, not pass/fail of the target
  1  unexpected internal error (no verdict printed)
  2  usage error or unsupported sample (no verdict)
  3  missing, unknown or invalid contract (no verdict)
  4  environment unavailable: report DB cannot be created, or evidence DB path is
     unwritable / exists without --overwrite (no verdict)
"""


def _seed(value: str) -> int:
    try:
        seed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"seed must be an integer, got {value!r}") from exc
    if not 0 <= seed <= MAX_SEED:
        raise argparse.ArgumentTypeError(f"seed must be between 0 and {MAX_SEED}")
    return seed


class _Parser(argparse.ArgumentParser):
    json_errors = False

    def error(self, message: str) -> NoReturn:
        if self.json_errors:
            err = CliError(EXIT_USAGE, "usage_error", message)
            print(json.dumps(err.to_json()), file=sys.stderr)
            raise SystemExit(EXIT_USAGE)
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def build_parser() -> _Parser:
    parser = _Parser(
        prog="hauntgraph",
        description="HauntGraph developer CLI (laboratory-fixture samples; no network, no LLM).",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    ev = sub.add_parser(
        "evaluate",
        help="run a supported sample and print its independently verified outcome",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ev.add_argument("--sample", required=True, help=f"one of: {', '.join(sorted(SAMPLES))}")
    ev.add_argument("--contract", metavar="NAME[@VERSION]", help="default: the sample's contract")
    ev.add_argument("--fault", choices=("on", "off"), default="on")
    ev.add_argument("--seed", type=_seed, help="fault seed (default: the scenario default)")
    ev.add_argument(
        "--db",
        metavar="PATH",
        help="NEW evidence DB path (local operator input only; default: unique temp file)",
    )
    ev.add_argument("--overwrite", action="store_true", help="replace an existing --db file")
    ev.add_argument("--json", dest="json_out", metavar="PATH|-", help="also write JSON result")
    ev.add_argument("--format", choices=("text", "json"), default="text", dest="fmt")
    sub.add_parser("list-samples", help="print the supported samples and contracts")
    return parser


def _emit_error(err: CliError, as_json: bool) -> int:
    if as_json:
        print(json.dumps(err.to_json()), file=sys.stderr)
    else:
        print(f"error: {err.message}", file=sys.stderr)
    return err.exit_code


def _list_samples() -> int:
    print("Supported samples:")
    for s in SAMPLES.values():
        print(f"  {s.id:28} {s.description}")
    print("Supported contracts:")
    for name, version in SUPPORTED_CONTRACTS:
        print(f"  {name}@{version}")
    return EXIT_OK


def _output(doc: dict, args: argparse.Namespace) -> None:
    """Write the JSON file first so a failure there happens before anything is printed."""
    rendered = json.dumps(doc, indent=2, sort_keys=False)
    if args.json_out and args.json_out != "-":
        try:
            Path(args.json_out).write_text(rendered + "\n", encoding="utf-8")
        except OSError as exc:
            raise environment_unavailable(
                f"cannot write JSON output {args.json_out} ({type(exc).__name__})"
            ) from exc
    if args.fmt == "json" or args.json_out == "-":
        print(rendered)
        if args.fmt == "text":
            print(render_text(doc), file=sys.stderr)
    else:
        print(render_text(doc))


def main(argv: Sequence[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    parser.json_errors = any(
        a == "json" and i > 0 and args_list[i - 1] == "--format" or a == "--format=json"
        for i, a in enumerate(args_list)
    )
    for action in parser._subparsers._group_actions:  # type: ignore[union-attr]
        for sp in action.choices.values():  # type: ignore[union-attr]
            sp.json_errors = parser.json_errors
    try:
        args = parser.parse_args(args_list)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE
    if args.command == "list-samples":
        return _list_samples()
    as_json = args.fmt == "json"
    try:
        doc = evaluate_sample(
            EvaluateRequest(
                sample=args.sample,
                contract=args.contract,
                fault=args.fault,
                seed=args.seed,
                db=Path(args.db) if args.db else None,
                overwrite=args.overwrite,
            )
        )
        _output(doc, args)
    except CliError as err:
        return _emit_error(err, as_json)
    except Exception as exc:  # noqa: BLE001 - last resort: never print a verdict on failure
        err = CliError(EXIT_INTERNAL, "internal_error", f"unexpected {type(exc).__name__}")
        return _emit_error(err, as_json)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
