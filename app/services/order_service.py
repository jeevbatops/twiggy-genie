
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

    # -----------------------------------------------------
    # HELPERS
    # -----------------------------------------------------

    def normalize_allergen(self, value: str) -> str:
        """Normalize common allergen spelling variations."""

        value = value.strip().lower()

        aliases = {
            "peanuts": "peanut",
            "dairies": "dairy",
            "eggs": "egg",
            "tree nuts": "tree_nut",
        }

        return aliases.get(value, value)

    def _get_profile(self, db, user_id):
        user = db.query(User).filter(User.id == user_id).first()

        if user is None:
            raise ValueError("User not found")

        return user

    def _validate_cart(self, cart, user):

        if not cart.items:
            raise ValueError("Cannot preview an empty cart")

        restaurant = cart_service.restaurants.get(cart.restaurant_id)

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

            diet = user.diet.lower()
            veg_type = dish.veg_type.lower()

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
                self.normalize_allergen(a)
                for a in (user.allergens or [])
            }

            allergens = {
                self.normalize_allergen(a)
                for a in (dish.allergens or [])
            }

            conflicts = blocked.intersection(allergens)

            if conflicts:
                raise ValueError(
                    "Cart contains an allergen conflict: "
                    + ", ".join(sorted(conflicts))
                )

            if item.quantity <= 0:
                raise ValueError("Invalid cart quantity")

            canonical_items.append((item, dish))

        subtotal = sum(
            dish.price * item.quantity
            for item, dish in canonical_items
        )

        if subtotal > user.default_budget:
            raise ValueError(
                f"Order total ₹{subtotal} exceeds your "
                f"budget of ₹{user.default_budget}"
            )

        return restaurant, canonical_items, subtotal

    def _validate_preview_integrity(
        self,
        preview,
        canonical_items,
        subtotal,
    ):
        """Ensure the current cart matches the approved preview."""

        current_items = sorted(
            [
                (
                    dish.id,
                    item.quantity,
                    float(dish.price),
                )
                for item, dish in canonical_items
            ]
        )

        preview_items = sorted(
            [
                (
                    item.dish_id,
                    item.quantity,
                    float(item.unit_price),
                )
                for item in preview.items
            ]
        )

        if current_items != preview_items:
            raise ValueError(
                "Cart changed after preview. "
                "Please preview the order again."
            )

        if float(subtotal) != float(preview.subtotal):
            raise ValueError(
                "Order total changed after preview. "
                "Please preview the order again."
            )

    def _to_order_response(self, record):
        return OrderResponse(
            order_id=record.id,
            confirmation_id=record.confirmation_id,
            items=[
                OrderItemPreview.model_validate(item)
                for item in record.items
            ],
            subtotal=record.subtotal,
            delivery_fee=record.delivery_fee,
            total=record.total,
            estimated_delivery_minutes=(
                record.estimated_delivery_minutes
            ),
            status=record.status,
        )

    # -----------------------------------------------------
    # PREVIEW
    # -----------------------------------------------------

    def preview_order(self, user_id: str) -> OrderPreviewResponse:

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

            confirmation_id = str(uuid.uuid4())
            delivery_fee = 0.0

            preview = OrderPreviewResponse(
                confirmation_id=confirmation_id,
                items=items,
                subtotal=subtotal,
                delivery_fee=delivery_fee,
                total=subtotal + delivery_fee,
                estimated_delivery_minutes=eta,
            )

            now = datetime.now(timezone.utc)

            confirmation = ConfirmationRecord(
                id=confirmation_id,
                user_id=user_id,
                preview=preview.model_dump(mode="json"),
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

    # -----------------------------------------------------
    # CONFIRMATION VALIDATION
    # -----------------------------------------------------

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
                raise ValueError(
                    "Confirmation has already been used"
                )

            return {
                "user_id": confirmation.user_id,
                "preview": OrderPreviewResponse.model_validate(
                    confirmation.preview
                ),
                "created_at": confirmation.created_at,
                "expires_at": expires_at,
                "used": confirmation.used,
                "high_value_approved": (
                    confirmation.high_value_approved
                ),
            }

    # -----------------------------------------------------
    # HIGH-VALUE APPROVAL
    # -----------------------------------------------------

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

    # -----------------------------------------------------
    # PLACE ORDER
    # -----------------------------------------------------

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

            preview = OrderPreviewResponse.model_validate(
                confirmation.preview
            )

            user = self._get_profile(db, user_id)
            cart = cart_service.get_cart(user_id)

            _, canonical_items, subtotal = self._validate_cart(
                cart,
                user,
            )

            self._validate_preview_integrity(
                preview,
                canonical_items,
                subtotal,
            )

            if preview.total > self.HIGH_VALUE_THRESHOLD:

                if not confirmation.high_value_approved:
                    raise ValueError(
                        "Additional explicit high-value approval required"
                    )

            order_id = (
                f"ORD-{uuid.uuid4().hex[:10].upper()}"
            )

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
            )

            record = OrderRecord(
                id=order_id,
                user_id=user_id,
                confirmation_id=confirmation_id,
                items=[
                    item.model_dump(mode="json")
                    for item in preview.items
                ],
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

    # -----------------------------------------------------
    # TRACK ORDER
    # -----------------------------------------------------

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

    # -----------------------------------------------------
    # CANCEL ORDER
    # -----------------------------------------------------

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

            if record.status not in ["PLACED", "ACCEPTED"]:
                raise ValueError(
                    "Order cannot be cancelled at this stage"
                )

            record.status = "CANCELLED"

            db.commit()
            db.refresh(record)

            return self._to_order_response(record)


order_service = OrderService()
