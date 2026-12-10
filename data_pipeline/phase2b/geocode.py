"""Submit public federal addresses to Census and verify locally cached responses."""

import csv
import hashlib
import io
import json
import re
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from ..sources import PipelineError, file_digest, safe_directory, write_json
from .geography import NAD83, Point, global_point, texas_envelope
from .model import Address, normalize_address

ENDPOINT = "https://geocoding.geo.census.gov/geocoder/geographies/addressbatch"
BENCHMARK = "8"
VINTAGE = "826"
MAX_BATCH = 200
MAX_RESPONSE = 2_000_000
HTTP_DELAY_SECONDS = 1
ATTEMPTS = 3


@dataclass(frozen=True)
class GeocodeResult:
    request_id: str
    original_echo: str
    status: str
    match_type: str | None = None
    matched_address: str | None = None
    raw_xy: str | None = None
    point: Point | None = None
    county: str | None = None
    tigerline_id: str | None = None
    side: str | None = None
    flags: tuple[str, ...] = ()

    def evidence(self) -> dict:
        return {
            **asdict(self),
            "crs": NAD83,
            "benchmark": BENCHMARK,
            "vintage": VINTAGE,
        }


def request_id(address: Address) -> str:
    return f"tx-{address.work_key[:24]}"


def batch_csv(addresses: list[Address]) -> tuple[bytes, dict[str, Address]]:
    addresses = sorted(set(addresses), key=lambda address: address.work_key)
    if not addresses or len(addresses) > MAX_BATCH:
        raise PipelineError(
            f"A geocoder batch needs 1 to {MAX_BATCH} unique addresses."
        )
    requests = {request_id(address): address for address in addresses}
    if len(requests) != len(addresses):
        raise PipelineError("Geocoder request identifiers collided.")
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    for identifier, address in requests.items():
        writer.writerow(
            (identifier, address.street, address.city, address.state, address.zip5)
        )
    return stream.getvalue().encode("utf-8"), requests


def parse_response(
    response: bytes, requests: dict[str, Address]
) -> dict[str, GeocodeResult]:
    results = {}
    try:
        rows = csv.reader(
            io.StringIO(response.decode("utf-8-sig"), newline=""), strict=True
        )
        for row in rows:
            if len(row) < 3 or row[0] not in requests or row[0] in results:
                raise PipelineError(
                    "Unexpected, repeated, or malformed Census response identifier."
                )
            identifier, echoed, raw_status = row[:3]
            source_address = requests[identifier]
            expected_echo = " ".join(
                (
                    source_address.street,
                    source_address.city,
                    source_address.state,
                    source_address.zip5,
                )
            )
            if " ".join(echoed.replace(",", " ").upper().split()) != expected_echo:
                raise PipelineError(
                    "Census response echoed a different request address."
                )
            status = raw_status.strip().casefold().replace(" ", "_")
            if status in {"no_match", "tie"}:
                if len(row) > 12 or any(value.strip() for value in row[3:]):
                    raise PipelineError(
                        "Unexpected match fields in an unmatched Census response."
                    )
                results[identifier] = GeocodeResult(identifier, echoed, status)
                continue
            if status != "match" or len(row) != 12:
                raise PipelineError(
                    "Unexpected Census match status or geography response schema."
                )
            match_type, matched, xy, tigerline, side, state, county = row[3:10]
            coords = xy.split(",")
            point = global_point(*coords) if len(coords) == 2 else None
            flags = []
            if point is None:
                flags.append("invalid_coordinates" if xy else "missing_coordinate_pair")
            if (
                len(coords) == 2
                and (swapped := global_point(coords[1], coords[0]))
                and texas_envelope(swapped)
            ):
                flags.append("coordinate_order_swapped")
            if state != "48":
                flags.append("geocoder_state_disagreement")
            if not re.fullmatch(r"[0-9]{2}", state) or not re.fullmatch(
                r"[0-9]{3}", county
            ):
                flags.append("geocoder_county_missing_or_invalid")
                fips = None
            else:
                fips = state + county
            parts = matched.split(",")
            normalized = normalize_address(*parts) if len(parts) == 4 else None
            if normalized != requests[identifier]:
                flags.append("matched_address_disagrees")
            if match_type.strip().casefold() != "exact":
                flags.append("non_exact_address_match")
            results[identifier] = GeocodeResult(
                identifier,
                echoed,
                status,
                match_type,
                matched,
                xy,
                point,
                fips,
                tigerline or None,
                side or None,
                tuple(flags),
            )
    except (csv.Error, UnicodeError) as error:
        raise PipelineError(f"Malformed Census response CSV: {error}") from error
    if results.keys() != requests.keys():
        raise PipelineError("Census response omitted one or more request identifiers.")
    return results


def _submit(request: bytes) -> bytes:
    for attempt in range(ATTEMPTS):
        time.sleep(HTTP_DELAY_SECONDS * (2**attempt))
        try:
            response = subprocess.run(
                [
                    "node",
                    str(Path(__file__).with_name("census.mjs")),
                    ENDPOINT,
                    BENCHMARK,
                    VINTAGE,
                    str(MAX_RESPONSE),
                ],
                input=request,
                capture_output=True,
                check=False,
                timeout=85,
            )
        except subprocess.TimeoutExpired as error:
            if attempt == ATTEMPTS - 1:
                raise PipelineError("Census geocoder request timed out.") from error
            continue
        if response.returncode == 0:
            return response.stdout
        if response.returncode != 75 or attempt == ATTEMPTS - 1:
            raise PipelineError(
                response.stderr.decode("utf-8", errors="replace").strip()
            )
    raise AssertionError("Census retry loop did not complete.")


def cached_geocode(
    cache: Path,
    addresses: list[Address],
    *,
    online: bool,
) -> tuple[dict[str, GeocodeResult], dict]:
    request, identifiers = batch_csv(addresses)
    checksum = hashlib.sha256(request).hexdigest()
    cache_key = hashlib.sha256(
        f"{ENDPOINT}|{BENCHMARK}|{VINTAGE}|{checksum}".encode()
    ).hexdigest()
    target = cache / cache_key
    if target.is_symlink() or target.resolve() != cache.resolve() / cache_key:
        raise PipelineError("Unsafe Census cache path.")
    if not target.exists():
        if not online:
            raise PipelineError(
                f"Census cache missing for {cache_key}. Run the geocoding workflow online first."
            )
        response = _submit(request)
        parse_response(response, identifiers)
        with tempfile.TemporaryDirectory(prefix=".census-", dir=cache) as temporary:
            staging = Path(temporary)
            (staging / "request.csv").write_bytes(request)
            (staging / "response.csv").write_bytes(response)
            write_json(
                staging / "receipt.json",
                {
                    "endpoint": ENDPOINT,
                    "benchmark": BENCHMARK,
                    "vintage": VINTAGE,
                    "crs": NAD83,
                    "request_sha256": checksum,
                    "response_sha256": hashlib.sha256(response).hexdigest(),
                    "retrieved_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
                    "submitted_addresses": len(identifiers),
                    "cache_key": cache_key,
                },
            )
            try:
                staging.rename(target)
            except OSError:
                if not target.is_dir():
                    raise
    safe_directory(cache, cache_key)
    for filename in ("request.csv", "response.csv", "receipt.json"):
        artifact = target / filename
        if not artifact.is_file() or artifact.is_symlink():
            raise PipelineError("Census cache includes an unsafe or missing file.")
    receipt = json.loads((target / "receipt.json").read_text(encoding="utf-8"))
    response_path = target / "response.csv"
    if (
        receipt["request_sha256"] != checksum
        or file_digest(target / "request.csv") != checksum
        or receipt["endpoint"] != ENDPOINT
        or receipt["benchmark"] != BENCHMARK
        or receipt["vintage"] != VINTAGE
        or receipt["crs"] != NAD83
        or receipt["cache_key"] != cache_key
        or receipt["submitted_addresses"] != len(identifiers)
        or response_path.stat().st_size > MAX_RESPONSE
        or file_digest(response_path) != receipt["response_sha256"]
    ):
        raise PipelineError("Census cache checksum or provenance mismatch.")
    return parse_response(response_path.read_bytes(), identifiers), receipt
