
import uuid
from datetime import datetime, timedelta, timezone

from jose import jwt

from sqlalchemy.orm import Session

from app.core.database import settings
from app.models.user import User


ALGORITHM = "HS256"
TOKEN_EXPIRY_HOURS = 24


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

    expiry = datetime.now(timezone.utc) + timedelta(
        hours=TOKEN_EXPIRY_HOURS
    )

    payload = {
        "sub": user.id,
        "exp": expiry,
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET,
        algorithm=ALGORITHM,
    )

    return token
