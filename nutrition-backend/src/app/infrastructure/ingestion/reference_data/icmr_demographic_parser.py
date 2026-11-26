"""
Parses ICMR-NIN's demographic row labels ("Adult Men >18y", "Boys
10-12y", "Pregnant woman (2nd Trimester)", ...) into the structured
(gender, age_min_years, age_max_years, life_stage) shape the platform
schema uses. This is a one-off structural parser for this specific
label vocabulary — not a general NLP solution — because ICMR-NIN
labels aren't machine-readable by construction; a source that already
provided structured columns wouldn't need this at all.

Every mapping here is definitional (what age range does "Boys
10-12y" mean), never a nutrient amount or threshold, so it doesn't
fall under "never hardcode scientific values" — the actual RDA/UL
numbers always come from the sheet cells, never from this module.
"""
import re
from dataclasses import dataclass

# Upper bound used for "no stated upper age" categories (e.g. "Adult
# Men >18y"). Not a scientific value — just a sentinel for "and older",
# consistent with how ReferenceRange/RDA/UL age_max_years is used
# elsewhere in the schema (an inclusive band, not a hard cutoff).
NO_UPPER_AGE_BOUND = 120


@dataclass(frozen=True)
class ParsedDemographic:
    gender: str  # male | female | any
    age_min_years: int
    age_max_years: int
    life_stage: str | None = None


def parse_icmr_demographic_label(primary_label: str, secondary_label: str | None = None) -> ParsedDemographic | None:
    """
    `primary_label` is the row's main category text (e.g. "Adult Men
    >18y", "Boys 10-12y", "Men", "Women"). `secondary_label` is an
    optional second column some sheets split out (e.g. UL sheet's
    "Category of Work" holding "Pregnant woman" / "Lactation 0-6m"
    for Women rows) — passed in when the demographic detail lives in
    a second column rather than the primary label itself.

    Returns None for labels this parser doesn't recognize, so the
    importer can report an explicit "couldn't parse demographic"
    failure rather than guessing.
    """
    label = primary_label.strip()
    sub = (secondary_label or "").strip()

    # Pregnancy / lactation (may appear in either column depending on sheet)
    for text in (label, sub):
        preg_match = re.search(r"Pregnant.*?(\d)(?:st|nd|rd|th)\s*Trimester", text, re.IGNORECASE)
        if preg_match:
            return ParsedDemographic("female", 18, 50, f"pregnancy_trimester_{preg_match.group(1)}")
        if re.search(r"^Pregnant", text, re.IGNORECASE):
            return ParsedDemographic("female", 18, 50, "pregnancy")
        lact_match = re.search(r"Lactation\s*(\d+)\s*-\s*(\d+)\s*m", text, re.IGNORECASE)
        if lact_match:
            return ParsedDemographic("female", 18, 50, f"lactation_{lact_match.group(1)}_{lact_match.group(2)}m")

    # Infants (months, approximated to a 0-1 year band; life_stage
    # disambiguates the two ICMR infant sub-categories). Checked
    # against each column individually and combined, since some
    # sheets split "Infants" and "0-6 m" across two columns.
    for text in (label, sub, f"{label} {sub}"):
        infant_match = re.search(r"Infants?\D*(\d+)\s*-\s*(\d+)\s*m", text, re.IGNORECASE)
        if infant_match:
            return ParsedDemographic("any", 0, 1, f"infant_{infant_match.group(1)}_{infant_match.group(2)}m")

    combined = f"{label} {sub}".strip()

    # Adult Men/Women with ">18y" or similar "no upper bound" marker
    adult_match = re.search(r"(Men|Women)\b.*?>\s*(\d+)\s*y", combined, re.IGNORECASE)
    if adult_match:
        gender = "male" if adult_match.group(1).lower() == "men" else "female"
        return ParsedDemographic(gender, int(adult_match.group(2)), NO_UPPER_AGE_BOUND)

    # Bare "Men" / "Women" (UL sheet's Age Group column, adult rows)
    if re.fullmatch(r"Men", label, re.IGNORECASE):
        return ParsedDemographic("male", 18, NO_UPPER_AGE_BOUND)
    if re.fullmatch(r"Women", label, re.IGNORECASE):
        return ParsedDemographic("female", 18, NO_UPPER_AGE_BOUND)

    # Boys/Girls/Children with an explicit "X-Yy" range
    range_match = re.search(r"(Boys|Girls|Children)\b.*?(\d+)\s*-\s*(\d+)\s*y", combined, re.IGNORECASE)
    if range_match:
        category = range_match.group(1).lower()
        gender = "male" if category == "boys" else "female" if category == "girls" else "any"
        return ParsedDemographic(gender, int(range_match.group(2)), int(range_match.group(3)))

    return None
