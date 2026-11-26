from app.domain.repositories.food_category_repository import FoodCategoryRepository
from app.domain.repositories.food_repository import FoodRepository
from app.domain.repositories.nutrient_repository import FoodNutrientRepository, NutrientRepository
from app.infrastructure.db.models.food import Food, FoodCategory
from app.infrastructure.db.models.nutrient import FoodNutrient, Nutrient, ServingSize
from app.infrastructure.ingestion.base import CanonicalFoodRecord, Loader


class RepositoryBackedLoader(Loader):
    """
    The one Loader implementation every dataset importer shares.
    Because it only depends on repository interfaces, swapping the
    target database (or pointing it at a test double) requires no
    changes here — only a different repository binding.
    """

    def __init__(
        self,
        food_repo: FoodRepository,
        nutrient_repo: NutrientRepository,
        food_nutrient_repo: FoodNutrientRepository,
        food_category_repo: FoodCategoryRepository | None = None,
    ) -> None:
        self._food_repo = food_repo
        self._nutrient_repo = nutrient_repo
        self._food_nutrient_repo = food_nutrient_repo
        self._food_category_repo = food_category_repo

    def load(self, records: list[CanonicalFoodRecord]) -> None:
        for record in records:
            self._load_one(record)

    def _load_one(self, record: CanonicalFoodRecord) -> None:
        category_id = None
        if record.category_name and self._food_category_repo is not None:
            category_id = self._food_category_repo.get_or_create(record.category_name).id

        food = self._food_repo.get_by_source_ref(record.source, record.source_ref_id)
        if food is None:
            food = Food(
                name=record.name,
                description=record.description,
                source=record.source,
                source_ref_id=record.source_ref_id,
                category_id=category_id,
            )
            food = self._food_repo.add(food)
        else:
            food.name = record.name
            food.description = record.description
            if category_id is not None:
                food.category_id = category_id
            food = self._food_repo.update(food)

        for serving in record.serving_sizes:
            food.serving_sizes.append(
                ServingSize(
                    food_id=food.id,
                    description=serving.description,
                    # USDA portion descriptions are household measures
                    # (e.g. "1 cup chopped") rather than raw metric
                    # amounts or item counts.
                    unit_type="household_measure",
                    gram_weight=serving.gram_weight,
                    source=record.source,
                )
            )

        for nutrient_amount in record.nutrients:
            nutrient = self._nutrient_repo.get_by_name(nutrient_amount.nutrient_name)
            if nutrient is None:
                # Unknown nutrient labels should be resolved via a
                # curated alias map during transform; encountering one
                # here means the transformer's mapping is incomplete
                # for this dataset and needs to register it explicitly
                # (never silently guessed).
                continue

            self._food_nutrient_repo.upsert(
                FoodNutrient(
                    food_id=food.id,
                    nutrient_id=nutrient.id,
                    amount_per_100g=nutrient_amount.amount_per_100g,
                    source=record.source,
                )
            )
