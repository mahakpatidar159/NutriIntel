"""
Indian Food Composition Table extractor for the wide-format Excel
layout: one row per food, one column per nutrient (per 100g edible
portion), e.g. columns Food Code / Food Name / Food Group / Energy /
Protein / Iron / Vitamin C / ...

This is structurally different from USDA's relational-CSV layout
(usda/extractor.py joins three files), so it gets its own extractor
rather than reusing that one — but both produce the same RawRecord
shape, so the shared Transformer/Loader/DatasetImporter contract from
infrastructure/ingestion/base.py still applies unchanged.
"""
from collections.abc import Iterator
from typing import Any

import openpyxl

from app.infrastructure.ingestion.base import Extractor, RawRecord

SOURCE_NAME = "ifct"

# Master Database sheet's first three columns are identifying fields;
# every column after them is a nutrient amount per 100g. Listing them
# explicitly (rather than "everything after column 3") makes the
# extractor fail loudly if the sheet layout changes instead of
# silently misreading a shifted column as a nutrient.
IDENTIFYING_COLUMNS = {"Food Code", "Food Name", "Food Group"}


class IfctExcelExtractor(Extractor):
    def __init__(self, sheet_name: str = "Master Database") -> None:
        self._sheet_name = sheet_name

    def extract(self, file_path: str) -> Iterator[RawRecord]:
        workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        if self._sheet_name not in workbook.sheetnames:
            raise ValueError(f"sheet '{self._sheet_name}' not found; available: {workbook.sheetnames}")
        worksheet = workbook[self._sheet_name]

        rows_iter = worksheet.iter_rows(values_only=True)
        header = next(rows_iter)
        columns = [str(c).strip() if c is not None else "" for c in header]
        nutrient_columns = [c for c in columns if c and c not in IDENTIFYING_COLUMNS]

        for values in rows_iter:
            if values is None or all(v is None for v in values):
                continue
            row = dict(zip(columns, values))
            food_code = row.get("Food Code")
            food_name = row.get("Food Name")
            if not food_code or not food_name:
                continue  # skip malformed/blank rows rather than guessing

            nutrients: list[dict[str, Any]] = []
            for nutrient_name in nutrient_columns:
                amount = row.get(nutrient_name)
                if amount is None or amount == "":
                    continue
                try:
                    amount_val = float(amount)
                except (TypeError, ValueError):
                    continue  # non-numeric cell — skip rather than fail the whole food row
                nutrients.append({"name": nutrient_name, "amount_per_100g": amount_val})

            yield RawRecord(
                source=SOURCE_NAME,
                source_ref_id=str(food_code),
                payload={
                    "food_name": str(food_name).strip(),
                    "food_group": row.get("Food Group"),
                    "nutrients": nutrients,
                },
            )
