
from fastapi import APIRouter, HTTPException

from app.schemas.cart import AddToCartRequest, UpdateCartRequest
from app.services.cart_service import cart_service


router = APIRouter(prefix="/api/cart", tags=["Cart"])


# Temporary identity for local development only.
# We will replace this with verified bearer-token authentication.
DEV_USER_ID = "dev-user"


@router.get("")
def view_cart():
    return cart_service.get_cart(DEV_USER_ID)


@router.post("/items")
def add_to_cart(request: AddToCartRequest):
    try:
        return cart_service.add_item(
            DEV_USER_ID,
            request.dish_id,
            request.quantity
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.put("/items/{dish_id}")
def update_cart_item(dish_id: str, request: UpdateCartRequest):
    try:
        return cart_service.update_item(
            DEV_USER_ID,
            dish_id,
            request.quantity
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.delete("/items/{dish_id}")
def remove_cart_item(dish_id: str):
    try:
        return cart_service.remove_item(DEV_USER_ID, dish_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))
