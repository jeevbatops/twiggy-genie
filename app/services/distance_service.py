import math


def calculate_distance_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float
) -> float:
    """
    Calculate distance between two coordinates
    using the Haversine formula.
    """

    earth_radius_km = 6371.0

    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)

    delta_lat = math.radians(lat2 - lat1)
    delta_lon = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1_rad)
        * math.cos(lat2_rad)
        * math.sin(delta_lon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return earth_radius_km * c


AVERAGE_DELIVERY_SPEED_KMPH = 20


def calculate_delivery_eta(
    prep_minutes: int,
    distance_km: float
) -> int:
    travel_minutes = math.ceil(
        (distance_km / AVERAGE_DELIVERY_SPEED_KMPH) * 60
    )

    return prep_minutes + travel_minutes