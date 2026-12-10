"""Evaluate the USGS National Map separately from the frozen pilot gate."""

import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

from ..phase2b.geography import NAD83, Geography, distance_m, global_point
from ..phase2b.model import clean_label, normalize_address
from ..phase2b.reconcile import Candidate
from ..sources import PipelineError
from .locations import equivalent
from .pilot import disagreement


def diagnostics(
    path: Path,
    digest: str,
    expected_count: int,
    selected: list[Candidate],
    assessments: list[dict],
    geography: Geography,
) -> tuple[dict, list[dict]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    features = data.get("features", [])
    if (
        data.get("geometryType") != "esriGeometryPoint"
        or data.get("spatialReference", {}).get("wkid") != NAD83
        or data.get("exceededTransferLimit")
        or len(features) != expected_count
    ):
        raise PipelineError("Unexpected National Map query count, geometry or CRS.")
    points, by_name, identifiers = [], defaultdict(list), set()
    for feature in features:
        attrs = {key.upper(): item for key, item in feature["attributes"].items()}
        identity = attrs["PERMANENT_IDENTIFIER"]
        shape = feature["geometry"]
        point = global_point(shape["x"], shape["y"])
        if (
            not identity
            or identity in identifiers
            or point is None
            or attrs["STATE"] != "TX"
        ):
            raise PipelineError("Unexpected or duplicate structure in the USGS input.")
        identifiers.add(identity)
        loaded = (
            datetime.fromtimestamp(attrs["LOADDATE"] / 1000, UTC).date().isoformat()
        )
        entry = {
            "source_ref": f"usgs-nsd:{digest}:{identity}",
            "coordinates": point,
            "point_class": attrs["POINTLOCATIONTYPE"],
            "loaded_on": loaded,
            "source_originator": attrs["SOURCE_ORIGINATOR"],
        }
        points.append(entry)
        address = normalize_address(
            attrs["ADDRESS"], attrs["CITY"], "TX", attrs["ZIPCODE"]
        )
        if address:
            by_name[clean_label(attrs["NAME"])].append((address, entry))
    assessed = {row["candidate_key"]: row for row in assessments}
    review = []
    for candidate in selected:
        matched = {}
        for name in {clean_label(item.name) for item in candidate.evidence}:
            for address, entry in by_name.get(name, []):
                if (
                    equivalent(candidate.address, address)
                    and not geography.validate(
                        candidate.address,
                        entry["coordinates"],
                        candidate.county_ids,
                        None,
                    )[0]
                ):
                    matched[entry["source_ref"]] = entry
        row = assessed[candidate.key]
        census = row["census"]["point"] if row["census"] else None
        confirmed = next(iter(matched.values())) if len(matched) == 1 else None
        offset = (
            round(distance_m(tuple(census), confirmed["coordinates"]), 2)
            if census and confirmed
            else None
        )
        review.append(
            {
                "candidate_key": candidate.key,
                "matches": list(matched.values()),
                "census_disagreement_m": offset,
            }
        )
    distances = [
        row["census_disagreement_m"]
        for row in review
        if row["census_disagreement_m"] is not None
    ]
    return {
        "texas_features": len(points),
        "point_class_counts": dict(Counter(row["point_class"] for row in points)),
        "load_dates": [
            min(row["loaded_on"] for row in points),
            max(row["loaded_on"] for row in points),
        ],
        "heldout_unique_matches": sum(len(row["matches"]) == 1 for row in review),
        "heldout_ambiguous_matches": sum(len(row["matches"]) > 1 for row in review),
        "census_to_usgs_centroid": disagreement(distances),
        "use": "supplemental_diagnostic_outside_preregistered_gate",
    }, review
