from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.user import EvalTokenRequest, EvalTokenResponse
from app.services.auth_service import create_eval_user


router = APIRouter(prefix="/api/eval", tags=["Authentication"])


@router.post("/token", response_model=EvalTokenResponse)
def generate_eval_token(
    profile: EvalTokenRequest,
    db: Session = Depends(get_db),
):
    token = create_eval_user(db, profile)

    return {"token": token}