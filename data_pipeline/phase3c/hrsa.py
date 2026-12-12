"""Capture and replay the public HRSA query service in a local research workspace."""

import argparse
import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, build_opener

from ..sources import PipelineError, safe_directory, write_json

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = Path(__file__).with_name("protocol.json")
HOST = "https://gisportal.hrsa.gov"
SERVICE = (
    HOST
    + "/server/rest/services/HealthCareFacilities/CMSApprovedFacilities_FS/MapServer"
)
ITEM = HOST + "/portal/sharing/rest/content/items/c4a31ed6065e44538f70c3a8d3afeed2"
NAMES = ("Hospitals", "Critical Access Hospitals")
FIELDS = (
    "OBJECTID",
    "CMS_PROVIDER_NUM",
    "FACILITY_NM",
    "CMS_PROVIDER_ADDRESS",
    "CMS_PROVIDER_CITY",
    "CMS_PROVIDER_STATE_ABBR",
    "CMS_PROVIDER_ZIP_CD",
    "CMS_PROVIDER_CAT_CD",
    "CMS_PROVIDER_CAT_SUB_TYP_CD",
    "CMS_PROVIDER_CAT_SUB_TYP_DESC",
)
PAGE_SIZE = 200
MAX_BYTES = 5 * 1024 * 1024


def workspace() -> Path:
    return safe_directory(safe_directory(ROOT, ".hospital-data"), "phase3c")


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise PipelineError(f"Unexpected HRSA redirect: {code}")


def fetch(url: str) -> bytes:
    with build_opener(NoRedirect()).open(url, timeout=45) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise PipelineError("HRSA response exceeds the bounded capture size")
    return raw


def get_json(url: str, load: Callable[[str], bytes]) -> dict:
    try:
        body = json.loads(load(url))
        if (
            not isinstance(body, dict)
            or body.get("error")
            or body.get("exceededTransferLimit")
        ):
            raise ValueError("Incomplete or unsuccessful ArcGIS response")
        canonical(body)
    except (ValueError, TypeError) as exc:
        raise PipelineError(f"Invalid HRSA response at {url}: {exc}") from exc
    return body


def query(layer: int, **parameters) -> str:
    states = json.loads(PROTOCOL.read_text(encoding="utf-8"))[
        "federal_inventory_states"
    ]
    where = (
        "CMS_PROVIDER_STATE_ABBR IN ("
        + ",".join(f"'{state}'" for state in states)
        + ")"
    )
    return f"{SERVICE}/{layer}/query?" + urlencode(
        {"f": "json", "where": where, **parameters}
    )


def object_ids(value: object) -> list[int]:
    if not isinstance(value, list) or any(
        type(item) is not int or item <= 0 for item in value
    ):
        raise PipelineError("Invalid HRSA object IDs")
    if len(set(value)) != len(value):
        raise PipelineError("Duplicate HRSA object IDs")
    return sorted(value)


def sweep(load: Callable[[str], bytes]) -> dict:
    urls = [f"{SERVICE}?f=json", f"{SERVICE}/info/iteminfo?f=json", f"{ITEM}?f=json"]
    service, item_info, portal = [get_json(url, load) for url in urls]
    if (
        portal.get("id") != ITEM.rsplit("/", 1)[1]
        or service.get("serviceItemId") != portal["id"]
        or service.get("spatialReference", {}).get("wkid") != 4326
    ):
        raise PipelineError("Unexpected HRSA service identity or coordinate system")
    layers = []
    for index, name in enumerate(NAMES):
        layer = get_json(f"{SERVICE}/{index}?f=json", load)
        metadata_fields = layer.get("fields")
        if not isinstance(metadata_fields, list) or any(
            not isinstance(field, dict)
            or not isinstance(field.get("name"), str)
            or not isinstance(field.get("type"), str)
            for field in metadata_fields
        ):
            raise PipelineError(f"Invalid field metadata for HRSA layer {index}")
        fields = {field["name"]: field["type"] for field in metadata_fields}
        if (
            layer.get("name") != name
            or layer.get("id") != index
            or layer.get("geometryType") != "esriGeometryPoint"
            or type(layer.get("maxRecordCount")) is not int
            or layer["maxRecordCount"] < PAGE_SIZE
            or len(fields) != len(metadata_fields)
            or fields.get("OBJECTID") != "esriFieldTypeOID"
            or any(fields.get(field) != "esriFieldTypeString" for field in FIELDS[1:])
        ):
            raise PipelineError(f"Unexpected metadata for HRSA layer {index}")
        listing = get_json(query(index, returnIdsOnly="true"), load)
        if listing.get("objectIdFieldName", "").upper() != "OBJECTID":
            raise PipelineError("Unexpected HRSA object ID field")
        ids = object_ids(listing.get("objectIds"))
        if not ids:
            raise PipelineError("HRSA layer is unexpectedly empty in the capture scope")
        features = []
        for offset in range(0, len(ids), PAGE_SIZE):
            batch = ids[offset : offset + PAGE_SIZE]
            page = get_json(
                query(
                    index,
                    objectIds=",".join(map(str, batch)),
                    outFields=",".join(FIELDS),
                    orderByFields="OBJECTID ASC",
                    returnGeometry="true",
                    outSR=4326,
                ),
                load,
            )
            if (
                page.get("geometryType") != "esriGeometryPoint"
                or page.get("spatialReference", {}).get("wkid") != 4326
                or not isinstance(page.get("features"), list)
            ):
                raise PipelineError(
                    "Unexpected HRSA page structure or coordinate system"
                )
            rows = page["features"]
            if any(
                not isinstance(row, dict)
                or not isinstance(row.get("attributes"), dict)
                or set(row["attributes"]) != set(FIELDS)
                or any(
                    row["attributes"][field] is not None
                    and not isinstance(row["attributes"][field], str)
                    for field in FIELDS[1:]
                )
                for row in rows
            ):
                raise PipelineError("Unexpected HRSA attributes")
            if object_ids([row["attributes"]["OBJECTID"] for row in rows]) != batch:
                raise PipelineError("HRSA page has missing or unrequested records")
            features.extend(sorted(rows, key=lambda row: row["attributes"]["OBJECTID"]))
        if (
            object_ids(
                get_json(query(index, returnIdsOnly="true"), load).get("objectIds")
            )
            != ids
        ):
            raise PipelineError("HRSA object IDs changed during retrieval")
        layers.append({"metadata": layer, "features": features})
    return {
        "service": service,
        "item_info": item_info,
        "portal": portal,
        "layers": layers,
    }


def consistent_capture(load: Callable[[str], bytes]) -> dict:
    first = sweep(load)
    if canonical(first) != canonical(sweep(load)):
        raise PipelineError("HRSA features or metadata changed across retrieval sweeps")
    return first


def acquire(folder: Path) -> Path:
    receipts = []
    with TemporaryDirectory(dir=folder) as temporary:
        stage = Path(temporary) / "capture"
        stage.mkdir()

        def record(url: str) -> bytes:
            raw = fetch(url)
            name = f"{len(receipts):04d}.json"
            (stage / name).write_bytes(raw)
            receipts.append(
                {"file": name, "url": url, "bytes": len(raw), "sha256": digest(raw)}
            )
            return raw

        started = datetime.now(UTC).isoformat()
        result = consistent_capture(record)
        token = digest(canonical(receipts))
        write_json(
            stage / "receipt.json",
            {
                "sha256": token,
                "started_utc": started,
                "completed_utc": datetime.now(UTC).isoformat(),
                "responses": receipts,
                "normalized_sha256": digest(canonical(result)),
            },
        )
        destination = folder / f"snapshot-{token}"
        replay(stage)
        if destination.exists():
            replay(destination)
        else:
            try:
                stage.rename(destination)
            except OSError:
                if not destination.is_dir():
                    raise
                replay(destination)
    return destination


def replay(folder: Path) -> dict:
    receipt = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
    entries = receipt["responses"]
    token = digest(canonical(entries))
    if token != receipt["sha256"] or (
        folder.name != "capture" and folder.name != f"snapshot-{token}"
    ):
        raise PipelineError("HRSA receipt identifier mismatch")
    requests = iter(enumerate(entries))

    def read(url: str) -> bytes:
        entry = next(requests, None)
        if entry is None:
            raise PipelineError("Missing HRSA response")
        index, details = entry
        name = f"{index:04d}.json"
        if details["url"] != url or details["file"] != name:
            raise PipelineError("HRSA request sequence mismatch")
        raw = (folder / name).read_bytes()
        if len(raw) != details["bytes"] or digest(raw) != details["sha256"]:
            raise PipelineError(f"HRSA response {name} failed byte verification")
        return raw

    result = consistent_capture(read)
    if (
        next(requests, None) is not None
        or digest(canonical(result)) != receipt["normalized_sha256"]
    ):
        raise PipelineError("HRSA normalized capture mismatch")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("acquire", "verify"))
    parser.add_argument("snapshot", nargs="?")
    args = parser.parse_args()
    folder = safe_directory(workspace(), "hrsa")
    if args.action == "acquire":
        print(acquire(folder).name)
    else:
        if (
            not args.snapshot
            or len(args.snapshot) != 64
            or set(args.snapshot) - set("0123456789abcdef")
        ):
            parser.error("verify requires a SHA-256 snapshot identifier")
        result = replay(folder / f"snapshot-{args.snapshot}")
        print([len(layer["features"]) for layer in result["layers"]])


if __name__ == "__main__":
    main()
