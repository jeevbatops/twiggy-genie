import uuid
from datetime import datetime, timedelta, timezone

from jose import jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from sqlalchemy import func
from fastapi import HTTPException

from app.core.database import settings
from app.models.user import User


ALGORITHM = "HS256"
TOKEN_EXPIRY_HOURS = 24

password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def create_access_token(user_id: str) -> str:
    expiry = datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRY_HOURS)
    payload = {"sub": user_id, "exp": expiry}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=ALGORITHM)


def register_user(db: Session, data) -> tuple[str, str]:
    email = data.email.strip().lower()
    existing = db.query(User).filter(func.lower(User.email) == email).first()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    if len(data.password.encode("utf-8")) > 72:
        raise HTTPException(status_code=400, detail="Password must be at most 72 bytes")

    user = User(
        id=str(uuid.uuid4()),
        email=email,
        password_hash=password_context.hash(data.password),
        diet=data.diet,
        allergens=data.allergens,
        city=data.city,
        address=data.address,
        latitude=data.latitude,
        longitude=data.longitude,
        default_budget=data.budget,
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except Exception:
        db.rollback()
        raise
    return create_access_token(user.id), user.id


def login_user(db: Session, email: str, password: str) -> tuple[str, str]:
    user = db.query(User).filter(func.lower(User.email) == email.strip().lower()).first()
    if (
        user is None
        or user.password_hash is None
        or not password_context.verify(password, user.password_hash)
    ):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return create_access_token(user.id), user.id


def create_eval_user(db: Session, profile):
    user = User(
        id=str(uuid.uuid4()),
        diet=profile.diet,
        allergens=profile.allergens,
        city=profile.city,
        address=profile.address,
        default_budget=profile.budget,
        latitude=profile.latitude,
        longitude=profile.longitude,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return create_access_token(user.id)
