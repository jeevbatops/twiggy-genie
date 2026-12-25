from pydantic import BaseModel, Field
from typing import Literal


class RegisterRequest(BaseModel):
    email: str = Field(
        min_length=6,
        max_length=255,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )
    password: str = Field(min_length=8, max_length=72)

    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str
    address: str = "Not provided"
    latitude: float | None = None
    longitude: float | None = None
    budget: int = Field(default=500, gt=0)


class LoginRequest(BaseModel):
    email: str
    password: str


class AuthResponse(BaseModel):
    token: str
    user_id: str
