
from fastapi import FastAPI, HTTPException
from app.api.cart import router as cart_router
from app.services.data_loader import load_all_data
from app.api.orders import router as orders_router
from app.core.database import Base, engine
from app.models.user import User
from app.api.auth import router as auth_router
from fastapi import FastAPI, HTTPException, Depends
from app.core.security import get_current_user
from contextlib import asynccontextmanager
from app.mcp.server import mcp
from fastapi.responses import FileResponse
from pathlib import Path
from app.models import (
    User,
    CartRecord,
    ConfirmationRecord,
    OrderRecord,
)
from app.services.distance_service import (
    calculate_distance_km,
    calculate_delivery_eta
)
from app.api.genie import router as genie_router

from mcp.server.transport_security import TransportSecuritySettings

mcp_app = mcp.streamable_http_app(
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "localhost",
            "localhost:*",
            "127.0.0.1",
            "127.0.0.1:*",
            "testserver",
            "twiggy-genie-ojym.onrender.com",
            "twiggy-genie-ojym.onrender.com:*",
        ],
        validate_host=True,
    )
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield

app = FastAPI(
    title="Twiggy Commerce API",
    description="Backend API for the Twiggy Genie food ordering platform",
    version="1.0.0",
    lifespan=lifespan
)
Base.metadata.create_all(bind=engine)

app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(auth_router)
app.include_router(genie_router)

data = load_all_data()
restaurants = data["restaurants"]
dishes = data["dishes"]
intents = data["intents"]


@app.get("/")
def root():
    return FileResponse(
        Path(__file__).parent / "static" / "index.html"
    )


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.get("/api/restaurants")
def get_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    veg_only: bool | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    is_open: bool | None = None,
    max_eta: int | None = None,
    user=Depends(get_current_user)
):
    results = restaurants
    restaurant_eta = {}

    if city:
        results = [
            r for r in results
            if r.city.lower() == city.lower()
        ]

    if cuisine:
        results = [
            r for r in results
            if cuisine.lower() in r.cuisine.lower()
        ]

    if min_rating is not None:
        results = [
            r for r in results
            if r.rating >= min_rating
        ]

    if is_open is not None:
        results = [
            r for r in results
            if r.is_open == is_open
        ]

    filtered_results = []



    for restaurant in results:
        matching_dishes = [
            dish for dish in dishes
            if dish.restaurant_id == restaurant.id
            and (not veg_only or dish.veg_type.lower() == "veg")
            and (max_price is None or dish.price <= max_price)
        ]

        if not matching_dishes:
            continue

        eta = None

        if user.latitude is not None and user.longitude is not None:
            distance = calculate_distance_km(
                user.latitude,
                user.longitude,
                restaurant.lat,
                restaurant.lng,
            )

            quickest = min(
                matching_dishes,
                key=lambda dish: dish.prep_minutes,
            )

            eta = calculate_delivery_eta(
                quickest.prep_minutes,
                distance,
            )

        if max_eta is not None and (
            eta is None or eta > max_eta
        ):
            continue

        filtered_results.append({
            **restaurant.model_dump(),
            "estimated_delivery_minutes": eta,
        })

    return {
        "count": len(filtered_results),
        "restaurants": filtered_results,
    }

    return {
        "count": len(filtered_results),
        "restaurants": [
            {
                **restaurant.model_dump(),
                "estimated_delivery_minutes": restaurant_eta.get(
                    restaurant.id
                )
            }
            for restaurant in filtered_results
        ]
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

@app.get("/genie")
def genie_interface():
    return FileResponse(
        Path(__file__).parent / "static" / "index.html"
    )

app.mount("/", mcp_app)