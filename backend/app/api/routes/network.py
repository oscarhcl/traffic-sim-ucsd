from fastapi import APIRouter
from pathlib import Path
import json

from app.core.config import get_settings

router = APIRouter()
settings = get_settings()

NETWORK_GEOJSON = Path("/app/network/generated/network.geojson")


@router.get("/roads")
async def get_road_network():
    """Get road network as GeoJSON."""
    if NETWORK_GEOJSON.exists():
        try:
            with open(NETWORK_GEOJSON) as f:
                geojson = json.load(f)
            geojson["bounds"] = {
                "north": settings.ucsd_north,
                "south": settings.ucsd_south,
                "east": settings.ucsd_east,
                "west": settings.ucsd_west,
            }
            return geojson
        except Exception:
            pass

    return {
        "type": "FeatureCollection",
        "features": [],
        "bounds": {
            "north": settings.ucsd_north,
            "south": settings.ucsd_south,
            "east": settings.ucsd_east,
            "west": settings.ucsd_west,
        },
    }


@router.get("/parking-locations")
async def get_parking_locations():
    """Get parking lot locations as GeoJSON."""
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [-117.2353, 32.8756],
                },
                "properties": {
                    "id": "P502",
                    "name": "Hopkins Parking Structure",
                    "capacity": 1200,
                },
            },
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [-117.2420, 32.8825],
                },
                "properties": {
                    "id": "P704",
                    "name": "Pangea Parking Structure",
                    "capacity": 800,
                },
            },
        ],
    }


@router.get("/config")
async def get_map_config():
    """Get map configuration for frontend."""
    return {
        "center": {
            "lat": settings.ucsd_center_lat,
            "lng": settings.ucsd_center_lon,
        },
        "zoom": 15,
        "bounds": {
            "north": settings.ucsd_north,
            "south": settings.ucsd_south,
            "east": settings.ucsd_east,
            "west": settings.ucsd_west,
        },
    }
