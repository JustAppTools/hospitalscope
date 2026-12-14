"""Independently check prospective cases against the pinned public profiles."""

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "public" / "population"
OUTPUT = ROOT / ".hospital-data" / "phase6" / "reference-cases.json"


def read(path, expected=None, size=None):
    payload = path.read_bytes()
    if (expected and hashlib.sha256(payload).hexdigest() != expected) or (
        size is not None and len(payload) != size
    ):
        raise ValueError(f"Input differs from its frozen pin: {path.name}")
    return json.loads(payload)


def number(value):
    return value if isinstance(value, (float, int)) else None


def total(cells):
    estimates = [number(value) for value, _ in cells]
    margins = [number(margin) for _, margin in cells]
    estimate = sum(estimates) if None not in estimates else None
    margin = (
        math.sqrt(sum(value * value for value in margins))
        if estimate is not None and None not in margins
        else None
    )
    return estimate, margin


def uninsured(rows, index):
    values = [row[4][index] for row in rows]
    n, mn = total([value[0] for value in values])
    d, md = total([value[1] for value in values])
    if len(rows) == 1:
        share, margin = map(number, values[0][2])
        if share is not None and not math.isclose(share, 100 * n / d, abs_tol=1e-9):
            raise ValueError("Released share disagrees with its source counts")
    elif n is None or d is None or not 0 <= n <= d or not d:
        share = margin = None
    else:
        ratio = n / d
        share = 100 * ratio
        variance = None if mn is None or md is None else mn**2 - (ratio * md) ** 2
        margin = (
            None
            if variance is None
            else 100
            * math.sqrt(variance if variance >= 0 else mn**2 + (ratio * md) ** 2)
            / d
        )
    return {"numerator": n, "denominator": d, "estimate": share, "margin": margin}


def run():
    digest = read(ROOT / "src/community/protocol-pin.json")["sha256"]
    protocol = read(Path(__file__).with_name("protocol.json"), digest)
    manifest = read(PUBLIC / "manifest.json", protocol["releases"]["population"])
    if manifest["snapshot_sha256"] != protocol["releases"]["populationSnapshot"]:
        raise ValueError("The Phase 3A snapshot does not match the protocol")
    keys = [item["key"] for item in manifest["indicators"]]
    uninsured_index = keys.index("uninsured")
    median_index = keys.index("median_household_income")

    def partition(name):
        asset = manifest["artifacts"][name]
        entries = read(PUBLIC / name, asset["sha256"], asset["bytes"])["records"]
        return {entry[0]: entry for entry in entries}

    profiles = partition("counties.json")
    if (
        sum(row[3][2] for key, row in profiles.items() if key != "48")
        != profiles["48"][3][2]
    ):
        raise ValueError(
            "2020 county totals did not conserve the Texas Census population"
        )
    if (
        sum(row[3][3] for key, row in profiles.items() if key != "48")
        != profiles["48"][3][3]
    ):
        raise ValueError(
            "2020 county group quarters did not conserve the Texas Census total"
        )
    cases = protocol["cases"]
    harris = partition(f"tracts/{cases['urban'][0]}.json")
    montgomery = partition(f"tracts/{cases['local'][0]}.json")
    for rows, county in ((harris, cases["urban"][0]), (montgomery, cases["local"][0])):
        if sum(row[3][2] for row in rows.values()) != profiles[county][3][2]:
            raise ValueError(f"2020 tract counts did not conserve county {county}")

    def has_uncertain_share(row):
        estimate, margin = map(number, row[4][uninsured_index][2])
        return estimate is not None and margin is not None and 0 < estimate <= margin

    def eligible(row):
        n, d, _, _ = row[4][uninsured_index]
        return (
            number(row[4][0][0][0])
            and number(n[0]) is not None
            and number(d[0])
            and d[0] > 0
        )

    uncertain = next(key for key in sorted(harris) if has_uncertain_share(harris[key]))
    two_tracts = [key for key in sorted(montgomery) if eligible(montgomery[key])][:2]
    if len(two_tracts) != 2:
        raise ValueError(
            "The prespecified Montgomery tract selector needs two eligible tracts"
        )
    profiles.update(harris)
    profiles.update(montgomery)
    descriptions = [
        ("harris", cases["urban"], "48"),
        ("brewster", cases["rural"], "48"),
        ("montgomery", cases["local"], "48"),
        ("harris-montgomery", cases["multiCounty"], "48"),
        ("harris-uncertain-tract", [uncertain], cases["urban"][0]),
        ("montgomery-tracts", two_tracts, cases["local"][0]),
        ("loving-sensitivity", cases["missingSensitivity"], "48"),
    ]
    results = []
    for case, ids, reference in descriptions:
        rows = [profiles[key] for key in ids]
        for i, left in enumerate(ids):
            if any(
                left.startswith(right) or right.startswith(left) for right in ids[:i]
            ):
                raise ValueError("Case definition double-counts a member")
        population = total([row[4][0][0] for row in rows])
        coverage = [
            (item["key"], rows[0][4][i][0])
            for i, item in enumerate(manifest["indicators"])
        ]
        findings = uninsured(rows, uninsured_index)
        ref = uninsured([profiles[reference]], uninsured_index)
        results.append(
            {
                "name": case,
                "study": ids,
                "members": [row[1] for row in rows],
                "reference": reference,
                "referenceName": profiles[reference][1],
                "population": population,
                "censusPopulation": sum(row[3][2] for row in rows),
                "groupQuarters": sum(row[3][3] for row in rows),
                "landKm2": sum(row[2] for row in rows) / 1e6,
                "uninsured": findings,
                "referenceUninsured": ref,
                "differencePoints": (
                    findings["estimate"] - ref["estimate"]
                    if findings["estimate"] is not None
                    else None
                ),
                "median_household_income": rows[0][4][median_index][0]
                if len(rows) == 1
                else None,
                "firstMemberUnavailableEstimates": [
                    key for key, (estimate, _) in coverage if number(estimate) is None
                ],
            }
        )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps({"protocolSha256": digest, "cases": results}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Verified {len(results)} prospective Texas cases and 2020 population conservation. {OUTPUT}"
    )


if __name__ == "__main__":
    run()
