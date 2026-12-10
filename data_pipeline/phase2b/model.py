"""Dated source observations and conservative address comparison."""

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from datetime import date

SCHEMA_VERSION = "1.0.0"
POS_SOURCE = "cms-pos-qies"
CARE_SOURCE = "cms-care-compare"
HHSC_SOURCE = "texas-hhsc"
FEDERAL = frozenset({POS_SOURCE, CARE_SOURCE})

_DIRECTION = {
    "NORTH": "N",
    "SOUTH": "S",
    "EAST": "E",
    "WEST": "W",
    "NORTHEAST": "NE",
    "NORTHWEST": "NW",
    "SOUTHEAST": "SE",
    "SOUTHWEST": "SW",
}
_SUFFIX = {
    "STREET": "ST",
    "ROAD": "RD",
    "AVENUE": "AVE",
    "DRIVE": "DR",
    "BOULEVARD": "BLVD",
    "LANE": "LN",
    "PARKWAY": "PKWY",
    "COURT": "CT",
    "CIRCLE": "CIR",
    "PLACE": "PL",
    "HIGHWAY": "HWY",
    "TRAIL": "TRL",
}
_UNIT = frozenset(
    {"APT", "BLDG", "BUILDING", "DEPT", "FLOOR", "ROOM", "STE", "SUITE", "UNIT", "#"}
)
_STREET_NUMBER = re.compile(r"[0-9]+[A-Z]?(?:-[0-9]+[A-Z]?)?", re.ASCII)
_POSTAL_ROUTE = re.compile(
    r"^(?:P\s*O\s+BOX|POST\s+OFFICE\s+BOX|RR\s|RURAL\s+ROUTE|HC\s)"
)


def clean_label(raw: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", raw).upper().split())


@dataclass(frozen=True, order=True)
class Address:
    street: str
    city: str
    state: str
    zip5: str

    @property
    def work_key(self) -> str:
        # This key identifies a review address, never a persistent campus.
        return hashlib.sha256(
            "\x1f".join((self.street, self.city, self.state, self.zip5)).encode()
        ).hexdigest()


def normalize_address(
    street: str, city: str, state: str, postal: str
) -> Address | None:
    street = clean_label(street).replace(".", "").replace(",", " ").replace("#", " # ")
    locality = clean_label(city)
    region = clean_label(state)
    zip_code = clean_label(postal)
    if (
        region != "TX"
        or not locality
        or locality in {"UNKNOWN", "NOT AVAILABLE", "N/A"}
        or not re.fullmatch(r"(?!00000)[0-9]{5}(?:-?[0-9]{4})?", zip_code)
        or _POSTAL_ROUTE.match(street)
    ):
        return None
    tokens = street.split()
    if len(tokens) < 2 or not _STREET_NUMBER.fullmatch(tokens[0]):
        return None
    unit_start = next(
        (i for i, token in enumerate(tokens[2:], start=2) if token in _UNIT),
        len(tokens),
    )
    main = tokens[:unit_start]
    if len(main) < 2 or not any(
        character.isalpha() for character in " ".join(main[1:])
    ):
        return None
    if len(main) > 2:
        main[1] = _DIRECTION.get(main[1], main[1])
        main[-1] = _DIRECTION.get(main[-1], main[-1])
        trailing_direction = main[-1] in _DIRECTION.values()
        suffix_index = -2 if trailing_direction and len(main) > 3 else -1
        main[suffix_index] = _SUFFIX.get(main[suffix_index], main[suffix_index])
    return Address(" ".join(main + tokens[unit_start:]), locality, region, zip_code[:5])


@dataclass(frozen=True)
class Observation:
    ref: str
    source: str
    as_of: date
    name: str
    ccn: str | None
    license_id: str | None
    raw_address: tuple[str, str, str, str]
    classification: str | None = None
    program_status: str | None = None
    county: str | None = None
    emergency: bool | None = None
    service_class: str | None = None
    effective: date | None = None
    expires: date | None = None
    participation: str | None = None
    reported_identifier: str | None = None
    reported_license_id: str | None = None
    reported_county: str | None = None

    @property
    def address(self) -> Address | None:
        return normalize_address(*self.raw_address)

    @property
    def contemporary(self) -> bool:
        if self.source == POS_SOURCE:
            return self.program_status == "active_provider_code"
        if self.source == CARE_SOURCE:
            return True
        return (
            self.source == HHSC_SOURCE
            and self.effective is not None
            and self.expires is not None
            and self.effective <= self.as_of <= self.expires
        )
