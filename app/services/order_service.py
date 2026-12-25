import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.commerce_db import ConfirmationRecord, OrderRecord
from app.models.user import User

from app.services.cart_service import cart_service
from app.services.distance_service import (
    calculate_distance_km,
    calculate_delivery_eta,
)

from app.schemas.order import (
    OrderItemPreview,
    OrderPreviewResponse,
    OrderResponse,
)


class OrderService:

    CONFIRMATION_EXPIRY_MINUTES = 10
    HIGH_VALUE_THRESHOLD = 2000

    # Deterministic demonstration coupon catalogue.
    # The backend, not the model or browser, owns these rules.
    COUPONS = {
        "TWIGGY10": {
            "minimum_subtotal": 500,
            "discount_type": "percent",
            "discount_value": 10,
            "maximum_discount": 100,
            "description": "10% off orders above ₹500, up to ₹100.",
        },
        "SAVE50": {
            "minimum_subtotal": 750,
            "discount_type": "fixed",
            "discount_value": 50,
            "maximum_discount": 50,
            "description": "₹50 off orders above ₹750.",
        },
        "FEAST15": {
            "minimum_subtotal": 1000,
            "discount_type": "percent",
            "discount_value": 15,
            "maximum_discount": 150,
            "description": "15% off orders above ₹1,000, up to ₹150.",
        },
    }

    # -------------------------------------------------
    # HELPERS
    # -------------------------------------------------

    @staticmethod
    def normalize_allergen(value: str) -> str:
        value = str(value).strip().lower()

        aliases = {
            "peanuts": "peanut",
            "dairies": "dairy",
            "eggs": "egg",
            "tree nuts": "tree_nut",
        }

        return aliases.get(value, value)

    @staticmethod
    def _get_profile(db, user_id):
        user = db.query(User).filter(
            User.id == user_id
        ).first()

        if user is None:
            raise ValueError("User not found")

        return user

    def _validate_cart(self, cart, user):

        if not cart.items:
            raise ValueError("Cannot preview an empty cart")

        restaurant = cart_service.restaurants.get(
            cart.restaurant_id
        )

        if restaurant is None:
            raise ValueError("Restaurant not found")

        if not restaurant.is_open:
            raise ValueError("Restaurant is currently closed")

        canonical_items = []

        for item in cart.items:

            dish = cart_service.dishes.get(item.dish_id)

            if dish is None:
                raise ValueError(
                    f"Dish {item.dish_id} no longer exists"
                )

            if dish.restaurant_id != cart.restaurant_id:
                raise ValueError(
                    "Cart contains an invalid restaurant item"
                )

            diet = (user.diet or "").lower()
            veg_type = (dish.veg_type or "").lower()

            if diet in ("veg", "jain") and veg_type != "veg":
                raise ValueError(
                    "Cart violates vegetarian preference"
                )

            if diet == "jain" and not dish.jain_friendly:
                raise ValueError(
                    "Cart contains a non-Jain-friendly dish"
                )

            if diet == "eggetarian" and veg_type == "nonveg":
                raise ValueError(
                    "Cart violates eggetarian preference"
                )

            blocked = {
                self.normalize_allergen(value)
                for value in (user.allergens or [])
            }

            allergens = {
                self.normalize_allergen(value)
                for value in (dish.allergens or [])
            }

            conflicts = blocked.intersection(allergens)

            if conflicts:
                raise ValueError(
                    "Cart contains an allergen conflict: "
                    + ", ".join(sorted(conflicts))
                )

            if (
                isinstance(item.quantity, bool)
                or not isinstance(item.quantity, int)
                or item.quantity <= 0
            ):
                raise ValueError("Invalid cart quantity")

            canonical_items.append((item, dish))

        subtotal = round(
            sum(
                dish.price * item.quantity
                for item, dish in canonical_items
            ),
            2,
        )

        if subtotal > user.default_budget:
            raise ValueError(
                f"Order subtotal ₹{subtotal} exceeds your "
                f"budget of ₹{user.default_budget}"
            )

        return restaurant, canonical_items, subtotal

    def _validate_preview_integrity(
        self,
        preview_data,
        canonical_items,
        subtotal,
    ):
        """Ensure the current cart still matches the stored preview."""

        current_items = sorted(
            (
                dish.id,
                item.quantity,
                round(float(dish.price), 2),
            )
            for item, dish in canonical_items
        )

        preview_items = sorted(
            (
                item["dish_id"],
                item["quantity"],
                round(float(item["unit_price"]), 2),
            )
            for item in preview_data["items"]
        )

        if current_items != preview_items:
            raise ValueError(
                "Cart changed after preview. "
                "Please preview the order again."
            )

        if round(float(subtotal), 2) != round(
            float(preview_data["subtotal"]), 2
        ):
            raise ValueError(
                "Order subtotal changed after preview. "
                "Please preview the order again."
            )

        # Recalculate coupon from the stored code and current subtotal.
        coupon_code = preview_data.get("coupon_code")
        expected_discount = 0.0

        if coupon_code:
            expected_discount = self._calculate_coupon_discount(
                coupon_code,
                subtotal,
            )

        actual_discount = round(
            float(preview_data.get("discount_amount", 0)),
            2,
        )

        if actual_discount != expected_discount:
            raise ValueError(
                "Coupon discount validation failed. "
                "Please create a new preview."
            )

        expected_total = round(
            subtotal
            + float(preview_data.get("delivery_fee", 0))
            - expected_discount,
            2,
        )

        if round(float(preview_data["total"]), 2) != expected_total:
            raise ValueError(
                "Preview total integrity check failed."
            )

    def _calculate_coupon_discount(self, coupon_code, subtotal):
        code = (coupon_code or "").strip().upper()

        if not code:
            return 0.0

        coupon = self.COUPONS.get(code)

        if coupon is None:
            raise ValueError(
                f"Coupon {code} is not valid."
            )

        minimum = coupon["minimum_subtotal"]

        if subtotal < minimum:
            remaining = round(minimum - subtotal, 2)
            raise ValueError(
                f"{code} requires a subtotal of ₹{minimum}. "
                f"Add ₹{remaining} more to qualify."
            )

        if coupon["discount_type"] == "percent":
            discount = (
                subtotal * coupon["discount_value"] / 100
            )
        else:
            discount = coupon["discount_value"]

        discount = min(
            discount,
            coupon["maximum_discount"],
            subtotal,
        )

        return round(discount, 2)

    def _coupon_details(self, coupon_code, subtotal):
        if not coupon_code:
            return {
                "coupon_code": None,
                "discount_amount": 0.0,
            }

        code = coupon_code.strip().upper()
        discount = self._calculate_coupon_discount(
            code,
            subtotal,
        )

        return {
            "coupon_code": code,
            "discount_amount": discount,
        }

    def _to_order_response(self, record):
        """
        Order metadata is stored as a reserved final entry in the
        existing JSON items column to avoid a database migration.
        """

        raw_items = record.items or []

        metadata = {}

        if raw_items and isinstance(raw_items[-1], dict):
            if raw_items[-1].get("__order_metadata__"):
                metadata = raw_items[-1]["__order_metadata__"]
                raw_items = raw_items[:-1]

        return OrderResponse(
            order_id=record.id,
            confirmation_id=record.confirmation_id,
            items=[
                OrderItemPreview.model_validate(item)
                for item in raw_items
            ],
            subtotal=record.subtotal,
            delivery_fee=record.delivery_fee,
            total=record.total,
            estimated_delivery_minutes=(
                record.estimated_delivery_minutes
            ),
            status=record.status,
            coupon_code=metadata.get("coupon_code"),
            discount_amount=metadata.get("discount_amount", 0),
        )

    # -------------------------------------------------
    # B3 — COUPON PROGRESS
    # -------------------------------------------------

    def get_coupon_progress(self, user_id):
        cart = cart_service.get_cart(user_id)

        if not cart.items:
            return {
                "subtotal": 0,
                "offers": [],
                "message": "Add dishes to your cart to unlock offers.",
            }

        subtotal = round(float(cart.subtotal), 2)
        offers = []

        for code, coupon in self.COUPONS.items():

            threshold = coupon["minimum_subtotal"]
            remaining = max(
                round(threshold - subtotal, 2),
                0,
            )

            if coupon["discount_type"] == "percent":
                discount_description = (
                    f'{coupon["discount_value"]}% off, '
                    f'up to ₹{coupon["maximum_discount"]}'
                )
            else:
                discount_description = (
                    f'₹{coupon["discount_value"]} off'
                )

            suggested_addons = []

            if remaining > 0:
                # Only suggest dishes from the current cart's restaurant.
                restaurant_id = cart.restaurant_id

                for dish in cart_service.dishes.values():

                    if dish.restaurant_id != restaurant_id:
                        continue

                    if dish.price < remaining:
                        continue

                    try:
                        with SessionLocal() as db:
                            user = self._get_profile(db, user_id)
                            cart_service._validate_dish_for_user(
                                dish,
                                user,
                            )
                            cart_service._validate_restaurant(dish)
                    except ValueError:
                        continue

                    suggested_addons.append({
                        "dish_id": dish.id,
                        "dish_name": dish.name,
                        "price": dish.price,
                        "amount_over_threshold": round(
                            dish.price - remaining,
                            2,
                        ),
                    })

                    if len(suggested_addons) >= 3:
                        break

            offers.append({
                "coupon_code": code,
                "description": coupon["description"],
                "minimum_subtotal": threshold,
                "current_subtotal": subtotal,
                "remaining_amount": remaining,
                "eligible": remaining <= 0,
                "discount_type": coupon["discount_type"],
                "discount_value": coupon["discount_value"],
                "maximum_discount": coupon["maximum_discount"],
                "discount_description": discount_description,
                "suggested_addons": suggested_addons,
            })

        return {
            "subtotal": subtotal,
            "offers": offers,
        }

    # -------------------------------------------------
    # PREVIEW
    # -------------------------------------------------

    def preview_order(
        self,
        user_id: str,
        coupon_code: str | None = None,
    ) -> OrderPreviewResponse:

        cart = cart_service.get_cart(user_id)

        with SessionLocal() as db:

            user = self._get_profile(db, user_id)

            restaurant, canonical_items, subtotal = (
                self._validate_cart(cart, user)
            )

            items = [
                OrderItemPreview(
                    dish_id=dish.id,
                    dish_name=dish.name,
                    quantity=item.quantity,
                    unit_price=dish.price,
                    total_price=dish.price * item.quantity,
                )
                for item, dish in canonical_items
            ]

            prep_minutes = max(
                dish.prep_minutes
                for _, dish in canonical_items
            )

            eta = prep_minutes

            if (
                user.latitude is not None
                and user.longitude is not None
            ):
                distance = calculate_distance_km(
                    user.latitude,
                    user.longitude,
                    restaurant.lat,
                    restaurant.lng,
                )

                eta = calculate_delivery_eta(
                    prep_minutes,
                    distance,
                )

            delivery_fee = 0.0

            coupon_details = self._coupon_details(
                coupon_code,
                subtotal,
            )

            discount_amount = coupon_details["discount_amount"]

            total = round(
                subtotal + delivery_fee - discount_amount,
                2,
            )

            confirmation_id = str(uuid.uuid4())

            preview = OrderPreviewResponse(
                confirmation_id=confirmation_id,
                items=items,
                subtotal=subtotal,
                delivery_fee=delivery_fee,
                total=total,
                estimated_delivery_minutes=eta,
                coupon_code=coupon_details["coupon_code"],
                discount_amount=discount_amount,
            )

            now = datetime.now(timezone.utc)

            confirmation_data = preview.model_dump(mode="json")

            confirmation = ConfirmationRecord(
                id=confirmation_id,
                user_id=user_id,
                preview=confirmation_data,
                created_at=now,
                expires_at=now + timedelta(
                    minutes=self.CONFIRMATION_EXPIRY_MINUTES
                ),
                used=False,
                high_value_approved=False,
            )

            db.add(confirmation)
            db.commit()

        return preview

    # -------------------------------------------------
    # CONFIRMATION VALIDATION
    # -------------------------------------------------

    def validate_confirmation(self, user_id, confirmation_id):

        with SessionLocal() as db:

            confirmation = db.get(
                ConfirmationRecord,
                confirmation_id,
            )

            if confirmation is None:
                raise ValueError("Invalid confirmation ID")

            if confirmation.user_id != user_id:
                raise ValueError(
                    "Confirmation does not belong to this user"
                )

            expires_at = confirmation.expires_at

            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(
                    tzinfo=timezone.utc
                )

            if datetime.now(timezone.utc) >= expires_at:
                raise ValueError("Confirmation has expired")

            if confirmation.used:
                raise ValueError("Confirmation has already been used")

            preview = OrderPreviewResponse.model_validate(
                confirmation.preview
            )

            return {
                "user_id": confirmation.user_id,
                "preview": preview,
                "created_at": confirmation.created_at,
                "expires_at": expires_at,
                "used": confirmation.used,
                "high_value_approved": (
                    confirmation.high_value_approved
                ),
            }

    # -------------------------------------------------
    # HIGH-VALUE APPROVAL
    # -------------------------------------------------

    def approve_high_value(self, user_id, confirmation_id):

        with SessionLocal() as db:

            confirmation = db.execute(
                select(ConfirmationRecord)
                .where(
                    ConfirmationRecord.id == confirmation_id
                )
                .with_for_update()
            ).scalar_one_or_none()

            if (
                confirmation is None
                or confirmation.user_id != user_id
            ):
                raise ValueError("Invalid confirmation ID")

            expires_at = confirmation.expires_at

            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(
                    tzinfo=timezone.utc
                )

            if datetime.now(timezone.utc) >= expires_at:
                raise ValueError("Confirmation has expired")

            if confirmation.used:
                raise ValueError("Confirmation already used")

            preview = OrderPreviewResponse.model_validate(
                confirmation.preview
            )

            if preview.total <= self.HIGH_VALUE_THRESHOLD:
                raise ValueError(
                    "Additional approval is not required"
                )

            confirmation.high_value_approved = True
            db.commit()

        return {
            "approved": True,
            "confirmation_id": confirmation_id,
            "message": "High-value approval recorded",
        }

    # -------------------------------------------------
    # PLACE ORDER
    # -------------------------------------------------

    def place_order(self, user_id, confirmation_id):

        with SessionLocal() as db:

            confirmation = db.execute(
                select(ConfirmationRecord)
                .where(
                    ConfirmationRecord.id == confirmation_id
                )
                .with_for_update()
            ).scalar_one_or_none()

            if confirmation is None:
                raise ValueError("Invalid confirmation ID")

            if confirmation.user_id != user_id:
                raise ValueError(
                    "Confirmation does not belong to this user"
                )

            now = datetime.now(timezone.utc)
            expires_at = confirmation.expires_at

            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(
                    tzinfo=timezone.utc
                )

            if now >= expires_at:
                raise ValueError("Confirmation has expired")

            if confirmation.used:
                raise ValueError("Confirmation already used")

            preview_data = confirmation.preview
            preview = OrderPreviewResponse.model_validate(
                preview_data
            )

            user = self._get_profile(db, user_id)
            cart = cart_service.get_cart(user_id)

            _, canonical_items, subtotal = self._validate_cart(
                cart,
                user,
            )

            self._validate_preview_integrity(
                preview_data,
                canonical_items,
                subtotal,
            )

            if preview.total > self.HIGH_VALUE_THRESHOLD:
                if not confirmation.high_value_approved:
                    raise ValueError(
                        "Additional explicit high-value approval required"
                    )

            order_id = f"ORD-{uuid.uuid4().hex[:10].upper()}"

            order = OrderResponse(
                order_id=order_id,
                confirmation_id=confirmation_id,
                items=preview.items,
                subtotal=preview.subtotal,
                delivery_fee=preview.delivery_fee,
                total=preview.total,
                estimated_delivery_minutes=(
                    preview.estimated_delivery_minutes
                ),
                status="PLACED",
                coupon_code=preview.coupon_code,
                discount_amount=preview.discount_amount,
            )

            persisted_items = [
                item.model_dump(mode="json")
                for item in preview.items
            ]

            # Store coupon metadata in the existing JSON column.
            persisted_items.append({
                "__order_metadata__": {
                    "coupon_code": preview.coupon_code,
                    "discount_amount": preview.discount_amount,
                }
            })

            record = OrderRecord(
                id=order_id,
                user_id=user_id,
                confirmation_id=confirmation_id,
                items=persisted_items,
                subtotal=preview.subtotal,
                delivery_fee=preview.delivery_fee,
                total=preview.total,
                estimated_delivery_minutes=(
                    preview.estimated_delivery_minutes
                ),
                status="PLACED",
                created_at=now,
            )

            confirmation.used = True

            db.add(record)
            db.commit()

        cart_service.clear_cart(user_id)

        return order

    # -------------------------------------------------
    # ORDER HISTORY — B1
    # -------------------------------------------------

    def get_order_history(self, user_id, limit=10):

        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or limit < 1
            or limit > 50
        ):
            raise ValueError("Order history limit must be 1–50")

        with SessionLocal() as db:

            records = db.execute(
                select(OrderRecord)
                .where(OrderRecord.user_id == user_id)
                .order_by(OrderRecord.created_at.desc())
                .limit(limit)
            ).scalars().all()

            orders = []

            for record in records:
                response = self._to_order_response(record)

                order_items = []

                for item in response.items:
                    dish = cart_service.dishes.get(item.dish_id)

                    restaurant = (
                        cart_service.restaurants.get(dish.restaurant_id)
                        if dish else None
                    )

                    order_items.append({
                        "dish_id": item.dish_id,
                        "dish_name": item.dish_name,
                        "quantity": item.quantity,
                        "unit_price": item.unit_price,
                        "restaurant_id": (
                            dish.restaurant_id if dish else None
                        ),
                        "restaurant_name": (
                            restaurant.name if restaurant else None
                        ),
                    })

                orders.append({
                    "order_id": response.order_id,
                    "confirmation_id": response.confirmation_id,
                    "status": response.status,
                    "created_at": record.created_at.isoformat(),
                    "subtotal": response.subtotal,
                    "delivery_fee": response.delivery_fee,
                    "coupon_code": response.coupon_code,
                    "discount_amount": response.discount_amount,
                    "total": response.total,
                    "estimated_delivery_minutes": (
                        response.estimated_delivery_minutes
                    ),
                    "items": order_items,
                })

            return orders

    # -------------------------------------------------
    # REORDER — B1
    # -------------------------------------------------

    def reorder_previous_order(self, user_id, order_id):

        with SessionLocal() as db:

            record = db.execute(
                select(OrderRecord).where(
                    OrderRecord.id == order_id,
                    OrderRecord.user_id == user_id,
                )
            ).scalar_one_or_none()

            if record is None:
                raise ValueError("Order not found")

            if record.status == "CANCELLED":
                raise ValueError("A cancelled order cannot be reordered")

            source_items = record.items or []

            # Remove reserved metadata entry from JSON storage.
            if (
                source_items
                and isinstance(source_items[-1], dict)
                and source_items[-1].get("__order_metadata__")
            ):
                source_items = source_items[:-1]

            replacement_items = []

            for item in source_items:
                replacement_items.append({
                    "dish_id": item["dish_id"],
                    "quantity": item["quantity"],
                })

        # replace_cart validates every item before saving the new cart.
        cart = cart_service.replace_cart(
            user_id,
            replacement_items,
        )

        return {
            "message": (
                "Previous order restored to your cart. "
                "Review it before checkout."
            ),
            "source_order_id": order_id,
            "cart": cart.model_dump(),
            "requires_new_preview": True,
            "order_placed": False,
        }

    # -------------------------------------------------
    # READ ORDER STATUS
    # -------------------------------------------------

    def get_order_status(self, user_id, order_id):

        with SessionLocal() as db:

            record = db.execute(
                select(OrderRecord).where(
                    OrderRecord.id == order_id,
                    OrderRecord.user_id == user_id,
                )
            ).scalar_one_or_none()

            if record is None:
                raise ValueError("Order not found")

            return self._to_order_response(record)

    # -------------------------------------------------
    # TRACK ORDER
    # -------------------------------------------------

    def track_order(self, user_id, order_id):

        with SessionLocal() as db:

            record = db.execute(
                select(OrderRecord).where(
                    OrderRecord.id == order_id,
                    OrderRecord.user_id == user_id,
                )
            ).scalar_one_or_none()

            if record is None:
                raise ValueError("Order not found")

            statuses = [
                "PLACED",
                "ACCEPTED",
                "PREPARING",
                "OUT_FOR_DELIVERY",
                "DELIVERED",
            ]

            if record.status not in statuses:
                raise ValueError(
                    "Order is not in a trackable state"
                )

            index = statuses.index(record.status)

            if index < len(statuses) - 1:
                record.status = statuses[index + 1]

            db.commit()
            db.refresh(record)

            return self._to_order_response(record)

    # -------------------------------------------------
    # CANCEL ORDER
    # -------------------------------------------------

    def cancel_order(self, user_id, order_id):

        with SessionLocal() as db:

            record = db.execute(
                select(OrderRecord).where(
                    OrderRecord.id == order_id,
                    OrderRecord.user_id == user_id,
                )
            ).scalar_one_or_none()

            if record is None:
                raise ValueError("Order not found")

            if record.status not in ("PLACED", "ACCEPTED"):
                raise ValueError(
                    "Order cannot be cancelled at this stage"
                )

            record.status = "CANCELLED"

            db.commit()
            db.refresh(record)

            return self._to_order_response(record)

    # -------------------------------------------------
    # PREFERENCE MEMORY — G2
    # -------------------------------------------------

    def get_preference_memory(self, user_id: str, limit: int = 10):

        with SessionLocal() as db:

            orders = db.execute(
                select(OrderRecord)
                .where(
                    OrderRecord.user_id == user_id,
                    OrderRecord.status != "CANCELLED",
                )
                .order_by(OrderRecord.created_at.desc())
                .limit(limit)
            ).scalars().all()

        dish_counts = {}
        restaurant_counts = {}
        recent_orders = []

        for order in orders:

            order_items = []

            raw_items = order.items or []

            if (
                raw_items
                and isinstance(raw_items[-1], dict)
                and raw_items[-1].get("__order_metadata__")
            ):
                raw_items = raw_items[:-1]

            for item in raw_items:

                dish_id = item.get("dish_id")
                dish = cart_service.dishes.get(dish_id)

                if dish is None:
                    continue

                quantity = item.get("quantity", 1)

                dish_counts[dish.name] = (
                    dish_counts.get(dish.name, 0) + quantity
                )

                restaurant = cart_service.restaurants.get(
                    dish.restaurant_id
                )

                if restaurant:
                    restaurant_counts[restaurant.name] = (
                        restaurant_counts.get(restaurant.name, 0) + 1
                    )

                order_items.append({
                    "dish": dish.name,
                    "quantity": quantity,
                    "restaurant": (
                        restaurant.name if restaurant else None
                    ),
                })

            if order_items:
                recent_orders.append({
                    "items": order_items,
                    "date": order.created_at.isoformat(),
                })

        return {
            "frequent_dishes": sorted(
                dish_counts.items(),
                key=lambda item: item[1],
                reverse=True,
            )[:5],
            "frequent_restaurants": sorted(
                restaurant_counts.items(),
                key=lambda item: item[1],
                reverse=True,
            )[:5],
            "recent_orders": recent_orders[:5],
        }


order_service = OrderService()