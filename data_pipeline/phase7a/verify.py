"""Independently cross-check selected pilot estimates and exact CMS source rows."""

import csv
import json
import math
from collections import Counter
from datetime import date, datetime
from decimal import Decimal

from ..phase5a.inputs import load_inputs
from ..sources import PipelineError, raw_file, source_rows
from .inputs import BASE, WORK, protocol
from .publish import PUBLIC, verify_active


def read(path):
    return json.loads(path.read_bytes())


def profiles(root, geoid):
    file = "counties.json" if len(geoid) <= 5 else f"tracts/{geoid[:5]}.json"
    return next(
        row for row in read(root / "population" / file)["records"] if row[0] == geoid
    )


def direct_acs(ids, numerator, denominator):
    def number(raw):
        return (
            float(raw)
            if raw
            not in {
                "",
                "-555555555",
                "-666666666",
                "-999999999",
                "-222222222",
                "-888888888",
            }
            else None
        )

    found = {}
    path = BASE / "phase3a" / "raw" / "acsdt5y2024-b27001.dat"
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, delimiter="|")
        header = next(reader)
        geography = header.index("GEO_ID")
        n = [header.index(key.replace("_", "_E")) for key in numerator]
        d = [header.index(key.replace("_", "_E")) for key in denominator]
        nm = [header.index(key.replace("_", "_M")) for key in numerator]
        dm = [header.index(key.replace("_", "_M")) for key in denominator]
        for row in reader:
            code = row[geography].partition("US")[2]
            if code not in ids or not row[geography].startswith(
                ("0400000US", "0500000US", "1400000US")
            ):
                continue
            found[code] = [[number(row[i]) for i in group] for group in (n, d, nm, dm)]
    if set(found) != ids:
        raise PipelineError("Reference cases do not match source ACS geography")
    return found


def uninsured(raw, ids):
    entries = [list(values) for values in zip(*(raw[key] for key in ids), strict=True)]
    n, d, n_error, d_error = [sum(item, []) for item in entries]
    if None in n or None in d or sum(d) == 0:
        return None, None, None, None
    share = sum(n) / sum(d)
    if None in n_error or None in d_error:
        margin = None
    else:
        numerator_variance = sum(value**2 for value in n_error)
        denominator_variance = share**2 * sum(value**2 for value in d_error)
        variance = numerator_variance - denominator_variance
        if variance < 0:
            variance = numerator_variance + denominator_variance
        margin = 100 * math.sqrt(variance) / sum(d)
    return sum(n), sum(d), 100 * share, margin


def compare_state_finance(roots, state):
    root = roots[state]
    manifest = read(root / "finance/manifest.json")
    index = read(root / "finance/index.json")
    verification = read(WORK / f"finance-audit-{state}.json")
    selected = [
        int(identifier.rsplit(":", 1)[-1])
        for identifier in verification["verification_pair"]
    ]
    ccn, history = next(
        (ccn, reports)
        for ccn, reports in index
        if {row[2] for row in reports} >= set(selected)
        and {row[1] for row in reports}
        >= {item.rsplit(":", 2)[1] for item in verification["verification_pair"]}
    )
    details = read(root / f"finance/providers/{ccn}.json")[1]
    j = next(
        i
        for i, item in enumerate(manifest["indicators"])
        if item["id"] == "net_patient_revenue"
    )
    verified = []
    for edition_id in verification["verification_pair"]:
        _, edition, report_number, ordinal = edition_id.split(":")
        source = next(
            item for item in load_inputs().releases.values() if item.release == edition
        )
        _, row = next(
            (line, record)
            for line, record in source_rows(
                raw_file(BASE / "phase5a", source, source.data), source
            )
            if line == int(ordinal)
        )
        summary = next(
            item
            for item in history
            if item[2] == int(ordinal) and item[1] == report_number
        )
        detail = next(item for item in details if item[:2] == [summary[0], summary[2]])
        value = detail[5][j]
        if isinstance(value, list):
            value = value[0]
        fiscal = [date.fromisoformat(summary[i]) for i in (3, 4)]
        raw_fiscal = [
            datetime.strptime(
                row[name], "%m/%d/%Y" if "/" in row[name] else "%Y-%m-%d"
            ).date()
            for name in ("Fiscal Year Begin Date", "Fiscal Year End Date")
        ]
        if (
            row["Provider CCN"] != ccn
            or row["rpt_rec_num"] != report_number
            or (
                row["State Code"] != manifest["scope"]
                or fiscal != raw_fiscal
                or Decimal(value) != Decimal(row["Net Patient Revenue"])
            )
        ):
            raise PipelineError(
                "Financial case differs from its original exact source observation"
            )
        verified.append(
            {
                "id": edition_id,
                "report": report_number,
                "period": summary[3:5],
                "value": str(value),
            }
        )
    subject = next(item for item in history if item[1] == verified[-1]["report"])
    cap = date.fromisoformat(subject[4])
    finances = dict(read(root / "finance/reports.json"))
    eligible = []
    for peer, candidates in index:
        cohort_counts = Counter(item[0] for item in candidates)
        if peer == ccn:
            continue
        for row, observation in zip(candidates, finances[peer], strict=True):
            end = date.fromisoformat(row[4])
            if (
                row[0] != subject[0]
                or end.year != cap.year
                or cohort_counts[row[0]] != 1
                or not row[18]
                or row[9] != subject[9]
                or abs((end - cap).days) > 92
            ):
                continue
            item = observation[5][j]
            if isinstance(item, list):
                item = item[0] if len(item) == 2 else None
            eligible.append(item)
    expected = verification["historical"]["peer_examples"][ccn]["net_patient_revenue"][
        "default"
    ]
    ordered = sorted(Decimal(item) for item in eligible if item is not None)
    if (expected["eligible"], expected["valid"]) != (len(eligible), len(ordered)):
        raise PipelineError(
            "An independent peer count differs from the published sample"
        )
    if len(ordered) >= 20 and [Decimal(value) for value in expected["quantiles"]] != [
        ordered[(len(ordered) * percentile + 99) // 100 - 1]
        for percentile in (10, 25, 50, 75, 90)
    ]:
        raise PipelineError("Independent nearest-rank peer quantiles differ")
    return {
        "state": state,
        "ccn": ccn,
        "exactReports": verified,
        "studyPanels": verification["historical"]["panels"],
        "peerExample": expected,
    }


def main():
    active = verify_active()
    frozen, checksum = protocol()
    roots = {
        key: PUBLIC / "releases" / entry["version"]
        for key, entry in active["releases"].items()
    }
    cases = [
        [[id], id[:2]] for id in frozen["cases"]["urban"] + frozen["cases"]["rural"]
    ]
    cases += [[["40"], "22"], [["22"], "40"], [frozen["cases"]["multigeography"], "40"]]
    for urban in frozen["cases"]["urban"]:
        path = roots[urban[:2]] / "population" / "tracts" / f"{urban}.json"
        rows = read(path)["records"]
        i = next(
            i
            for i, item in enumerate(
                read(roots[urban[:2]] / "population/manifest.json")["indicators"]
            )
            if item["key"] == "uninsured"
        )
        selected = [
            row[0]
            for row in rows
            if isinstance(row[4][i][1][0], (float, int)) and row[4][i][1][0] > 0
        ]
        numeric = [
            row[0]
            for row in rows
            if row[0] in selected
            and isinstance(row[4][i][2][1], (float, int))
            and isinstance(row[4][i][2][0], (float, int))
            and row[4][i][2][0] > 0
        ]
        cases.append([[min(numeric or selected)], urban])
    manifest = read(roots["40"] / "population/manifest.json")
    definition = next(
        item for item in manifest["indicators"] if item["key"] == "uninsured"
    )
    indicator = manifest["indicators"].index(definition)
    requested = {key for study, reference in cases for key in [*study, reference]}
    direct = direct_acs(requested, definition["numerator"], definition["denominator"])
    results = []
    for study, reference in cases:
        source = uninsured(direct, study)
        reference_rate = uninsured(direct, [reference])[2]
        if len(study) == 1:
            row = profiles(roots[study[0][:2]], study[0])[4][indicator]
            actual = [row[0][0], row[1][0], row[2][0], row[2][1]]
            if any(
                not math.isclose(a, b, abs_tol=1e-9)
                if isinstance(a, (int, float)) and b is not None
                else isinstance(a, (int, float)) or b is not None
                for a, b in zip(actual, source, strict=True)
            ):
                raise PipelineError(
                    f"ACS case differs from independent source check: {study}"
                )
        counts = [profiles(roots[key[:2]], key) for key in study]
        results.append(
            {
                "study": study,
                "label": " + ".join(row[1] for row in counts),
                "reference": reference,
                "n": source[0],
                "d": source[1],
                "estimate": source[2],
                "moe": source[3],
                "referenceEstimate": reference_rate,
                "difference": source[2] - reference_rate
                if source[2] is not None and reference_rate is not None
                else None,
                "population2020": sum(row[3][2] for row in counts),
                "population2024ACS": sum(row[4][0][0][0] for row in counts),
            }
        )
    destination = WORK / "verification.json"
    destination.write_text(
        json.dumps(
            {
                "protocol": checksum,
                "cases": results,
                "finance": [
                    compare_state_finance(roots, state) for state in sorted(roots)
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(
        f"Verified {len(results)} independent community cases and four exact CMS report rows."
    )


if __name__ == "__main__":
    main()
