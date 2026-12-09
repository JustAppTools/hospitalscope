"""Run the local Phase 2A data pipeline."""

import argparse
import sys
from pathlib import Path

from .inventory import build_inventory
from .output import publish_inventory
from .sources import (
    PipelineError,
    acquire_artifact,
    load_sources,
    raw_file,
    source_rows,
    verify_file,
)

REPOSITORY = Path(__file__).resolve().parent.parent
DEFAULT_WORKSPACE = REPOSITORY / ".hospital-data"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workspace", type=Path, default=DEFAULT_WORKSPACE, help="Local data workspace"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for command, description in (
        ("acquire", "Download and verify pinned raw CSVs"),
        (
            "build",
            "Build an inventory from verified local files without using the network",
        ),
        ("run", "Acquire the pinned CSVs and build the inventory"),
    ):
        subparser = commands.add_parser(command, help=description)
        if command != "build":
            subparser.add_argument(
                "--include-dictionaries",
                action="store_true",
                help="Also verify the inspected PDFs",
            )
    args = parser.parse_args(argv)

    try:
        if args.workspace.is_symlink():
            raise PipelineError(
                f"Use a workspace directory without a symbolic-link alias: {args.workspace}"
            )
        workspace = args.workspace.resolve()
        if workspace.is_relative_to(REPOSITORY) and not workspace.is_relative_to(
            DEFAULT_WORKSPACE
        ):
            raise PipelineError(
                "Use .hospital-data inside the checkout, or a workspace outside the checkout."
            )
        sources = load_sources()
        if args.command != "build":
            for source in sources.values():
                acquire_artifact(workspace, source, source.data)
                if args.include_dictionaries:
                    acquire_artifact(workspace, source, source.dictionary)
            print(f"Verified pinned downloads in {workspace / 'raw'}")
        if args.command != "acquire":
            pos, care = sources["cms-pos-qies"], sources["cms-care-compare"]
            pos_path, care_path = (
                raw_file(workspace, pos, pos.data),
                raw_file(workspace, care, care.data),
            )
            verify_file(pos_path, pos.data)
            verify_file(care_path, care.data)
            inventory = build_inventory(
                source_rows(pos_path, pos), source_rows(care_path, care), pos, care
            )
            snapshot = publish_inventory(workspace, inventory, sources)
            print(
                f"Wrote {len(inventory.records):,} Texas provider observations to {snapshot}"
            )
    except (PipelineError, OSError) as error:
        print(f"HospitalScope: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
