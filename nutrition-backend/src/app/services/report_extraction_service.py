"""Upload -> candidate biomarker rows. SAVES NOTHING.

The caller shows these rows to the person to review and correct; only then does the existing
POST /blood-reports persist them. Review is not optional UX: OCR and layout parsing can misread
a decimal point or a unit, and a wrong number must never be saved silently in a health app.
"""
from pydantic import BaseModel

from app.domain.repositories.reference_data_repository import BiomarkerRepository
from app.infrastructure.ingestion.report_extraction.aliases import match_biomarker, normalise_unit
from app.infrastructure.ingestion.report_extraction.parser import parse_report_text
from app.infrastructure.ingestion.report_extraction.text_extractor import extract_text


class ExtractedEntryDTO(BaseModel):
    raw_biomarker_name: str            # as printed on the report
    suggested_biomarker: str | None    # canonical catalog name, if recognised
    value: float
    unit: str | None
    expected_unit: str | None = None   # the catalog's unit for the suggested biomarker
    unit_mismatch: bool = False
    reference_text: str | None = None  # the report's own range, shown for context only
    qualifier: str | None = None       # '<' or '>' if the report printed e.g. '<5'
    source_line: str


class ReportExtractionResultDTO(BaseModel):
    method: str
    pages: int
    entries: list[ExtractedEntryDTO]
    recognised_count: int
    notes: list[str]


class ReportExtractionService:
    def __init__(self, biomarker_repo: BiomarkerRepository) -> None:
        self._biomarker_repo = biomarker_repo

    def extract(self, content: bytes, filename: str) -> ReportExtractionResultDTO:
        extracted = extract_text(content, filename)
        catalog = {b.name: b for b in self._biomarker_repo.list_all()}
        names = list(catalog)

        entries: list[ExtractedEntryDTO] = []
        for row in parse_report_text(extracted.text):
            suggested = match_biomarker(row.name, names)
            unit = normalise_unit(row.unit)
            expected = catalog[suggested].unit if suggested else None
            mismatch = bool(suggested and unit and expected and unit.lower() != expected.lower())
            entries.append(
                ExtractedEntryDTO(
                    raw_biomarker_name=row.name, suggested_biomarker=suggested, value=row.value, unit=unit,
                    expected_unit=expected, unit_mismatch=mismatch, reference_text=row.reference,
                    qualifier=row.qualifier, source_line=row.source_line,
                )
            )
        entries.sort(key=lambda e: (e.suggested_biomarker is None,))   # recognised first, report order kept
        recognised = sum(1 for e in entries if e.suggested_biomarker)

        notes = []
        if extracted.method.startswith("ocr"):
            notes.append("Read with OCR — please check every number against your report before saving.")
        if not entries:
            notes.append("No test results were recognised. You can still type the values in manually.")
        elif not recognised:
            notes.append(f"None of the {len(entries)} lines matched the {len(names)} biomarker(s) in the catalog yet.")
        if any(e.unit_mismatch for e in entries):
            notes.append("Some units differ from the catalog's unit — check them before saving.")
        return ReportExtractionResultDTO(
            method=extracted.method, pages=extracted.pages, entries=entries, recognised_count=recognised, notes=notes
        )
