
import json
from pathlib import Path

from app.models.restaurant import Restaurant
from app.models.dish import Dish
from app.models.intent import Intent


DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def load_data(filename):
    with open(DATA_DIR / filename, encoding="utf-8") as file:
        return json.load(file)


def test_all_restaurants():
    records = load_data("restaurants.json")
    validated = [Restaurant.model_validate(record) for record in records]
    assert len(validated) == 120


def test_all_dishes():
    records = load_data("dishes.json")
    validated = [Dish.model_validate(record) for record in records]
    assert len(validated) == 3000


def test_all_intents():
    records = load_data("intents.json")
    validated = [Intent.model_validate(record) for record in records]
    assert len(validated) == 40
