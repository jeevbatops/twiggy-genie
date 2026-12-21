
import pytest
from app.services.cart_service import CartService


@pytest.fixture
def service():
    return CartService()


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
