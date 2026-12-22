
from app.schemas.cart import Cart, CartItem
from app.services.data_loader import load_all_data
from app.core.database import SessionLocal
from app.models.commerce_db import CartRecord


class CartService:
    def __init__(self):
        data = load_all_data()

        self.dishes = {dish.id: dish for dish in data["dishes"]}
        self.restaurants = {
            restaurant.id: restaurant
            for restaurant in data["restaurants"]
        }

    def _get_or_create_cart(self, db, user_id: str):
        record = db.query(CartRecord).filter(
            CartRecord.user_id == user_id
        ).first()

        if record is None:
            record = CartRecord(
                user_id=user_id,
                restaurant_id=None,
                items=[],
                subtotal=0,
                total=0,
            )
            db.add(record)
            db.commit()
            db.refresh(record)

        return record

    def _to_cart(self, record) -> Cart:
        return Cart(
            restaurant_id=record.restaurant_id,
            items=[
                CartItem(**item)
                for item in (record.items or [])
            ],
            subtotal=record.subtotal,
            total=record.total,
        )

    def _save_cart(self, db, record, cart: Cart):
        record.restaurant_id = cart.restaurant_id
        record.items = [
            item.model_dump()
            for item in cart.items
        ]
        record.subtotal = cart.subtotal
        record.total = cart.total

        db.commit()
        db.refresh(record)

    def get_cart(self, user_id: str) -> Cart:
        with SessionLocal() as db:
            record = self._get_or_create_cart(db, user_id)
            return self._to_cart(record)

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

        with SessionLocal() as db:
            record = self._get_or_create_cart(db, user_id)
            cart = self._to_cart(record)

            if cart.restaurant_id and cart.restaurant_id != dish.restaurant_id:
                raise ValueError(
                    "Cannot add dishes from different restaurants"
                )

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
            self._save_cart(db, record, cart)
            return cart

    def update_item(
        self, user_id: str, dish_id: str, quantity: int
    ) -> Cart:
        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero")

        with SessionLocal() as db:
            record = self._get_or_create_cart(db, user_id)
            cart = self._to_cart(record)

            item = next(
                (item for item in cart.items if item.dish_id == dish_id),
                None
            )

            if item is None:
                raise ValueError("Dish not found in cart")

            item.quantity = quantity
            item.line_total = item.unit_price * quantity

            self._calculate_totals(cart)
            self._save_cart(db, record, cart)
            return cart

    def remove_item(self, user_id: str, dish_id: str) -> Cart:
        with SessionLocal() as db:
            record = self._get_or_create_cart(db, user_id)
            cart = self._to_cart(record)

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
            self._save_cart(db, record, cart)
            return cart

    def _calculate_totals(self, cart: Cart):
        cart.subtotal = sum(
            item.line_total for item in cart.items
        )
        cart.total = cart.subtotal

    
    def clear_cart(self, user_id: str) -> None:
        with SessionLocal() as db:
            record = self._get_or_create_cart(db, user_id)

            record.items = []
            record.restaurant_id = None
            record.subtotal = 0
            record.total = 0

            db.commit()



cart_service = CartService()
