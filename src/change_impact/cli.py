"""Command line: parses options, calls the import functions and prints their results."""

import argparse
import sys
from collections.abc import Sequence

DEFAULT_DATABASE = "change_impact.db"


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
    args = build_parser().parse_args(argv)
    print(f"The {args.command} command is not available yet.", file=sys.stderr)
    return 1
