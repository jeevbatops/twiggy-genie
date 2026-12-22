
import pytest
import uuid

from app.services.cart_service import CartService
from app.core.database import SessionLocal
from app.models.user import User
from app.models.commerce_db import CartRecord


@pytest.fixture
def service():
    service = CartService()

    user_ids = ["user1", "user2"]

    with SessionLocal() as db:
        for user_id in user_ids:
            existing = db.query(User).filter(
                User.id == user_id
            ).first()

            if not existing:
                db.add(
                    User(
                        id=user_id,
                        diet="veg",
                        allergens=[],
                        city="Bengaluru",
                        address="Test Address",
                        default_budget=500,
                    )
                )

        db.commit()

    # Clean test carts before each test.
    with SessionLocal() as db:
        db.query(CartRecord).filter(
            CartRecord.user_id.in_(user_ids)
        ).delete(synchronize_session=False)
        db.commit()

    yield service

    # Clean up after each test.
    with SessionLocal() as db:
        db.query(CartRecord).filter(
            CartRecord.user_id.in_(user_ids)
        ).delete(synchronize_session=False)
        db.commit()


def test_add_item(service):
    cart = service.add_item("user1", "D0001", 2)

    assert len(cart.items) == 1
    assert cart.items[0].dish_id == "D0001"
    assert cart.items[0].quantity == 2
    assert cart.total == cart.items[0].unit_price * 2


def test_add_same_item_again(service):
    service.add_item("user1", "D0001", 2)
    cart = service.add_item("user1", "D0001", 1)

    assert cart.items[0].quantity == 3


def test_update_quantity(service):
    service.add_item("user1", "D0001", 2)
    cart = service.update_item("user1", "D0001", 5)

    assert cart.items[0].quantity == 5


def test_remove_item(service):
    service.add_item("user1", "D0001", 2)
    cart = service.remove_item("user1", "D0001")

    assert len(cart.items) == 0
    assert cart.total == 0
    assert cart.restaurant_id is None


def test_user_cart_isolation(service):
    service.add_item("user1", "D0001", 2)

    user2_cart = service.get_cart("user2")

    assert len(user2_cart.items) == 0


def test_unknown_dish(service):
    with pytest.raises(ValueError):
        service.add_item("user1", "INVALID", 1)


def test_zero_quantity(service):
    with pytest.raises(ValueError):
        service.add_item("user1", "D0001", 0)
