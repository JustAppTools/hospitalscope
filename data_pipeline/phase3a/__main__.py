"""Acquire, build offline, or verify the pinned Texas population snapshot."""

import argparse
import re
import sys
from http.client import HTTPException
from pathlib import Path

from ..sources import PipelineError
from .inputs import WORKSPACE, ensure_cache, load_lock


def _workspace(path: Path) -> Path:
    canonical = WORKSPACE.resolve()
    resolved = path.resolve()
    if path.is_symlink() or (
        resolved != canonical and not resolved.is_relative_to(canonical)
    ):
        raise PipelineError(f"Phase 3A must use the ignored workspace at {WORKSPACE}")
    if WORKSPACE.is_symlink() or WORKSPACE.parent.is_symlink():
        raise PipelineError("The Phase 3A workspace cannot be redirected")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=WORKSPACE)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "acquire", help="Cache downloads and write local verification receipts"
    )
    commands.add_parser(
        "build", help="Verify cached inputs and build a snapshot without network access"
    )
    verify = commands.add_parser(
        "verify", help="Verify every file of an existing snapshot"
    )
    verify.add_argument("sha256")
    args = parser.parse_args(argv)
    try:
        workspace = _workspace(args.workspace)
        if args.command == "verify":
            from .workflow import verify_snapshot

            if not re.fullmatch(r"[0-9a-f]{64}", args.sha256):
                raise PipelineError("Expected a 64-character snapshot SHA-256")
            verify_snapshot(workspace / "snapshots" / f"snapshot-{args.sha256}")
            print(f"Verified {args.sha256}")
        else:
            lock, pins = load_lock()
            raw = ensure_cache(workspace, pins, online=args.command == "acquire")
            if args.command == "build":
                from .workflow import build_snapshot

                print(f"Population snapshot {build_snapshot(workspace, raw, lock)}")
            else:
                print(
                    f"Verified {len(pins)} pinned Census files ({sum(pin.bytes for pin in pins.values()):,} bytes)"
                )
        return 0
    except (PipelineError, OSError, HTTPException, ValueError) as error:
        print(f"HospitalScope Phase 3A: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
