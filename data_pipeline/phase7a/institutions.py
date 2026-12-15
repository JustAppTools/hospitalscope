"""Project provider records and financial histories by original CMS state."""

import json
from collections import Counter, defaultdict
from itertools import combinations

from ..phase2b1.directory import (
    CARE_SOURCE,
    FIELD_COLUMNS,
    POS_SOURCE,
    provider_observation,
    source_metadata,
)
from ..phase2c.publish import (
    ATTESTATION,
    ROW_FIELDS,
    SOURCE_ORDER,
    SUPPLEMENTAL,
    dataset_bytes,
    packed_cell,
)
from ..phase5a.inputs import load_inputs
from ..phase5a.quality import cohort_quality, compare_histories
from ..phase5a.reports import periods_by_identity
from ..phase5a.workflow import canonical, read_reports
from ..phase5b.publish import project_release
from ..phase5c.publish import evaluate_pairs, project_history, read_observations
from ..phase5c.sources import load as load_history
from ..records import normalize_pos, text, value
from ..sources import PipelineError, load_sources, raw_file, source_rows, verify_file
from .inputs import BASE, WORK, digest, protocol
from .population import write_assets


def provider_projection():
    specification, _ = protocol()
    states = {scope["postal"]: fips for fips, scope in specification["states"].items()}
    all_rows = {state: [] for state in states}
    evidence = {state: defaultdict(set) for state in states}
    metadata = []
    national_ids = defaultdict(set)
    conflicts = defaultdict(set)
    source_pins = load_sources()
    for source_id in SOURCE_ORDER:
        source = source_pins[source_id]
        metadata.append(
            {
                "id": source_id,
                **source_metadata(source),
                **{
                    key: source.manifest[key]
                    for key in (
                        "version_id",
                        "catalog_url",
                        "reporting_period",
                        "published_on",
                    )
                },
                "national_record_count": source.record_count,
                "columns": {
                    key: list(columns)
                    for key, columns in (
                        FIELD_COLUMNS[source_id] | SUPPLEMENTAL[source_id]
                    ).items()
                },
            }
        )
        path = raw_file(BASE, source, source.data)
        verify_file(path, source.data)
        state_col = "STATE_CD" if source_id == POS_SOURCE else "State"
        id_col = "PRVDR_NUM" if source_id == POS_SOURCE else "Facility ID"
        for ordinal, row in source_rows(path, source):
            state = row[state_col].strip()
            identifier = row[id_col].strip()
            if (
                identifier
                and len(identifier) == 6
                and identifier.isascii()
                and identifier.isalnum()
            ):
                national_ids[identifier].add(state)
            if state not in states or (
                source_id == POS_SOURCE and row["PRVDR_CTGRY_CD"].strip() != "01"
            ):
                continue
            provider = provider_observation(source, ordinal, row)
            fields = provider["fields"]
            if (
                fields["name"]["state"] != "known"
                or fields["provider_id"]["state"] != "known"
            ):
                conflicts[state].add(ordinal)
                continue
            if (
                fields["state"]["value"] != state
                or fields["provider_id"]["value"] != identifier
            ):
                raise PipelineError(
                    "CMS source observation identity changed in normalization"
                )
            if source_id == POS_SOURCE:
                extra = normalize_pos(row, ordinal, source)
                fields |= {
                    "county": extra["address"]["county_fips"],
                    "program_participation": extra["program_participation"],
                    "initial_certification_survey_date": extra[
                        "initial_certification_survey_date"
                    ],
                }
                if state != "TX":
                    county = row["FIPS_CNTY_CD"].strip()
                    fips = states[state]
                    count = specification["states"][fips]["county_count"]
                    matching = (
                        row["FIPS_STATE_CD"].strip() == fips
                        and county.isascii()
                        and county.isdecimal()
                        and len(county) == 3
                        and 1 <= int(county) <= count * 2 - 1
                        and int(county) % 2 == 1
                    )
                    fields["county"] = (
                        value("known", fips + county)
                        if matching
                        else value("unverified" if county else "missing")
                    )
            else:
                fields |= {
                    "county": text(row["County/Parish"]),
                    "program_participation": value("not_applicable"),
                    "initial_certification_survey_date": value("not_applicable"),
                }
            all_rows[state].append(
                [source_id, ordinal, *(packed_cell(fields[key]) for key in ROW_FIELDS)]
            )
            evidence[state][identifier].add(source_id)
    summary = {}
    for state, fips in states.items():
        rows = all_rows[state]
        counts = {
            source: sum(row[0] == source for row in rows)
            for source in sorted(SOURCE_ORDER)
        }
        positions = {key: i + 2 for i, key in enumerate(ROW_FIELDS)}
        institutions = defaultdict(list)
        for row in rows:
            institutions[row[2]].append(row)
        summary[fips] = {
            "observations": counts,
            "distinct_ccns": len(evidence[state]),
            "cross_source_ccns": sum(
                len(sources) > 1 for sources in evidence[state].values()
            ),
            "ccns_with_other_reported_states": sum(
                len(national_ids[key]) > 1 for key in evidence[state]
            ),
            "missing_or_annotated_fields": {
                key: sum(row[i] is None or isinstance(row[i], list) for row in rows)
                for key, i in positions.items()
            },
            "conflicting_fields": {
                key: sum(
                    len({row[i] for row in items if isinstance(row[i], str)}) > 1
                    for items in institutions.values()
                )
                for key, i in positions.items()
            },
            "terminated_observations": sum(
                row[positions["certification_status"]] == "terminated_provider_code"
                for row in rows
            ),
            "contemporary_observations": sum(
                row[0] == CARE_SOURCE
                or row[positions["certification_status"]] == "active_provider_code"
                for row in rows
            ),
            "unresolved_pos_certification": sum(
                row[0] == POS_SOURCE
                and row[positions["certification_status"]]
                not in ("active_provider_code", "terminated_provider_code")
                for row in rows
            ),
            "excluded_invalid_name_or_identity": len(conflicts[state]),
        }
        header = {
            "schema_version": "1.0.0",
            "readiness": "publishable_provider_observation",
            "region": state,
            "attribution": ATTESTATION,
            "sources": metadata,
            "counts_by_source": counts,
            "distinct_provider_ids": len(evidence[state]),
        }
        asset = dataset_bytes(header, rows)
        if fips == "48":
            baseline = BASE.parent / "public/data/texas-cms-providers.v1.json"
            if json.loads(asset) != json.loads(baseline.read_bytes()):
                raise PipelineError(
                    "Cross-state replay changed the Texas provider directory"
                )
        else:
            write_assets(WORK / "candidates" / fips, {"providers.json": asset})
    sets = [set(items) for items in evidence.values()]
    cross_state = {
        f"{a}-{b}": sorted(evidence[a].keys() & evidence[b].keys())
        for a, b in combinations(evidence, 2)
    }
    summary["distinct_pilot_ccns"] = len(set.union(*sets))
    summary["distinct_national_source_ccns"] = len(national_ids)
    summary["cross_state_pilot_ccns"] = cross_state
    (WORK / "provider-audit.json").write_bytes(canonical(summary))
    return evidence


def finance_projection(fips, scope, providers):
    folder = BASE / "phase5a"
    state = scope["postal"]
    inputs = load_inputs()
    reports, national, national_ids = read_reports(folder, inputs, state)
    histories = periods_by_identity(reports, national_ids)
    if sum(map(len, histories.values())) != len(reports):
        raise PipelineError("A finance observation has no valid source CCN")
    if len({item.observation_id for item in reports}) != len(reports):
        raise PipelineError("Cost report source observations are not unique")
    cohorts = {
        year: cohort_quality([item for item in reports if item.cohort == year])
        for year in inputs.releases
    }
    if any(
        len([item for item in reports if item.cohort == year])
        != national[year]["state_rows"][state]
        for year in inputs.releases
    ):
        raise PipelineError(
            "State observations do not match independent cohort scan totals"
        )
    summary, pairs = compare_histories(histories)
    review = defaultdict(set)
    for pair in pairs:
        for endpoint in ("earlier", "later"):
            review[pair[endpoint]].update(pair["flags"])
    snapshot = digest(canonical([report.observation_id for report in reports]))
    assets, pin, _ = project_release(
        inputs, histories, review, state, snapshot, (len(reports), len(histories))
    )
    root = WORK / "candidates" / fips
    write_assets(root / "finance", assets)
    manifest, observations = read_observations(
        root / "finance", assets["manifest.json"]
    )
    lock, cpi, market, events, source_qa = load_history(
        BASE / "phase5c", set(histories), False
    )
    decisions = evaluate_pairs(observations, events, pairs)
    eligible_pairs = sorted(
        (observations[second].ccn, observations[second].end, first, second)
        for first, second, category, *_ in decisions
        if category == "structural_only"
        and observations[second].ccn in providers
        and observations[first].eligible
        and observations[second].eligible
    )
    if not eligible_pairs:
        raise PipelineError("No prespecified financial verification case is eligible")
    _, _, before, after = eligible_pairs[0]
    overlay, research = project_history(
        manifest,
        pin["sha256"],
        observations,
        decisions,
        lock,
        cpi,
        market,
        events,
        {"source_qa": source_qa},
        [observations[after]],
    )
    write_assets(root / "history", overlay)
    completeness = Counter(
        key
        for item in reports
        for key, measure in (item.reported | item.derived).items()
        if measure.value is not None
    )
    quality = {
        "reports": len(reports),
        "providers": len(histories),
        "exact_in_state_directory_ccns": len(histories.keys() & providers.keys()),
        "cohorts": cohorts,
        "periods": dict(Counter(item.fiscal.classification for item in reports)),
        "multiple_reports_same_cohort": sum(
            count > 1
            for items in histories.values()
            for count in Counter(row.cohort for row in items).values()
        ),
        "completeness": dict(completeness),
        "phase5a_comparison": summary,
        "historical": research,
        "verification_pair": [observations[before].id, observations[after].id],
    }
    (WORK / f"finance-audit-{fips}.json").write_bytes(canonical(quality))
    print(
        f"{fips}: verified {len(reports)} cost reports, {len(histories)} CCNs, {len(decisions)} historical pairs",
        flush=True,
    )


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    providers = provider_projection()
    states, _ = protocol()
    for fips in ("40", "22"):
        scope = states["states"][fips]
        finance_projection(fips, scope, providers[scope["postal"]])
    print(
        json.loads((WORK / "provider-audit.json").read_bytes())["distinct_pilot_ccns"],
        "distinct CCNs in the pilot",
        flush=True,
    )


if __name__ == "__main__":
    main()
