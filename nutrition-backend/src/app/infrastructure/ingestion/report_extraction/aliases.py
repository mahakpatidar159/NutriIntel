"""Names and units as they appear on Indian/international lab reports.

Only IDENTITY mappings live here (which printed name means which catalog
biomarker, which printed unit spelling means which canonical unit). No
clinical thresholds and no reference ranges: classification always uses the
ranges stored in the database.

The catalog currently holds 3 biomarkers; extending it means adding the
biomarker to the catalog (with CITED reference ranges) and its printed
aliases here.
"""
import re

# canonical catalog name -> spellings seen on reports (compared after normalise_name)
BIOMARKER_ALIASES: dict[str, tuple[str, ...]] = {
    "Hemoglobin": ("hemoglobin", "haemoglobin", "hb", "hgb", "hemoglobin hb", "haemoglobin hb"),
    "Ferritin": ("ferritin", "serum ferritin", "s ferritin", "ferritin serum"),
    "Vitamin D": (
        "vitamin d", "vit d", "vitamin d3", "25 oh vitamin d", "25 hydroxy vitamin d", "25 hydroxyvitamin d",
        "25 oh vitamin d total", "vitamin d 25 hydroxy", "vitamin d 25 oh", "25 oh d", "25 oh d3",
    ),
}

_UNIT_CANONICAL = {
    "g/dl": "g/dL", "gm/dl": "g/dL", "gms/dl": "g/dL", "g%": "g/dL", "gm%": "g/dL",
    "ng/ml": "ng/mL", "ng/dl": "ng/dL", "ug/l": "µg/L", "µg/l": "µg/L", "μg/l": "µg/L", "mcg/l": "µg/L",
    "ug/dl": "µg/dL", "µg/dl": "µg/dL", "μg/dl": "µg/dL", "mcg/dl": "µg/dL",
    "pg/ml": "pg/mL", "mg/dl": "mg/dL", "mg/l": "mg/L", "mmol/l": "mmol/L", "iu/l": "IU/L", "u/l": "U/L",
    "miu/l": "mIU/L", "uiu/ml": "µIU/mL", "µiu/ml": "µIU/mL", "μiu/ml": "µIU/mL", "fl": "fL", "pg": "pg", "%": "%",
    "/cumm": "/cumm", "cells/cumm": "/cumm", "10^3/ul": "10³/µL", "10^3/µl": "10³/µL", "thou/ul": "10³/µL",
    "lakhs/cumm": "lakhs/cumm", "million/cumm": "million/cumm",
}


def normalise_name(raw: str) -> str:
    """lowercase, drop (parenthetical) text, keep letters/digits, collapse spaces."""
    text = re.sub(r"\([^)]*\)", " ", raw.lower())
    text = re.sub(r"[^a-z0-9µ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalise_unit(raw: str | None) -> str | None:
    if not raw:
        return None
    key = raw.strip().lower().replace(" ", "")
    return _UNIT_CANONICAL.get(key, raw.strip())


def match_biomarker(printed_name: str, catalog_names: list[str]) -> str | None:
    """Canonical catalog name for a printed name, or None.

    Order: exact alias, exact catalog name, then a whole-phrase alias contained in the
    printed name (e.g. '25-OH Vitamin D, Total' contains '25 oh vitamin d'). Only names that
    actually exist in `catalog_names` are returned, so an alias for a biomarker not loaded
    in the database never produces a suggestion."""
    norm = normalise_name(printed_name)
    if not norm:
        return None
    available = {n for n in catalog_names}
    lookup: dict[str, str] = {}
    for canonical, aliases in BIOMARKER_ALIASES.items():
        if canonical in available:
            for a in aliases:
                lookup[a] = canonical
    for n in catalog_names:
        lookup.setdefault(normalise_name(n), n)
    if norm in lookup:
        return lookup[norm]
    padded = f" {norm} "
    for alias in sorted(lookup, key=len, reverse=True):
        if len(alias) >= 4 and f" {alias} " in padded:
            return lookup[alias]
    return None
