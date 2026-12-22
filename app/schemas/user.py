from pydantic import BaseModel, Field
from typing import Literal


class EvalTokenRequest(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: int = Field(gt=0)
    address: str = "Not provided"
    latitude: float | None = None
    longitude: float | None = None


class EvalTokenResponse(BaseModel):
    token: str