
from pydantic import BaseModel, Field


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(gt=0)


class UpdateCartRequest(BaseModel):
    quantity: int = Field(gt=0)


class CartItem(BaseModel):
    dish_id: str
    restaurant_id: str
    dish_name: str
    unit_price: int
    quantity: int
    line_total: int


class Cart(BaseModel):
    restaurant_id: str | None = None
    items: list[CartItem] = Field(default_factory=list)
    subtotal: int = 0
    total: int = 0
