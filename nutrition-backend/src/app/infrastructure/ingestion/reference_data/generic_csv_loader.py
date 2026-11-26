"""
Generic row-level reading + validation, shared across all 10
knowledge-base datasets. One reader instead of ten bespoke ones
because every dataset's ETL "Extract" stage is identical in shape:
open a file, turn each row into a plain dict, validate it against its
Pydantic schema, and hand back (valid_rows, row_errors) — only the
"Transform" (name->UUID resolution) and "Load" (which repository)
steps differ per dataset, and those live in importers.py.

Supports both CSV and Excel (.xlsx) as first-class sources — real
knowledge-base datasets (e.g. ICMR-NIN, IFCT exports) commonly arrive
as Excel workbooks, so exporting to CSV first is no longer required.
Both entry points funnel through the same `_validate_rows` core so
validation behavior (error format, None-normalization) is identical
regardless of source format.
"""
import csv
from pathlib import Path
from typing import Any, TypeVar

import openpyxl
from pydantic import BaseModel, ValidationError

RowSchemaT = TypeVar("RowSchemaT", bound=BaseModel)


class RowValidationError:
    def __init__(self, row_number: int, errors: str) -> None:
        self.row_number = row_number
        self.errors = errors

    def __str__(self) -> str:
        return f"row {self.row_number}: {self.errors}"


class ReferenceDataCsvReader:
    """Reads a CSV file and validates each row against the given
    Pydantic schema."""

    def read_and_validate(
        self,
        file_path: str,
        row_schema: type[RowSchemaT],
        column_mapping: dict[str, str] | None = None,
    ) -> tuple[list[RowSchemaT], list[RowValidationError]]:
        path = Path(file_path)
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            raw_rows = list(reader)
        return _validate_rows(raw_rows, row_schema, column_mapping)


class ReferenceDataExcelReader:
    """
    Reads one sheet of an Excel workbook and validates each row
    against the given Pydantic schema. Expects the first non-empty
    row of the sheet to be the header row (column names matching the
    schema's field names) — the same contract as the CSV reader's
    header row, just inside a worksheet instead of a standalone file.

    Deliberately does not attempt to parse multi-header, merged-cell,
    or "wide" (one-row-per-group, one-column-per-nutrient) workbook
    layouts — several source workbooks use that shape (e.g. ICMR-NIN
    RDA/UL tables). Those need a dedicated wide-to-long transform
    upstream of this reader (see icmr_transform.py) rather than a
    generic flag here, since the reshaping logic is source-specific,
    not a generic CSV/Excel concern.
    """

    def read_and_validate(
        self,
        file_path: str,
        sheet_name: str,
        row_schema: type[RowSchemaT],
        header_row: int = 1,
        column_mapping: dict[str, str] | None = None,
    ) -> tuple[list[RowSchemaT], list[RowValidationError]]:
        workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        if sheet_name not in workbook.sheetnames:
            raise ValueError(f"sheet '{sheet_name}' not found; available: {workbook.sheetnames}")
        worksheet = workbook[sheet_name]

        rows_iter = worksheet.iter_rows(values_only=True)
        for _ in range(header_row - 1):
            next(rows_iter, None)
        header = next(rows_iter, None)
        if header is None:
            return [], []
        columns = [str(c).strip() if c is not None else "" for c in header]

        raw_rows: list[dict[str, Any]] = []
        for values in rows_iter:
            if values is None or all(v is None for v in values):
                continue  # skip fully blank rows (common at sheet end)
            raw_rows.append(dict(zip(columns, values)))

        return _validate_rows(raw_rows, row_schema, column_mapping)


def _validate_rows(
    raw_rows: list[dict[str, Any]],
    row_schema: type[RowSchemaT],
    column_mapping: dict[str, str] | None = None,
) -> tuple[list[RowSchemaT], list[RowValidationError]]:
    """
    `column_mapping` translates a source file's actual header text
    (e.g. "Nutrient Name") to the schema's field name (e.g.
    "nutrient_name") before validation. Real-world sources rarely use
    the schema's exact snake_case names, and header text varies too
    much between sources (spacing, casing, parenthetical notes) for
    automatic normalization to be reliable — each importer supplies
    the mapping appropriate to the file it reads.
    """
    mapping = column_mapping or {}
    valid_rows: list[RowSchemaT] = []
    errors: list[RowValidationError] = []

    for row_number, raw_row in enumerate(raw_rows, start=2):  # header is row 1
        cleaned = {
            mapping.get(k, k): (v.strip() if isinstance(v, str) else v)
            for k, v in raw_row.items()
            if k  # drop unnamed/blank columns
        }
        cleaned = {k: (None if v == "" else v) for k, v in cleaned.items()}
        try:
            valid_rows.append(row_schema.model_validate(cleaned))
        except ValidationError as exc:
            errors.append(RowValidationError(row_number, _format_errors(exc)))

    return valid_rows, errors


def _format_errors(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors():
        field = ".".join(str(loc) for loc in err["loc"])
        parts.append(f"{field}: {err['msg']}")
    return "; ".join(parts)
