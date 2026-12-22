from pydantic import BaseModel, Field
from typing import Literal


class OrderItemPreview(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int = Field(gt=0)
    unit_price: float = Field(ge=0)
    total_price: float = Field(ge=0)


class OrderPreviewResponse(BaseModel):
    confirmation_id: str
    items: list[OrderItemPreview]
    subtotal: float
    delivery_fee: float
    total: float
    estimated_delivery_minutes: int
    status: Literal["AWAITING_CONFIRMATION"] = "AWAITING_CONFIRMATION"


class PlaceOrderRequest(BaseModel):
    confirmation_id: str


class OrderResponse(BaseModel):
    order_id: str
    confirmation_id: str
    items: list[OrderItemPreview]
    subtotal: float
    delivery_fee: float
    total: float
    estimated_delivery_minutes: int
    status: Literal[
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
        "CANCELLED"
    ]


class OrderStatusResponse(BaseModel):
    order_id: str
    status: Literal[
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
        "CANCELLED"
    ]