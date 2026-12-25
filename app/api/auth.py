from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.user import EvalTokenRequest, EvalTokenResponse
from app.schemas.auth import RegisterRequest, LoginRequest, AuthResponse
from app.services.auth_service import create_eval_user, register_user, login_user


router = APIRouter(tags=["Authentication"])


@router.post("/api/auth/register", response_model=AuthResponse)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    token, user_id = register_user(db, data)
    return {"token": token, "user_id": user_id}


@router.post("/api/auth/login", response_model=AuthResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    token, user_id = login_user(db, data.email, data.password)
    return {"token": token, "user_id": user_id}


@router.post("/api/eval/token", response_model=EvalTokenResponse)
def generate_eval_token(profile: EvalTokenRequest, db: Session = Depends(get_db)):
    token = create_eval_user(db, profile)
    return {"token": token}
