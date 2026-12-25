from app.schemas.cart import Cart, CartItem
from app.services.data_loader import load_all_data
from app.core.database import SessionLocal
from app.models.commerce_db import CartRecord
from app.models.user import User


class CartService:
    """User-isolated cart operations with server-side validation."""

    def __init__(self):
        data = load_all_data()
        self.dishes = {dish.id: dish for dish in data["dishes"]}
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

    @staticmethod
    def _validate_quantity(quantity):
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise ValueError("Quantity must be a positive integer")
        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero")

    def _get_user(self, db, user_id):
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise ValueError("User not found")
        return user

    def _get_or_create_cart(self, db, user_id):
        record = (
            db.query(CartRecord)
            .filter(CartRecord.user_id == user_id)
            .with_for_update()
            .first()
        )

        if record is None:
            record = CartRecord(
                user_id=user_id,
                restaurant_id=None,
                items=[],
                subtotal=0,
                total=0,
            )
            db.add(record)
            db.flush()

        return record

    # -------------------------------------------------
    # VALIDATION
    # -------------------------------------------------

    def _validate_dish_for_user(self, dish, user):
        diet = (user.diet or "").strip().lower()
        veg_type = (dish.veg_type or "").strip().lower()

        if diet in ("veg", "jain") and veg_type != "veg":
            raise ValueError(
                "Dish violates your vegetarian preference"
            )

        if diet == "jain" and not dish.jain_friendly:
            raise ValueError("Dish is not suitable for a Jain diet")

        if diet == "eggetarian" and veg_type == "nonveg":
            raise ValueError(
                "Dish violates your eggetarian preference"
            )

        restricted = {
            self.normalize_allergen(value)
            for value in (user.allergens or [])
        }
        dish_allergens = {
            self.normalize_allergen(value)
            for value in (dish.allergens or [])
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

        return restaurant

    def _validate_cart(self, cart, user):
        if not cart.items:
            if cart.restaurant_id is not None:
                raise ValueError("Empty cart cannot have a restaurant")
            return

        if not cart.restaurant_id:
            raise ValueError("Cart restaurant is missing")

        for item in cart.items:
            self._validate_quantity(item.quantity)

            dish = self.dishes.get(item.dish_id)
            if dish is None:
                raise ValueError(f"Dish not found: {item.dish_id}")

            if dish.restaurant_id != cart.restaurant_id:
                raise ValueError(
                    "Cart contains items from different restaurants"
                )

            self._validate_dish_for_user(dish, user)
            self._validate_restaurant(dish)

    def _validate_budget(self, cart, user):
        if cart.total > user.default_budget:
            raise ValueError(
                f"Cart total ₹{cart.total} exceeds "
                f"your budget of ₹{user.default_budget}"
            )

    # -------------------------------------------------
    # SERIALIZATION AND TOTALS
    # -------------------------------------------------

    @staticmethod
    def _calculate_totals(cart):
        cart.subtotal = sum(
            item.unit_price * item.quantity
            for item in cart.items
        )
        cart.total = cart.subtotal

    @staticmethod
    def _to_cart(record):
        return Cart(
            restaurant_id=record.restaurant_id,
            items=[
                CartItem(**item)
                for item in (record.items or [])
            ],
            subtotal=record.subtotal,
            total=record.total,
        )

    @staticmethod
    def _save_cart(db, record, cart):
        record.restaurant_id = cart.restaurant_id
        record.items = [
            item.model_dump()
            for item in cart.items
        ]
        record.subtotal = cart.subtotal
        record.total = cart.total
        db.commit()
        db.refresh(record)

    def _build_cart_from_items(self, items, user):
        """
        Build and validate a replacement cart without modifying
        the persisted cart. Each item is {"dish_id": str, "quantity": int}.
        """
        if not isinstance(items, list) or not items:
            raise ValueError("A reorder must contain at least one item")

        normalized = {}
        restaurant_id = None

        for entry in items:
            if not isinstance(entry, dict):
                raise ValueError("Invalid cart item")

            dish_id = str(entry.get("dish_id", "")).strip()
            quantity = entry.get("quantity")

            self._validate_quantity(quantity)

            dish = self.dishes.get(dish_id)
            if dish is None:
                raise ValueError(f"Dish not found: {dish_id}")

            self._validate_dish_for_user(dish, user)
            self._validate_restaurant(dish)

            if restaurant_id is None:
                restaurant_id = dish.restaurant_id
            elif restaurant_id != dish.restaurant_id:
                raise ValueError(
                    "A cart can contain dishes from only one restaurant"
                )

            normalized[dish_id] = normalized.get(dish_id, 0) + quantity

        cart_items = []
        for dish_id, quantity in normalized.items():
            dish = self.dishes[dish_id]
            cart_items.append(
                CartItem(
                    dish_id=dish.id,
                    restaurant_id=dish.restaurant_id,
                    dish_name=dish.name,
                    unit_price=dish.price,
                    quantity=quantity,
                    line_total=dish.price * quantity,
                )
            )

        cart = Cart(
            restaurant_id=restaurant_id,
            items=cart_items,
            subtotal=0,
            total=0,
        )
        self._calculate_totals(cart)
        self._validate_cart(cart, user)
        self._validate_budget(cart, user)
        return cart

    # -------------------------------------------------
    # READ CART
    # -------------------------------------------------

    def get_cart(self, user_id):
        with SessionLocal() as db:
            self._get_user(db, user_id)
            record = self._get_or_create_cart(db, user_id)
            db.commit()
            return self._to_cart(record)

    # -------------------------------------------------
    # ADD ITEM — quantity is an increment
    # -------------------------------------------------

    def add_item(self, user_id, dish_id, quantity=1):
        self._validate_quantity(quantity)

        dish = self.dishes.get(dish_id)
        if dish is None:
            raise ValueError("Dish not found")

        self._validate_restaurant(dish)

        with SessionLocal() as db:
            user = self._get_user(db, user_id)
            self._validate_dish_for_user(dish, user)

            record = self._get_or_create_cart(db, user_id)
            cart = self._to_cart(record)

            if (
                cart.restaurant_id
                and cart.restaurant_id != dish.restaurant_id
            ):
                raise ValueError(
                    "Cannot add dishes from different restaurants"
                )

            cart.restaurant_id = dish.restaurant_id

            existing = next(
                (item for item in cart.items if item.dish_id == dish_id),
                None,
            )

            if existing:
                existing.quantity += quantity
                existing.line_total = (
                    existing.unit_price * existing.quantity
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
    # SET ITEM QUANTITY — absolute quantity
    # -------------------------------------------------

    def update_item(self, user_id, dish_id, quantity):
        self._validate_quantity(quantity)

        with SessionLocal() as db:
            user = self._get_user(db, user_id)
            record = self._get_or_create_cart(db, user_id)
            cart = self._to_cart(record)

            item = next(
                (item for item in cart.items if item.dish_id == dish_id),
                None,
            )
            if item is None:
                raise ValueError("Dish not found in cart")

            item.quantity = quantity
            item.line_total = item.unit_price * quantity

            self._calculate_totals(cart)
            self._validate_cart(cart, user)
            self._validate_budget(cart, user)
            self._save_cart(db, record, cart)
            return cart

    # -------------------------------------------------
    # ADJUST ITEM QUANTITY — relative delta
    # -------------------------------------------------

    def adjust_quantity(self, user_id, dish_id, delta):
        if isinstance(delta, bool) or not isinstance(delta, int) or delta == 0:
            raise ValueError("Quantity adjustment must be a non-zero integer")

        with SessionLocal() as db:
            user = self._get_user(db, user_id)
            record = self._get_or_create_cart(db, user_id)
            cart = self._to_cart(record)

            item = next(
                (item for item in cart.items if item.dish_id == dish_id),
                None,
            )
            if item is None:
                raise ValueError("Dish not found in cart")

            new_quantity = item.quantity + delta

            if new_quantity <= 0:
                raise ValueError(
                    "Quantity cannot be reduced below one; "
                    "use remove_from_cart to remove the dish"
                )

            item.quantity = new_quantity
            item.line_total = item.unit_price * new_quantity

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
            self._get_user(db, user_id)
            record = self._get_or_create_cart(db, user_id)
            cart = self._to_cart(record)

            item = next(
                (item for item in cart.items if item.dish_id == dish_id),
                None,
            )
            if item is None:
                raise ValueError("Dish not found in cart")

            cart.items.remove(item)

            if not cart.items:
                cart.restaurant_id = None

            self._calculate_totals(cart)
            self._save_cart(db, record, cart)
            return cart

    # -------------------------------------------------
    # ATOMIC CART REPLACEMENT — used by reorder
    # -------------------------------------------------

    def replace_cart(self, user_id, items):
        """
        Validate every replacement item before saving anything.
        An invalid reorder leaves the customer's existing cart intact.
        """
        with SessionLocal() as db:
            user = self._get_user(db, user_id)
            replacement = self._build_cart_from_items(items, user)
            record = self._get_or_create_cart(db, user_id)
            self._save_cart(db, record, replacement)
            return replacement

    # -------------------------------------------------
    # CLEAR CART
    # -------------------------------------------------

    def clear_cart(self, user_id):
        with SessionLocal() as db:
            self._get_user(db, user_id)
            record = self._get_or_create_cart(db, user_id)

            record.items = []
            record.restaurant_id = None
            record.subtotal = 0
            record.total = 0

            db.commit()
            db.refresh(record)
            return self._to_cart(record)


cart_service = CartService()