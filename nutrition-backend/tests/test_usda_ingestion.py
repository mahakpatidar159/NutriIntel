"""
Tests the USDA Extractor -> Transformer stage against a small
synthetic fixture shaped like the real USDA CSV export. No real
nutrition figures are asserted as "facts" here — this only verifies
the parsing/joining/alias-resolution mechanics work.
"""
import csv
from pathlib import Path

import pytest

from app.infrastructure.ingestion.usda.extractor import UsdaFoodDataCentralExtractor
from app.infrastructure.ingestion.usda.transformer import UsdaFoodDataCentralTransformer


@pytest.fixture
def usda_fixture_dir(tmp_path: Path) -> Path:
    (tmp_path / "food.csv").write_text(
        "fdc_id,description,food_category_id\n1001,Spinach raw,vegetables\n"
    )
    (tmp_path / "nutrient.csv").write_text(
        'id,name,unit_name\n303,"Iron, Fe",MG\n401,"Vitamin C, total ascorbic acid",MG\n'
    )
    (tmp_path / "food_nutrient.csv").write_text(
        "fdc_id,nutrient_id,amount\n1001,303,2.71\n1001,401,28.1\n"
    )
    (tmp_path / "food_portion.csv").write_text(
        "fdc_id,portion_description,gram_weight\n1001,1 cup chopped,30\n"
    )
    return tmp_path


def test_extract_and_transform(usda_fixture_dir):
    extractor = UsdaFoodDataCentralExtractor()
    transformer = UsdaFoodDataCentralTransformer()

    raw_records = list(extractor.extract(str(usda_fixture_dir)))
    assert len(raw_records) == 1
    assert raw_records[0].source == "usda_fdc"
    assert raw_records[0].source_ref_id == "1001"

    canonical = transformer.transform(raw_records[0])
    assert canonical.name == "Spinach raw"
    assert canonical.source_ref_id == "1001"

    nutrient_names = {n.nutrient_name for n in canonical.nutrients}
    # Alias map should have resolved USDA's raw labels to canonical names
    assert "Iron" in nutrient_names
    assert "Vitamin C" in nutrient_names
    assert "Iron, Fe" not in nutrient_names

    assert len(canonical.serving_sizes) == 1
    assert canonical.serving_sizes[0].gram_weight == 30.0
