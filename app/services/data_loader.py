
import json
from pathlib import Path

from app.models.restaurant import Restaurant
from app.models.dish import Dish
from app.models.intent import Intent


DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def load_json(filename):
    file_path = DATA_DIR / filename

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def load_restaurants():
    records = load_json("restaurants.json")
    return [Restaurant.model_validate(record) for record in records]


def load_dishes():
    records = load_json("dishes.json")
    return [Dish.model_validate(record) for record in records]


def load_intents():
    records = load_json("intents.json")
    return [Intent.model_validate(record) for record in records]


def load_all_data():
    return {
        "restaurants": load_restaurants(),
        "dishes": load_dishes(),
        "intents": load_intents()
    }
