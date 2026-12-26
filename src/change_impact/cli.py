"""Command line: parses options, calls the import functions and prints their results."""

import argparse
import io
import sys
from collections.abc import Sequence

from change_impact.importer import import_files
from change_impact.problems import Problem, escape_text
from change_impact.storage import StorageError, list_imports
from change_impact.validation import Counts

DEFAULT_DATABASE = "change_impact.db"
MAX_SHOWN_PROBLEMS = 100
EXIT_CANCELLED = 130  # the usual code for a command stopped with Ctrl+C


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m change_impact", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    import_command = commands.add_parser(
        "import", help="check three CSV files and save them as a new import", allow_abbrev=False
    )
    import_command.add_argument("--parts", required=True, metavar="FILE", help="parts CSV file")
    import_command.add_argument("--bom", required=True, metavar="FILE", help="BOM CSV file")
    import_command.add_argument(
        "--documents", required=True, metavar="FILE", help="documents CSV file"
    )

    list_command = commands.add_parser("imports", help="list the imports", allow_abbrev=False)

    for command in (import_command, list_command):
        command.add_argument(
            "--db",
            default=DEFAULT_DATABASE,
            metavar="FILE",
            help="database file (default: %(default)s in the current folder)",
        )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            # Not every terminal can show every character. That must not stop the command.
            stream.reconfigure(errors="backslashreplace")
    args = build_parser().parse_args(argv)
    try:
        if args.command == "import":
            return _run_import(args)
        return _run_list(args)
    except StorageError as error:
        _print_error(str(error))
    except KeyboardInterrupt:
        # The interrupt may arrive just after the save, so do not claim that nothing was saved.
        print(
            "Cancelled. An import is saved completely or not at all; "
            "use the imports command to see what is saved.",
            file=sys.stderr,
        )
        return EXIT_CANCELLED
    except Exception as error:  # the analyst gets a message, never a stack trace
        _print_error(f"Unexpected problem ({type(error).__name__}).")
    return 1


def _print_error(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr)


def _run_import(args: argparse.Namespace) -> int:
    result = import_files(args.parts, args.bom, args.documents, args.db)
    _print_problems("Warning", result.warnings)
    for note in result.notes:
        print(f"Note: {note}", file=sys.stderr)
    if result.errors:
        _print_problems("Error", result.errors)
        print(f"Nothing was saved. Total errors: {len(result.errors)}", file=sys.stderr)
        return 1
    if result.already_loaded:
        print(f"This data is already loaded as import {result.number}. No new import was made.")
    else:
        print(f"Saved import {result.number}: {_describe_counts(result.counts)}.")
    return 0


def _run_list(args: argparse.Namespace) -> int:
    imports = list_imports(args.db)
    if not imports:
        print("There are no imports yet.")
    for position, item in enumerate(imports):
        names = ", ".join(map(escape_text, (item.parts_file, item.bom_file, item.documents_file)))
        current = " (current)" if position == 0 else ""
        print(
            f"Import {item.number}{current}: {item.imported_at:%Y-%m-%d %H:%M:%S} UTC, "
            f"{_describe_counts(item.counts)}, from {names}"
        )
    return 0


def _print_problems(label: str, problems: Sequence[Problem]) -> None:
    for problem in problems[:MAX_SHOWN_PROBLEMS]:
        print(f"{label}: {problem}", file=sys.stderr)
    if len(problems) > MAX_SHOWN_PROBLEMS:
        print(f"Only the first {MAX_SHOWN_PROBLEMS} are shown.", file=sys.stderr)


def _describe_counts(counts: Counts) -> str:
    return f"{counts.parts} parts, {counts.links} BOM links, {counts.documents} documents"
