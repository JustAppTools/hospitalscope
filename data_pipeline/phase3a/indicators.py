"""Explicit ACS catalog. Line identifiers are checked against the pinned table shells."""

from dataclasses import dataclass

from .uncertainty import Estimate, proportion, sum_estimates

POPULATION = "Total population"
HOUSEHOLDS = "Households"
CIVILIAN = "Civilian noninstitutionalized population"


@dataclass(frozen=True, slots=True)
class Indicator:
    key: str
    table: str
    universe: str
    numerator: tuple[int, ...]
    denominator: tuple[int, ...] = ()
    unit: str = "people"

    @property
    def lines(self) -> set[int]:
        return set(self.numerator + self.denominator)

    def definition(self) -> dict:
        return {
            "key": self.key,
            "table": self.table,
            "table_universe": self.universe,
            "numerator": [f"{self.table}_{line:03}" for line in self.numerator],
            "denominator": [f"{self.table}_{line:03}" for line in self.denominator],
            "unit": self.unit,
        }

    def evaluate(self, published: dict[int, Estimate]) -> dict:
        numerator = sum_estimates([published[line] for line in self.numerator])
        result = {
            "value": numerator.compact(),
            "value_method": "published"
            if len(self.numerator) == 1
            else "approximate_sum",
        }
        if self.denominator:
            denominator = sum_estimates([published[line] for line in self.denominator])
            percentage, method = proportion(numerator, denominator)
            result |= {
                "denominator": denominator.compact(),
                "percentage": percentage.compact(),
                "percentage_moe_method": method,
            }
        return result


INDICATORS = (
    Indicator("population", "B01003", POPULATION, (1,)),
    Indicator("age_under_18", "B01001", POPULATION, (3, 4, 5, 6, 27, 28, 29, 30), (1,)),
    Indicator(
        "age_18_to_64", "B01001", POPULATION, (*range(7, 20), *range(31, 44)), (1,)
    ),
    Indicator(
        "age_65_plus", "B01001", POPULATION, (*range(20, 26), *range(44, 50)), (1,)
    ),
    Indicator("median_household_income", "B19013", HOUSEHOLDS, (1,), unit="2024_usd"),
    Indicator(
        "below_poverty",
        "C17002",
        "Population for whom poverty status is determined",
        (2, 3),
        (1,),
    ),
    Indicator(
        "high_school_or_higher",
        "B15003",
        "Population 25 years and over",
        tuple(range(17, 26)),
        (1,),
    ),
    Indicator(
        "civilian_employed", "B23025", "Population 16 years and over", (4,), (3,)
    ),
    Indicator(
        "civilian_unemployed", "B23025", "Population 16 years and over", (5,), (3,)
    ),
    Indicator(
        "uninsured", "B27001", CIVILIAN, (*range(5, 30, 3), *range(33, 58, 3)), (1,)
    ),
    Indicator("uninsured_under_19", "B27001", CIVILIAN, (5, 8, 33, 36), (3, 6, 31, 34)),
    Indicator("any_disability", "C18108", CIVILIAN, (3, 4, 7, 8, 11, 12), (1,)),
    Indicator("disability_age_65_plus", "C18108", CIVILIAN, (11, 12), (10,)),
    Indicator("households_no_vehicle", "B08201", HOUSEHOLDS, (2,), (1,), "households"),
    Indicator(
        "households_living_alone", "B11001", HOUSEHOLDS, (8,), (1,), "households"
    ),
    Indicator("hispanic_any_race", "B03002", POPULATION, (12,), (1,)),
    *(
        Indicator(f"non_hispanic_{category}", "B03002", POPULATION, (code,), (1,))
        for code, category in enumerate(
            (
                "white_alone",
                "black_alone",
                "aian_alone",
                "asian_alone",
                "nhpi_alone",
                "other_alone",
                "multiracial",
            ),
            3,
        )
    ),
    Indicator(
        "households_english_only", "C16002", HOUSEHOLDS, (2,), (1,), "households"
    ),
    Indicator(
        "households_limited_english",
        "C16002",
        HOUSEHOLDS,
        (4, 7, 10, 13),
        (1,),
        "households",
    ),
)
