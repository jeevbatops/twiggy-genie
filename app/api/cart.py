
from fastapi import APIRouter, HTTPException, Depends

from app.schemas.cart import AddToCartRequest, UpdateCartRequest
from app.services.cart_service import cart_service
from app.core.security import get_current_user


router = APIRouter(prefix="/api/cart", tags=["Cart"])


@router.get("")
def view_cart(user=Depends(get_current_user)):
    return cart_service.get_cart(user.id)


@router.post("/items")
def add_to_cart(
    request: AddToCartRequest,
    user=Depends(get_current_user)
):
    try:
        return cart_service.add_item(
            user.id,
            request.dish_id,
            request.quantity
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.put("/items/{dish_id}")
def update_cart_item(
    dish_id: str,
    request: UpdateCartRequest,
    user=Depends(get_current_user)
):
    try:
        return cart_service.update_item(
            user.id,
            dish_id,
            request.quantity
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.delete("/items/{dish_id}")
def remove_cart_item(
    dish_id: str,
    user=Depends(get_current_user)
):
    try:
        return cart_service.remove_item(user.id, dish_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))
