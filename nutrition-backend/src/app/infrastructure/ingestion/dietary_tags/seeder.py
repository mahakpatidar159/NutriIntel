"""Applies the rules in rules.py to every food in the database.

Idempotent by construction: tags and food-tag links are only created when
missing (the table also has a unique (food_id, tag_id) constraint), so
re-running changes nothing — unlike the dataset importers, which duplicate
rows on a second run (HANDOFF issue #1).
"""
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.db.models.dietary_tag import DietaryTag, FoodDietaryTag
from app.infrastructure.db.models.food import Food, FoodCategory
from app.infrastructure.ingestion.dietary_tags.rules import ALL_TAG_VOCABULARY, derive_tags


@dataclass
class DietaryTagSeedSummary:
    foods_scanned: int = 0
    foods_tagged: int = 0
    tags_created: int = 0
    links_created: int = 0
    links_already_present: int = 0
    per_tag_counts: dict[str, int] = field(default_factory=dict)


class DietaryTagSeeder:
    def __init__(self, session: Session) -> None:
        self._session = session

    def run(self) -> DietaryTagSeedSummary:
        summary = DietaryTagSeedSummary()

        existing_tags = {(t.name, t.category): t for t in self._session.execute(select(DietaryTag)).scalars()}
        for name, category, description in ALL_TAG_VOCABULARY:
            if (name, category) not in existing_tags:
                tag = DietaryTag(name=name, category=category, description=description)
                self._session.add(tag)
                existing_tags[(name, category)] = tag
                summary.tags_created += 1
        self._session.flush()

        existing_links = set(self._session.execute(select(FoodDietaryTag.food_id, FoodDietaryTag.tag_id)).all())

        rows = self._session.execute(
            select(Food.id, Food.name, FoodCategory.name).outerjoin(FoodCategory, FoodCategory.id == Food.category_id)
        ).all()
        for food_id, food_name, category_name in rows:
            summary.foods_scanned += 1
            derived = derive_tags(food_name, category_name)
            if derived:
                summary.foods_tagged += 1
            for d in derived:
                tag = existing_tags[(d.name, d.category)]
                key = (food_id, tag.id)
                summary.per_tag_counts[f"{d.category}:{d.name}"] = summary.per_tag_counts.get(f"{d.category}:{d.name}", 0) + 1
                if key in existing_links:
                    summary.links_already_present += 1
                    continue
                self._session.add(FoodDietaryTag(food_id=food_id, tag_id=tag.id, presence="contains", note=d.reason[:300]))
                existing_links.add(key)
                summary.links_created += 1
        self._session.flush()
        return summary
