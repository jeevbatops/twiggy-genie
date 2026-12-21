
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_vegetarian_filter():
    response = client.get(
        "/api/restaurants/R001/menu?veg_type=veg"
    )
    assert response.status_code == 200

    for dish in response.json()["menu"]:
        assert dish["veg_type"] == "veg"


def test_price_filter():
    response = client.get(
        "/api/restaurants/R001/menu?max_price=300"
    )
    assert response.status_code == 200

    for dish in response.json()["menu"]:
        assert dish["price"] <= 300


def test_jain_filter():
    response = client.get(
        "/api/restaurants/R001/menu?jain_friendly=true"
    )
    assert response.status_code == 200

    for dish in response.json()["menu"]:
        assert dish["jain_friendly"] is True


def test_combined_filters():
    response = client.get(
        "/api/restaurants/R001/menu?veg_type=veg&max_price=300"
    )
    assert response.status_code == 200

    for dish in response.json()["menu"]:
        assert dish["veg_type"] == "veg"
        assert dish["price"] <= 300
