
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from app.core.security import get_current_user
from app.agent.genie import stream_chat_with_genie
from app.services.order_service import order_service


router = APIRouter(
    prefix="/api/genie",
    tags=["Genie"],
)

bearer = HTTPBearer()

HIGH_VALUE_THRESHOLD = 2000


# ---------------------------------------------------------
# REQUEST SCHEMAS
# ---------------------------------------------------------

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[dict] = Field(default_factory=list, max_length=30)


class ConfirmRequest(BaseModel):
    confirmation_id: str
    high_value_approved: bool = False


# ---------------------------------------------------------
# STREAMING CHAT
# ---------------------------------------------------------

@router.post("/chat")
def chat(
    request: ChatRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    user=Depends(get_current_user),
):
    message = request.message.strip()

    if not message:
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty.",
        )

    def event_stream():
        try:
            for event in stream_chat_with_genie(
                access_token=credentials.credentials,
                message=message,
                history=request.history,
            ):
                yield (
                    "data: "
                    + json.dumps(
                        event,
                        ensure_ascii=False,
                        default=str,
                    )
                    + "\n\n"
                )

        except Exception as error:
            print(
                f"Genie streaming error: "
                f"{type(error).__name__}: {error}"
            )

            yield (
                "data: "
                + json.dumps({
                    "type": "error",
                    "message": (
                        "Genie could not process your request. "
                        "Please try again."
                    ),
                })
                + "\n\n"
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------
# ORDER CONFIRMATION
# ---------------------------------------------------------

@router.post("/confirm")
def confirm_order(
    request: ConfirmRequest,
    user=Depends(get_current_user),
):
    try:
        confirmation = order_service.validate_confirmation(
            user.id,
            request.confirmation_id,
        )

        preview = confirmation["preview"]

        # Orders above ₹2,000 require a separate explicit approval.
        if preview.total > HIGH_VALUE_THRESHOLD:
            if not request.high_value_approved:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "requires_high_value_confirmation": True,
                        "message": (
                            "This order exceeds ₹2,000. "
                            "Please explicitly approve it to proceed."
                        ),
                    },
                )

        # The confirmation ID is validated again inside place_order.
        # The service consumes it atomically to prevent reuse.
        order = order_service.place_order(
            user.id,
            request.confirmation_id,
        )

        return order.model_dump(mode="json")

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception as error:
        print(
            f"Order confirmation error: "
            f"{type(error).__name__}: {error}"
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to place the order. Please try again.",
        )
