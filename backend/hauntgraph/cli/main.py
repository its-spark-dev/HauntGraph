"""Developer_CLI entry point: ``python -m hauntgraph.cli`` / ``hauntgraph``.

Exit codes
    0  a verdict was produced and printed (VERIFIED, VIOLATION, PENDING or INCONCLUSIVE).
       The CLI reports a verification result; it does not pass/fail the target.
    1  unexpected internal error (never prints a verdict)
    2  usage error or unsupported sample (names it; no verdict)
    3  missing, unknown or invalid contract (names it; no verdict)
    4  environment unavailable: isolated report DB cannot be created, or the evidence DB
       path is unwritable or already exists without --overwrite (no verdict)

``verify-artifact`` (Task 14.2; LOCAL developer capability, never exposed by the API)
uses the same codes and adds
    3  also: the contract file is missing, invalid, out of scope or oversized
    5  artifact rejected before any read: missing, oversized, out of scope, not a
       regular file, unreadable, traversal / symlink escape (no verdict)
    6  capability disabled (``HAUNTGRAPH_LOCAL_ARTIFACTS=off``; no verdict)

With ``--format json`` errors are also JSON on stderr and stdout stays empty.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

from hauntgraph.api.schemas import MAX_SEED
from hauntgraph.artifact.evaluate import VerifyArtifactRequest, verify_artifact
from hauntgraph.artifact.evaluate import render_text as render_artifact_text
from hauntgraph.artifact.scope import DEFAULT_MAX_BYTES, HARD_MAX_BYTES
from hauntgraph.cli.errors import (
    EXIT_DISABLED,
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


ARTIFACT_EPILOG = f"""\
verify-artifact verifies ONE local JSON artifact against a DECLARED local contract
file through the same verdict engine. It is a local developer capability and is never
exposed through the API or the public demo. Both files must be regular files inside
--allow-root (default: the current directory) and at most --max-bytes (default
{DEFAULT_MAX_BYTES}, hard maximum {HARD_MAX_BYTES}). Without --claim no claim exists and
Claim_Alignment is NOT_ASSESSABLE.

exit codes:
  0  a verdict was produced and printed (any verdict)
  1  unexpected internal error (no verdict)
  2  usage error (no verdict)
  3  contract file missing, invalid, out of scope, oversized, or using an unsupported
     source/predicate (no verdict)
  4  environment unavailable: evidence DB path unwritable / exists without --overwrite
  5  artifact rejected before any read: missing, oversized, out of scope, not a regular
     file, unreadable, traversal or symlink escape (no verdict)
  6  capability disabled (HAUNTGRAPH_LOCAL_ARTIFACTS=off)
"""

LOCAL_ARTIFACTS_ENV = "HAUNTGRAPH_LOCAL_ARTIFACTS"


def local_artifacts_enabled() -> bool:
    """Capability toggle for the local CLI: on unless the variable says off."""
    return os.environ.get(LOCAL_ARTIFACTS_ENV, "on").strip().lower() not in {
        "off",
        "0",
        "false",
        "no",
    }


def _max_bytes(value: str) -> int:
    try:
        n = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"max-bytes must be an integer, got {value!r}") from exc
    if n < 1:
        raise argparse.ArgumentTypeError("max-bytes must be at least 1")
    return n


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
        epilog=EPILOG + "\n" + ARTIFACT_EPILOG,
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
    va = sub.add_parser(
        "verify-artifact",
        help="verify one local JSON artifact against a declared local contract file",
        epilog=ARTIFACT_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    va.add_argument("--artifact", required=True, metavar="PATH", help="local JSON artifact")
    va.add_argument("--contract-file", required=True, metavar="PATH", help="declared contract JSON")
    va.add_argument(
        "--allow-root",
        metavar="DIR",
        help="both files must resolve inside this directory (default: current directory)",
    )
    va.add_argument(
        "--claim",
        choices=("success", "failure"),
        help="optional UNTRUSTED claim to compare with the independent outcome",
    )
    va.add_argument(
        "--max-bytes",
        type=_max_bytes,
        metavar="N",
        help=f"per-file size limit (default {DEFAULT_MAX_BYTES}; hard maximum {HARD_MAX_BYTES})",
    )
    va.add_argument(
        "--db",
        metavar="PATH",
        help="NEW evidence DB path (local operator input only; default: unique temp file)",
    )
    va.add_argument("--overwrite", action="store_true", help="replace an existing --db file")
    va.add_argument("--json", dest="json_out", metavar="PATH|-", help="also write JSON result")
    va.add_argument("--format", choices=("text", "json"), default="text", dest="fmt")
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


def _output(doc: dict, args: argparse.Namespace, render=None) -> None:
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
            print((render or render_text)(doc), file=sys.stderr)
    else:
        print((render or render_text)(doc))


def _verify_artifact(args: argparse.Namespace, as_json: bool) -> int:
    try:
        if not local_artifacts_enabled():
            raise CliError(
                EXIT_DISABLED,
                "capability_disabled",
                f"verify-artifact is disabled ({LOCAL_ARTIFACTS_ENV}=off)",
            )
        doc = verify_artifact(
            VerifyArtifactRequest(
                artifact=args.artifact,
                contract_file=args.contract_file,
                allow_root=args.allow_root,
                claim=args.claim,
                max_bytes=args.max_bytes,
                db=Path(args.db) if args.db else None,
                overwrite=args.overwrite,
            )
        )
        _output(doc, args, render_artifact_text)
    except CliError as err:
        return _emit_error(err, as_json)
    except Exception as exc:  # noqa: BLE001 - last resort: never print a verdict on failure
        err = CliError(EXIT_INTERNAL, "internal_error", f"unexpected {type(exc).__name__}")
        return _emit_error(err, as_json)
    return EXIT_OK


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
    if args.command == "verify-artifact":
        return _verify_artifact(args, as_json)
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
