
from fastapi import APIRouter, HTTPException, Depends

from app.services.order_service import order_service
from app.schemas.order import (
    OrderPreviewResponse,
    PlaceOrderRequest,
    OrderResponse,
)
from app.core.security import get_current_user

router = APIRouter(prefix="/api/orders", tags=["Orders"])


@router.post("/preview", response_model=OrderPreviewResponse)
def preview_order(user=Depends(get_current_user)):
    try:
        return order_service.preview_order(user.id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/{confirmation_id}/approve-high-value")
def approve_high_value(
    confirmation_id: str,
    user=Depends(get_current_user),
):
    try:
        return order_service.approve_high_value(
            user.id, confirmation_id
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/place", response_model=OrderResponse)
def place_order(
    request: PlaceOrderRequest,
    user=Depends(get_current_user),
):
    try:
        return order_service.place_order(
            user.id, request.confirmation_id
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/{order_id}/track", response_model=OrderResponse)
def track_order(order_id: str, user=Depends(get_current_user)):
    try:
        return order_service.track_order(user.id, order_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(order_id: str, user=Depends(get_current_user)):
    try:
        return order_service.cancel_order(user.id, order_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
