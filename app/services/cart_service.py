
from app.schemas.cart import Cart, CartItem
from app.services.data_loader import load_all_data
from app.core.database import SessionLocal
from app.models.commerce_db import CartRecord
from app.models.user import User


class CartService:

    def __init__(self):
        data = load_all_data()

        self.dishes = {
            dish.id: dish for dish in data["dishes"]
        }

        self.restaurants = {
            restaurant.id: restaurant
            for restaurant in data["restaurants"]
        }

    # -------------------------------------------------
    # HELPERS
    # -------------------------------------------------

    @staticmethod
    def normalize_allergen(value: str) -> str:
        value = str(value).strip().lower()

        aliases = {
            "peanuts": "peanut",
            "eggs": "egg",
            "dairies": "dairy",
            "tree nuts": "tree_nut",
        }

        return aliases.get(value, value)

    def _get_user(self, db, user_id):
        user = db.query(User).filter(
            User.id == user_id
        ).first()

        if user is None:
            raise ValueError("User not found")

        return user

    def _get_or_create_cart(self, db, user_id):
        record = db.query(CartRecord).filter(
            CartRecord.user_id == user_id
        ).with_for_update().first()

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

    # -------------------------------------------------
    # VALIDATION
    # -------------------------------------------------

    def _validate_dish_for_user(self, dish, user):

        diet = (user.diet or "").lower()
        veg_type = (dish.veg_type or "").lower()

        if diet in ("veg", "jain") and veg_type != "veg":
            raise ValueError(
                "Dish violates your vegetarian preference"
            )

        if diet == "jain":
            if not dish.jain_friendly:
                raise ValueError(
                    "Dish is not suitable for a Jain diet"
                )

        if diet == "eggetarian" and veg_type == "nonveg":
            raise ValueError(
                "Dish violates your eggetarian preference"
            )

        restricted = {
            self.normalize_allergen(a)
            for a in (user.allergens or [])
        }

        dish_allergens = {
            self.normalize_allergen(a)
            for a in (dish.allergens or [])
        }

        conflicts = restricted.intersection(dish_allergens)

        if conflicts:
            raise ValueError(
                "Dish contains restricted allergens: "
                + ", ".join(sorted(conflicts))
            )

    def _validate_restaurant(self, dish):

        restaurant = self.restaurants.get(dish.restaurant_id)

        if restaurant is None:
            raise ValueError("Restaurant not found")

        if not restaurant.is_open:
            raise ValueError("Restaurant is currently closed")

    def _validate_cart(self, cart, user):

        for item in cart.items:

            dish = self.dishes.get(item.dish_id)

            if dish is None:
                raise ValueError(
                    f"Dish not found: {item.dish_id}"
                )

            if dish.restaurant_id != cart.restaurant_id:
                raise ValueError(
                    "Cart contains an invalid restaurant item"
                )

            self._validate_dish_for_user(dish, user)
            self._validate_restaurant(dish)

            if item.quantity <= 0:
                raise ValueError("Invalid cart quantity")

    def _validate_budget(self, cart, user):

        if cart.total > user.default_budget:
            raise ValueError(
                f"Cart total ₹{cart.total} exceeds "
                f"your budget of ₹{user.default_budget}"
            )

    # -------------------------------------------------
    # CART SERIALIZATION AND TOTALS
    # -------------------------------------------------

    def _calculate_totals(self, cart):

        cart.subtotal = sum(
            item.unit_price * item.quantity
            for item in cart.items
        )

        cart.total = cart.subtotal

    def _to_cart(self, record):

        return Cart(
            restaurant_id=record.restaurant_id,
            items=[
                CartItem(**item)
                for item in (record.items or [])
            ],
            subtotal=record.subtotal,
            total=record.total,
        )

    def _save_cart(self, db, record, cart):

        record.restaurant_id = cart.restaurant_id

        record.items = [
            item.model_dump()
            for item in cart.items
        ]

        record.subtotal = cart.subtotal
        record.total = cart.total

        db.commit()
        db.refresh(record)

    # -------------------------------------------------
    # READ CART
    # -------------------------------------------------

    def get_cart(self, user_id):

        with SessionLocal() as db:

            record = self._get_or_create_cart(
                db, user_id
            )

            return self._to_cart(record)

    # -------------------------------------------------
    # ADD ITEM
    # -------------------------------------------------

    def add_item(self, user_id, dish_id, quantity=1):

        if quantity <= 0:
            raise ValueError(
                "Quantity must be greater than zero"
            )

        dish = self.dishes.get(dish_id)

        if dish is None:
            raise ValueError("Dish not found")

        self._validate_restaurant(dish)

        with SessionLocal() as db:

            user = self._get_user(db, user_id)

            self._validate_dish_for_user(dish, user)

            record = self._get_or_create_cart(
                db, user_id
            )

            cart = self._to_cart(record)

            if (
                cart.restaurant_id
                and cart.restaurant_id != dish.restaurant_id
            ):
                raise ValueError(
                    "Cannot add dishes from different restaurants"
                )

            cart.restaurant_id = dish.restaurant_id

            existing_item = next(
                (
                    item for item in cart.items
                    if item.dish_id == dish_id
                ),
                None,
            )

            if existing_item:

                existing_item.quantity += quantity

                existing_item.line_total = (
                    existing_item.unit_price
                    * existing_item.quantity
                )

            else:

                cart.items.append(
                    CartItem(
                        dish_id=dish.id,
                        restaurant_id=dish.restaurant_id,
                        dish_name=dish.name,
                        unit_price=dish.price,
                        quantity=quantity,
                        line_total=dish.price * quantity,
                    )
                )

            self._calculate_totals(cart)
            self._validate_cart(cart, user)
            self._validate_budget(cart, user)

            self._save_cart(db, record, cart)

            return cart

    # -------------------------------------------------
    # SET ITEM QUANTITY
    # -------------------------------------------------

    def update_item(self, user_id, dish_id, quantity):

        if quantity <= 0:
            raise ValueError(
                "Quantity must be greater than zero"
            )

        with SessionLocal() as db:

            user = self._get_user(db, user_id)

            record = self._get_or_create_cart(
                db, user_id
            )

            cart = self._to_cart(record)

            item = next(
                (
                    item for item in cart.items
                    if item.dish_id == dish_id
                ),
                None,
            )

            if item is None:
                raise ValueError(
                    "Dish not found in cart"
                )

            item.quantity = quantity

            item.line_total = (
                item.unit_price * quantity
            )

            self._calculate_totals(cart)
            self._validate_cart(cart, user)
            self._validate_budget(cart, user)

            self._save_cart(db, record, cart)

            return cart

    # -------------------------------------------------
    # REMOVE ITEM
    # -------------------------------------------------

    def remove_item(self, user_id, dish_id):

        with SessionLocal() as db:

            record = self._get_or_create_cart(
                db, user_id
            )

            cart = self._to_cart(record)

            item = next(
                (
                    item for item in cart.items
                    if item.dish_id == dish_id
                ),
                None,
            )

            if item is None:
                raise ValueError(
                    "Dish not found in cart"
                )

            cart.items.remove(item)

            if not cart.items:
                cart.restaurant_id = None

            self._calculate_totals(cart)

            self._save_cart(db, record, cart)

            return cart

    # -------------------------------------------------
    # CLEAR CART
    # -------------------------------------------------

    def clear_cart(self, user_id):

        with SessionLocal() as db:

            record = self._get_or_create_cart(
                db, user_id
            )

            record.items = []
            record.restaurant_id = None
            record.subtotal = 0
            record.total = 0

            db.commit()


cart_service = CartService()
