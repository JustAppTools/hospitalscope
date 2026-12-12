"""Compare pinned provider observations and a local HRSA retrieval."""

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path
from statistics import median

from shapely import Point as ShapePoint
from shapely import STRtree

from ..phase2b.geography import distance_m
from ..phase2b.model import Address, clean_label, normalize_address
from ..phase2b1.locations import read_hifld, street_key
from ..phase3a.geography import read_boundaries
from ..phase3a.inputs import WORKSPACE as CENSUS_WORKSPACE
from ..phase3a.inputs import load_lock
from ..records import POS_SUBTYPE, _certification, ccn
from ..sources import (
    PipelineError,
    file_digest,
    load_sources,
    raw_file,
    source_rows,
    verify_file,
    write_json,
)
from .hrsa import PROTOCOL, ROOT, replay, workspace
from .proximity import Point

STATE_FIPS = {"AR": "05", "LA": "22", "NM": "35", "OK": "40", "TX": "48"}
CARE_TYPES = {
    "Acute Care Hospitals": "general_acute_short_term",
    "Critical Access Hospitals": "critical_access",
    "Childrens": "childrens",
    "Psychiatric": "psychiatric",
    "Rural Emergency Hospitals": "rural_emergency",
}


def label(value: str) -> str:
    return " ".join(re.sub(r"[^\w ]", " ", clean_label(value)).split())


def address(street: str, city: str, state: str, postal: str) -> Address | None:
    if state not in STATE_FIPS:
        return None
    # Use the existing U.S. lexical rules and preserve the original state in the key.
    normalized = normalize_address(street, city, "TX", postal)
    return (
        replace(normalized, state=state, street=street_key(normalized.street))
        if normalized
        else None
    )


@dataclass(frozen=True)
class ProviderRow:
    ref: str
    ccn: str | None
    name: str
    state: str
    address: Address | None
    classification: str | None
    county: str | None = None
    status: str | None = None
    effective: str | None = None
    point: Point | None = None
    coordinate_state: str = "absent"
    reported_address: str = ""
    reported_ccn: str = ""


def hrsa_rows(capture: dict) -> list[ProviderRow]:
    result = []
    for layer, values in enumerate(capture["layers"]):
        for row in values["features"]:
            fields = row["attributes"]
            region = fields["CMS_PROVIDER_STATE_ABBR"]
            if region not in STATE_FIPS:
                raise PipelineError(
                    "HRSA returned a record outside the requested states"
                )
            geometry = row.get("geometry")
            point, state = None, "missing"
            if geometry is not None:
                try:
                    point = Point(geometry["x"], geometry["y"])
                    state = "valid_global"
                except TypeError, KeyError, ValueError:
                    state = "invalid"
            name = fields["FACILITY_NM"] or ""
            street, city, postal = [
                fields["CMS_PROVIDER_" + key] or ""
                for key in ("ADDRESS", "CITY", "ZIP_CD")
            ]
            provider = fields["CMS_PROVIDER_NUM"] or ""
            result.append(
                ProviderRow(
                    ref=f"hrsa:{layer}:{fields['OBJECTID']}",
                    ccn=ccn(provider)["value"],
                    name=name,
                    state=region,
                    address=address(street, city, region, postal),
                    classification=POS_SUBTYPE.get(
                        fields["CMS_PROVIDER_CAT_SUB_TYP_CD"]
                    ),
                    point=point,
                    coordinate_state=state,
                    reported_address=f"{street} | {city} | {region} | {postal}",
                    reported_ccn=provider,
                )
            )
    return result


def census_counties(stage: Path) -> tuple[dict, STRtree, dict]:
    _, pins = load_lock()
    filename = "tl_2020_us_county.zip"
    artifact = CENSUS_WORKSPACE / "raw" / filename
    verify_file(artifact, pins[filename])
    counties = {}
    names = {}
    for state in STATE_FIPS.values():
        for boundary, geometry in read_boundaries(
            artifact, stage, 2020, state, "county", {}, {}
        ):
            if geometry is None or not geometry.is_valid:
                raise PipelineError("Invalid county diagnostic geometry")
            geoid = boundary.identity.geoid
            counties[geoid] = geometry
            name = re.sub(r" (COUNTY|PARISH)$", "", label(boundary.name))
            names[state, name] = geoid
    return counties, STRtree(list(counties.values())), names


def federal_rows(
    folder: Path, county_names: dict
) -> tuple[list[ProviderRow], list[ProviderRow]]:
    sources = load_sources()
    pos, care = sources["cms-pos-qies"], sources["cms-care-compare"]
    rows = []
    care_rows = []
    for source in (pos, care):
        path = raw_file(folder, source, source.data)
        verify_file(path, source.data)
        for line, original in source_rows(path, source):
            ref = f"{source.id}:{source.data.sha256}:{line}"
            if source == pos:
                region = original["STATE_CD"]
                if region not in STATE_FIPS or original["PRVDR_CTGRY_CD"] != "01":
                    continue
                status, effective = _certification(
                    original["PGM_TRMNTN_CD"], original["TRMNTN_EXPRTN_DT"], []
                )
                county = original["FIPS_STATE_CD"] + original["FIPS_CNTY_CD"]
                rows.append(
                    ProviderRow(
                        ref,
                        ccn(original["PRVDR_NUM"])["value"],
                        original["FAC_NAME"],
                        region,
                        address(
                            original["ST_ADR"],
                            original["CITY_NAME"],
                            region,
                            original["ZIP_CD"],
                        ),
                        POS_SUBTYPE.get(original["PRVDR_CTGRY_SBTYP_CD"]),
                        county if county in county_names.values() else None,
                        status["value"] or status["state"],
                        effective["value"],
                        reported_address=original["ST_ADR"],
                        reported_ccn=original["PRVDR_NUM"],
                    )
                )
            elif (region := original["State"]) in STATE_FIPS:
                name = re.sub(
                    r" (COUNTY|PARISH)$", "", label(original["County/Parish"])
                )
                care_rows.append(
                    ProviderRow(
                        ref,
                        ccn(original["Facility ID"])["value"],
                        original["Facility Name"],
                        region,
                        address(
                            original["Address"],
                            original["City/Town"],
                            region,
                            original["ZIP Code"],
                        ),
                        CARE_TYPES.get(original["Hospital Type"]),
                        county_names.get((STATE_FIPS[region], name)),
                        reported_address=original["Address"],
                        reported_ccn=original["Facility ID"],
                    )
                )
    return rows, care_rows


def group_ccn(rows: list[ProviderRow]) -> dict[str, list[ProviderRow]]:
    result = defaultdict(list)
    for row in rows:
        if row.ccn is not None:
            result[row.ccn].append(row)
    return result


def compare(
    row: ProviderRow, peers: list[ProviderRow], counties: tuple[str, ...]
) -> dict:
    def compare_field(original, candidates):
        usable = {candidate for candidate in candidates if candidate}
        if not original or not usable:
            return "insufficient"
        if usable == {original}:
            return "agree"
        return "agree_and_disagree" if original in usable else "disagree"

    return {
        "address": compare_field(row.address, (peer.address for peer in peers)),
        "name": compare_field(label(row.name), (label(peer.name) for peer in peers)),
        "classification": compare_field(
            row.classification, (peer.classification for peer in peers)
        ),
        "county": compare_field(
            counties[0] if len(counties) == 1 else None, (peer.county for peer in peers)
        ),
    }


def point_counties(
    point: Point | None, geographies: dict, index: STRtree
) -> tuple[str, ...]:
    if point is None:
        return ()
    return tuple(
        sorted(
            tuple(geographies)[int(row)]
            for row in index.query(
                ShapePoint(point.lon, point.lat), predicate="intersects"
            )
        )
    )


def compare_hifld(rows: list[ProviderRow], folder: Path) -> dict:
    pins = json.loads(
        (ROOT / "data_pipeline/phase2b1/pins.json").read_text(encoding="utf-8")
    )
    pin = pins["hifld"]
    path = folder / pin["filename"]
    if path.stat().st_size != pin["bytes"] or file_digest(path) != pin["sha256"]:
        raise PipelineError("HIFLD pinned cache failed verification")
    hifld = read_hifld(path, pin["sha256"], pin["records"])
    former, current = defaultdict(set), defaultdict(set)
    for record in hifld:
        if record.address:
            former[
                replace(record.address, street=street_key(record.address.street))
            ].add(record.point)
    for row in rows:
        if row.state == "TX" and row.address and row.point:
            current[row.address].add((row.point.lon, row.point.lat))
    common = former.keys() & current.keys()
    gaps = sorted(
        distance_m(next(iter(former[key])), next(iter(current[key])))
        for key in common
        if len(former[key]) == len(current[key]) == 1
    )
    return {
        "normalized_tx_addresses_both": len(common),
        "single_distinct_point_on_each_side": len(gaps),
        "within_1_meter": sum(gap <= 1 for gap in gaps),
        "within_100_meters": sum(gap <= 100 for gap in gaps),
        "over_1000_meters": sum(gap > 1000 for gap in gaps),
        "median_pair_gap_m": round(median(gaps), 3) if gaps else None,
    }


def reconcile(capture: dict, folder: Path) -> dict:
    geographies, spatial_index, names = census_counties(folder)
    pos, care = federal_rows(ROOT / ".hospital-data", names)
    associations = {"pos": group_ccn(pos), "care": group_ccn(care)}
    rows = hrsa_rows(capture)
    by_point = defaultdict(list)
    by_ccn = group_ccn(rows)
    counts = defaultdict(Counter)
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    as_of = date.fromisoformat(protocol["facility_evidence_as_of"])
    search = set(protocol["search_counties"])
    candidates = []
    by_region = Counter()
    for row in rows:
        by_region[row.state, row.ref.split(":")[1]] += 1
        if row.point:
            by_point[row.point].append(row)
        counties = point_counties(row.point, geographies, spatial_index)
        local = any(county.startswith(STATE_FIPS[row.state]) for county in counties)
        for domain in ("all", row.state):
            count = counts[domain]
            count["rows"] += 1
            count[
                "valid_ccn"
                if row.ccn
                else "invalid_ccn"
                if row.reported_ccn.strip()
                else "missing_ccn"
            ] += 1
            count[row.coordinate_state] += 1
            if row.point and not local:
                count["outside_reported_state"] += 1
            for name, grouped in associations.items():
                peers = grouped.get(row.ccn, [])
                if peers:
                    count[f"{name}_exact_ccn"] += 1
                    for field, assessment in compare(row, peers, counties).items():
                        count[f"{name}_{field}_{assessment}"] += 1
            retired = any(
                peer.status == "terminated_provider_code"
                and peer.effective
                and date.fromisoformat(peer.effective) <= as_of
                for peer in associations["pos"].get(row.ccn, [])
            )
            if retired:
                count["pos_terminated_effective_before_study"] += 1
                if row.ccn in associations["care"]:
                    count["pos_terminated_also_listed_by_care"] += 1
        peers = [
            peer for group in associations.values() for peer in group.get(row.ccn, [])
        ]
        if search.intersection(counties) or any(
            peer.county in search for peer in peers
        ):
            candidates.append(
                {
                    **asdict(row),
                    "source": "hrsa",
                    "point_counties": counties,
                    "matched_federal_reported_counties": sorted(
                        {peer.county for peer in peers if peer.county}
                    ),
                }
            )
    for name, source_rows_list in (("pos", pos), ("care", care)):
        candidates.extend(
            {**asdict(row), "source": name}
            for row in source_rows_list
            if row.county in search
        )
    report = {
        "scopes": {},
        "state_layer_rows": {
            f"{state}_{layer}": n for (state, layer), n in by_region.items()
        },
    }
    for domain in ("all", *STATE_FIPS):
        selected = [row for row in rows if domain == "all" or row.state == domain]
        valid_ids = {row.ccn for row in selected if row.ccn}
        report["scopes"][domain] = {
            **counts[domain],
            "distinct_valid_ccns": len(valid_ids),
            "ccns_multiple_normalized_addresses": sum(
                len(
                    {
                        row.address
                        for row in by_ccn[ccn_id]
                        if row.address and (domain == "all" or row.state == domain)
                    }
                )
                > 1
                for ccn_id in valid_ids
            ),
            "ccns_multiple_distinct_points": sum(
                len(
                    {
                        row.point
                        for row in by_ccn[ccn_id]
                        if row.point and (domain == "all" or row.state == domain)
                    }
                )
                > 1
                for ccn_id in valid_ids
            ),
        }
    duplicate = [group for group in by_point.values() if len(group) > 1]
    report["duplicates"] = {
        "distinct_valid_points": len(by_point),
        "duplicate_point_groups": len(duplicate),
        "duplicate_point_rows": sum(map(len, duplicate)),
        "groups_with_multiple_normalized_addresses": sum(
            len({row.address for row in group if row.address}) > 1
            for group in duplicate
        ),
    }
    report["regional_observation_counts"] = dict(
        Counter(row["source"] for row in candidates)
    )
    report["hifld_comparison"] = compare_hifld(
        rows, ROOT / ".hospital-data/geographic-recovery/inputs"
    )
    write_json(folder / "regional-candidate-observations.json", candidates)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{64}", args.snapshot):
        parser.error("expected an HRSA SHA-256 snapshot identifier")
    folder = workspace()
    result = reconcile(replay(folder / "hrsa" / f"snapshot-{args.snapshot}"), folder)
    write_json(folder / "reconciliation.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
