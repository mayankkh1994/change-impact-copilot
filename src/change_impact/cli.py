"""Command line: parses options, calls the other modules and prints their results."""

import argparse
import io
import logging
import os
import sys
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import replace

from change_impact.api_key import ApiKeyError, find_api_key
from change_impact.impact import Change, find_impact
from change_impact.impact_report import describe_impact
from change_impact.importer import import_files
from change_impact.model_settings import describe_sending
from change_impact.problems import Problem, escape_text, show_value
from change_impact.request_file import RequestFileError, read_request_file
from change_impact.request_reader import read_request
from change_impact.request_report import describe_reading, list_warnings
from change_impact.storage import ImportData, StorageError, list_imports, read_current_import
from change_impact.validation import Counts

logger = logging.getLogger(__name__)

DEFAULT_DATABASE = "change_impact.db"
MAX_SHOWN_PROBLEMS = 100
EXIT_CANCELLED = 130  # the usual code for a command stopped with Ctrl+C


class OutputError(Exception):
    """The result cannot be written to standard output. The message is safe to display."""


class _AddChange(argparse.Action):
    """Collects the change options in the order given."""

    def __call__(self, parser, namespace, values, option_string=None):
        changes = namespace.changes or []
        kind = option_string.removeprefix("--")
        namespace.changes = [*changes, Change(kind, *values)]


class _SetAssembly(argparse.Action):
    """Limits the change just before this option to one assembly."""

    def __call__(self, parser, namespace, values, option_string=None):
        changes = namespace.changes
        if not changes:
            parser.error(f"{option_string} must follow the change it belongs to")
        if changes[-1].assembly is not None:
            parser.error(f"{option_string} can be given only once for each change")
        namespace.changes = [*changes[:-1], replace(changes[-1], assembly=values)]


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

    impact_command = commands.add_parser(
        "impact",
        help="find the parts and documents that changes affect in the current import",
        description="Find the parts and documents that changes affect in the current import. "
        "Give one or more changes.",
        allow_abbrev=False,
    )
    for option, names, explanation in (
        ("--replace", ("OLD", "NEW"), "replace a part, everywhere or in one assembly"),
        ("--remove", ("PART",), "remove a part, everywhere or from one assembly"),
        ("--add", ("PART",), "add a part to an assembly; needs --in"),
        ("--revise", ("PART",), "revise a part, everywhere it is used"),
    ):
        impact_command.add_argument(
            option,
            dest="changes",
            action=_AddChange,
            nargs=len(names),
            metavar=names,
            help=explanation,
        )
    impact_command.add_argument(
        "--in",
        dest="changes",
        action=_SetAssembly,
        metavar="ASSEMBLY",
        help="limit the change just before this option to one assembly",
    )

    read_command = commands.add_parser(
        "read",
        help="read a written change request with an AI model and show its impact",
        description="Read a written change request with an AI model. Show what it changes, what is "
        "missing, and its impact on the current import if every change is clear.",
        allow_abbrev=False,
    )
    read_command.add_argument("file", metavar="FILE", help="change request, a UTF-8 text file")
    read_command.add_argument(
        "--yes", action="store_true", help="send the text to Anthropic without asking first"
    )
    read_command.set_defaults(sending=False)

    for command in (import_command, list_command, impact_command, read_command):
        command.set_defaults(usage_error=command.error)  # shows the usage of this command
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
    # parse_args would report unknown words with the general usage, and without escaping them.
    args, unknown = build_parser().parse_known_args(argv)
    if unknown:
        args.usage_error(f"unrecognized arguments: {', '.join(map(show_value, unknown))}")
    if args.command == "impact" and not args.changes:
        args.usage_error("give at least one of --replace, --remove, --add and --revise")
    try:
        if args.command == "import":
            return _run_import(args)
        if args.command == "impact":
            return _run_impact(args)
        if args.command == "read":
            return _run_read(args)
        return _run_list(args)
    except (StorageError, RequestFileError, ApiKeyError, OutputError) as error:
        _print_error(str(error))
    except KeyboardInterrupt:
        if args.command == "impact":
            message = "The impact check did not finish. It never changes the imported data."
        elif args.command == "read":
            message = (
                "The text may already have been sent to Anthropic and charged."
                if args.sending
                else "Nothing was sent."
            )
        else:
            # The interrupt may arrive just after the save, so do not claim nothing was saved.
            message = (
                "An import is saved completely or not at all; "
                "use the imports command to see what is saved."
            )
        print(f"Cancelled. {message}", file=sys.stderr)
        return EXIT_CANCELLED
    except Exception as error:  # the analyst gets a message, never a stack trace
        _print_error(f"Unexpected problem ({type(error).__name__}).")
    return 1


def _print_error(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr)


def _write_output(text: str, note: str = "") -> None:
    """Write a result to standard output, now, so that a failure is reported here.

    `note` is added to the error message, for what the user must know even without the output.
    """
    try:
        if sys.stdout is None:  # Python does this if the command is started without one
            raise OSError
        sys.stdout.write(text)
        sys.stdout.flush()
    except OSError as error:
        _discard_output()
        message = f"The output could not be written completely ({type(error).__name__}). {note}"
        raise OutputError(message.rstrip()) from error


def _discard_output() -> None:
    """Send what is left in the buffer nowhere. Python would otherwise fail on it at exit."""
    with suppress(AttributeError, OSError):
        null_device = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(null_device, sys.stdout.fileno())
        finally:
            os.close(null_device)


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
        message = f"This data is already loaded as import {result.number}. No new import was made."
    else:
        message = f"Saved import {result.number}: {_describe_counts(result.counts)}."
    _write_output(f"{message}\n", note=message)
    return 0


def _run_list(args: argparse.Namespace) -> int:
    imports = list_imports(args.db)
    lines = [] if imports else ["There are no imports yet."]
    for position, item in enumerate(imports):
        names = ", ".join(map(escape_text, (item.parts_file, item.bom_file, item.documents_file)))
        current = " (current)" if position == 0 else ""
        lines.append(
            f"Import {item.number}{current}: {item.imported_at:%Y-%m-%d %H:%M:%S} UTC, "
            f"{_describe_counts(item.counts)}, from {names}"
        )
    _write_output("\n".join(lines) + "\n")
    return 0


def _run_impact(args: argparse.Namespace) -> int:
    data = _read_data(args.db, "Impact check")
    if data is None:
        return 1
    result = find_impact(data, args.changes)
    if result.impact is None:
        for error in result.errors:
            place = "" if error.change_number is None else f"change {error.change_number}: "
            _print_error(f"{place}{error.message}")
        print(f"No impact is reported. Total errors: {len(result.errors)}", file=sys.stderr)
        return 1
    for warning in result.impact.warnings:
        print(f"Warning: {warning}", file=sys.stderr)
    _write_output(describe_impact(result.impact))
    return 0


def _run_read(args: argparse.Namespace) -> int:
    text = read_request_file(args.file)
    data = _read_data(args.db, "Request reading")
    if data is None:
        return 1
    key = find_api_key()
    # Imported here, because the SDK takes a second to load and the other commands do not need it.
    from change_impact.anthropic_client import AnthropicClient

    print(describe_sending([text]), file=sys.stderr)
    if not args.yes:
        agreed = ask_to_send()
        if agreed is None:
            _print_error(
                "Nothing was sent, because there is no terminal where you can answer the "
                "question. Use --yes to agree without being asked."
            )
            return 1
        if not agreed:
            print("Nothing was sent.", file=sys.stderr)
            return 1

    args.sending = True
    result = read_request(text, data, AnthropicClient(key))
    if result.usage is not None:
        print(result.usage, file=sys.stderr)
    if result.reading is None:
        _print_error(result.error.message)
        return 1
    for warning in list_warnings(result.reading):
        print(f"Warning: {warning}", file=sys.stderr)
    _write_output(describe_reading(result.reading))
    return 0


def ask_to_send() -> bool | None:
    """Return whether the user agrees, or None if there is no terminal where they can answer.

    This asks on standard error, because standard output is for results.
    """
    if sys.stdin is None or not sys.stdin.isatty():
        return None
    print("Send it? Type y or yes to agree: ", end="", file=sys.stderr, flush=True)
    reply = sys.stdin.readline()
    # Windows calls the empty device NUL a terminal. It gives no reply at all, not even a line end.
    return reply.strip().lower() in ("y", "yes") if reply else None


def _read_data(path: str, task: str) -> ImportData | None:
    """Return the current import, or None after telling the analyst that there is none."""
    try:
        data = read_current_import(path)
    except StorageError as error:
        logger.info("%s failed: %s", task, type(error).__name__)
        raise
    if data is None:
        _print_error("There is no import yet. Import data first, with the import command.")
    return data


def _print_problems(label: str, problems: Sequence[Problem]) -> None:
    for problem in problems[:MAX_SHOWN_PROBLEMS]:
        print(f"{label}: {problem}", file=sys.stderr)
    if len(problems) > MAX_SHOWN_PROBLEMS:
        print(f"Only the first {MAX_SHOWN_PROBLEMS} are shown.", file=sys.stderr)


def _describe_counts(counts: Counts) -> str:
    return f"{counts.parts} parts, {counts.links} BOM links, {counts.documents} documents"
