
from app.services.data_loader import load_all_data


def test_load_all_data():
    data = load_all_data()

    assert len(data["restaurants"]) == 120
    assert len(data["dishes"]) == 3000
    assert len(data["intents"]) == 40

    print("All challenge datasets loaded successfully.")
