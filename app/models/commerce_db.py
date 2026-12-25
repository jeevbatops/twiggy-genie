from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    Boolean,
    DateTime,
    ForeignKey,
    JSON,
)

from app.core.database import Base


class CartRecord(Base):
    __tablename__ = "carts"

    user_id = Column(
        String,
        ForeignKey("users.id"),
        primary_key=True,
    )

    restaurant_id = Column(String, nullable=True)
    items = Column(JSON, default=list, nullable=False)
    subtotal = Column(Float, default=0, nullable=False)
    total = Column(Float, default=0, nullable=False)


class ConfirmationRecord(Base):
    __tablename__ = "order_confirmations"

    id = Column(String, primary_key=True)

    user_id = Column(
        String,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    preview = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used = Column(Boolean, default=False, nullable=False)
    high_value_approved = Column(Boolean, default=False, nullable=False)


class OrderRecord(Base):
    __tablename__ = "orders"

    id = Column(String, primary_key=True)

    user_id = Column(
        String,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    confirmation_id = Column(
        String,
        ForeignKey("order_confirmations.id"),
        nullable=False,
    )

    items = Column(JSON, nullable=False)

    subtotal = Column(Float, nullable=False)
    delivery_fee = Column(Float, nullable=False)

    discount_amount = Column(
        Float,
        default=0.0,
        nullable=False,
    )

    coupon_code = Column(
        String,
        nullable=True,
    )

    total = Column(Float, nullable=False)

    estimated_delivery_minutes = Column(
        Integer,
        nullable=False,
    )

    status = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)