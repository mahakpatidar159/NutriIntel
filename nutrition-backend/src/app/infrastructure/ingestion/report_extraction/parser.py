"""Turns the text of a lab report into candidate (name, value, unit) rows.

Pure functions, no I/O. The parser is deliberately permissive — it proposes rows and the
person reviews them before anything is saved — but it skips the obvious non-results
(page numbers, dates, ids, phone numbers, headers).
"""
import re
from dataclasses import dataclass

_LINE = re.compile(
    r"""^\s*
    (?P<name>[A-Za-z0-9][A-Za-z0-9 \-\(\)\/,\.'’%+]*?)      # printed test name
    \s*[:\-]?\s+
    (?P<flag>[<>≤≥])?\s*(?P<value>\d{1,6}(?:[.,]\d{1,3})?)   # first number after the name
    \s*(?P<unit>(?:[A-Za-zµμ%][A-Za-z0-9µμ%\^\.\*³]*)(?:\s?/\s?[A-Za-z0-9µμ³\^]+)?|/[A-Za-z]+)?   # optional unit
    (?P<rest>.*)$""",
    re.X,
)
_REFERENCE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:[.,]\d+)?)")
_NOISE_WORDS = re.compile(
    r"\b(page|date|dob|age|years?|yrs|phone|mobile|contact|reg|registration|sample|collected|received|reported|"
    r"barcode|ref(?:erence)?\.?|doctor|dr\.?|patient|lab(?:oratory)?|address|pin|sid|uhid|invoice|bill|time|"
    r"report\s?id|accession|method|interval|result|test\s?name|normal|range|units?)\b",
    re.I,
)
_UNIT_LIKE = re.compile(r"(/|%|^(?:g|mg|ng|pg|iu|u|miu|mmol|fl|µg|μg|ug|mcg|gm|gms|lakhs|million)\b)", re.I)


# OCR often fuses a label and its number into one word: 'Serum Ferritin8.0 ng/mL'. Left alone, the
# parser would read the name as 'Serum Ferritin8.0 ng/mL' and take the NEXT number (the reference
# range) as the result — a silently wrong value. Split a lowercase letter from a number that is
# clearly a result: a decimal, or an integer followed by a unit that contains '/' or '%'.
# (Uppercase-letter + digit, as in 'Vitamin B12' or 'HbA1c', is deliberately left alone.)
_GLUED_DECIMAL = re.compile(r"(?<=[a-z])(?=\d{1,6}[.,]\d)")
_GLUED_INTEGER_WITH_UNIT = re.compile(r"(?<=[a-z])(?=\d{1,6}\s*[A-Za-zµμ]*[/%])")


def _unglue(line: str) -> str:
    return _GLUED_INTEGER_WITH_UNIT.sub(" ", _GLUED_DECIMAL.sub(" ", line))


@dataclass(frozen=True)
class ParsedLine:
    name: str
    value: float
    unit: str | None
    reference: str | None
    source_line: str
    qualifier: str | None = None   # '<' or '>' when the report printed e.g. '<5'


def parse_report_text(text: str) -> list[ParsedLine]:
    rows: list[ParsedLine] = []
    seen: set[tuple[str, float]] = set()
    for raw in text.splitlines():
        line = _unglue(re.sub(r"\s+", " ", raw).strip())
        if len(line) < 4 or len(line) > 160:
            continue
        m = _LINE.match(line)
        if not m:
            continue
        name = m.group("name").strip(" .:-,")
        letters = sum(c.isalpha() for c in name)
        if letters < 3 or _NOISE_WORDS.search(name):
            continue
        unit = (m.group("unit") or "").strip() or None
        if unit and not _UNIT_LIKE.search(unit):
            unit = None   # a stray word, not a unit
        try:
            value = float(m.group("value").replace(",", "."))
        except ValueError:
            continue
        ref = _REFERENCE.search(m.group("rest") or "")
        reference = f"{ref.group(1)} - {ref.group(2)}" if ref else None
        key = (name.lower(), value)
        if key in seen:
            continue
        seen.add(key)
        rows.append(ParsedLine(name=name, value=value, unit=unit, reference=reference, source_line=line, qualifier=m.group("flag")))
    return rows
