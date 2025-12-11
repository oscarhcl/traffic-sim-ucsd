"""
Parking data collector for UCSD campus.
Fetches real-time parking availability from UCSD APIs.
"""
import httpx
import asyncio
from datetime import datetime
from typing import List, Dict, Optional, Any
import logging

logger = logging.getLogger(__name__)

# UCSD Parking API endpoints
UCSD_PARKING_API = "https://mobile.ucsd.edu/replatform/v1/qa/webview/parking/parking_lots.json"

# Known parking lot coordinates (not provided by API)
PARKING_COORDINATES = {
    "P406": {"lat": 32.8807, "lng": -117.2405},
    "P784": {"lat": 32.8750, "lng": -117.2320},
    "P782": {"lat": 32.8820, "lng": -117.2380},
    "P386": {"lat": 32.8890, "lng": -117.2500},
    "P704": {"lat": 32.8825, "lng": -117.2420},
    "P705": {"lat": 32.8830, "lng": -117.2430},
    "P502": {"lat": 32.8756, "lng": -117.2353},
    "P702": {"lat": 32.8789, "lng": -117.2345},
    "P208": {"lat": 32.8810, "lng": -117.2380},
    "P103": {"lat": 32.8720, "lng": -117.2290},
}


class ParkingCollector:
    """Collects parking availability data from UCSD sources."""

    def __init__(self):
        self.client = httpx.AsyncClient(timeout=30.0)
        self._last_fetch: Optional[datetime] = None
        self._cache: Dict[str, Any] = {}
        self._lot_info: Dict[str, Dict] = {}

    async def fetch_from_api(self) -> List[Dict]:
        """Fetch parking data from UCSD mobile API."""
        try:
            # Step 1: Get list of parking lots
            response = await self.client.get(UCSD_PARKING_API)
            response.raise_for_status()
            lots_data = response.json()

            if not isinstance(lots_data, list):
                logger.error("Expected list from API")
                return []

            self._last_fetch = datetime.now()

            # Step 2: Fetch availability for each lot (in parallel)
            lots = []
            tasks = []

            for lot_info in lots_data:
                lot_id = lot_info.get("LocationId", "")
                if lot_id and lot_info.get("LocationEndpoint"):
                    tasks.append(self._fetch_lot_availability(lot_info))

            # Run all availability fetches in parallel
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for result in results:
                if isinstance(result, dict) and result:
                    lots.append(result)

            logger.info(f"Fetched {len(lots)} parking lots with availability")
            return lots

        except httpx.HTTPError as e:
            logger.error(f"Failed to fetch parking data: {e}")
            return []
        except Exception as e:
            logger.error(f"Error parsing parking data: {e}")
            return []

    async def _fetch_lot_availability(self, lot_info: Dict) -> Optional[Dict]:
        """Fetch availability for a single parking lot."""
        lot_id = lot_info.get("LocationId", "unknown")
        endpoint = lot_info.get("LocationEndpoint", "")
        provider = lot_info.get("LocationProvider", "")

        try:
            # Different providers have different API formats
            if provider == "Parking Logix":
                # Parking Logix requires location ID in request
                response = await self.client.post(
                    endpoint,
                    json={"locationId": lot_id},
                    timeout=10.0,
                )
            else:
                # Visionful and others use GET
                response = await self.client.get(endpoint, timeout=10.0)

            if response.status_code == 200:
                data = response.json()
                return self._normalize_lot(lot_info, data)

        except Exception as e:
            logger.debug(f"Failed to fetch availability for {lot_id}: {e}")

        # Return lot info without live availability
        return self._normalize_lot(lot_info, None)

    def _normalize_lot(self, lot_info: Dict, availability_data: Optional[Dict]) -> Dict:
        """Normalize parking lot data to standard format."""
        lot_id = lot_info.get("LocationId", "unknown")

        # Get coordinates from our known list or use defaults
        coords = PARKING_COORDINATES.get(lot_id, {"lat": 32.88, "lng": -117.234})

        # Extract availability if provided
        capacity = 0
        available = 0
        percent_full = 0.0

        if availability_data:
            # Try different field names used by different providers
            capacity = availability_data.get("capacity", availability_data.get("totalSpaces", 0))
            available = availability_data.get("available", availability_data.get("availableSpaces", 0))

            if capacity > 0:
                percent_full = round(((capacity - available) / capacity) * 100, 2)

        # Get spot types
        spot_types = lot_info.get("LocationSpotTypes", ["S"])
        lot_type = spot_types[0] if spot_types else "S"

        return {
            "id": lot_id,
            "name": lot_info.get("LocationName", f"Lot {lot_id}"),
            "context": lot_info.get("LocationContext", ""),
            "location": coords,
            "capacity": capacity,
            "available": available,
            "percent_full": percent_full,
            "lot_type": lot_type,
            "provider": lot_info.get("LocationProvider", "unknown"),
            "last_updated": datetime.now().isoformat(),
        }

    async def get_current_availability(self) -> List[Dict]:
        """Get current parking availability, using cache if recent."""
        # Return cached data if less than 1 minute old
        if self._last_fetch and self._cache:
            age = (datetime.now() - self._last_fetch).total_seconds()
            if age < 60:
                return list(self._cache.values())

        lots = await self.fetch_from_api()

        # If API fails, returns no data, or returns data with all zero capacities, use mock data
        # The UCSD API often returns lot info without availability data
        has_valid_data = lots and any(lot.get("capacity", 0) > 0 for lot in lots)
        if not has_valid_data:
            logger.info("Using mock parking data (API returned no valid availability)")
            lots = self._get_mock_data()

        # Update cache
        self._cache = {lot["id"]: lot for lot in lots}

        return lots

    def _get_mock_data(self) -> List[Dict]:
        """Return mock parking data for development/testing."""
        import random

        # UCSD parking lots with coordinates verified from OpenStreetMap
        # Only includes lots with confirmed coordinates
        mock_lots = [
            # === PARKING STRUCTURES (from OSM with verified coordinates) ===
            {
                "id": "Athena",
                "name": "Athena Parking Structure",
                "location": {"lat": 32.8792598, "lng": -117.2216855},
                "capacity": 1279,
                "lot_type": "S",
            },
            {
                "id": "Gilman",
                "name": "Gilman Parking Structure",
                "location": {"lat": 32.8775882, "lng": -117.2336831},
                "capacity": 500,
                "lot_type": "S",
            },
            {
                "id": "Hopkins",
                "name": "Hopkins Parking Structure",
                "location": {"lat": 32.8837915, "lng": -117.2393593},
                "capacity": 1395,
                "lot_type": "S",
            },
            {
                "id": "Pangea",
                "name": "Pangea Parking Structure",
                "location": {"lat": 32.8842428, "lng": -117.2430954},
                "capacity": 961,
                "lot_type": "S",
            },
            {
                "id": "Scholars",
                "name": "Scholars Parking Structure",
                "location": {"lat": 32.8803346, "lng": -117.2416709},
                "capacity": 1200,
                "lot_type": "S",
            },
            {
                "id": "South",
                "name": "South Parking Structure",
                "location": {"lat": 32.8740136, "lng": -117.2371457},
                "capacity": 800,
                "lot_type": "S",
            },
            # === SURFACE LOTS (from OSM with verified coordinates) ===
            # SIO/Scripps Area
            {
                "id": "P001",
                "name": "P001",
                "location": {"lat": 32.8644185, "lng": -117.2538478},
                "capacity": 100,
                "lot_type": "S",
            },
            {
                "id": "P002",
                "name": "P002",
                "location": {"lat": 32.8637622, "lng": -117.2543243},
                "capacity": 80,
                "lot_type": "S",
            },
            {
                "id": "P003",
                "name": "P003",
                "location": {"lat": 32.8638751, "lng": -117.2537981},
                "capacity": 80,
                "lot_type": "S",
            },
            {
                "id": "P007",
                "name": "P007",
                "location": {"lat": 32.8666603, "lng": -117.253548},
                "capacity": 60,
                "lot_type": "S",
            },
            {
                "id": "P008",
                "name": "P008",
                "location": {"lat": 32.8670603, "lng": -117.2531164},
                "capacity": 60,
                "lot_type": "S",
            },
            {
                "id": "P010",
                "name": "P010",
                "location": {"lat": 32.8687316, "lng": -117.252922},
                "capacity": 50,
                "lot_type": "S",
            },
            {
                "id": "P011",
                "name": "P011",
                "location": {"lat": 32.8695641, "lng": -117.2526881},
                "capacity": 50,
                "lot_type": "S",
            },
            {
                "id": "P012",
                "name": "P012",
                "location": {"lat": 32.869914, "lng": -117.2521595},
                "capacity": 50,
                "lot_type": "S",
            },
            {
                "id": "P013",
                "name": "P013",
                "location": {"lat": 32.8701755, "lng": -117.2519445},
                "capacity": 50,
                "lot_type": "S",
            },
            {
                "id": "P014",
                "name": "P014",
                "location": {"lat": 32.8695501, "lng": -117.2512422},
                "capacity": 50,
                "lot_type": "S",
            },
            {
                "id": "P016",
                "name": "P016",
                "location": {"lat": 32.8672929, "lng": -117.2514538},
                "capacity": 50,
                "lot_type": "S",
            },
            {
                "id": "P017",
                "name": "P017",
                "location": {"lat": 32.8656902, "lng": -117.2487028},
                "capacity": 60,
                "lot_type": "S",
            },
            # Central/East Campus Lots
            {
                "id": "P206",
                "name": "P206",
                "location": {"lat": 32.8794212, "lng": -117.2400597},
                "capacity": 100,
                "lot_type": "S",
            },
            {
                "id": "P302",
                "name": "P302",
                "location": {"lat": 32.8813369, "lng": -117.2418387},
                "capacity": 80,
                "lot_type": "S",
            },
            {
                "id": "P401",
                "name": "P401",
                "location": {"lat": 32.8794723, "lng": -117.2295272},
                "capacity": 100,
                "lot_type": "V",
            },
            {
                "id": "P406",
                "name": "P406",
                "location": {"lat": 32.8785299, "lng": -117.2304934},
                "capacity": 150,
                "lot_type": "S",
            },
            {
                "id": "P503",
                "name": "P503",
                "location": {"lat": 32.8822998, "lng": -117.2357689},
                "capacity": 100,
                "lot_type": "S",
            },
            {
                "id": "P506",
                "name": "P506",
                "location": {"lat": 32.8811412, "lng": -117.2322344},
                "capacity": 120,
                "lot_type": "S",
            },
            {
                "id": "P507",
                "name": "P507",
                "location": {"lat": 32.8808182, "lng": -117.232858},
                "capacity": 80,
                "lot_type": "S",
            },
            {
                "id": "P508",
                "name": "P508",
                "location": {"lat": 32.8803745, "lng": -117.2334695},
                "capacity": 100,
                "lot_type": "S",
            },
            {
                "id": "P510",
                "name": "P510",
                "location": {"lat": 32.8814201, "lng": -117.2299566},
                "capacity": 150,
                "lot_type": "S",
            },
            {
                "id": "P610",
                "name": "P610",
                "location": {"lat": 32.8749627, "lng": -117.2379024},
                "capacity": 80,
                "lot_type": "S",
            },
            {
                "id": "P701",
                "name": "P701",
                "location": {"lat": 32.881073, "lng": -117.2273225},
                "capacity": 403,
                "lot_type": "S",
            },
            {
                "id": "P702",
                "name": "P702",
                "location": {"lat": 32.8817095, "lng": -117.2244673},
                "capacity": 200,
                "lot_type": "S",
            },
            {
                "id": "P705",
                "name": "P705",
                "location": {"lat": 32.880919, "lng": -117.2195779},
                "capacity": 150,
                "lot_type": "S",
            },
            {
                "id": "P760",
                "name": "P760",
                "location": {"lat": 32.8803664, "lng": -117.222685},
                "capacity": 252,
                "lot_type": "S",
            },
            # North Campus
            {
                "id": "P384",
                "name": "P384 (SIO)",
                "location": {"lat": 32.8683302, "lng": -117.2510621},
                "capacity": 100,
                "lot_type": "S",
            },
        ]

        # Add random availability based on time of day
        hour = datetime.now().hour
        base_occupancy = self._get_base_occupancy(hour)

        for lot in mock_lots:
            # Add some randomness
            occupancy = base_occupancy + random.uniform(-0.1, 0.1)
            occupancy = max(0.1, min(0.95, occupancy))

            occupied = int(lot["capacity"] * occupancy)
            lot["available"] = lot["capacity"] - occupied
            lot["percent_full"] = round(occupancy * 100, 2)
            lot["last_updated"] = datetime.now().isoformat()
            lot["context"] = f"Lot {lot['id']}"
            lot["provider"] = "mock"

        return mock_lots

    def _get_base_occupancy(self, hour: int) -> float:
        """Get base occupancy rate for a given hour."""
        # Typical university parking pattern
        occupancy_by_hour = {
            0: 0.15, 1: 0.12, 2: 0.10, 3: 0.10, 4: 0.10, 5: 0.12,
            6: 0.20, 7: 0.45, 8: 0.70, 9: 0.85, 10: 0.90, 11: 0.88,
            12: 0.85, 13: 0.82, 14: 0.78, 15: 0.72, 16: 0.60, 17: 0.45,
            18: 0.35, 19: 0.28, 20: 0.22, 21: 0.18, 22: 0.16, 23: 0.15,
        }
        return occupancy_by_hour.get(hour, 0.5)

    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()


# Global collector instance
_collector: Optional[ParkingCollector] = None


def get_parking_collector() -> ParkingCollector:
    """Get or create the global parking collector."""
    global _collector
    if _collector is None:
        _collector = ParkingCollector()
    return _collector
