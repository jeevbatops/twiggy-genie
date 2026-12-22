
from fastapi import FastAPI, HTTPException
from app.api.cart import router as cart_router
from app.services.data_loader import load_all_data
from app.api.orders import router as orders_router
from app.core.database import Base, engine
from app.models.user import User
from app.api.auth import router as auth_router
from app.models import (
    User,
    CartRecord,
    ConfirmationRecord,
    OrderRecord,
)

app = FastAPI(
    title="Twiggy Commerce API",
    description="Backend API for the Twiggy Genie food ordering platform",
    version="1.0.0"
)
Base.metadata.create_all(bind=engine)

app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(auth_router)

data = load_all_data()
restaurants = data["restaurants"]
dishes = data["dishes"]
intents = data["intents"]


@app.get("/")
def root():
    return {
        "message": "Welcome to Twiggy Commerce API",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.get("/api/restaurants")
def get_restaurants(city: str | None = None):
    results = restaurants

    if city:
        results = [
            restaurant for restaurant in results
            if restaurant.city.lower() == city.lower()
        ]

    return {
        "count": len(results),
        "restaurants": results
    }


@app.get("/api/restaurants/{restaurant_id}")
def get_restaurant(restaurant_id: str):
    for restaurant in restaurants:
        if restaurant.id == restaurant_id:
            return restaurant

    raise HTTPException(
        status_code=404,
        detail="Restaurant not found"
    )



@app.get("/api/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    veg_type: str | None = None,
    max_price: float | None = None,
    jain_friendly: bool | None = None
):
    restaurant = next(
        (r for r in restaurants if r.id == restaurant_id),
        None
    )

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    menu = [
        dish for dish in dishes
        if dish.restaurant_id == restaurant_id
    ]

    if veg_type:
        menu = [
            dish for dish in menu
            if dish.veg_type.lower() == veg_type.lower()
        ]

    if max_price is not None:
        menu = [
            dish for dish in menu
            if dish.price <= max_price
        ]

    if jain_friendly is not None:
        menu = [
            dish for dish in menu
            if dish.jain_friendly == jain_friendly
        ]

    return {
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant.name,
        "count": len(menu),
        "menu": menu
    }

