"""Promote complete, verified state candidates through an immutable coverage manifest."""

import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from ..phase5a.workflow import canonical
from ..phase5b.publish import signature
from ..sources import PipelineError
from .inputs import ROOT, WORK, digest, protocol
from .population import write_assets

PUBLIC = ROOT / "public" / "pilot"
PIN = ROOT / "src" / "pilot" / "coverage-pin.json"
PLACES = ROOT / "src" / "pilot" / "geography-index.json"
TEXAS_ROOTS = (
    "data/texas-cms-providers.v1.json",
    "population/manifest.json",
    "finance/manifest.json",
    "financial-history/manifest.json",
)
PATTERN = re.compile(
    r"providers\.json|search\.json|population/(?:manifest\.json|state\.json|counties\.(?:json|geojson)|tracts/[0-9]{5}\.(?:json|geojson))|"
    r"finance/(?:manifest\.json|index\.json|overview\.json|reports\.json|providers/[0-9]{2}[0-9A-Z]{4}\.json)|"
    r"history/(?:manifest\.json|evidence\.json|panels\.json|peer-values\.json)"
)


def load_files(path):
    payloads = {}
    for item in sorted(path.rglob("*")):
        if item.is_symlink():
            raise PipelineError("The release contains a symbolic link")
        if item.is_file():
            name = item.relative_to(path).as_posix()
            if not PATTERN.fullmatch(name):
                raise PipelineError(f"Unexpected public pilot path: {name}")
            payloads[name] = item.read_bytes()
    return payloads


def verify_state(files, fips, scope):
    population = json.loads(files["population/manifest.json"])
    finance = json.loads(files["finance/manifest.json"])
    history = json.loads(files["history/manifest.json"])
    provider = json.loads(files["providers.json"])
    counts = population["coverage"]
    if (
        counts["counties"] != scope["county_count"]
        or any(not geoid.startswith(fips) for geoid in counts["partitions"])
        or json.loads(files["population/state.json"])[0] != fips
        or json.loads(files["population/state.json"])[3][2]
        != scope["census_population"]
        or provider["region"] != scope["postal"]
        or finance["scope"] != scope["postal"]
        or history["report_count"] != finance["reports"]
        or history["provider_count"] != finance["providers"]
        or history["financial_release_sha256"] != digest(files["finance/manifest.json"])
    ):
        raise PipelineError(f"Cross-state release manifests disagree for {fips}")
    expected = {"population/state.json", "providers.json", "search.json"}
    for root, manifest in (
        ("population", population),
        ("finance", finance),
        ("history", history),
    ):
        expected.add(f"{root}/manifest.json")
        for name, stamp in manifest["artifacts"].items():
            key = f"{root}/{name}"
            expected.add(key)
            if signature(files[key]) != {k: stamp[k] for k in ("bytes", "sha256")}:
                raise PipelineError(
                    f"State {fips} has an invalid manifest digest at {key}"
                )
    required_tracts = {
        f"population/tracts/{geoid}.{kind}"
        for geoid in counts["partitions"]
        for kind in ("json", "geojson")
    }
    if set(files) != expected or not required_tracts <= expected:
        raise PipelineError(f"State {fips} file coverage is incomplete")
    return {
        "providers": provider["distinct_provider_ids"],
        "observations": len(provider["records"]),
        "financial_providers": finance["providers"],
        "reports": finance["reports"],
        "counties": counts["counties"],
        "tracts": counts["tracts"],
        "assets": len(files),
        "bytes": sum(map(len, files.values())),
    }


def create_search(provider):
    return canonical(
        [
            [row[2], row[3], row[5] if isinstance(row[5], str) else None, row[0]]
            for row in json.loads(provider)["records"]
        ]
    )


def atomic_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        stage = Path(directory) / path.name
        stage.write_bytes(data)
        stage.replace(path)


def indexes(entries):
    texas = json.loads((ROOT / "public/population/counties.json").read_bytes())[
        "records"
    ]
    places = {"48": [[row[0], row[1]] for row in texas[1:]]}
    for fips, entry in entries.items():
        path = PUBLIC / "releases" / entry["version"] / "population" / "counties.json"
        rows = json.loads(path.read_bytes())["records"]
        places[fips] = [[row[0], row[1]] for row in rows[1:]]
    search = create_search(
        (ROOT / "public/data/texas-cms-providers.v1.json").read_bytes()
    )
    return canonical({"counties": places, "texasProfile": texas[0]}), search


def verify_active():
    frozen, checksum = protocol()
    raw = (PUBLIC / "coverage.json").read_bytes()
    pin = json.loads(PIN.read_bytes())
    active = json.loads(raw)
    places, texas_search = indexes(active["releases"])
    texas, texas_pointer = texas_release(checksum)
    if (
        pin
        != {
            "coverage": signature(raw),
            "scopes": frozen["states"],
            "protocol": checksum,
            "texasSearch": signature(texas_search),
        }
        or active["protocol"] != checksum
        or PLACES.read_bytes() != places
        or (PUBLIC / "texas-search.json").read_bytes() != texas_search
        or (PUBLIC / "texas-manifest.json").read_bytes() != texas
        or active["texas"] != texas_pointer
    ):
        raise PipelineError("Active coverage pointer differs from its protocol")
    if set(active["releases"]) != {"22", "40"}:
        raise PipelineError("The approved cross-state coverage is incomplete")
    for fips, entry in active["releases"].items():
        manifest_folder = PUBLIC / "releases" / entry["version"]
        if not re.fullmatch(f"{fips}-[0-9a-f]{{20}}", entry["version"]):
            raise PipelineError("Invalid immutable state release name")
        manifest_bytes = (manifest_folder / "state-manifest.json").read_bytes()
        if signature(manifest_bytes) != entry["manifest"]:
            raise PipelineError("State manifest does not match coverage pointer")
        state = json.loads(manifest_bytes)
        files = load_files_without_index(manifest_folder)
        if state != state_manifest(files, fips, frozen["states"][fips], checksum):
            raise PipelineError("State asset coverage or integrity differs")
    return active


def load_files_without_index(folder):
    contents = {}
    for item in folder.rglob("*"):
        if item.is_symlink():
            raise PipelineError("Symbolic link in immutable release")
        if item.is_file():
            name = item.relative_to(folder).as_posix()
            if name == "state-manifest.json":
                continue
            if not PATTERN.fullmatch(name):
                raise PipelineError(f"Unapproved immutable path {name}")
            contents[name] = item.read_bytes()
    return contents


def state_manifest(files, fips, state, checksum):
    inside = _inner_assets(files)
    return {
        "schema": 1,
        "state": fips,
        "eligible": True,
        "geography_vintages": [2020, 2024],
        "protocol": checksum,
        "reproduction": "python -m data_pipeline.phase7a.publish --check",
        "coverage": verify_state(files, fips, state),
        "assets": {
            name: signature(payload)
            for name, payload in sorted(files.items())
            if name not in inside
        },
    }


def _inner_assets(files):
    return {
        f"{root}/{name}"
        for root in ("population", "finance", "history")
        for name in json.loads(files[f"{root}/manifest.json"])["artifacts"]
    }


def texas_release(checksum):
    roots = {name: (ROOT / "public" / name).read_bytes() for name in TEXAS_ROOTS}
    provider, population, finance, history = map(json.loads, roots.values())
    nested = [
        asset
        for manifest in (population, finance, history)
        for asset in manifest["artifacts"].values()
    ]
    counts = {
        "providers": provider["distinct_provider_ids"],
        "observations": len(provider["records"]),
        "financial_providers": finance["providers"],
        "reports": finance["reports"],
        "counties": population["coverage"]["counties"],
        "tracts": population["coverage"]["tracts"],
        "assets": len(roots) + len(nested),
        "bytes": sum(map(len, roots.values()))
        + sum(asset["bytes"] for asset in nested),
    }
    manifest = canonical(
        {
            "schema": 1,
            "state": "48",
            "eligible": True,
            "geography_vintages": [2020, 2024],
            "protocol": checksum,
            "reproduction": "python -m data_pipeline.phase7a.publish --check",
            "coverage": counts,
            "assets": {name: signature(raw) for name, raw in roots.items()},
        }
    )
    return manifest, {
        "version": "legacy",
        "manifest": signature(manifest),
        "coverage": counts,
    }


def publish(check=False):
    frozen, checksum = protocol()
    entries = {}
    if check:
        verify_active()
    for fips in ("22", "40"):
        state = frozen["states"][fips]
        files = load_files(WORK / "candidates" / fips)
        files["search.json"] = create_search(files["providers.json"])
        manifest = state_manifest(files, fips, state, checksum)
        data = canonical(manifest)
        version = f"{fips}-{digest(data)[:20]}"
        entries[fips] = {
            "version": version,
            "manifest": signature(data),
            "coverage": manifest["coverage"],
        }
        destination = PUBLIC / "releases" / version
        if destination.exists():
            if (
                load_files_without_index(destination) != files
                or (destination / "state-manifest.json").read_bytes() != data
            ):
                raise PipelineError("Conflicting data under immutable release version")
        elif not check:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=destination.parent) as work:
                candidate = Path(work) / version
                write_assets(candidate, files | {"state-manifest.json": data})
                candidate.rename(destination)
        else:
            raise PipelineError(
                "Replayed candidate is absent from the immutable release"
            )
    texas, texas_pointer = texas_release(checksum)
    payload = canonical(
        {"schema": 1, "protocol": checksum, "texas": texas_pointer, "releases": entries}
    )
    places, texas_search = indexes(entries)
    pin = canonical(
        {
            "coverage": signature(payload),
            "scopes": frozen["states"],
            "protocol": checksum,
            "texasSearch": signature(texas_search),
        }
    )
    if check:
        if (
            PUBLIC / "coverage.json"
        ).read_bytes() != payload or PIN.read_bytes() != pin:
            raise PipelineError("Replayed candidates do not match the active coverage")
    else:
        atomic_file(PLACES, places)
        atomic_file(PUBLIC / "texas-search.json", texas_search)
        atomic_file(PUBLIC / "texas-manifest.json", texas)
        atomic_file(PUBLIC / "coverage.json", payload)
        atomic_file(PIN, pin)
    print(json.dumps(verify_active(), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    publish(parser.parse_args().check)
