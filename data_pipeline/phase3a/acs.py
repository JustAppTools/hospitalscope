"""Key-free ACS table-based Summary File ingestion with retained source cells."""

import csv
from collections import Counter, defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ..sources import PipelineError
from .identity import LEVELS, Level, qualified_geoid, require_components
from .indicators import INDICATORS, Indicator
from .uncertainty import Estimate, parse_cell, unavailable

ACS_LEVELS = {key: value for key, value in LEVELS.items() if value != "block"}
GEO_FILE = "Geos20245YR.txt"
SHELL_FILE = "ACS20245YR_Table_Shells.txt"


@contextmanager
def table_rows(path: Path, required: set[str]) -> Iterator:
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, delimiter="|", strict=True)
            columns = next(reader, [])
            if not required <= set(columns) or len(set(columns)) != len(columns):
                raise PipelineError(
                    f"{path.name}: missing required variables or duplicate columns"
                )

            def records():
                for ordinal, row in enumerate(reader, 1):
                    if len(row) != len(columns):
                        raise PipelineError(
                            f"{path.name}: invalid field count at row {ordinal}"
                        )
                    yield ordinal, row

            yield columns, records()
    except (csv.Error, UnicodeError) as error:
        raise PipelineError(f"{path.name}: invalid summary file: {error}") from error


def read_shell(path: Path, catalog: tuple[Indicator, ...]) -> dict:
    fields = {"Table ID", "Unique ID", "Label", "Title", "Universe", "Type"}
    selected: dict[str, dict[int, str]] = defaultdict(dict)
    for indicator in catalog:
        selected[indicator.table].update(
            dict.fromkeys(indicator.lines, indicator.universe)
        )
    entries: dict = {table: {} for table in selected}
    with table_rows(path, fields) as (columns, rows):
        offsets = {field: columns.index(field) for field in fields}
        for _, row in rows:
            table = row[offsets["Table ID"]]
            variable = row[offsets["Unique ID"]]
            if table not in selected or not variable.startswith(f"{table}_"):
                continue
            suffix = variable.removeprefix(f"{table}_")
            if (
                not suffix.isascii()
                or not suffix.isdecimal()
                or int(suffix) not in selected[table]
            ):
                continue
            line = int(suffix)
            entry = {key: row[offsets[key]] for key in sorted(fields)}
            if (
                line in entries[table]
                or entry["Universe"] != selected[table][line]
                or entry["Type"] != "int"
                or not entry["Label"]
            ):
                raise PipelineError(
                    f"{path.name}: inconsistent dictionary for {variable}"
                )
            entries[table][line] = entry
    for table, lines in selected.items():
        if entries[table].keys() != lines.keys():
            raise PipelineError(f"{path.name}: missing catalog variables for {table}")
    return entries


def read_geography(
    path: Path, vintage: int, state_fips: str
) -> tuple[dict[str, str], dict]:
    fields = {
        "SUMLEVEL",
        "COMPONENT",
        "STATE",
        "COUNTY",
        "TRACT",
        "BLKGRP",
        "GEO_ID",
        "NAME",
    }
    names: dict[str, str] = {}
    nationwide: Counter = Counter()
    with table_rows(path, fields) as (columns, rows):
        offsets = {field: columns.index(field) for field in fields}
        for _, row in rows:
            summary = row[offsets["SUMLEVEL"]]
            if summary not in ACS_LEVELS or row[offsets["COMPONENT"]] != "00":
                continue
            nationwide[summary] += 1
            if row[offsets["STATE"]] != state_fips:
                continue
            full_id = row[offsets["GEO_ID"]]
            name = row[offsets["NAME"]]
            identity = qualified_geoid(full_id, vintage)
            codes = [
                row[offsets[key]] for key in ("STATE", "COUNTY", "TRACT", "BLKGRP")
            ]
            require_components(identity, codes[: list(ACS_LEVELS).index(summary) + 1])
            if summary != full_id[:3] or full_id in names or not name:
                raise PipelineError(
                    f"{path.name}: invalid or duplicate geography {full_id}"
                )
            names[full_id] = name
    return names, dict(nationwide)


def read_table(
    path: Path,
    table: str,
    lines: list[int],
    state_fips: str,
    vintage: int,
) -> Iterator[tuple[int, str, dict[int, Estimate] | None]]:
    columns_by_line = {
        line: (f"{table}_E{line:03}", f"{table}_M{line:03}") for line in lines
    }
    required = {"GEO_ID", *(item for pair in columns_by_line.values() for item in pair)}
    with table_rows(path, required) as (columns, rows):
        full_id_offset = columns.index("GEO_ID")
        offsets = {
            line: (columns.index(estimate), columns.index(moe))
            for line, (estimate, moe) in columns_by_line.items()
        }
        for ordinal, row in rows:
            full_id = row[full_id_offset]
            if not full_id:
                raise PipelineError(f"{path.name}: missing geography at row {ordinal}")
            if full_id[:3] not in ACS_LEVELS or not full_id[3:].startswith(
                "0000US" + state_fips
            ):
                yield ordinal, full_id, None
                continue
            qualified_geoid(full_id, vintage)
            try:
                yield (
                    ordinal,
                    full_id,
                    {
                        line: Estimate(
                            parse_cell(row[estimate], signed=table == "B19013"),
                            parse_cell(row[margin], margin=True),
                        )
                        for line, (estimate, margin) in offsets.items()
                    },
                )
            except PipelineError as error:
                raise PipelineError(
                    f"{path.name} row {ordinal}, {full_id}: {error}"
                ) from error


def state_of(compact: int | float | list) -> str:
    return compact[0] if isinstance(compact, list) else "known"


def read_acs(
    raw: Path,
    vintage: int,
    state_fips: str,
    published_output,
    catalog: tuple[Indicator, ...] = INDICATORS,
) -> tuple[dict[Level, dict], dict, list]:
    shell = read_shell(raw / SHELL_FILE, catalog)
    names, national_geographies = read_geography(raw / GEO_FILE, vintage, state_fips)
    observations: dict[Level, dict] = {level: {} for level in ACS_LEVELS.values()}
    geography_issues = {
        "table_rows_without_geography": {},
        "geographies_without_total_population": [],
    }
    for full_id, name in sorted(names.items()):
        identity = qualified_geoid(full_id, vintage)
        observations[identity.level][identity.geoid] = {"name": name, "estimates": {}}
    reports, definitions = {}, []
    for table, entries in shell.items():
        selected = [item for item in catalog if item.table == table]
        filename = f"acsdt5y2024-{table.lower()}.dat"
        national_by_level: Counter = Counter()
        texas_by_level: Counter = Counter()
        value_states: Counter = Counter()
        annotation_tokens: Counter = Counter()
        accepted = {}
        seen = set()
        total_rows = 0
        for total_rows, full_id, cells in read_table(
            raw / filename, table, sorted(entries), state_fips, vintage
        ):
            if full_id[:3] in ACS_LEVELS and full_id[3:9] == "0000US":
                national_by_level[full_id[:3]] += 1
            if cells is None:
                continue
            if full_id in seen:
                raise PipelineError(f"{filename}: duplicate Texas geography {full_id}")
            seen.add(full_id)
            if full_id not in names:
                geography_issues["table_rows_without_geography"].setdefault(
                    table, []
                ).append(full_id)
            texas_by_level[full_id[:3]] += 1
            for value in cells.values():
                for kind, component in (
                    ("estimate", value.estimate),
                    ("moe", value.moe),
                ):
                    value_states[f"{kind}.{component.state}"] += 1
                    if component.source_token is not None:
                        annotation_tokens[f"{kind}.{component.source_token}"] += 1
            accepted[full_id] = (total_rows, cells)
        if not seen:
            raise PipelineError(f"{filename}: no Texas observations")
        indicator_states = {item.key: defaultdict(Counter) for item in selected}
        with published_output(table) as write:
            for full_id, (ordinal, cells) in sorted(accepted.items()):
                write(
                    [
                        full_id,
                        ordinal,
                        *(cells[line].compact() for line in sorted(entries)),
                    ]
                )
            for full_id in sorted(names):
                identity = qualified_geoid(full_id, vintage)
                result = observations[identity.level][identity.geoid]["estimates"]
                if full_id in accepted:
                    cells = accepted[full_id][1]
                else:
                    reason = (
                        "unavailable_geography"
                        if not national_by_level[full_id[:3]]
                        else "missing_table_row"
                    )
                    cells = dict.fromkeys(entries, unavailable(reason))
                    if table == "B01003":
                        geography_issues["geographies_without_total_population"].append(
                            full_id
                        )
                for item in selected:
                    value = item.evaluate(cells)
                    result[item.key] = value
                    stats = indicator_states[item.key][identity.level]
                    stats["denominator_geographies"] += 1
                    for field in ("value", "percentage"):
                        if field in value:
                            estimate, moe = value[field]
                            stats[f"{field}.estimate.{state_of(estimate)}"] += 1
                            stats[f"{field}.moe.{state_of(moe)}"] += 1
        reports[table] = {
            "national_file_rows_all_geographies": total_rows,
            "national_rows_by_selected_summary_level": dict(national_by_level),
            "texas_rows_by_summary_level": dict(texas_by_level),
            "published_variable_count": len(entries),
            "published_value_states": dict(value_states),
            "annotation_tokens": dict(annotation_tokens),
            "indicator_states_by_level": indicator_states,
        }
        definitions.append(
            {
                "artifact": filename,
                "published_file_columns": [
                    "qualified_geoid",
                    "data_row_number",
                    *(entries[line]["Unique ID"] for line in sorted(entries)),
                ],
                "published_variables": [entries[line] for line in sorted(entries)],
                "indicators": [item.definition() for item in selected],
                "observed_summary_levels": sorted(national_by_level),
            }
        )
    return (
        observations,
        {
            "national_geography_rows_by_summary_level": national_geographies,
            "geography_exceptions": geography_issues,
            "tables": reports,
        },
        definitions,
    )
