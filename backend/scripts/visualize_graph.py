#!/usr/bin/env python3
"""
Developer tool to visualize the integrated road + parking graph system.

Usage:
    python scripts/visualize_graph.py [--output graph.html]

This generates an interactive HTML file using Folium that shows:
- Road network edges (blue lines)
- Road network nodes/intersections (small blue dots)
- Parking lots (green markers)
- Connector edges from roads to parking (orange dashed lines)
- Entry/exit points at borders (red/purple markers)
- Graph statistics and legend
"""

import argparse
import json
import sys
from pathlib import Path
from collections import defaultdict
from typing import Dict, List, Tuple, Set, Any

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    import folium
    from folium import plugins
except ImportError:
    print("Installing folium...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "folium"])
    import folium
    from folium import plugins


# Constants matching manager.py
NETWORK_GEOJSON = Path(__file__).parent.parent / "network" / "generated" / "network.geojson"

MAP_BOUNDS = {
    "north": 32.8925,
    "south": 32.8640,
    "east": -117.2180,
    "west": -117.2515
}

BORDER_TOLERANCE = 0.002

# Parking lot data (same as in manager.py)
PARKING_LOTS = [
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


def haversine(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
    """Calculate distance between two lat/lng points in meters."""
    import math
    R = 6371000
    lat1, lon1 = math.radians(p1[0]), math.radians(p1[1])
    lat2, lon2 = math.radians(p2[0]), math.radians(p2[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    c = 2 * math.asin(math.sqrt(a))
    return R * c


def is_at_border(lat: float, lng: float) -> bool:
    """Check if a point is at the map border."""
    return (
        abs(lat - MAP_BOUNDS["north"]) < BORDER_TOLERANCE or
        abs(lat - MAP_BOUNDS["south"]) < BORDER_TOLERANCE or
        abs(lng - MAP_BOUNDS["east"]) < BORDER_TOLERANCE or
        abs(lng - MAP_BOUNDS["west"]) < BORDER_TOLERANCE
    )


def round_point(point: Tuple[float, float], precision: int = 5) -> Tuple[float, float]:
    """Round a point for use as a dictionary key."""
    return (round(point[0], precision), round(point[1], precision))


class IntegratedGraph:
    """Unified graph with roads and parking lots."""

    def __init__(self):
        # Nodes: node_id -> {"lat": float, "lng": float, "type": str, "data": dict}
        self.nodes: Dict[str, Dict[str, Any]] = {}

        # Edges: list of {"from": node_id, "to": node_id, "type": str, "data": dict}
        self.edges: List[Dict[str, Any]] = []

        # For quick lookup
        self.node_connections: Dict[str, Set[str]] = defaultdict(set)

        # Statistics
        self.stats = {
            "road_nodes": 0,
            "parking_nodes": 0,
            "road_edges": 0,
            "connector_edges": 0,
            "entry_points": 0,
            "exit_points": 0,
        }

    def load_road_network(self, geojson_path: Path):
        """Load road network and create nodes at intersections."""
        if not geojson_path.exists():
            print(f"Warning: Network file not found: {geojson_path}")
            return

        with open(geojson_path) as f:
            geojson = json.load(f)

        # First pass: collect all unique points and create nodes
        point_to_node: Dict[Tuple[float, float], str] = {}
        edge_data = []

        for i, feature in enumerate(geojson.get("features", [])):
            geometry = feature.get("geometry", {})
            properties = feature.get("properties", {})

            if geometry.get("type") == "LineString":
                coords_raw = geometry.get("coordinates", [])
                if len(coords_raw) >= 2:
                    # Convert [lng, lat] to (lat, lng)
                    coords = [(c[1], c[0]) for c in coords_raw]

                    start = coords[0]
                    end = coords[-1]

                    start_key = round_point(start)
                    end_key = round_point(end)

                    # Create nodes for start and end points
                    if start_key not in point_to_node:
                        node_id = f"road_{len(point_to_node)}"
                        point_to_node[start_key] = node_id

                        node_type = "entry" if is_at_border(start[0], start[1]) else "intersection"
                        if node_type == "entry":
                            self.stats["entry_points"] += 1

                        self.nodes[node_id] = {
                            "lat": start[0],
                            "lng": start[1],
                            "type": node_type,
                            "data": {"point_key": start_key}
                        }
                        self.stats["road_nodes"] += 1

                    if end_key not in point_to_node:
                        node_id = f"road_{len(point_to_node)}"
                        point_to_node[end_key] = node_id

                        node_type = "exit" if is_at_border(end[0], end[1]) else "intersection"
                        if node_type == "exit":
                            self.stats["exit_points"] += 1

                        self.nodes[node_id] = {
                            "lat": end[0],
                            "lng": end[1],
                            "type": node_type,
                            "data": {"point_key": end_key}
                        }
                        self.stats["road_nodes"] += 1

                    # Store edge data for second pass
                    edge_data.append({
                        "start_key": start_key,
                        "end_key": end_key,
                        "coords": coords,
                        "properties": properties,
                        "edge_idx": i,
                    })

        # Second pass: create edges
        for edge in edge_data:
            from_node = point_to_node[edge["start_key"]]
            to_node = point_to_node[edge["end_key"]]

            # Get road properties
            highway = edge["properties"].get("highway", "unclassified")
            if isinstance(highway, list):
                highway = highway[0]
            name = edge["properties"].get("name", "")

            # Calculate length
            length = 0
            for i in range(len(edge["coords"]) - 1):
                length += haversine(edge["coords"][i], edge["coords"][i + 1])

            self.edges.append({
                "from": from_node,
                "to": to_node,
                "type": "road",
                "data": {
                    "coords": edge["coords"],
                    "highway": highway,
                    "name": name,
                    "length": length,
                    "edge_idx": edge["edge_idx"],
                }
            })

            self.node_connections[from_node].add(to_node)
            self.node_connections[to_node].add(from_node)  # Bidirectional
            self.stats["road_edges"] += 1

        # Store point_to_node for parking lot connections
        self._point_to_node = point_to_node

    def add_parking_lots(self, parking_lots: List[Dict]):
        """Add parking lots as nodes and create connector edges."""
        for lot in parking_lots:
            lot_id = f"parking_{lot['id']}"
            lat = lot["location"]["lat"]
            lng = lot["location"]["lng"]

            # Add parking node
            self.nodes[lot_id] = {
                "lat": lat,
                "lng": lng,
                "type": "parking",
                "data": {
                    "id": lot["id"],
                    "name": lot["name"],
                    "capacity": lot["capacity"],
                    "lot_type": lot["lot_type"],
                }
            }
            self.stats["parking_nodes"] += 1

            # Find nearest road node and create connector
            nearest_node = None
            nearest_dist = float('inf')

            for node_id, node in self.nodes.items():
                if node["type"] in ("intersection", "entry", "exit"):
                    dist = haversine((lat, lng), (node["lat"], node["lng"]))
                    if dist < nearest_dist:
                        nearest_dist = dist
                        nearest_node = node_id

            if nearest_node and nearest_dist < 500:  # Max 500m connector
                # Create bidirectional connector edges
                self.edges.append({
                    "from": nearest_node,
                    "to": lot_id,
                    "type": "parking_connector",
                    "data": {
                        "length": nearest_dist,
                        "parking_id": lot["id"],
                        "parking_name": lot["name"],
                    }
                })
                self.edges.append({
                    "from": lot_id,
                    "to": nearest_node,
                    "type": "parking_connector",
                    "data": {
                        "length": nearest_dist,
                        "parking_id": lot["id"],
                        "parking_name": lot["name"],
                    }
                })

                self.node_connections[nearest_node].add(lot_id)
                self.node_connections[lot_id].add(nearest_node)
                self.stats["connector_edges"] += 2

    def get_node_degree(self, node_id: str) -> int:
        """Get the number of connections for a node."""
        return len(self.node_connections.get(node_id, set()))

    def print_stats(self):
        """Print graph statistics."""
        print("\n" + "=" * 60)
        print("INTEGRATED GRAPH STATISTICS")
        print("=" * 60)
        print(f"Road Nodes (intersections):  {self.stats['road_nodes']}")
        print(f"Parking Nodes:               {self.stats['parking_nodes']}")
        print(f"Total Nodes:                 {len(self.nodes)}")
        print("-" * 60)
        print(f"Road Edges:                  {self.stats['road_edges']}")
        print(f"Parking Connector Edges:     {self.stats['connector_edges']}")
        print(f"Total Edges:                 {len(self.edges)}")
        print("-" * 60)
        print(f"Entry Points (border):       {self.stats['entry_points']}")
        print(f"Exit Points (border):        {self.stats['exit_points']}")
        print("=" * 60 + "\n")


def create_visualization(graph: IntegratedGraph, output_path: Path):
    """Create an interactive Folium map visualization."""

    # Calculate center
    center_lat = (MAP_BOUNDS["north"] + MAP_BOUNDS["south"]) / 2
    center_lng = (MAP_BOUNDS["east"] + MAP_BOUNDS["west"]) / 2

    # Create map
    m = folium.Map(
        location=[center_lat, center_lng],
        zoom_start=15,
        tiles="cartodbpositron"
    )

    # Add map bounds rectangle
    folium.Rectangle(
        bounds=[
            [MAP_BOUNDS["south"], MAP_BOUNDS["west"]],
            [MAP_BOUNDS["north"], MAP_BOUNDS["east"]]
        ],
        color="gray",
        weight=2,
        fill=False,
        dash_array="5, 5",
        popup="Map Bounds"
    ).add_to(m)

    # Create feature groups for layers
    road_edges_group = folium.FeatureGroup(name="Road Edges", show=True)
    connector_edges_group = folium.FeatureGroup(name="Parking Connectors", show=True)
    intersection_nodes_group = folium.FeatureGroup(name="Intersections", show=False)
    parking_nodes_group = folium.FeatureGroup(name="Parking Lots", show=True)
    entry_exit_group = folium.FeatureGroup(name="Entry/Exit Points", show=True)

    # Draw road edges
    for edge in graph.edges:
        if edge["type"] == "road":
            coords = edge["data"]["coords"]
            # Folium expects [lat, lng] format
            line_coords = [[c[0], c[1]] for c in coords]

            popup_text = f"""
            <b>Road Edge</b><br>
            Type: {edge['data']['highway']}<br>
            Name: {edge['data']['name'] or 'Unnamed'}<br>
            Length: {edge['data']['length']:.0f}m<br>
            From: {edge['from']}<br>
            To: {edge['to']}
            """

            folium.PolyLine(
                line_coords,
                color="#3388ff",
                weight=3,
                opacity=0.7,
                popup=folium.Popup(popup_text, max_width=300)
            ).add_to(road_edges_group)

    # Draw parking connector edges
    for edge in graph.edges:
        if edge["type"] == "parking_connector":
            from_node = graph.nodes[edge["from"]]
            to_node = graph.nodes[edge["to"]]

            popup_text = f"""
            <b>Parking Connector</b><br>
            Parking: {edge['data']['parking_name']}<br>
            Length: {edge['data']['length']:.0f}m
            """

            folium.PolyLine(
                [[from_node["lat"], from_node["lng"]],
                 [to_node["lat"], to_node["lng"]]],
                color="#ff7800",
                weight=2,
                opacity=0.8,
                dash_array="5, 10",
                popup=folium.Popup(popup_text, max_width=300)
            ).add_to(connector_edges_group)

    # Draw nodes
    for node_id, node in graph.nodes.items():
        degree = graph.get_node_degree(node_id)

        if node["type"] == "parking":
            popup_text = f"""
            <b>{node['data']['name']}</b><br>
            ID: {node['data']['id']}<br>
            Capacity: {node['data']['capacity']}<br>
            Type: {node['data']['lot_type']}<br>
            Node ID: {node_id}<br>
            Connections: {degree}
            """

            folium.Marker(
                [node["lat"], node["lng"]],
                popup=folium.Popup(popup_text, max_width=300),
                icon=folium.Icon(color="green", icon="car", prefix="fa"),
                tooltip=node['data']['name']
            ).add_to(parking_nodes_group)

        elif node["type"] == "entry":
            popup_text = f"""
            <b>Entry Point</b><br>
            Node ID: {node_id}<br>
            Connections: {degree}
            """

            folium.CircleMarker(
                [node["lat"], node["lng"]],
                radius=8,
                color="#ff0000",
                fill=True,
                fillColor="#ff0000",
                fillOpacity=0.7,
                popup=folium.Popup(popup_text, max_width=300),
                tooltip="Entry Point"
            ).add_to(entry_exit_group)

        elif node["type"] == "exit":
            popup_text = f"""
            <b>Exit Point</b><br>
            Node ID: {node_id}<br>
            Connections: {degree}
            """

            folium.CircleMarker(
                [node["lat"], node["lng"]],
                radius=8,
                color="#800080",
                fill=True,
                fillColor="#800080",
                fillOpacity=0.7,
                popup=folium.Popup(popup_text, max_width=300),
                tooltip="Exit Point"
            ).add_to(entry_exit_group)

        else:  # intersection
            popup_text = f"""
            <b>Intersection</b><br>
            Node ID: {node_id}<br>
            Connections: {degree}
            """

            folium.CircleMarker(
                [node["lat"], node["lng"]],
                radius=4,
                color="#3388ff",
                fill=True,
                fillColor="#3388ff",
                fillOpacity=0.5,
                popup=folium.Popup(popup_text, max_width=300)
            ).add_to(intersection_nodes_group)

    # Add all groups to map
    road_edges_group.add_to(m)
    connector_edges_group.add_to(m)
    intersection_nodes_group.add_to(m)
    parking_nodes_group.add_to(m)
    entry_exit_group.add_to(m)

    # Add layer control
    folium.LayerControl().add_to(m)

    # Add legend
    legend_html = f"""
    <div style="position: fixed; bottom: 50px; left: 50px; z-index: 1000;
                background-color: white; padding: 15px; border-radius: 5px;
                border: 2px solid gray; font-family: Arial;">
        <h4 style="margin: 0 0 10px 0;">Graph Legend</h4>
        <div><span style="color: #3388ff;">━━━</span> Road Edge ({graph.stats['road_edges']})</div>
        <div><span style="color: #ff7800;">╍╍╍</span> Parking Connector ({graph.stats['connector_edges']//2})</div>
        <div><span style="color: #3388ff;">●</span> Intersection ({graph.stats['road_nodes'] - graph.stats['entry_points'] - graph.stats['exit_points']})</div>
        <div><span style="color: #00ff00;">📍</span> Parking Lot ({graph.stats['parking_nodes']})</div>
        <div><span style="color: #ff0000;">●</span> Entry Point ({graph.stats['entry_points']})</div>
        <div><span style="color: #800080;">●</span> Exit Point ({graph.stats['exit_points']})</div>
        <hr style="margin: 10px 0;">
        <div><b>Total Nodes:</b> {len(graph.nodes)}</div>
        <div><b>Total Edges:</b> {len(graph.edges)}</div>
    </div>
    """
    m.get_root().html.add_child(folium.Element(legend_html))

    # Add fullscreen button
    plugins.Fullscreen().add_to(m)

    # Add mouse position
    plugins.MousePosition().add_to(m)

    # Save
    m.save(str(output_path))
    print(f"\nVisualization saved to: {output_path}")
    print(f"Open in browser: file://{output_path.absolute()}")


def export_graph_json(graph: IntegratedGraph, output_path: Path):
    """Export graph as JSON for programmatic inspection."""
    data = {
        "stats": graph.stats,
        "nodes": graph.nodes,
        "edges": graph.edges,
        "bounds": MAP_BOUNDS,
    }

    with open(output_path, 'w') as f:
        json.dump(data, f, indent=2)

    print(f"Graph JSON exported to: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Visualize integrated road + parking graph")
    parser.add_argument("--output", "-o", default="graph_visualization.html",
                        help="Output HTML file path")
    parser.add_argument("--json", "-j", action="store_true",
                        help="Also export graph as JSON")
    parser.add_argument("--network", "-n", default=str(NETWORK_GEOJSON),
                        help="Path to network GeoJSON file")
    args = parser.parse_args()

    # Build graph
    print("Building integrated graph...")
    graph = IntegratedGraph()

    network_path = Path(args.network)
    graph.load_road_network(network_path)
    graph.add_parking_lots(PARKING_LOTS)

    # Print statistics
    graph.print_stats()

    # Create visualization
    output_path = Path(args.output)
    create_visualization(graph, output_path)

    # Optionally export JSON
    if args.json:
        json_path = output_path.with_suffix('.json')
        export_graph_json(graph, json_path)


if __name__ == "__main__":
    main()
