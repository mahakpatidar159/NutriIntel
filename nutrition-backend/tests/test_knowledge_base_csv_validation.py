"""
Tests the generic CSV reader + Pydantic row-schema validation layer
shared by all 10 knowledge-base dataset importers.
"""
from pathlib import Path

from app.infrastructure.ingestion.reference_data.generic_csv_loader import ReferenceDataCsvReader
from app.infrastructure.ingestion.reference_data.row_schemas import (
    BiomarkerNutrientMappingRow,
    DrugFoodInteractionRow,
    FoodAliasRow,
    FoodInteractionRow,
    ReferenceRangeRow,
)


def _write_csv(path: Path, content: str) -> str:
    path.write_text(content)
    return str(path)


def test_valid_reference_range_rows_parse(tmp_path):
    file_path = _write_csv(
        tmp_path / "ranges.csv",
        "biomarker_name,gender,age_min_years,age_max_years,low_threshold,high_threshold,"
        "severely_low_threshold,unit,source\n"
        "Ferritin,female,18,45,20,250,10,ng/mL,WHO\n"
        "Ferritin,male,18,99,30,300,15,ng/mL,WHO\n",
    )
    reader = ReferenceDataCsvReader()
    rows, errors = reader.read_and_validate(file_path, ReferenceRangeRow)
    assert len(rows) == 2
    assert len(errors) == 0
    assert rows[0].biomarker_name == "Ferritin"


def test_invalid_range_ordering_is_rejected(tmp_path):
    file_path = _write_csv(
        tmp_path / "ranges.csv",
        "biomarker_name,gender,age_min_years,age_max_years,low_threshold,high_threshold,"
        "severely_low_threshold,unit,source\n"
        "Ferritin,female,18,45,300,250,10,ng/mL,WHO\n",  # low > high
    )
    reader = ReferenceDataCsvReader()
    rows, errors = reader.read_and_validate(file_path, ReferenceRangeRow)
    assert len(rows) == 0
    assert len(errors) == 1
    assert "row 2" in str(errors[0])


def test_invalid_gender_enum_is_rejected(tmp_path):
    file_path = _write_csv(
        tmp_path / "ranges.csv",
        "biomarker_name,gender,age_min_years,age_max_years,low_threshold,high_threshold,"
        "severely_low_threshold,unit,source\n"
        "Ferritin,unspecified,18,45,20,250,10,ng/mL,WHO\n",
    )
    reader = ReferenceDataCsvReader()
    rows, errors = reader.read_and_validate(file_path, ReferenceRangeRow)
    assert len(rows) == 0
    assert "gender" in errors[0].errors


def test_biomarker_nutrient_mapping_strength_bounds(tmp_path):
    file_path = _write_csv(
        tmp_path / "mappings.csv",
        "biomarker_name,nutrient_name,direction,inference_strength,rationale,source\n"
        "Ferritin,Iron,low_indicates_deficiency,0.9,strong direct marker,WHO\n"
        "Albumin,Protein,low_indicates_deficiency,1.5,out of range,WHO\n",  # 1.5 > max 1.0
    )
    reader = ReferenceDataCsvReader()
    rows, errors = reader.read_and_validate(file_path, BiomarkerNutrientMappingRow)
    assert len(rows) == 1
    assert len(errors) == 1
    assert rows[0].nutrient_name == "Iron"


def test_food_interaction_requires_exactly_one_target(tmp_path):
    file_path = _write_csv(
        tmp_path / "interactions.csv",
        "food_name,interacting_food_name,interacting_substance_name,interaction_type,"
        "mechanism,effect_description,net_effect_percent,source\n"
        "Spinach,,Vitamin C,synergistic,absorption,improves iron uptake,30,study1\n"
        "Spinach,Kale,Vitamin C,synergistic,absorption,ambiguous - both set,30,study1\n",
    )
    reader = ReferenceDataCsvReader()
    rows, errors = reader.read_and_validate(file_path, FoodInteractionRow)
    assert len(rows) == 1
    assert len(errors) == 1
    assert "exactly one" in errors[0].errors


def test_drug_food_interaction_requires_exactly_one_target(tmp_path):
    file_path = _write_csv(
        tmp_path / "drug_interactions.csv",
        "drug_name,nutrient_name,food_name,food_category_name,severity,mechanism,"
        "effect_description,clinical_recommendation,source\n"
        "Warfarin,Vitamin K,,,serious,antagonizes anticoagulant effect,monitor INR,,FDA\n"
        "Statin,,,,,moderate,x,y,FDA\n",  # zero targets set
    )
    reader = ReferenceDataCsvReader()
    rows, errors = reader.read_and_validate(file_path, DrugFoodInteractionRow)
    assert len(rows) == 1
    assert len(errors) == 1


def test_food_alias_must_differ_from_canonical_name(tmp_path):
    file_path = _write_csv(
        tmp_path / "aliases.csv",
        "food_name,alias_name,alias_type,language_code,region_code,source\n"
        "Eggplant,Aubergine,regional_name,en,GB,manual\n"
        "Eggplant,Eggplant,synonym,en,US,manual\n",  # identical to canonical
    )
    reader = ReferenceDataCsvReader()
    rows, errors = reader.read_and_validate(file_path, FoodAliasRow)
    assert len(rows) == 1
    assert len(errors) == 1
    assert rows[0].alias_name == "Aubergine"
