"""Resolve only the federal editions approved by the existing locks and the pilot."""

import hashlib
import json
from pathlib import Path

from ..phase3a.inputs import ensure_cache, load_lock, official_url
from ..sources import Artifact, PipelineError, verify_file

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".hospital-data" / "phase7a"
BASE = ROOT / ".hospital-data"
HERE = Path(__file__).resolve().parent
RESEARCH = HERE / "protocol.json"
NEW_SOURCES = HERE / "sources.json"


def digest(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def protocol():
    payload = RESEARCH.read_bytes()
    checksum = digest(payload)
    if checksum != (HERE / "protocol.sha256").read_text(encoding="ascii").strip():
        raise PipelineError("The frozen cross-state protocol differs from its digest")
    return json.loads(payload), checksum


def census_inputs(online=False):
    research, _ = protocol()
    states = research["states"]
    expected = {
        name
        for fips, scope in states.items()
        if fips != "48"
        for name in (
            f"{scope['postal'].lower()}2020.pl.zip",
            f"tl_2020_{fips}_tract.zip",
            f"tl_2024_{fips}_tract.zip",
        )
    }
    document = json.loads(NEW_SOURCES.read_bytes())
    additions = {entry["filename"]: Artifact(**entry) for entry in document["files"]}
    if set(additions) != expected or not all(
        item.format == "zip"
        and official_url(item.url)
        and item.url.endswith("/" + name)
        for name, item in additions.items()
    ):
        raise PipelineError("Unexpected cross-state Census archive")
    raw = ensure_cache(WORK, additions, online=online)
    baseline, common = load_lock()
    legacy = BASE / "phase3a" / "raw"
    for filename, artifact in common.items():
        if (
            filename.endswith(".dat")
            or filename.endswith(".txt")
            or "us_state" in filename
            or "us_county" in filename
        ):
            verify_file(legacy / filename, artifact)
    return legacy, raw, baseline["sources"], document["files"]
