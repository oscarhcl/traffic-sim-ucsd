#!/usr/bin/env python3
"""
Extract UCSD road network from OpenStreetMap using OSMnx
and convert to SUMO format.
"""
import os
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import osmnx as ox
import networkx as nx
import math
from typing import Tuple, List

# UCSD Campus bounding box (expanded to include all major roads)
UCSD_BOUNDS = {
    "north": 32.8950,   # Extended north for N Torrey Pines Rd
    "south": 32.8620,   # Extended south for Genesee Ave connection
    "east": -117.2150,  # Extended east to capture eastern campus roads
    "west": -117.2520,  # Extended west slightly
}

# Custom filter to include service roads (like Muir Lane) but exclude driveways/alleys
CUSTOM_ROAD_FILTER = (
    '["highway"]["area"!~"yes"]'
    '["highway"!~"cycleway|footway|path|pedestrian|steps|corridor|bridleway|'
    'elevator|escalator|proposed|construction|abandoned|platform|raceway"]'
    '["service"!~"parking_aisle|driveway|alley"]'
)

# Output directory
OUTPUT_DIR = Path(__file__).parent / "generated"


def extract_ucsd_network() -> nx.MultiDiGraph:
    """Extract road network for UCSD campus from OpenStreetMap."""
    print("Extracting UCSD road network from OpenStreetMap...")

    # Configure OSMnx
    ox.settings.use_cache = True
    ox.settings.log_console = True

    # Get network by bounding box
    # OSMnx 2.x uses bbox as tuple: (left, bottom, right, top) = (west, south, east, north)
    bbox = (
        UCSD_BOUNDS["west"],   # left
        UCSD_BOUNDS["south"],  # bottom
        UCSD_BOUNDS["east"],   # right
        UCSD_BOUNDS["north"],  # top
    )
    G = ox.graph_from_bbox(
        bbox=bbox,
        network_type="drive_service",  # Include service roads (for Muir Lane, etc.)
        custom_filter=CUSTOM_ROAD_FILTER,
        simplify=True,
        retain_all=False,
        truncate_by_edge=True,
    )

    print(f"Extracted network with {len(G.nodes)} nodes and {len(G.edges)} edges")

    return G


def add_edge_speeds(G: nx.MultiDiGraph) -> nx.MultiDiGraph:
    """Add speed limits to edges based on road type."""
    # Default speeds by highway type (km/h)
    speed_limits = {
        "motorway": 105,
        "motorway_link": 80,
        "trunk": 80,
        "trunk_link": 65,
        "primary": 65,
        "primary_link": 50,
        "secondary": 50,
        "secondary_link": 40,
        "tertiary": 40,
        "tertiary_link": 30,
        "residential": 40,
        "living_street": 20,
        "service": 30,
        "unclassified": 40,
    }

    for u, v, key, data in G.edges(keys=True, data=True):
        highway = data.get("highway", "unclassified")

        # Handle list of highway types
        if isinstance(highway, list):
            highway = highway[0]

        # Get speed limit
        if "maxspeed" in data:
            maxspeed = data["maxspeed"]
            if isinstance(maxspeed, list):
                maxspeed = maxspeed[0]
            try:
                # Try to parse speed (could be "25 mph" or "40")
                speed = int("".join(filter(str.isdigit, str(maxspeed))))
                # Convert mph to km/h if needed
                if "mph" in str(maxspeed).lower():
                    speed = int(speed * 1.60934)
            except (ValueError, TypeError):
                speed = speed_limits.get(highway, 40)
        else:
            speed = speed_limits.get(highway, 40)

        G[u][v][key]["speed_kph"] = speed

    return G


def export_to_osm(G: nx.MultiDiGraph, output_path: Path):
    """Export network to OSM XML format."""
    print(f"Exporting to OSM format: {output_path}")
    ox.save_graph_xml(G, filepath=output_path)


def convert_to_sumo(osm_path: Path, output_dir: Path) -> Tuple[Path, Path]:
    """Convert OSM network to SUMO format using netconvert."""
    net_path = output_dir / "ucsd.net.xml"
    poly_path = output_dir / "ucsd.poly.xml"

    print(f"Converting to SUMO format: {net_path}")

    # Build netconvert command
    cmd = [
        "netconvert",
        "--osm-files",
        str(osm_path),
        "--output-file",
        str(net_path),
        "--geometry.remove",
        "--ramps.guess",
        "--junctions.join",
        "--tls.guess",
        "--tls.join",
        "--edges.join",
        "--keep-edges.by-vclass",
        "passenger",
        "--remove-edges.isolated",
        "--no-turnarounds",
        "--junctions.corner-detail",
        "5",
        "--output.street-names",
        "--output.original-names",
    ]

    import subprocess

    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"netconvert warning/errors:\n{result.stderr}")
        else:
            print("Network conversion successful!")
    except FileNotFoundError:
        print("ERROR: netconvert not found. Please install SUMO.")
        print("On macOS: brew install sumo")
        print("On Ubuntu: sudo apt-get install sumo sumo-tools")
        raise

    return net_path, poly_path


def create_sumo_config(output_dir: Path, net_path: Path):
    """Create SUMO configuration file."""
    config_path = output_dir / "ucsd.sumocfg"

    config_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<configuration xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
               xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/sumoConfiguration.xsd">
    <input>
        <net-file value="{net_path.name}"/>
        <route-files value="routes.rou.xml"/>
    </input>
    <time>
        <begin value="0"/>
        <end value="86400"/>
        <step-length value="0.1"/>
    </time>
    <processing>
        <time-to-teleport value="-1"/>
    </processing>
    <report>
        <verbose value="true"/>
        <no-step-log value="true"/>
    </report>
</configuration>
"""

    with open(config_path, "w") as f:
        f.write(config_content)

    print(f"Created SUMO config: {config_path}")

    return config_path


def create_empty_routes(output_dir: Path):
    """Create empty routes file (will be populated dynamically)."""
    routes_path = output_dir / "routes.rou.xml"

    routes_content = """<?xml version="1.0" encoding="UTF-8"?>
<routes xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
        xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/routes_file.xsd">
    <!-- Vehicle types -->
    <vType id="car" accel="2.6" decel="4.5" sigma="0.5" length="4.5"
           minGap="2.5" maxSpeed="50" guiShape="passenger"/>

    <!-- Routes will be generated dynamically -->
</routes>
"""

    with open(routes_path, "w") as f:
        f.write(routes_content)

    print(f"Created routes file: {routes_path}")

    return routes_path


def create_parking_areas(output_dir: Path) -> Path:
    """Create SUMO parking areas definition."""
    parking_path = output_dir / "parking.add.xml"

    # UCSD parking lot locations (approximate edge IDs will need adjustment)
    parking_lots = [
        ("P502", "Hopkins", 32.8756, -117.2353, 1200),
        ("P704", "Pangea", 32.8825, -117.2420, 800),
        ("P702", "Gilman", 32.8789, -117.2345, 1500),
        ("P406", "Osler", 32.8745, -117.2310, 900),
    ]

    parking_content = """<?xml version="1.0" encoding="UTF-8"?>
<additional xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
            xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/additional_file.xsd">
    <!-- Parking areas for UCSD campus -->
    <!-- Note: lane IDs need to be updated based on actual network -->
"""

    for lot_id, name, lat, lon, capacity in parking_lots:
        parking_content += f"""
    <!-- {name} Parking Structure -->
    <!-- <parkingArea id="{lot_id}" lane="EDGE_ID_0" startPos="0" endPos="50"
                 roadsideCapacity="{capacity}" name="{name}"/> -->
"""

    parking_content += "\n</additional>\n"

    with open(parking_path, "w") as f:
        f.write(parking_content)

    print(f"Created parking areas file: {parking_path}")

    return parking_path


def calculate_bearing(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
    """Calculate bearing from p1 to p2 in degrees (0=North, 90=East)."""
    lat1, lon1 = math.radians(p1[0]), math.radians(p1[1])
    lat2, lon2 = math.radians(p2[0]), math.radians(p2[1])

    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)

    bearing = math.degrees(math.atan2(x, y))
    return (bearing + 360) % 360


def offset_point(lat: float, lng: float, bearing: float, distance_m: float) -> Tuple[float, float]:
    """Move a point by distance_m meters in direction bearing."""
    R = 6371000  # Earth radius in meters
    d = distance_m / R

    lat1 = math.radians(lat)
    lon1 = math.radians(lng)
    brng = math.radians(bearing)

    lat2 = math.asin(math.sin(lat1) * math.cos(d) + math.cos(lat1) * math.sin(d) * math.cos(brng))
    lon2 = lon1 + math.atan2(math.sin(brng) * math.sin(d) * math.cos(lat1),
                             math.cos(d) - math.sin(lat1) * math.sin(lat2))

    return (math.degrees(lat2), math.degrees(lon2))


def offset_line_coords(coords: list, offset_meters: float) -> list:
    """
    Offset a line perpendicular to its direction.
    Positive offset = right side (when traveling from first to last point).
    """
    if len(coords) < 2:
        return coords

    offset_coords = []
    for i in range(len(coords)):
        # Get bearing at this point
        if i == 0:
            bearing = calculate_bearing(coords[0], coords[1])
        elif i == len(coords) - 1:
            bearing = calculate_bearing(coords[-2], coords[-1])
        else:
            # Average bearing of adjacent segments
            b1 = calculate_bearing(coords[i-1], coords[i])
            b2 = calculate_bearing(coords[i], coords[i+1])
            # Handle angle wrapping
            diff = ((b2 - b1 + 180) % 360) - 180
            bearing = (b1 + diff / 2) % 360

        # Perpendicular bearing (90 degrees clockwise for right-side offset)
        perp_bearing = (bearing + 90) % 360

        # Calculate offset point
        lat, lng = coords[i]
        new_lat, new_lng = offset_point(lat, lng, perp_bearing, offset_meters)
        offset_coords.append((new_lat, new_lng))

    return offset_coords


def save_network_geojson(G: nx.MultiDiGraph, output_dir: Path):
    """
    Save network as GeoJSON with bidirectional roads split into two offset edges.

    - One-way roads: Single edge with original coords
    - Bidirectional roads: Two edges, each offset 3m to the right of travel direction
    """
    import json

    LANE_OFFSET_METERS = 3.0  # Typical lane width offset

    geojson_path = output_dir / "network.geojson"

    features = []
    processed_bidirectional = set()  # Track (u,v) pairs for bidirectional roads

    for u, v, key, data in G.edges(keys=True, data=True):
        # Get coordinates
        if 'geometry' in data:
            coords_raw = list(data['geometry'].coords)
        else:
            # Fallback to node coordinates
            coords_raw = [(G.nodes[u]['x'], G.nodes[u]['y']),
                          (G.nodes[v]['x'], G.nodes[v]['y'])]

        # Convert from (lng, lat) to (lat, lng)
        coords_latlon = [(c[1], c[0]) for c in coords_raw]

        # Check if one-way
        oneway = data.get('oneway', False)
        if isinstance(oneway, list):
            oneway = oneway[0]
        # Convert string 'True'/'False' to bool
        if isinstance(oneway, str):
            oneway = oneway.lower() == 'true'

        # Build properties dict
        props = {
            "highway": data.get("highway", "unclassified"),
            "name": data.get("name", ""),
            "oneway": True,  # All edges are now one-way (bidirectional split into 2)
            "lanes": data.get("lanes", 1),
            "speed_kph": data.get("speed_kph", 40),
            "length": data.get("length", 0),
            "osmid": data.get("osmid", ""),
        }

        # Handle list types
        for key_name in ["highway", "name", "lanes"]:
            if isinstance(props.get(key_name), list):
                props[key_name] = props[key_name][0] if props[key_name] else ""

        if oneway:
            # One-way road: single edge, no offset needed (stays centered)
            feature = {
                "type": "Feature",
                "properties": {**props, "direction": "forward"},
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[c[1], c[0]] for c in coords_latlon]  # Back to [lng, lat]
                }
            }
            features.append(feature)
        else:
            # Bidirectional road: create two offset edges
            edge_key = tuple(sorted([u, v]))

            if edge_key not in processed_bidirectional:
                processed_bidirectional.add(edge_key)

                # Forward direction (offset right)
                forward_coords = offset_line_coords(coords_latlon, LANE_OFFSET_METERS)
                feature_fwd = {
                    "type": "Feature",
                    "properties": {**props, "direction": "forward"},
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[c[1], c[0]] for c in forward_coords]
                    }
                }
                features.append(feature_fwd)

                # Reverse direction (reverse coords, then offset right)
                reversed_coords = coords_latlon[::-1]
                reverse_offset_coords = offset_line_coords(reversed_coords, LANE_OFFSET_METERS)
                feature_rev = {
                    "type": "Feature",
                    "properties": {**props, "direction": "reverse"},
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[c[1], c[0]] for c in reverse_offset_coords]
                    }
                }
                features.append(feature_rev)

    geojson = {
        "type": "FeatureCollection",
        "features": features
    }

    with open(geojson_path, "w") as f:
        json.dump(geojson, f)

    # Count stats
    oneway_count = sum(1 for f in features if f["properties"].get("direction") == "forward" and
                       any(k not in processed_bidirectional for k in [tuple(sorted([0,0]))]))
    print(f"Saved network GeoJSON: {geojson_path}")
    print(f"  Total edges: {len(features)}")
    print(f"  Bidirectional roads split: {len(processed_bidirectional)}")

    return geojson_path


def extract_unsimplified_network() -> nx.MultiDiGraph:
    """Extract unsimplified road network for OSM export."""
    print("Extracting unsimplified network for OSM export...")

    ox.settings.use_cache = True
    ox.settings.all_oneway = True  # Required for OSM XML export

    bbox = (
        UCSD_BOUNDS["west"],
        UCSD_BOUNDS["south"],
        UCSD_BOUNDS["east"],
        UCSD_BOUNDS["north"],
    )
    G = ox.graph_from_bbox(
        bbox=bbox,
        network_type="drive_service",  # Include service roads
        custom_filter=CUSTOM_ROAD_FILTER,
        simplify=False,  # Don't simplify for OSM export
        retain_all=False,
        truncate_by_edge=True,
    )

    print(f"Extracted unsimplified network with {len(G.nodes)} nodes and {len(G.edges)} edges")
    return G


def main():
    """Main function to extract and convert UCSD network."""
    # Create output directory
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Step 1: Extract simplified network for analysis/visualization
    G = extract_ucsd_network()

    # Step 2: Add speed information
    G = add_edge_speeds(G)

    # Step 3: Extract unsimplified network and export to OSM format
    osm_path = OUTPUT_DIR / "ucsd.osm"
    G_unsimplified = extract_unsimplified_network()
    export_to_osm(G_unsimplified, osm_path)

    # Step 4: Convert to SUMO format
    try:
        net_path, _ = convert_to_sumo(osm_path, OUTPUT_DIR)
    except FileNotFoundError:
        print("\nSUMO not installed. Skipping network conversion.")
        print("You can run this step manually after installing SUMO.")
        net_path = OUTPUT_DIR / "ucsd.net.xml"

    # Step 5: Create SUMO configuration
    create_sumo_config(OUTPUT_DIR, net_path)

    # Step 6: Create empty routes file
    create_empty_routes(OUTPUT_DIR)

    # Step 7: Create parking areas
    create_parking_areas(OUTPUT_DIR)

    # Step 8: Save GeoJSON for frontend (use simplified graph)
    save_network_geojson(G, OUTPUT_DIR)

    print("\n" + "=" * 50)
    print("Network extraction complete!")
    print(f"Output directory: {OUTPUT_DIR}")
    print("=" * 50)


if __name__ == "__main__":
    main()
