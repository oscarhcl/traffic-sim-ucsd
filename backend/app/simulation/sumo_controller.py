"""
SUMO Traffic Simulation Controller using TraCI.
"""
import os
import sys
from typing import List, Dict, Any, Optional
from pathlib import Path

# Add SUMO tools to path
if "SUMO_HOME" in os.environ:
    tools = os.path.join(os.environ["SUMO_HOME"], "tools")
    sys.path.append(tools)


class SUMOController:
    """
    Controls SUMO simulation via TraCI (Traffic Control Interface).
    """

    def __init__(self, network_dir: str = "network/generated"):
        self.network_dir = Path(network_dir)
        self.config_file = self.network_dir / "ucsd.sumocfg"
        self.is_running = False
        self.connection = None
        self._port = 8813

    def start(
        self,
        day_of_week: int = 0,
        start_hour: int = 8,
        traffic_multiplier: float = 1.0,
        gui: bool = False,
    ):
        """Start SUMO simulation."""
        try:
            import traci

            if not self.config_file.exists():
                raise FileNotFoundError(
                    f"SUMO config not found: {self.config_file}. "
                    "Run network extraction first."
                )

            sumo_binary = "sumo-gui" if gui else "sumo"
            sumo_cmd = [
                sumo_binary,
                "-c",
                str(self.config_file),
                "--step-length",
                "0.1",
                "--start",
                "--quit-on-end",
            ]

            traci.start(sumo_cmd, port=self._port)
            self.connection = traci
            self.is_running = True

            # Load traffic demand based on parameters
            self._load_traffic_demand(day_of_week, start_hour, traffic_multiplier)

        except ImportError:
            raise RuntimeError("TraCI not available. Ensure SUMO is installed.")
        except Exception as e:
            raise RuntimeError(f"Failed to start SUMO: {e}")

    def stop(self):
        """Stop SUMO simulation."""
        if self.is_running and self.connection:
            try:
                self.connection.close()
            except Exception:
                pass
        self.is_running = False
        self.connection = None

    def step(self, steps: int = 1):
        """Advance simulation by given number of steps."""
        if not self.is_running or not self.connection:
            return

        for _ in range(steps):
            self.connection.simulationStep()

    def get_vehicles(self) -> List[Dict[str, Any]]:
        """Get all vehicle positions and states."""
        if not self.is_running or not self.connection:
            return []

        vehicles = []
        try:
            vehicle_ids = self.connection.vehicle.getIDList()

            for vid in vehicle_ids:
                x, y = self.connection.vehicle.getPosition(vid)
                lon, lat = self.connection.simulation.convertGeo(x, y)

                vehicles.append(
                    {
                        "id": vid,
                        "lat": lat,
                        "lng": lon,
                        "speed": self.connection.vehicle.getSpeed(vid),
                        "heading": self.connection.vehicle.getAngle(vid),
                        "route_id": self.connection.vehicle.getRouteID(vid),
                    }
                )
        except Exception as e:
            print(f"Error getting vehicles: {e}")

        return vehicles

    def get_edge_densities(self) -> List[Dict[str, Any]]:
        """Get traffic density for each edge (road segment)."""
        if not self.is_running or not self.connection:
            return []

        densities = []
        try:
            edge_ids = self.connection.edge.getIDList()

            for eid in edge_ids:
                if eid.startswith(":"):  # Skip internal edges
                    continue

                vehicle_count = self.connection.edge.getLastStepVehicleNumber(eid)
                mean_speed = self.connection.edge.getLastStepMeanSpeed(eid)
                occupancy = self.connection.edge.getLastStepOccupancy(eid)

                # Calculate density level (0-3)
                if occupancy < 0.2:
                    level = 0  # Free flow
                elif occupancy < 0.5:
                    level = 1  # Light traffic
                elif occupancy < 0.8:
                    level = 2  # Moderate traffic
                else:
                    level = 3  # Heavy traffic

                densities.append(
                    {
                        "id": eid,
                        "vehicle_count": vehicle_count,
                        "mean_speed": mean_speed,
                        "occupancy": occupancy,
                        "level": level,
                    }
                )
        except Exception as e:
            print(f"Error getting edge densities: {e}")

        return densities

    def _load_traffic_demand(
        self,
        day_of_week: int,
        start_hour: int,
        traffic_multiplier: float,
    ):
        """
        Load traffic demand based on time parameters.
        This would typically load a pre-generated route file or
        dynamically create vehicle routes.
        """
        # Traffic patterns by hour (relative to peak)
        hourly_factors = {
            0: 0.05,
            1: 0.03,
            2: 0.02,
            3: 0.02,
            4: 0.03,
            5: 0.10,
            6: 0.30,
            7: 0.70,
            8: 1.00,  # Peak
            9: 0.85,
            10: 0.60,
            11: 0.70,
            12: 0.80,
            13: 0.75,
            14: 0.65,
            15: 0.80,
            16: 0.95,
            17: 1.00,  # Peak
            18: 0.70,
            19: 0.45,
            20: 0.30,
            21: 0.20,
            22: 0.15,
            23: 0.08,
        }

        # Weekend reduction
        weekend_factor = 0.35 if day_of_week >= 5 else 1.0

        base_demand = hourly_factors.get(start_hour, 0.5)
        final_demand = base_demand * weekend_factor * traffic_multiplier

        # This would be used to adjust vehicle insertion rate
        # For now, we just store it
        self._current_demand = final_demand

    def add_vehicle(
        self,
        vehicle_id: str,
        route_id: str,
        depart_time: float = 0,
        vehicle_type: str = "car",
    ):
        """Add a vehicle to the simulation."""
        if not self.is_running or not self.connection:
            return False

        try:
            self.connection.vehicle.add(
                vehicle_id,
                route_id,
                departLane="best",
                departSpeed="max",
            )
            return True
        except Exception as e:
            print(f"Error adding vehicle: {e}")
            return False

    def get_simulation_time(self) -> float:
        """Get current simulation time in seconds."""
        if not self.is_running or not self.connection:
            return 0.0

        return self.connection.simulation.getTime()
