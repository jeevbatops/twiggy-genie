
import pytest

from app.services.cart_service import CartService
from app.core.database import SessionLocal
from app.models.user import User


@pytest.fixture
def service():

    cart_service = CartService()

    user_ids = ["user1", "user2"]

    with SessionLocal() as db:

        for user_id in user_ids:

            user = db.query(User).filter(
                User.id == user_id
            ).first()

            if user is None:

                user = User(
                    id=user_id,
                    diet="veg",
                    allergens=[],
                    city="Bengaluru",
                    address="Test Address",
                    default_budget=1500
                )

                db.add(user)

            else:

                user.diet = "veg"
                user.allergens = []
                user.default_budget = 1500

        db.commit()

    for user_id in user_ids:
        cart_service.clear_cart(user_id)

    yield cart_service

    for user_id in user_ids:
        cart_service.clear_cart(user_id)


def test_add_item(service):

    cart = service.add_item("user1", "D0001", 2)

    assert len(cart.items) == 1
    assert cart.items[0].dish_id == "D0001"
    assert cart.items[0].quantity == 2
    assert cart.total == 686


def test_add_same_item_again(service):

    service.add_item("user1", "D0001", 1)

    cart = service.add_item("user1", "D0001", 1)

    assert len(cart.items) == 1
    assert cart.items[0].quantity == 2
    assert cart.total == 686


def test_update_quantity(service):

    service.add_item("user1", "D0001", 2)

    cart = service.update_item(
        "user1", "D0001", 3
    )

    assert len(cart.items) == 1
    assert cart.items[0].quantity == 3
    assert cart.total == 1029


def test_adjust_quantity_by_delta(service):

    service.add_item("user1", "D0001", 1)

    cart = service.adjust_quantity(
        "user1", "D0001", 1
    )

    assert len(cart.items) == 1
    assert cart.items[0].quantity == 2
    assert cart.total == 686


def test_adjust_quantity_cannot_implicitly_remove_item(service):

    service.add_item("user1", "D0001", 1)

    with pytest.raises(ValueError, match="use remove_from_cart"):
        service.adjust_quantity(
            "user1", "D0001", -1
        )

    cart = service.get_cart("user1")

    assert len(cart.items) == 1
    assert cart.items[0].quantity == 1
    assert cart.total == 343


def test_remove_item(service):

    service.add_item("user1", "D0001", 2)

    cart = service.remove_item(
        "user1", "D0001"
    )

    assert len(cart.items) == 0
    assert cart.total == 0


def test_user_cart_isolation(service):

    service.add_item("user1", "D0001", 2)

    user1_cart = service.get_cart("user1")
    user2_cart = service.get_cart("user2")

    assert len(user1_cart.items) == 1
    assert len(user2_cart.items) == 0


def test_unknown_dish(service):

    with pytest.raises(ValueError, match="Dish not found"):
        service.add_item(
            "user1", "INVALID_DISH", 1
        )


def test_zero_quantity(service):

    with pytest.raises(ValueError, match="greater than zero"):
        service.add_item(
            "user1", "D0001", 0
        )


def test_budget_limit(service):

    with SessionLocal() as db:

        user = db.query(User).filter(
            User.id == "user1"
        ).first()

        user.default_budget = 500
        db.commit()

    with pytest.raises(ValueError, match="exceeds"):

        service.add_item(
            "user1", "D0001", 2
        )

    cart = service.get_cart("user1")

    assert len(cart.items) == 0


def test_allergen_restriction(service):

    with SessionLocal() as db:

        user = db.query(User).filter(
            User.id == "user1"
        ).first()

        user.allergens = ["peanut"]
        db.commit()

    with pytest.raises(ValueError, match="restricted allergens"):

        service.add_item(
            "user1", "D0010", 1
        )


def test_diet_restriction(service):

    with SessionLocal() as db:

        user = db.query(User).filter(
            User.id == "user1"
        ).first()

        user.diet = "veg"
        db.commit()

    nonveg_dish = next(
        dish.id
        for dish in service.dishes.values()
        if dish.veg_type == "nonveg"
    )

    with pytest.raises(ValueError, match="vegetarian preference"):

        service.add_item(
            "user1", nonveg_dish, 1
        )
