
"""
===============================================================================
GENIE API ROUTES
===============================================================================
Purpose:
    Expose the authenticated HTTP interface used by the Genie web client.

Responsibilities:
    - Validate chat requests and stream assistant events as Server-Sent Events.
    - Validate preview confirmation and delegate order placement.
    - Translate expected service errors into meaningful HTTP responses.

Trust boundaries:
    Authentication is enforced by the API dependencies. Order validation,
    confirmation ownership, expiry and final cart checks remain in the service
    layer; this module coordinates those operations rather than duplicating them.
===============================================================================
"""

import json

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from fastapi.responses import StreamingResponse
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials,
)
from pydantic import BaseModel, Field

from app.core.security import get_current_user
from app.agent.genie import (
    chat_with_genie,
    stream_chat_with_genie,
)
from app.services.order_service import order_service


# ---------------------------------------------------------------------------
# ROUTER CONFIGURATION
# ---------------------------------------------------------------------------
router = APIRouter(
    prefix="/api/genie",
    tags=["Genie"],
)

bearer = HTTPBearer()


# ---------------------------------------------------------
# REQUEST SCHEMAS
# ---------------------------------------------------------

class ChatRequest(BaseModel):
    """Validated input for one Genie conversation turn.

    Attributes:
        message: Latest customer message.
        history: Recent conversational turns used as model context.
    """

    message: str = Field(
        min_length=1,
        max_length=4000,
    )

    history: list[dict] = Field(
        default_factory=list,
        max_length=30,
    )


class ConfirmRequest(BaseModel):
    """Customer approval for a previously generated order preview.

    Attributes:
        confirmation_id: Short-lived identifier returned by preview_order.
        high_value_approved: Explicit second approval for orders above threshold.
    """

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
    """Stream one assistant response as newline-delimited SSE events.

    The generator keeps model/tool execution incremental so the browser can
    render text and tool activity while the request is still in progress.
    """
    message = request.message.strip()

    if not message:
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty.",
        )

    def event_stream():
        """Serialize each orchestration event using the SSE wire format."""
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
    """Place an order after validating the customer's preview approval.

    Orders above the configured threshold require an additional explicit
    approval flag before the service is allowed to place the order.
    """
    try:
        confirmation = order_service.validate_confirmation(
            user.id,
            request.confirmation_id,
        )

        preview = confirmation["preview"]

        # Require additional explicit approval above ₹2,000.
        if preview.total > order_service.HIGH_VALUE_THRESHOLD:

            if not request.high_value_approved:

                raise HTTPException(
                    status_code=409,
                    detail={
                        "requires_high_value_confirmation": True,
                        "message": (
                            "This order exceeds ₹2,000. "
                            "Please confirm again."
                        ),
                    },
                )

            order_service.approve_high_value(
                user.id,
                request.confirmation_id,
            )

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
