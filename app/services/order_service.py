
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.commerce_db import ConfirmationRecord, OrderRecord

from app.services.cart_service import cart_service
from app.schemas.order import (
    OrderItemPreview,
    OrderPreviewResponse,
    OrderResponse,
)


class OrderService:
    CONFIRMATION_EXPIRY_MINUTES = 10

    def preview_order(self, user_id: str) -> OrderPreviewResponse:
        cart = cart_service.get_cart(user_id)

        if not cart.items:
            raise ValueError("Cannot preview an empty cart")

        restaurant = cart_service.restaurants.get(cart.restaurant_id)

        if restaurant is None:
            raise ValueError("Restaurant not found")

        if not restaurant.is_open:
            raise ValueError("Restaurant is currently closed")

        items = [
            OrderItemPreview(
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                total_price=item.line_total,
            )
            for item in cart.items
        ]

        estimated_delivery_minutes = max(
            cart_service.dishes[item.dish_id].prep_minutes
            for item in cart.items
        )

        delivery_fee = 0.0
        confirmation_id = str(uuid.uuid4())

        preview = OrderPreviewResponse(
            confirmation_id=confirmation_id,
            items=items,
            subtotal=cart.subtotal,
            delivery_fee=delivery_fee,
            total=cart.subtotal + delivery_fee,
            estimated_delivery_minutes=estimated_delivery_minutes,
        )

        now = datetime.now(timezone.utc)

        with SessionLocal() as db:
            confirmation = ConfirmationRecord(
                id=confirmation_id,
                user_id=user_id,
                preview=preview.model_dump(mode="json"),
                created_at=now,
                expires_at=now + timedelta(
                    minutes=self.CONFIRMATION_EXPIRY_MINUTES
                ),
                used=False,
            )

            db.add(confirmation)
            db.commit()

        return preview

    def validate_confirmation(
        self,
        user_id: str,
        confirmation_id: str,
    ) -> dict:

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

            now = datetime.now(timezone.utc)
            expires_at = confirmation.expires_at

            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)

            if now >= expires_at:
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
            }

    def place_order(
        self,
        user_id: str,
        confirmation_id: str,
    ) -> OrderResponse:

        with SessionLocal() as db:
            confirmation = db.execute(
                select(ConfirmationRecord)
                .where(ConfirmationRecord.id == confirmation_id)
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
                expires_at = expires_at.replace(tzinfo=timezone.utc)

            if now >= expires_at:
                raise ValueError("Confirmation has expired")

            if confirmation.used:
                raise ValueError(
                    "Confirmation has already been used"
                )

            preview = OrderPreviewResponse.model_validate(
                confirmation.preview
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
            )

            order_record = OrderRecord(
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
            db.add(order_record)

            # Persist the order and consume confirmation atomically.
            db.commit()

        # Clear cart only after successful order creation.
        cart_service.get_cart(user_id)
        cart_service.clear_cart(user_id)

        return order

    def _to_order_response(self, record: OrderRecord) -> OrderResponse:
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

    def track_order(
        self,
        user_id: str,
        order_id: str,
    ) -> OrderResponse:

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

            current_index = statuses.index(record.status)

            if current_index < len(statuses) - 1:
                record.status = statuses[current_index + 1]

            db.commit()
            db.refresh(record)

            return self._to_order_response(record)

    def cancel_order(
        self,
        user_id: str,
        order_id: str,
    ) -> OrderResponse:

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
