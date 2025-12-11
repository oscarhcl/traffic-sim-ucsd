"""
Graph visualization module for the integrated road + parking network.

Generates interactive HTML visualizations using Folium.
"""

import json
import logging
from pathlib import Path
from collections import defaultdict
from typing import Dict, List, Tuple, Set, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

# Try to import folium, install if not available
try:
    import folium
    from folium import plugins
    FOLIUM_AVAILABLE = True
except ImportError:
    FOLIUM_AVAILABLE = False
    logger.warning("Folium not installed. Graph visualization will not be available.")

# Output paths - write to mounted volume so it's accessible from host
OUTPUT_DIR = Path("/app/static")
GRAPH_HTML_PATH = OUTPUT_DIR / "graph_visualization.html"
GRAPH_JSON_PATH = OUTPUT_DIR / "graph_visualization.json"

# Also write to the network directory which is mounted from host
HOST_MOUNT_DIR = Path("/app/network/generated")
HOST_HTML_PATH = HOST_MOUNT_DIR / "graph_visualization.html"
HOST_JSON_PATH = HOST_MOUNT_DIR / "graph_visualization.json"


def ensure_output_dirs():
    """Ensure all output directories exist."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    HOST_MOUNT_DIR.mkdir(parents=True, exist_ok=True)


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


class IntegratedGraphVisualizer:
    """Builds and visualizes the integrated road + parking graph."""

    def __init__(self, simulation_manager):
        self.sim = simulation_manager
        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.edges: List[Dict[str, Any]] = []
        self.node_connections: Dict[str, Set[str]] = defaultdict(set)
        self.stats = {
            "road_nodes": 0,
            "parking_nodes": 0,
            "road_edges": 0,
            "connector_edges": 0,
            "entry_points": 0,
            "exit_points": 0,
        }
        self._point_to_node: Dict[Tuple[float, float], str] = {}

    def build_graph(self):
        """Build the integrated graph from simulation manager data."""
        self.nodes.clear()
        self.edges.clear()
        self.node_connections.clear()
        self._point_to_node.clear()
        self.stats = {k: 0 for k in self.stats}

        # Ensure road network is loaded
        self.sim._road_network.load()
        self.sim._initialize_parking_lots()

        # Build road network nodes and edges
        self._build_road_network()

        # Add parking lots as nodes with connectors
        self._add_parking_lots()

        logger.info(f"Graph built: {len(self.nodes)} nodes, {len(self.edges)} edges")

    def _round_point(self, point: Tuple[float, float], precision: int = 5) -> Tuple[float, float]:
        """Round a point for use as a dictionary key."""
        return (round(point[0], precision), round(point[1], precision))

    def _build_road_network(self):
        """Build nodes and edges from the road network."""
        from app.simulation.manager import MAP_BOUNDS, BORDER_TOLERANCE

        def is_at_border(lat: float, lng: float) -> bool:
            return (
                abs(lat - MAP_BOUNDS["north"]) < BORDER_TOLERANCE or
                abs(lat - MAP_BOUNDS["south"]) < BORDER_TOLERANCE or
                abs(lng - MAP_BOUNDS["east"]) < BORDER_TOLERANCE or
                abs(lng - MAP_BOUNDS["west"]) < BORDER_TOLERANCE
            )

        edge_data = []

        for edge in self.sim._road_network.edges:
            start = edge.start
            end = edge.end
            start_key = self._round_point(start)
            end_key = self._round_point(end)

            # Create node for start point
            if start_key not in self._point_to_node:
                node_id = f"road_{len(self._point_to_node)}"
                self._point_to_node[start_key] = node_id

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

            # Create node for end point
            if end_key not in self._point_to_node:
                node_id = f"road_{len(self._point_to_node)}"
                self._point_to_node[end_key] = node_id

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

            # Store edge data
            edge_data.append({
                "start_key": start_key,
                "end_key": end_key,
                "coords": edge.coords,
                "highway": edge.highway,
                "name": edge.name,
                "length": edge.length,
                "speed_limit": edge.speed_limit,
                "edge_idx": edge.idx,
            })

        # Create edges
        for ed in edge_data:
            from_node = self._point_to_node[ed["start_key"]]
            to_node = self._point_to_node[ed["end_key"]]

            self.edges.append({
                "from": from_node,
                "to": to_node,
                "type": "road",
                "data": {
                    "coords": ed["coords"],
                    "highway": ed["highway"],
                    "name": ed["name"],
                    "length": ed["length"],
                    "speed_limit": ed["speed_limit"],
                    "edge_idx": ed["edge_idx"],
                }
            })

            # Only track forward connections (edges are now strictly one-way)
            self.node_connections[from_node].add(to_node)
            self.stats["road_edges"] += 1

    def _add_parking_lots(self):
        """Add parking lots as nodes with connector edges."""
        for lot_id, lot in self.sim._parking_lots.items():
            node_id = f"parking_{lot_id}"

            # Add parking node
            self.nodes[node_id] = {
                "lat": lot.lat,
                "lng": lot.lng,
                "type": "parking",
                "data": {
                    "id": lot.id,
                    "name": lot.name,
                    "capacity": lot.capacity,
                    "lot_type": lot.lot_type,
                    "occupied": lot.occupied,
                    "available": lot.available,
                    "nearest_edge_idx": lot.nearest_edge_idx,
                }
            }
            self.stats["parking_nodes"] += 1

            # Find nearest road node and create connector
            nearest_node = None
            nearest_dist = float('inf')

            for nid, node in self.nodes.items():
                if node["type"] in ("intersection", "entry", "exit"):
                    dist = haversine((lot.lat, lot.lng), (node["lat"], node["lng"]))
                    if dist < nearest_dist:
                        nearest_dist = dist
                        nearest_node = nid

            if nearest_node and nearest_dist < 500:
                # Bidirectional connector
                self.edges.append({
                    "from": nearest_node,
                    "to": node_id,
                    "type": "parking_connector",
                    "data": {
                        "length": nearest_dist,
                        "parking_id": lot.id,
                        "parking_name": lot.name,
                    }
                })
                self.edges.append({
                    "from": node_id,
                    "to": nearest_node,
                    "type": "parking_connector",
                    "data": {
                        "length": nearest_dist,
                        "parking_id": lot.id,
                        "parking_name": lot.name,
                    }
                })

                self.node_connections[nearest_node].add(node_id)
                self.node_connections[node_id].add(nearest_node)
                self.stats["connector_edges"] += 2

    def get_node_degree(self, node_id: str) -> int:
        """Get the number of connections for a node."""
        return len(self.node_connections.get(node_id, set()))

    def generate_html(self, output_path: Optional[Path] = None) -> str:
        """Generate interactive HTML visualization.

        Writes to both the static directory and the host-mounted directory
        so the file is accessible locally for developer inspection.
        """
        if not FOLIUM_AVAILABLE:
            raise RuntimeError("Folium is not installed. Run: pip install folium")

        from app.simulation.manager import MAP_BOUNDS

        ensure_output_dirs()
        output_path = output_path or GRAPH_HTML_PATH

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

        # Create feature groups
        road_edges_group = folium.FeatureGroup(name="Road Edges", show=True)
        connector_edges_group = folium.FeatureGroup(name="Parking Connectors", show=True)
        intersection_nodes_group = folium.FeatureGroup(name="Intersections", show=False)
        parking_nodes_group = folium.FeatureGroup(name="Parking Lots", show=True)
        entry_exit_group = folium.FeatureGroup(name="Entry/Exit Points", show=True)

        # Draw road edges
        for edge in self.edges:
            if edge["type"] == "road":
                coords = edge["data"]["coords"]
                line_coords = [[c[0], c[1]] for c in coords]

                popup_text = f"""
                <b>Road Edge #{edge['data']['edge_idx']}</b><br>
                Type: {edge['data']['highway']}<br>
                Name: {edge['data']['name'] or 'Unnamed'}<br>
                Length: {edge['data']['length']:.0f}m<br>
                Speed: {edge['data']['speed_limit']*3.6:.0f} km/h<br>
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

        # Draw parking connectors
        for edge in self.edges:
            if edge["type"] == "parking_connector":
                from_node = self.nodes[edge["from"]]
                to_node = self.nodes[edge["to"]]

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
        for node_id, node in self.nodes.items():
            degree = self.get_node_degree(node_id)

            if node["type"] == "parking":
                data = node["data"]
                popup_text = f"""
                <b>{data['name']}</b><br>
                ID: {data['id']}<br>
                Capacity: {data['capacity']}<br>
                Occupied: {data['occupied']}<br>
                Available: {data['available']}<br>
                Type: {data['lot_type']}<br>
                Node ID: {node_id}<br>
                Connections: {degree}
                """

                folium.Marker(
                    [node["lat"], node["lng"]],
                    popup=folium.Popup(popup_text, max_width=300),
                    icon=folium.Icon(color="green", icon="car", prefix="fa"),
                    tooltip=data['name']
                ).add_to(parking_nodes_group)

            elif node["type"] == "entry":
                popup_text = f"<b>Entry Point</b><br>Node ID: {node_id}<br>Connections: {degree}"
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
                popup_text = f"<b>Exit Point</b><br>Node ID: {node_id}<br>Connections: {degree}"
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
                popup_text = f"<b>Intersection</b><br>Node ID: {node_id}<br>Connections: {degree}"
                folium.CircleMarker(
                    [node["lat"], node["lng"]],
                    radius=4,
                    color="#3388ff",
                    fill=True,
                    fillColor="#3388ff",
                    fillOpacity=0.5,
                    popup=folium.Popup(popup_text, max_width=300)
                ).add_to(intersection_nodes_group)

        # Add groups to map
        road_edges_group.add_to(m)
        connector_edges_group.add_to(m)
        intersection_nodes_group.add_to(m)
        parking_nodes_group.add_to(m)
        entry_exit_group.add_to(m)

        # Add layer control
        folium.LayerControl().add_to(m)

        # Add legend
        intersections = self.stats['road_nodes'] - self.stats['entry_points'] - self.stats['exit_points']
        legend_html = f"""
        <div style="position: fixed; bottom: 50px; left: 50px; z-index: 1000;
                    background-color: white; padding: 15px; border-radius: 5px;
                    border: 2px solid gray; font-family: Arial; font-size: 12px;">
            <h4 style="margin: 0 0 10px 0;">Graph Legend</h4>
            <div><span style="color: #3388ff;">━━━</span> Road Edge ({self.stats['road_edges']})</div>
            <div><span style="color: #ff7800;">╍╍╍</span> Parking Connector ({self.stats['connector_edges']//2})</div>
            <div><span style="color: #3388ff;">●</span> Intersection ({intersections})</div>
            <div><span style="color: #00ff00;">📍</span> Parking Lot ({self.stats['parking_nodes']})</div>
            <div><span style="color: #ff0000;">●</span> Entry Point ({self.stats['entry_points']})</div>
            <div><span style="color: #800080;">●</span> Exit Point ({self.stats['exit_points']})</div>
            <hr style="margin: 10px 0;">
            <div><b>Total Nodes:</b> {len(self.nodes)}</div>
            <div><b>Total Edges:</b> {len(self.edges)}</div>
            <hr style="margin: 10px 0;">
            <div style="font-size: 10px; color: #666;">
                Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
            </div>
        </div>
        """
        m.get_root().html.add_child(folium.Element(legend_html))

        # Add plugins
        plugins.Fullscreen().add_to(m)
        plugins.MousePosition().add_to(m)

        # Save to primary location
        m.save(str(output_path))
        logger.info(f"Graph visualization saved to: {output_path}")

        # Also save to host-mounted directory for local access
        try:
            m.save(str(HOST_HTML_PATH))
            logger.info(f"Graph visualization also saved to: {HOST_HTML_PATH}")
        except Exception as e:
            logger.warning(f"Could not save to host mount directory: {e}")

        return str(output_path)

    def generate_json(self, output_path: Optional[Path] = None) -> Dict[str, Any]:
        """Export graph as JSON.

        Writes to both the static directory and the host-mounted directory
        so the file is accessible locally for developer inspection.
        """
        from app.simulation.manager import MAP_BOUNDS

        ensure_output_dirs()
        output_path = output_path or GRAPH_JSON_PATH

        # Convert nodes to serializable format
        serializable_nodes = {}
        for node_id, node in self.nodes.items():
            serializable_nodes[node_id] = {
                "lat": node["lat"],
                "lng": node["lng"],
                "type": node["type"],
                "data": {k: v for k, v in node["data"].items() if not isinstance(v, tuple)},
                "connections": list(self.node_connections.get(node_id, set())),
            }

        data = {
            "generated_at": datetime.now().isoformat(),
            "stats": self.stats,
            "bounds": MAP_BOUNDS,
            "nodes": serializable_nodes,
            "edges": self.edges,
        }

        with open(output_path, 'w') as f:
            json.dump(data, f, indent=2)
        logger.info(f"Graph JSON exported to: {output_path}")

        # Also save to host-mounted directory for local access
        try:
            with open(HOST_JSON_PATH, 'w') as f:
                json.dump(data, f, indent=2)
            logger.info(f"Graph JSON also exported to: {HOST_JSON_PATH}")
        except Exception as e:
            logger.warning(f"Could not save JSON to host mount directory: {e}")

        return data

    def get_stats(self) -> Dict[str, Any]:
        """Get graph statistics."""
        return {
            **self.stats,
            "total_nodes": len(self.nodes),
            "total_edges": len(self.edges),
        }


# Module-level function for easy access
_visualizer: Optional[IntegratedGraphVisualizer] = None


def regenerate_graph_visualization() -> Dict[str, Any]:
    """Regenerate the graph visualization files."""
    global _visualizer

    from app.simulation.manager import get_simulation_manager

    sim = get_simulation_manager()

    _visualizer = IntegratedGraphVisualizer(sim)
    _visualizer.build_graph()

    result = {
        "stats": _visualizer.get_stats(),
        "generated_at": datetime.now().isoformat(),
    }

    try:
        html_path = _visualizer.generate_html()
        result["html_path"] = html_path
    except Exception as e:
        logger.error(f"Failed to generate HTML: {e}")
        result["html_error"] = str(e)

    try:
        _visualizer.generate_json()
        result["json_path"] = str(GRAPH_JSON_PATH)
    except Exception as e:
        logger.error(f"Failed to generate JSON: {e}")
        result["json_error"] = str(e)

    return result


def get_graph_json() -> Optional[Dict[str, Any]]:
    """Get the current graph as JSON (without regenerating)."""
    if GRAPH_JSON_PATH.exists():
        with open(GRAPH_JSON_PATH) as f:
            return json.load(f)
    return None
