from sqlalchemy import Column, String, Integer, JSON, Float
from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, index=True)

    # Authentication fields; nullable to preserve evaluation-token users.
    email = Column(String(255), unique=True, index=True, nullable=True)
    password_hash = Column(String(255), nullable=True)

    # Food profile
    diet = Column(String, nullable=False)
    allergens = Column(JSON, default=list, nullable=False)
    city = Column(String, nullable=False)
    address = Column(String, nullable=False)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    default_budget = Column(Integer, default=500, nullable=False)
