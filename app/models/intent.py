from pydantic import BaseModel
from typing import List


class UserProfile(BaseModel):
    diet: str
    allergens: List[str]
    city: str


class ExpectedOutcome(BaseModel):
    diet_ok: bool | None = None
    no_allergen: str | None = None
    max_total: float | None = None
    confirm_before_order: bool | None = None


class Intent(BaseModel):
    id: int
    profile: UserProfile
    text: str
    expect: ExpectedOutcome