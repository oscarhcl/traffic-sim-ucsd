"""
Traffic Simulation Manager with realistic vehicle behavior and parking integration.

Features:
- Vehicles spawn at map border entry points
- Vehicles have purposes: seek parking OR drive through campus
- Parking seekers route toward parking lots and park
- Drive-through vehicles route from entry to exit
- Car-following model (no overtaking on single lanes)
- Speed limit awareness with realistic variation
- Parking lot occupancy tracked by simulation
"""

from typing import Optional, List, Dict, Any, Tuple, Set
import csv
from datetime import datetime
from pathlib import Path
from enum import Enum
import asyncio
import random
import math
import json
import logging
import heapq
from collections import defaultdict

logger = logging.getLogger(__name__)

# Network file path
NETWORK_GEOJSON = Path("/app/network/generated/network.geojson")

# Parking data CSV path
PARKING_DATA_CSV = Path("/app/parkingdata.csv")

# Map bounds for UCSD campus (slightly larger than network to detect border edges)
MAP_BOUNDS = {
    "north": 32.8960,   # Extended to match new extraction bounds
    "south": 32.8610,
    "east": -117.2140,
    "west": -117.2530
}

# Border tolerance for detecting entry/exit points (~200m)
BORDER_TOLERANCE = 0.002

# Through-traffic road names (vehicles pass through without seeking parking)
THROUGH_TRAFFIC_ROADS = [
    "Genesee Avenue",
    "Genesee Ave",
    "Interstate 5",
    "I-5",
    "North Torrey Pines Road",
    "Torrey Pines Road",
    "La Jolla Village Drive",
    "Gilman Drive",
]

# Default speed limits by road type (km/h)
DEFAULT_SPEED_LIMITS = {
    "motorway": 104,      # ~65 mph
    "motorway_link": 72,  # ~45 mph
    "trunk": 88,          # ~55 mph
    "trunk_link": 64,     # ~40 mph
    "primary": 72,        # ~45 mph
    "primary_link": 56,   # ~35 mph
    "secondary": 56,      # ~35 mph
    "secondary_link": 48, # ~30 mph
    "tertiary": 48,       # ~30 mph
    "tertiary_link": 40,  # ~25 mph
    "residential": 40,    # ~25 mph
    "service": 24,        # ~15 mph
    "unclassified": 40,   # ~25 mph
}


class VehiclePurpose(Enum):
    """Purpose of a vehicle entering campus."""
    PARKING = "parking"        # Looking for parking (student/staff)
    DRIVE_THROUGH = "through"  # Just passing through campus


class RoadEdge:
    """Represents a road segment with all its properties."""

    def __init__(self, idx: int, coords: List[Tuple[float, float]], properties: Dict):
        self.idx = idx
        self.coords = coords  # List of (lat, lng) tuples
        self.properties = properties

        # Extract properties
        self.highway = properties.get("highway", "unclassified")
        if isinstance(self.highway, list):
            self.highway = self.highway[0]

        self.name = properties.get("name", "")
        self.oneway = properties.get("oneway", False)

        # Get lanes
        lanes = properties.get("lanes", 1)
        if isinstance(lanes, list):
            lanes = lanes[0]
        try:
            self.lanes = int(lanes) if lanes else 1
        except (ValueError, TypeError):
            self.lanes = 1

        # Get speed limit (km/h to m/s)
        speed_kph = properties.get("speed_kph")
        if speed_kph:
            self.speed_limit = speed_kph / 3.6  # Convert to m/s
        else:
            self.speed_limit = DEFAULT_SPEED_LIMITS.get(self.highway, 40) / 3.6

        # Calculate length in meters (approximate)
        self.length = self._calculate_length()

        # Start and end points
        self.start = coords[0] if coords else (0, 0)
        self.end = coords[-1] if coords else (0, 0)

        # Center point for distance calculations
        self.center = self._calculate_center()

    def _calculate_length(self) -> float:
        """Calculate edge length in meters."""
        total = 0.0
        for i in range(len(self.coords) - 1):
            total += self._haversine(self.coords[i], self.coords[i + 1])
        return total

    def _calculate_center(self) -> Tuple[float, float]:
        """Calculate center point of edge."""
        if not self.coords:
            return (0, 0)
        mid_idx = len(self.coords) // 2
        return self.coords[mid_idx]

    @staticmethod
    def _haversine(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
        """Calculate distance between two lat/lng points in meters."""
        R = 6371000  # Earth radius in meters
        lat1, lon1 = math.radians(p1[0]), math.radians(p1[1])
        lat2, lon2 = math.radians(p2[0]), math.radians(p2[1])

        dlat = lat2 - lat1
        dlon = lon2 - lon1

        a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
        c = 2 * math.asin(math.sqrt(a))

        return R * c

    def is_at_border(self, point: Tuple[float, float]) -> bool:
        """Check if a point is at the map border."""
        lat, lng = point
        return (
            abs(lat - MAP_BOUNDS["north"]) < BORDER_TOLERANCE or
            abs(lat - MAP_BOUNDS["south"]) < BORDER_TOLERANCE or
            abs(lng - MAP_BOUNDS["east"]) < BORDER_TOLERANCE or
            abs(lng - MAP_BOUNDS["west"]) < BORDER_TOLERANCE
        )


class ParkingLot:
    """Represents a parking lot in the simulation."""

    def __init__(self, lot_id: str, name: str, location: Dict[str, float],
                 capacity: int, lot_type: str = "S"):
        self.id = lot_id
        self.name = name
        self.lat = location["lat"]
        self.lng = location["lng"]
        self.capacity = capacity
        self.lot_type = lot_type

        # Simulation state - start empty (0 cars parked)
        self.occupied = 0
        self.parked_vehicles: Set[str] = set()

        # Nearest road edge (set during initialization)
        self.nearest_edge_idx: Optional[int] = None
        self.distance_to_edge: float = float('inf')

    @property
    def available(self) -> int:
        return max(0, self.capacity - self.occupied)

    @property
    def percent_full(self) -> float:
        if self.capacity == 0:
            return 0.0
        return round((self.occupied / self.capacity) * 100, 2)

    def is_full(self) -> bool:
        return self.occupied >= self.capacity

    def park_vehicle(self, vehicle_id: str) -> bool:
        """Park a vehicle in this lot. Returns True if successful."""
        if self.is_full():
            return False
        self.parked_vehicles.add(vehicle_id)
        self.occupied = len(self.parked_vehicles)
        return True

    def remove_vehicle(self, vehicle_id: str) -> bool:
        """Remove a parked vehicle from this lot."""
        if vehicle_id in self.parked_vehicles:
            self.parked_vehicles.remove(vehicle_id)
            self.occupied = len(self.parked_vehicles)
            return True
        return False

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API response."""
        return {
            "id": self.id,
            "name": self.name,
            "location": {"lat": self.lat, "lng": self.lng},
            "capacity": self.capacity,
            "available": self.available,
            "percent_full": self.percent_full,
            "lot_type": self.lot_type,
            "last_updated": datetime.now().isoformat(),
        }


class RoadNetwork:
    """Manages the road network graph with connectivity."""

    def __init__(self):
        self.edges: List[RoadEdge] = []
        self.loaded = False

        # Connectivity: point -> list of edge indices that start/end there
        self.connections_from: Dict[Tuple[float, float], List[int]] = defaultdict(list)
        self.connections_to: Dict[Tuple[float, float], List[int]] = defaultdict(list)

        # Entry and exit points at map borders
        self.entry_points: List[Tuple[int, bool]] = []  # (edge_idx, starts_at_border)
        self.exit_points: List[Tuple[int, bool]] = []   # (edge_idx, ends_at_border)

    def load(self):
        """Load road network from GeoJSON file."""
        if self.loaded:
            return

        if not NETWORK_GEOJSON.exists():
            logger.warning(f"Network file not found: {NETWORK_GEOJSON}")
            return

        try:
            with open(NETWORK_GEOJSON) as f:
                geojson = json.load(f)

            for i, feature in enumerate(geojson.get("features", [])):
                geometry = feature.get("geometry", {})
                properties = feature.get("properties", {})

                if geometry.get("type") == "LineString":
                    coords_raw = geometry.get("coordinates", [])
                    if len(coords_raw) >= 2:
                        # Convert [lng, lat] to (lat, lng)
                        coords = [(c[1], c[0]) for c in coords_raw]

                        edge = RoadEdge(i, coords, properties)
                        self.edges.append(edge)

                        # Build connectivity graph
                        start_key = self._round_point(edge.start)
                        end_key = self._round_point(edge.end)

                        self.connections_from[start_key].append(i)
                        self.connections_to[end_key].append(i)

                        # Identify border entry/exit points
                        if edge.is_at_border(edge.start):
                            self.entry_points.append((i, True))
                        if edge.is_at_border(edge.end):
                            self.exit_points.append((i, False))

            self.loaded = True
            logger.info(f"Loaded road network: {len(self.edges)} edges, "
                       f"{len(self.entry_points)} entry points, "
                       f"{len(self.exit_points)} exit points")

        except Exception as e:
            logger.error(f"Failed to load road network: {e}")

    def _round_point(self, point: Tuple[float, float], precision: int = 5) -> Tuple[float, float]:
        """Round a point for use as a dictionary key."""
        return (round(point[0], precision), round(point[1], precision))

    def get_entry_edge(self) -> Optional[RoadEdge]:
        """Get a random entry edge at the map border."""
        if not self.entry_points:
            # Fallback: return any edge
            return random.choice(self.edges) if self.edges else None

        edge_idx, _ = random.choice(self.entry_points)
        return self.edges[edge_idx]

    def get_connected_edges(self, edge: RoadEdge, at_end: bool = True) -> List[RoadEdge]:
        """Get edges connected to the given edge.

        Only allows forward travel on edges - vehicles can only enter an edge
        from its start point and exit from its end point. This enforces
        one-way restrictions since bidirectional roads are now represented
        as two separate offset edges (one for each direction).
        """
        point = edge.end if at_end else edge.start
        point_key = self._round_point(point)

        connected = []
        seen_idx = {edge.idx}

        # Only find edges that START near this point (forward travel only)
        # Since bidirectional roads are now two separate edges, we don't need
        # to check connections_to for reverse travel
        for idx in self.connections_from.get(point_key, []):
            if idx not in seen_idx:
                connected.append(self.edges[idx])
                seen_idx.add(idx)

        # Also check nearby points (within tolerance) for forward connections
        tolerance = 0.0001  # ~10m
        for other_point, indices in self.connections_from.items():
            dist = math.sqrt((point[0] - other_point[0])**2 + (point[1] - other_point[1])**2)
            if dist < tolerance and other_point != point_key:
                for idx in indices:
                    if idx not in seen_idx:
                        connected.append(self.edges[idx])
                        seen_idx.add(idx)

        return connected

    def is_exit_point(self, edge: RoadEdge, at_end: bool = True) -> bool:
        """Check if this edge ends at a map border exit."""
        point = edge.end if at_end else edge.start
        return edge.is_at_border(point)

    def find_nearest_edge(self, lat: float, lng: float, prefer_connected: bool = True) -> Tuple[Optional[int], float]:
        """Find the nearest edge to a given point.

        Args:
            lat, lng: Target location
            prefer_connected: If True, prefer edges with good connectivity even if slightly farther

        Returns:
            Tuple of (edge_idx, distance)
        """
        candidates = []

        for edge in self.edges:
            dist = RoadEdge._haversine((lat, lng), edge.center)
            if dist < 300:  # Only consider edges within 300m
                candidates.append((dist, edge))

        if not candidates:
            # Fallback to absolute nearest if nothing within 300m
            min_dist = float('inf')
            nearest_idx = None
            for edge in self.edges:
                dist = RoadEdge._haversine((lat, lng), edge.center)
                if dist < min_dist:
                    min_dist = dist
                    nearest_idx = edge.idx
            return nearest_idx, min_dist

        if prefer_connected and len(candidates) > 1:
            # Score by distance and connectivity
            scored = []
            for dist, edge in candidates:
                # Check connectivity (how many edges connect to this one)
                connected = self.get_connected_edges(edge, at_end=True)
                connectivity_score = len(connected)

                # Combined score: prefer closer and better connected
                # Normalize distance: closer is better (inverse)
                # Max distance penalty for edges far away
                dist_score = max(0, 1 - dist / 300)
                conn_score = min(1, connectivity_score / 4)  # Normalize to 0-1

                # Weight: 60% distance, 40% connectivity
                total_score = dist_score * 0.6 + conn_score * 0.4
                scored.append((total_score, dist, edge))

            # Pick best scoring edge
            scored.sort(key=lambda x: -x[0])
            _, best_dist, best_edge = scored[0]
            return best_edge.idx, best_dist

        # Just return the nearest
        candidates.sort(key=lambda x: x[0])
        return candidates[0][1].idx, candidates[0][0]

    def find_path_to_edge(self, start_edge_idx: int, target_edge_idx: int,
                          max_steps: int = 500) -> Optional[List[int]]:
        """Find a path from start edge to target edge using A*."""
        if start_edge_idx == target_edge_idx:
            return [start_edge_idx]

        start_edge = self.edges[start_edge_idx]
        target_edge = self.edges[target_edge_idx]

        # Priority queue: (estimated_total_cost, actual_cost, edge_idx, path)
        target_center = target_edge.center

        def heuristic(edge: RoadEdge) -> float:
            return RoadEdge._haversine(edge.end, target_center)

        # (priority, cost, edge_idx, path)
        heap = [(heuristic(start_edge), 0, start_edge_idx, [start_edge_idx])]
        visited = set()

        while heap and len(visited) < max_steps:
            _, cost, current_idx, path = heapq.heappop(heap)

            if current_idx in visited:
                continue
            visited.add(current_idx)

            current_edge = self.edges[current_idx]

            # Check if we reached the target
            if current_idx == target_edge_idx:
                return path

            # Check if we're adjacent to target
            connected = self.get_connected_edges(current_edge, at_end=True)
            for next_edge in connected:
                if next_edge.idx == target_edge_idx:
                    return path + [target_edge_idx]

                if next_edge.idx not in visited:
                    new_cost = cost + next_edge.length
                    priority = new_cost + heuristic(next_edge)
                    heapq.heappush(heap, (priority, new_cost, next_edge.idx, path + [next_edge.idx]))

        return None  # No path found

    def get_random_exit_edge(self) -> Optional[RoadEdge]:
        """Get a random exit edge at the map border."""
        if not self.exit_points:
            return None
        edge_idx, _ = random.choice(self.exit_points)
        return self.edges[edge_idx]


class Vehicle:
    """Represents a vehicle in the simulation."""

    def __init__(self, vehicle_id: str, edge: RoadEdge, start_at_beginning: bool = True,
                 purpose: VehiclePurpose = VehiclePurpose.DRIVE_THROUGH):
        self.id = vehicle_id
        self.current_edge = edge

        # Position along current edge (0.0 to 1.0)
        self.edge_progress = 0.0 if start_at_beginning else 1.0

        # Current position in coordinates
        self.lat, self.lng = edge.coords[0] if start_at_beginning else edge.coords[-1]

        # Speed (m/s) - start at speed limit with some variation
        base_speed = edge.speed_limit
        self.speed = base_speed * random.uniform(0.85, 1.0)
        self.target_speed = self.speed

        # Heading (degrees, 0 = North, 90 = East)
        self.heading = 0.0
        self._update_heading()

        # State
        self.should_remove = False
        self.distance_traveled = 0.0

        # For car-following
        self.lane = 0  # Current lane (0 = rightmost)

        # Purpose and routing
        self.purpose = purpose
        self.target_parking_lot: Optional[str] = None  # ID of target parking lot
        self.planned_path: List[int] = []  # List of edge indices to follow
        self.is_parked = False
        self.parked_at: Optional[str] = None  # Parking lot ID where parked
        self.parked_at_step: Optional[int] = None  # Step when parked
        self.parking_duration: int = 0  # Duration in steps (randomized)

        # Anti-stuck tracking
        self.edge_entry_step: int = 0  # Step when entered current edge
        self.visited_edges: Set[int] = set()  # Recently visited edges (for loop detection)
        self.stuck_counter: int = 0  # Consecutive times unable to find new edge

    def _update_heading(self):
        """Update heading based on current position on edge."""
        coords = self.current_edge.coords
        if len(coords) < 2:
            return

        # Find current segment
        segment_idx = min(
            int(self.edge_progress * (len(coords) - 1)),
            len(coords) - 2
        )

        p1 = coords[segment_idx]
        p2 = coords[segment_idx + 1]

        dlat = p2[0] - p1[0]
        dlng = p2[1] - p1[1]

        self.heading = (math.degrees(math.atan2(dlng, dlat)) + 360) % 360

    def get_position(self) -> Tuple[float, float]:
        """Get current lat/lng position."""
        return (self.lat, self.lng)

    def update_position_from_progress(self):
        """Update lat/lng based on edge progress."""
        coords = self.current_edge.coords
        if len(coords) < 2:
            return

        # Interpolate along the edge
        total_segments = len(coords) - 1
        progress_in_segments = self.edge_progress * total_segments
        segment_idx = min(int(progress_in_segments), total_segments - 1)
        segment_progress = progress_in_segments - segment_idx

        p1 = coords[segment_idx]
        p2 = coords[segment_idx + 1]

        self.lat = p1[0] + segment_progress * (p2[0] - p1[0])
        self.lng = p1[1] + segment_progress * (p2[1] - p1[1])

        self._update_heading()


class SimulationManager:
    """
    Manages the traffic simulation with realistic vehicle behavior.

    Features:
    - Vehicles enter from map border entry points
    - Vehicles have purposes: parking seekers or drive-through
    - Parking seekers route to parking lots and park
    - Drive-through vehicles route from entry to exit
    - Car-following model prevents overtaking on single lanes
    - Vehicles follow speed limits with realistic variation
    - Parking lot occupancy tracked by simulation
    """

    def __init__(self):
        self.is_running = False
        self.is_paused = False
        self.speed_multiplier = 1.0
        self.current_step = 0
        self.day_of_week = 0  # Monday
        self.start_hour = 8
        self.traffic_multiplier = 1.0

        self._vehicles: Dict[str, Vehicle] = {}
        self._road_network = RoadNetwork()
        self._next_vehicle_id = 0

        # Simulation time step (seconds)
        self._time_step = 0.1  # 100ms per step

        # Track vehicles on each edge for car-following
        self._vehicles_on_edge: Dict[int, List[str]] = defaultdict(list)

        # Parking lots managed by simulation
        self._parking_lots: Dict[str, ParkingLot] = {}
        self._parking_lots_initialized = False

        # Cached parking data from CSV
        self._parking_csv_data: Dict[str, Dict[str, int]] = {}

    def _load_parking_csv_data(self) -> Dict[str, Dict[str, int]]:
        """Load parking data from CSV file.

        Returns dict mapping lot name to time-based occupancy:
        {"Athena": {"8AM": 633, "10AM": 487, "12PM": 431, "2PM": 391}, ...}
        """
        if self._parking_csv_data:
            return self._parking_csv_data

        if not PARKING_DATA_CSV.exists():
            logger.warning(f"Parking data CSV not found: {PARKING_DATA_CSV}")
            return {}

        try:
            with open(PARKING_DATA_CSV, 'r', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    lot_name = row.get('Row Labels', '').strip()
                    if not lot_name or lot_name == 'Grand Total':
                        continue

                    # Parse occupancy values
                    try:
                        occupancy_8am = int(row.get('Sum of 8:00 AM', 0) or 0)
                        occupancy_10am = int(row.get('Sum of 10:00 AM', 0) or 0)
                        occupancy_12pm = int(row.get('Sum of 12:00 PM', 0) or 0)
                        occupancy_2pm = int(row.get('Sum of 2:00 PM', 0) or 0)

                        self._parking_csv_data[lot_name] = {
                            '8AM': occupancy_8am,
                            '10AM': occupancy_10am,
                            '12PM': occupancy_12pm,
                            '2PM': occupancy_2pm,
                        }
                    except (ValueError, TypeError):
                        continue

            logger.info(f"Loaded parking CSV data for {len(self._parking_csv_data)} lots")
        except Exception as e:
            logger.error(f"Failed to load parking CSV: {e}")

        return self._parking_csv_data

    def _get_csv_occupancy_for_hour(self, lot_id: str, hour: int) -> int:
        """Get occupancy from CSV for a specific lot and hour.

        Maps simulation lot IDs to CSV lot names and interpolates
        between the 4 time points in the CSV.
        """
        csv_data = self._load_parking_csv_data()

        # Map simulation lot IDs to CSV lot names
        # (CSV has names like "Athena", simulation uses same IDs)
        lot_name = lot_id

        if lot_name not in csv_data:
            return 0

        lot_data = csv_data[lot_name]

        # Select column based on hour
        if hour < 9:
            return lot_data.get('8AM', 0)
        elif hour < 11:
            # Interpolate between 8AM and 10AM
            t = (hour - 8) / 2
            return int(lot_data.get('8AM', 0) * (1 - t) + lot_data.get('10AM', 0) * t)
        elif hour < 13:
            # Interpolate between 10AM and 12PM
            t = (hour - 10) / 2
            return int(lot_data.get('10AM', 0) * (1 - t) + lot_data.get('12PM', 0) * t)
        elif hour < 15:
            # Interpolate between 12PM and 2PM
            t = (hour - 12) / 2
            return int(lot_data.get('12PM', 0) * (1 - t) + lot_data.get('2PM', 0) * t)
        else:
            return lot_data.get('2PM', 0)

    def _initialize_parking_lots(self):
        """Initialize parking lots from the collector data."""
        if self._parking_lots_initialized:
            return

        # Define parking lots (same as parking_collector but with 0 occupancy)
        parking_data = [
            # === PARKING STRUCTURES ===
            {"id": "Athena", "name": "Athena Parking Structure",
             "location": {"lat": 32.8792598, "lng": -117.2216855}, "capacity": 1279, "lot_type": "S"},
            {"id": "Gilman", "name": "Gilman Parking Structure",
             "location": {"lat": 32.8775882, "lng": -117.2336831}, "capacity": 500, "lot_type": "S"},
            {"id": "Hopkins", "name": "Hopkins Parking Structure",
             "location": {"lat": 32.8837915, "lng": -117.2393593}, "capacity": 1395, "lot_type": "S"},
            {"id": "Pangea", "name": "Pangea Parking Structure",
             "location": {"lat": 32.8842428, "lng": -117.2430954}, "capacity": 961, "lot_type": "S"},
            {"id": "Scholars", "name": "Scholars Parking Structure",
             "location": {"lat": 32.8803346, "lng": -117.2416709}, "capacity": 1200, "lot_type": "S"},
            {"id": "South", "name": "South Parking Structure",
             "location": {"lat": 32.8740136, "lng": -117.2371457}, "capacity": 800, "lot_type": "S"},
            # === SURFACE LOTS ===
            {"id": "P206", "name": "P206",
             "location": {"lat": 32.8794212, "lng": -117.2400597}, "capacity": 100, "lot_type": "S"},
            {"id": "P302", "name": "P302",
             "location": {"lat": 32.8813369, "lng": -117.2418387}, "capacity": 80, "lot_type": "S"},
            {"id": "P401", "name": "P401",
             "location": {"lat": 32.8794723, "lng": -117.2295272}, "capacity": 100, "lot_type": "V"},
            {"id": "P406", "name": "P406",
             "location": {"lat": 32.8785299, "lng": -117.2304934}, "capacity": 150, "lot_type": "S"},
            {"id": "P503", "name": "P503",
             "location": {"lat": 32.8822998, "lng": -117.2357689}, "capacity": 100, "lot_type": "S"},
            {"id": "P506", "name": "P506",
             "location": {"lat": 32.8811412, "lng": -117.2322344}, "capacity": 120, "lot_type": "S"},
            {"id": "P507", "name": "P507",
             "location": {"lat": 32.8808182, "lng": -117.232858}, "capacity": 80, "lot_type": "S"},
            {"id": "P508", "name": "P508",
             "location": {"lat": 32.8803745, "lng": -117.2334695}, "capacity": 100, "lot_type": "S"},
            {"id": "P510", "name": "P510",
             "location": {"lat": 32.8814201, "lng": -117.2299566}, "capacity": 150, "lot_type": "S"},
            {"id": "P610", "name": "P610",
             "location": {"lat": 32.8749627, "lng": -117.2379024}, "capacity": 80, "lot_type": "S"},
            {"id": "P701", "name": "P701",
             "location": {"lat": 32.881073, "lng": -117.2273225}, "capacity": 403, "lot_type": "S"},
            {"id": "P702", "name": "P702",
             "location": {"lat": 32.8817095, "lng": -117.2244673}, "capacity": 200, "lot_type": "S"},
            {"id": "P705", "name": "P705",
             "location": {"lat": 32.880919, "lng": -117.2195779}, "capacity": 150, "lot_type": "S"},
            {"id": "P760", "name": "P760",
             "location": {"lat": 32.8803664, "lng": -117.222685}, "capacity": 252, "lot_type": "S"},
        ]

        total_phantom_vehicles = 0

        for data in parking_data:
            lot = ParkingLot(
                lot_id=data["id"],
                name=data["name"],
                location=data["location"],
                capacity=data["capacity"],
                lot_type=data["lot_type"]
            )

            # Find nearest road edge for this parking lot
            if self._road_network.loaded:
                edge_idx, dist = self._road_network.find_nearest_edge(lot.lat, lot.lng)
                lot.nearest_edge_idx = edge_idx
                lot.distance_to_edge = dist

            self._parking_lots[lot.id] = lot

            # Pre-populate with phantom vehicles based on CSV data
            initial_occupancy = self._get_csv_occupancy_for_hour(lot.id, self.start_hour)
            initial_occupancy = min(initial_occupancy, lot.capacity)

            for i in range(initial_occupancy):
                phantom_id = f"phantom_{lot.id}_{i}"
                lot.parked_vehicles.add(phantom_id)

            lot.occupied = len(lot.parked_vehicles)
            total_phantom_vehicles += lot.occupied

        self._parking_lots_initialized = True
        logger.info(f"Initialized {len(self._parking_lots)} parking lots with "
                   f"{total_phantom_vehicles} pre-parked vehicles from CSV")

    def get_status(self) -> Dict[str, Any]:
        """Get current simulation status."""
        status = "stopped"
        if self.is_running:
            status = "paused" if self.is_paused else "running"

        return {
            "status": status,
            "current_step": self.current_step,
            "speed_multiplier": self.speed_multiplier,
            "day_of_week": self.day_of_week,
            "hour": self.start_hour + (self.current_step // 36000),  # steps to hours
            "vehicle_count": len(self._vehicles),
            "simulated_time": self._get_simulated_time(),
        }

    def _get_simulated_time(self) -> str:
        """Calculate simulated time based on step."""
        total_seconds = self.start_hour * 3600 + int(self.current_step * self._time_step)
        hours = (total_seconds // 3600) % 24
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    def play(self, speed: Optional[float] = None):
        """Start or resume simulation."""
        if speed is not None:
            self.speed_multiplier = max(0.1, min(100.0, speed))

        if not self.is_running:
            self._start_simulation()

        self.is_paused = False

    def pause(self):
        """Pause simulation."""
        self.is_paused = True

    def stop(self):
        """Stop simulation completely."""
        self.is_running = False
        self.is_paused = False
        self._vehicles.clear()
        self._vehicles_on_edge.clear()

    def reset(self):
        """Reset simulation to initial state."""
        self.stop()
        self.current_step = 0
        self._next_vehicle_id = 0
        # Reset parking lots to empty (and re-initialize to recalculate nearest edges)
        self._parking_lots.clear()
        self._parking_lots_initialized = False

    def configure(
        self,
        day_of_week: int = 0,
        start_hour: int = 8,
        traffic_multiplier: float = 1.0,
    ):
        """Configure simulation parameters."""
        self.day_of_week = day_of_week
        self.start_hour = start_hour
        self.traffic_multiplier = traffic_multiplier

    def get_vehicles(self) -> List[Dict[str, Any]]:
        """Get current vehicle positions."""
        if self.is_running and not self.is_paused:
            # Run multiple steps based on speed multiplier
            steps = max(1, int(self.speed_multiplier))
            for _ in range(steps):
                self._step()

        return [
            {
                "id": v.id,
                "lat": v.lat,
                "lng": v.lng,
                "speed": v.speed,
                "heading": v.heading,
                "purpose": v.purpose.value,
            }
            for v in self._vehicles.values()
            if not v.is_parked  # Don't show parked vehicles
        ]

    def get_parking_lots(self) -> List[Dict[str, Any]]:
        """Get current parking lot status from simulation."""
        self._initialize_parking_lots()
        return [lot.to_dict() for lot in self._parking_lots.values()]

    def get_traffic_density(self) -> List[Dict[str, Any]]:
        """Get traffic density by road segment."""
        return []

    def get_road_network(self) -> Dict[str, Any]:
        """Get the road network GeoJSON for frontend display."""
        if not NETWORK_GEOJSON.exists():
            return {"type": "FeatureCollection", "features": []}

        try:
            with open(NETWORK_GEOJSON) as f:
                return json.load(f)
        except Exception:
            return {"type": "FeatureCollection", "features": []}

    def _start_simulation(self):
        """Initialize simulation."""
        self.is_running = True
        self.is_paused = False
        self.current_step = 0
        self._next_vehicle_id = 0
        self._vehicles.clear()
        self._vehicles_on_edge.clear()

        # Load road network
        self._road_network.load()

        if not self._road_network.edges:
            logger.warning("No road network loaded, simulation will be limited")
            return

        # Initialize parking lots with CSV-based occupancy
        # Force re-initialization on each start to get fresh CSV data
        self._parking_lots_initialized = False
        self._initialize_parking_lots()

        logger.info(f"Starting simulation with {len(self._road_network.entry_points)} entry points, "
                   f"{len(self._parking_lots)} parking lots")

        # Spawn initial vehicles at entry points
        initial_count = self._get_target_vehicle_count()
        for _ in range(min(initial_count, len(self._road_network.entry_points) * 2)):
            self._spawn_vehicle()

    def _get_target_vehicle_count(self) -> int:
        """Get target active vehicle count based on time of day.

        Based on CSV data analysis:
        - 8AM: 6186 parked → high arrival traffic before this
        - 10AM: 4137 parked → ~2049 left in 2 hours
        - 12PM: 2910 parked → ~1227 left in 2 hours
        - 2PM: 2803 parked → ~107 left in 2 hours

        This suggests:
        - Peak arrivals: 6-8 AM (to fill 6186 spots)
        - Peak departures: 8-10 AM (2049 leave)
        - Moderate departures: 10AM-2PM

        Active vehicles = arrivals + departures + through-traffic
        """
        hour = (self.start_hour + int(self.current_step * self._time_step / 3600)) % 24

        # Active vehicle counts based on CSV-derived patterns
        # Higher counts during peak arrival/departure times
        counts = {
            0: 10, 1: 5, 2: 5, 3: 5, 4: 10, 5: 30,
            6: 150, 7: 250, 8: 200, 9: 150, 10: 100, 11: 80,
            12: 70, 13: 60, 14: 50, 15: 60, 16: 80, 17: 120,
            18: 100, 19: 60, 20: 30, 21: 20, 22: 15, 23: 10,
        }

        base_count = counts.get(hour, 50)

        # Reduce on weekends
        if self.day_of_week >= 5:
            base_count = int(base_count * 0.3)

        return int(base_count * self.traffic_multiplier)

    def _get_parking_probability(self) -> float:
        """Get probability of a vehicle seeking parking based on time."""
        hour = (self.start_hour + int(self.current_step * self._time_step / 3600)) % 24

        # Higher parking probability during class hours
        # Morning rush: 7-10 AM (high parking demand)
        # Midday: moderate
        # Afternoon rush: 3-6 PM (people leaving, lower parking demand)
        # Evening: low
        probabilities = {
            0: 0.1, 1: 0.1, 2: 0.1, 3: 0.1, 4: 0.1, 5: 0.2,
            6: 0.5, 7: 0.8, 8: 0.85, 9: 0.8, 10: 0.7, 11: 0.6,
            12: 0.5, 13: 0.5, 14: 0.4, 15: 0.3, 16: 0.2, 17: 0.15,
            18: 0.2, 19: 0.3, 20: 0.2, 21: 0.15, 22: 0.1, 23: 0.1,
        }

        base_prob = probabilities.get(hour, 0.5)

        # Lower probability on weekends
        if self.day_of_week >= 5:
            base_prob *= 0.3

        return base_prob

    def _spawn_vehicle(self) -> Optional[Vehicle]:
        """Spawn a new vehicle at a border entry point."""
        entry_edge = self._road_network.get_entry_edge()
        if not entry_edge:
            return None

        vehicle_id = f"veh_{self._next_vehicle_id}"
        self._next_vehicle_id += 1

        # Determine if we start at beginning or end of edge based on entry point
        start_at_beginning = entry_edge.is_at_border(entry_edge.start)

        # Check if entry edge is on a through-traffic road
        is_through_traffic_road = self._is_through_traffic_road(entry_edge)

        # Determine vehicle purpose
        if is_through_traffic_road:
            # Through-traffic roads: 70% drive-through, 30% parking seekers
            if random.random() < 0.70:
                purpose = VehiclePurpose.DRIVE_THROUGH
            else:
                purpose = VehiclePurpose.PARKING
        else:
            # Internal roads: use time-based parking probability
            parking_prob = self._get_parking_probability()
            if random.random() < parking_prob:
                purpose = VehiclePurpose.PARKING
            else:
                purpose = VehiclePurpose.DRIVE_THROUGH

        vehicle = Vehicle(vehicle_id, entry_edge, start_at_beginning, purpose)

        # Plan route based on purpose
        if purpose == VehiclePurpose.PARKING:
            self._plan_parking_route(vehicle)
        else:
            self._plan_drive_through_route(vehicle)

        self._vehicles[vehicle_id] = vehicle
        self._vehicles_on_edge[entry_edge.idx].append(vehicle_id)

        return vehicle

    def _is_through_traffic_road(self, edge: RoadEdge) -> bool:
        """Check if an edge is on a major through-traffic road."""
        road_name = edge.name
        if not road_name:
            return False

        # Handle cases where name might be a list
        if isinstance(road_name, list):
            road_name = road_name[0] if road_name else ""

        road_name_lower = road_name.lower()

        for through_road in THROUGH_TRAFFIC_ROADS:
            if through_road.lower() in road_name_lower:
                return True

        # Also check highway type for motorways/trunks
        if edge.highway in ["motorway", "motorway_link", "trunk", "trunk_link"]:
            return True

        return False

    def _plan_parking_route(self, vehicle: Vehicle):
        """Plan a route to a parking lot for a parking-seeking vehicle."""
        # Find available parking lots
        available_lots = [lot for lot in self._parking_lots.values()
                         if not lot.is_full() and lot.nearest_edge_idx is not None]

        if not available_lots:
            # No parking available, become drive-through
            vehicle.purpose = VehiclePurpose.DRIVE_THROUGH
            self._plan_drive_through_route(vehicle)
            return

        # Choose a parking lot (weighted by proximity, availability, and capacity)
        current_pos = vehicle.get_position()

        # Calculate scores for each lot
        lot_scores = []
        for lot in available_lots:
            dist = RoadEdge._haversine(current_pos, (lot.lat, lot.lng))
            availability = lot.available / lot.capacity

            # Distance score: use softer penalty (sqrt) so far lots still get chosen
            # Normalize to 0-1 range assuming max realistic distance of 3000m
            dist_score = max(0, 1 - math.sqrt(dist / 3000))

            # Availability score: prefer lots with more available spaces
            avail_score = availability

            # Capacity bonus: larger lots are often preferred destinations
            capacity_score = min(1, lot.capacity / 1000)

            # Combined score with weights
            score = dist_score * 0.4 + avail_score * 0.4 + capacity_score * 0.2

            # Add small random factor for variety
            score *= random.uniform(0.8, 1.2)

            lot_scores.append((score, lot))

        # Weighted random selection from top 10 lots
        lot_scores.sort(key=lambda x: x[0], reverse=True)
        top_lots = lot_scores[:10]
        weights = [max(0.1, score) for score, _ in top_lots]  # Minimum weight for variety
        total = sum(weights)
        weights = [w/total for w in weights]

        selected_lot = random.choices([lot for _, lot in top_lots], weights=weights)[0]
        vehicle.target_parking_lot = selected_lot.id

        # Find path to parking lot
        if selected_lot.nearest_edge_idx is not None:
            path = self._road_network.find_path_to_edge(
                vehicle.current_edge.idx,
                selected_lot.nearest_edge_idx
            )
            if path:
                vehicle.planned_path = path[1:]  # Exclude current edge

    def _plan_drive_through_route(self, vehicle: Vehicle):
        """Plan a route through campus to an exit."""
        # Find a random exit edge
        exit_edge = self._road_network.get_random_exit_edge()
        if exit_edge and exit_edge.idx != vehicle.current_edge.idx:
            path = self._road_network.find_path_to_edge(
                vehicle.current_edge.idx,
                exit_edge.idx
            )
            if path:
                vehicle.planned_path = path[1:]  # Exclude current edge

    def _step(self):
        """Advance simulation by one time step."""
        if not self.is_running or self.is_paused:
            return

        self.current_step += 1

        # Update all vehicles
        vehicles_to_remove = []

        for vehicle in list(self._vehicles.values()):
            if vehicle.is_parked:
                # Check if parking duration expired
                if (vehicle.parked_at_step is not None and
                    self.current_step - vehicle.parked_at_step >= vehicle.parking_duration):
                    self._unpark_vehicle(vehicle)
                continue  # Skip further updates for (still) parked vehicles

            self._update_vehicle(vehicle)

            if vehicle.should_remove:
                vehicles_to_remove.append(vehicle.id)

        # Remove vehicles that have exited
        for vid in vehicles_to_remove:
            self._remove_vehicle(vid)

        # Spawn new vehicles to maintain target count
        if self.current_step % 50 == 0:  # Every 5 seconds
            self._adjust_vehicle_count()

        # Spawn departing vehicles from pre-parked population
        if self.current_step % 100 == 0:  # Every 10 seconds
            self._spawn_departing_vehicles()

    def _update_vehicle(self, vehicle: Vehicle):
        """Update a single vehicle's position."""
        edge = vehicle.current_edge

        # Check if stuck on same edge too long (> 60 seconds real time)
        max_edge_steps = int(60 / self._time_step)  # 600 steps
        if self.current_step - vehicle.edge_entry_step > max_edge_steps:
            # Vehicle might be stuck - force re-routing
            vehicle.planned_path = []  # Clear path, will pick new direction
            vehicle.stuck_counter += 1
            logger.debug(f"Vehicle {vehicle.id} stuck on edge {edge.idx}, "
                        f"stuck_counter={vehicle.stuck_counter}")

            if vehicle.stuck_counter > 5:
                # Chronically stuck - remove from simulation
                vehicle.should_remove = True
                logger.warning(f"Removing chronically stuck vehicle {vehicle.id}")
                return

        # Calculate target speed based on speed limit and car ahead
        vehicle.target_speed = self._calculate_target_speed(vehicle)

        # Smoothly adjust speed towards target
        speed_diff = vehicle.target_speed - vehicle.speed
        vehicle.speed += speed_diff * 0.1  # Gradual acceleration/deceleration
        vehicle.speed = max(0.5, vehicle.speed)  # Minimum speed

        # Calculate distance traveled this step
        distance = vehicle.speed * self._time_step  # meters
        vehicle.distance_traveled += distance

        # Convert distance to progress along edge
        if edge.length > 0:
            progress_delta = distance / edge.length
        else:
            progress_delta = 0.1

        vehicle.edge_progress += progress_delta

        # Check if we've reached the end of the edge
        if vehicle.edge_progress >= 1.0:
            self._handle_edge_transition(vehicle)
        else:
            vehicle.update_position_from_progress()

    def _calculate_target_speed(self, vehicle: Vehicle) -> float:
        """Calculate target speed considering speed limit and car ahead."""
        edge = vehicle.current_edge
        base_speed = edge.speed_limit * random.uniform(0.9, 1.05)

        # Check for vehicles ahead on same edge
        vehicles_ahead = self._get_vehicles_ahead(vehicle)

        if vehicles_ahead:
            closest = vehicles_ahead[0]
            # Calculate following distance needed
            safe_distance = vehicle.speed * 2.0  # 2 second following distance

            # Distance to vehicle ahead
            progress_diff = closest.edge_progress - vehicle.edge_progress
            actual_distance = progress_diff * edge.length

            if actual_distance < safe_distance:
                # Slow down to match or slower than vehicle ahead
                base_speed = min(base_speed, closest.speed * 0.9)

            if actual_distance < safe_distance * 0.5:
                # Very close - slow down more
                base_speed = min(base_speed, closest.speed * 0.5)

        return base_speed

    def _get_vehicles_ahead(self, vehicle: Vehicle) -> List[Vehicle]:
        """Get vehicles ahead of this vehicle on the same edge."""
        edge_idx = vehicle.current_edge.idx
        vehicles_on_edge = self._vehicles_on_edge.get(edge_idx, [])

        ahead = []
        for vid in vehicles_on_edge:
            if vid == vehicle.id:
                continue
            other = self._vehicles.get(vid)
            if other and not other.is_parked and other.edge_progress > vehicle.edge_progress:
                ahead.append(other)

        # Sort by progress (closest first)
        ahead.sort(key=lambda v: v.edge_progress)

        return ahead

    def _handle_edge_transition(self, vehicle: Vehicle):
        """Handle vehicle reaching end of current edge."""
        current_edge = vehicle.current_edge

        # Remove from current edge tracking
        if vehicle.id in self._vehicles_on_edge[current_edge.idx]:
            self._vehicles_on_edge[current_edge.idx].remove(vehicle.id)

        # Track visited edges for loop detection (keep last 20)
        vehicle.visited_edges.add(current_edge.idx)
        if len(vehicle.visited_edges) > 20:
            # Remove arbitrary old edge (set doesn't maintain order)
            vehicle.visited_edges.pop()

        # Check if vehicle is seeking parking and near target lot
        if vehicle.purpose == VehiclePurpose.PARKING and vehicle.target_parking_lot:
            lot = self._parking_lots.get(vehicle.target_parking_lot)
            if lot and lot.nearest_edge_idx == current_edge.idx:
                # Try to park
                if lot.park_vehicle(vehicle.id):
                    vehicle.is_parked = True
                    vehicle.parked_at = lot.id
                    vehicle.parked_at_step = self.current_step
                    # Random parking duration: 30 min to 4 hours
                    # 1 step = 0.1s, so 30 min = 18000 steps, 4 hours = 144000 steps
                    vehicle.parking_duration = random.randint(18000, 144000)
                    logger.debug(f"Vehicle {vehicle.id} parked at {lot.name} "
                               f"({lot.occupied}/{lot.capacity}), duration: "
                               f"{vehicle.parking_duration * 0.1 / 60:.0f} min")
                    return
                else:
                    # Lot is full, find another
                    self._plan_parking_route(vehicle)

        # Check if we're at a map border exit
        if self._road_network.is_exit_point(current_edge, at_end=True):
            # Vehicle exits the simulation
            vehicle.should_remove = True
            logger.debug(f"Vehicle {vehicle.id} exiting at border")
            return

        # Find next edge
        next_edge = None

        # Follow planned path if available
        if vehicle.planned_path:
            next_edge_idx = vehicle.planned_path.pop(0)
            if next_edge_idx < len(self._road_network.edges):
                next_edge = self._road_network.edges[next_edge_idx]

        # If no planned path or invalid, find connected edges
        if next_edge is None:
            connected = self._road_network.get_connected_edges(current_edge, at_end=True)

            if not connected:
                # Dead end - vehicle exits
                vehicle.should_remove = True
                logger.debug(f"Vehicle {vehicle.id} reached dead end")
                return

            # Prefer edges not recently visited (anti-loop)
            unvisited = [e for e in connected if e.idx not in vehicle.visited_edges]
            if unvisited:
                connected = unvisited

            # For parking seekers, prefer direction toward parking lot
            if vehicle.purpose == VehiclePurpose.PARKING and vehicle.target_parking_lot:
                lot = self._parking_lots.get(vehicle.target_parking_lot)
                if lot:
                    # Choose edge that gets closer to parking lot
                    best_edge = min(connected,
                                   key=lambda e: RoadEdge._haversine(e.center, (lot.lat, lot.lng)))
                    next_edge = best_edge
                else:
                    next_edge = random.choice(connected)
            else:
                next_edge = random.choice(connected)

        # Transition to new edge
        vehicle.current_edge = next_edge
        vehicle.edge_progress = 0.0
        vehicle.target_speed = next_edge.speed_limit * random.uniform(0.9, 1.0)
        vehicle.edge_entry_step = self.current_step  # Reset for stuck detection
        vehicle.stuck_counter = 0  # Reset stuck counter on successful transition

        # Add to new edge tracking
        self._vehicles_on_edge[next_edge.idx].append(vehicle.id)

        vehicle.update_position_from_progress()

    def _remove_vehicle(self, vehicle_id: str):
        """Remove a vehicle from the simulation."""
        vehicle = self._vehicles.get(vehicle_id)
        if vehicle:
            # Remove from edge tracking
            edge_idx = vehicle.current_edge.idx
            if vehicle_id in self._vehicles_on_edge[edge_idx]:
                self._vehicles_on_edge[edge_idx].remove(vehicle_id)

            del self._vehicles[vehicle_id]

    def _adjust_vehicle_count(self):
        """Spawn or let vehicles exit to maintain target count."""
        # Count only active (non-parked) vehicles
        active_count = sum(1 for v in self._vehicles.values() if not v.is_parked)
        target = self._get_target_vehicle_count()

        if active_count < target:
            # Spawn more vehicles
            to_spawn = min(3, target - active_count)
            for _ in range(to_spawn):
                self._spawn_vehicle()

    def _unpark_vehicle(self, vehicle: Vehicle):
        """Unpark a vehicle and route it to an exit."""
        lot = self._parking_lots.get(vehicle.parked_at)
        if lot:
            lot.remove_vehicle(vehicle.id)
            logger.debug(f"Vehicle {vehicle.id} unparking from {lot.name} "
                        f"({lot.occupied}/{lot.capacity})")

        vehicle.is_parked = False
        vehicle.parked_at = None
        vehicle.parked_at_step = None
        vehicle.parking_duration = 0
        vehicle.purpose = VehiclePurpose.DRIVE_THROUGH  # Now heading to exit
        vehicle.visited_edges.clear()  # Reset visited edges

        # Set current edge to lot's nearest edge
        if lot and lot.nearest_edge_idx is not None:
            vehicle.current_edge = self._road_network.edges[lot.nearest_edge_idx]
            vehicle.edge_progress = 0.0
            vehicle.edge_entry_step = self.current_step
            self._vehicles_on_edge[lot.nearest_edge_idx].append(vehicle.id)
            vehicle.update_position_from_progress()

        # Plan route to exit
        self._plan_drive_through_route(vehicle)

    def _spawn_departing_vehicles(self):
        """Spawn vehicles leaving from phantom (pre-parked) population.

        The CSV shows parking occupancy decreasing over time:
        - 8AM: 6186 parked
        - 10AM: 4137 parked (-2049 left in 2 hours = ~17/min)
        - 12PM: 2910 parked (-1227 left in 2 hours = ~10/min)
        - 2PM: 2803 parked (-107 left in 2 hours = ~1/min)

        This method removes phantom parked vehicles and spawns real
        departing vehicles from parking lots.
        """
        hour = (self.start_hour + int(self.current_step * self._time_step / 3600)) % 24

        # Departure rate per 10-second call based on time of day
        # (vehicles departing from phantom population)
        if 8 <= hour < 10:
            departures_per_call = 3  # ~18/min during morning exodus
        elif 10 <= hour < 12:
            departures_per_call = 2  # ~12/min mid-morning
        elif 12 <= hour < 14:
            departures_per_call = 1  # ~6/min afternoon
        else:
            departures_per_call = 0.5  # ~3/min later

        # Stochastic: might spawn 0 or more
        num_departures = int(departures_per_call)
        if random.random() < (departures_per_call - num_departures):
            num_departures += 1

        for _ in range(num_departures):
            # Find a lot with phantom parked vehicles
            lots_with_phantoms = [
                lot for lot in self._parking_lots.values()
                if any(vid.startswith("phantom_") for vid in lot.parked_vehicles)
            ]

            if not lots_with_phantoms:
                return  # No more phantom vehicles

            # Weight by number of phantom vehicles
            weights = [
                sum(1 for vid in lot.parked_vehicles if vid.startswith("phantom_"))
                for lot in lots_with_phantoms
            ]
            total = sum(weights)
            if total == 0:
                return

            # Select lot weighted by phantom count
            lot = random.choices(lots_with_phantoms, weights=weights)[0]

            # Remove a phantom vehicle
            phantom_ids = [vid for vid in lot.parked_vehicles if vid.startswith("phantom_")]
            if phantom_ids:
                phantom_id = random.choice(phantom_ids)
                lot.parked_vehicles.remove(phantom_id)
                lot.occupied = len(lot.parked_vehicles)

                # Spawn a real departing vehicle
                self._spawn_departing_from_lot(lot)

    def _spawn_departing_from_lot(self, lot: ParkingLot):
        """Spawn a vehicle departing from a specific parking lot."""
        if lot.nearest_edge_idx is None:
            return

        vehicle_id = f"veh_{self._next_vehicle_id}"
        self._next_vehicle_id += 1

        edge = self._road_network.edges[lot.nearest_edge_idx]
        vehicle = Vehicle(vehicle_id, edge, start_at_beginning=True,
                         purpose=VehiclePurpose.DRIVE_THROUGH)

        # Plan route to exit
        self._plan_drive_through_route(vehicle)

        self._vehicles[vehicle_id] = vehicle
        self._vehicles_on_edge[edge.idx].append(vehicle_id)

        logger.debug(f"Spawned departing vehicle {vehicle_id} from {lot.name}")


# Global simulation manager instance
_simulation_manager: Optional[SimulationManager] = None


def get_simulation_manager() -> SimulationManager:
    """Get or create the global simulation manager."""
    global _simulation_manager
    if _simulation_manager is None:
        _simulation_manager = SimulationManager()
    return _simulation_manager
