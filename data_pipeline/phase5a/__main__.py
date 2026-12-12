"""Acquire, build, verify and measure the local hospital cost-report research release."""

import argparse
import json
import re
import sys
from time import perf_counter
from zipfile import BadZipFile

from ..phase3a.workflow import _peak_mib
from ..sources import PipelineError, raw_file, safe_directory, write_json
from .hcris import audit
from .inputs import ROOT, acquire, load_inputs, workspace
from .workflow import benchmark, build, verify_snapshot


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("acquire")
    for name in ("build", "audit-hcris"):
        actions.add_parser(name).add_argument("--state", default="TX")
    for name in ("verify", "benchmark"):
        actions.add_parser(name).add_argument("digest")
    args = parser.parse_args()
    try:
        folder = workspace()
        inputs = load_inputs()
        if hasattr(args, "state") and not re.fullmatch(r"[A-Z]{2}", args.state):
            raise PipelineError("Use an uppercase two-letter reported state")
        if args.action == "acquire":
            acquire(folder, inputs)
            print("Verified cost-report source receipts and files.")
        elif args.action == "build":
            start = perf_counter()
            path = build(folder, ROOT / ".hospital-data", inputs, args.state)
            print(
                json.dumps(
                    {
                        "snapshot": path.name,
                        "seconds": round(perf_counter() - start, 3),
                        "peak_process_MiB": round(_peak_mib(), 1),
                    },
                    sort_keys=True,
                )
            )
        elif args.action == "audit-hcris":
            start = perf_counter()
            raw = safe_directory(folder, "hcris")
            source = inputs.releases[2024]
            pin = inputs.metadata["hcris_fy2024"]
            results = audit(
                raw / "HOSP10FY2024.ZIP",
                pin,
                raw_file(folder, source, source.data),
                source,
                args.state,
            )
            write_json(folder / f"hcris-fy2024-{args.state}.json", results)
            print(
                json.dumps(
                    {
                        **results,
                        "seconds": round(perf_counter() - start, 3),
                        "peak_process_MiB": round(_peak_mib(), 1),
                    },
                    sort_keys=True,
                )
            )
        else:
            if not re.fullmatch(r"[a-f0-9]{64}", args.digest):
                raise PipelineError(
                    "Expected a cost-report SHA-256 snapshot identifier"
                )
            root = safe_directory(folder, "snapshots") / f"snapshot-{args.digest}"
            if args.action == "verify":
                manifest = verify_snapshot(root)
                print(
                    f"Verified {len(manifest['files'])} snapshot files for {args.digest}."
                )
            else:
                start = perf_counter()
                result = benchmark(root)
                print(
                    json.dumps(
                        {**result, "seconds": round(perf_counter() - start, 3)},
                        sort_keys=True,
                    )
                )
        return 0
    except (PipelineError, OSError, ValueError, BadZipFile) as exc:
        print(f"HospitalScope Phase 5A: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
