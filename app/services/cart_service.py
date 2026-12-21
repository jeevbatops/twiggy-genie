
from app.schemas.cart import Cart, CartItem
from app.services.data_loader import load_all_data


class CartService:
    def __init__(self):
        data = load_all_data()

        self.dishes = {dish.id: dish for dish in data["dishes"]}
        self.restaurants = {
            restaurant.id: restaurant
            for restaurant in data["restaurants"]
        }

        # Temporary in-memory storage, isolated by user ID.
        self.carts: dict[str, Cart] = {}

    def get_cart(self, user_id: str) -> Cart:
        if user_id not in self.carts:
            self.carts[user_id] = Cart()

        return self.carts[user_id]

    def add_item(
        self, user_id: str, dish_id: str, quantity: int
    ) -> Cart:
        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero")

        dish = self.dishes.get(dish_id)

        if dish is None:
            raise ValueError("Dish not found")

        restaurant = self.restaurants.get(dish.restaurant_id)

        if restaurant is None:
            raise ValueError("Restaurant not found")

        if not restaurant.is_open:
            raise ValueError("Restaurant is currently closed")

        cart = self.get_cart(user_id)

        if cart.restaurant_id and cart.restaurant_id != dish.restaurant_id:
            raise ValueError("Cannot add dishes from different restaurants")

        cart.restaurant_id = dish.restaurant_id

        existing_item = next(
            (item for item in cart.items if item.dish_id == dish_id),
            None
        )

        if existing_item:
            existing_item.quantity += quantity
            existing_item.line_total = (
                existing_item.unit_price * existing_item.quantity
            )
        else:
            cart.items.append(
                CartItem(
                    dish_id=dish.id,
                    restaurant_id=dish.restaurant_id,
                    dish_name=dish.name,
                    unit_price=dish.price,
                    quantity=quantity,
                    line_total=dish.price * quantity
                )
            )

        self._calculate_totals(cart)
        return cart

    def update_item(
        self, user_id: str, dish_id: str, quantity: int
    ) -> Cart:
        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero")

        cart = self.get_cart(user_id)

        item = next(
            (item for item in cart.items if item.dish_id == dish_id),
            None
        )

        if item is None:
            raise ValueError("Dish not found in cart")

        item.quantity = quantity
        item.line_total = item.unit_price * quantity

        self._calculate_totals(cart)
        return cart

    def remove_item(self, user_id: str, dish_id: str) -> Cart:
        cart = self.get_cart(user_id)

        item = next(
            (item for item in cart.items if item.dish_id == dish_id),
            None
        )

        if item is None:
            raise ValueError("Dish not found in cart")

        cart.items.remove(item)

        if not cart.items:
            cart.restaurant_id = None

        self._calculate_totals(cart)
        return cart

    def _calculate_totals(self, cart: Cart):
        cart.subtotal = sum(
            item.line_total for item in cart.items
        )
        cart.total = cart.subtotal


cart_service = CartService()
