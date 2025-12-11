"""
Traffic demand generator for UCSD campus simulation.
Generates vehicle routes based on time-of-day patterns.
"""
import random
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass
from datetime import datetime
import math


@dataclass
class TrafficDemand:
    """Represents traffic demand for a time period."""

    hour: int
    day_of_week: int
    inbound_rate: float  # vehicles per minute
    outbound_rate: float  # vehicles per minute
    internal_rate: float  # vehicles per minute


class TrafficPatterns:
    """University traffic patterns based on typical schedules."""

    # Hourly traffic factors (0-23), relative to peak = 1.0
    WEEKDAY_INBOUND = {
        0: 0.02,
        1: 0.01,
        2: 0.01,
        3: 0.01,
        4: 0.02,
        5: 0.05,
        6: 0.20,
        7: 0.60,
        8: 1.00,  # Peak - morning classes
        9: 0.80,
        10: 0.40,
        11: 0.30,
        12: 0.25,
        13: 0.20,
        14: 0.15,
        15: 0.10,
        16: 0.08,
        17: 0.05,
        18: 0.10,  # Evening classes
        19: 0.08,
        20: 0.05,
        21: 0.03,
        22: 0.02,
        23: 0.02,
    }

    WEEKDAY_OUTBOUND = {
        0: 0.02,
        1: 0.01,
        2: 0.01,
        3: 0.01,
        4: 0.01,
        5: 0.02,
        6: 0.05,
        7: 0.10,
        8: 0.15,
        9: 0.20,
        10: 0.25,
        11: 0.40,
        12: 0.50,
        13: 0.45,
        14: 0.50,
        15: 0.70,
        16: 0.90,
        17: 1.00,  # Peak - end of day
        18: 0.80,
        19: 0.50,
        20: 0.30,
        21: 0.20,
        22: 0.10,
        23: 0.05,
    }

    WEEKEND_FACTOR = 0.25  # Weekend traffic is 25% of weekday


class TrafficGenerator:
    """Generates traffic demand for simulation."""

    def __init__(
        self,
        base_vehicles_per_hour: int = 500,
        traffic_multiplier: float = 1.0,
    ):
        self.base_vehicles = base_vehicles_per_hour
        self.multiplier = traffic_multiplier
        self.patterns = TrafficPatterns()

        # Campus entry/exit points (edge IDs would be set after network load)
        self.entry_points: List[str] = []
        self.exit_points: List[str] = []
        self.parking_edges: Dict[str, str] = {}  # parking_id -> edge_id

    def get_demand(self, hour: int, day_of_week: int) -> TrafficDemand:
        """Get traffic demand for specific time."""
        is_weekend = day_of_week >= 5

        if is_weekend:
            inbound_factor = 0.3
            outbound_factor = 0.3
        else:
            inbound_factor = self.patterns.WEEKDAY_INBOUND.get(hour, 0.1)
            outbound_factor = self.patterns.WEEKDAY_OUTBOUND.get(hour, 0.1)

        base_rate = (self.base_vehicles / 60) * self.multiplier

        return TrafficDemand(
            hour=hour,
            day_of_week=day_of_week,
            inbound_rate=base_rate * inbound_factor,
            outbound_rate=base_rate * outbound_factor,
            internal_rate=base_rate * 0.2,  # Internal campus traffic
        )

    def generate_vehicle_departures(
        self,
        start_hour: int,
        end_hour: int,
        day_of_week: int,
    ) -> List[Dict]:
        """Generate vehicle departure schedule for a time period."""
        departures = []
        vehicle_id = 0

        for hour in range(start_hour, end_hour):
            demand = self.get_demand(hour, day_of_week)

            # Generate inbound vehicles
            num_inbound = int(demand.inbound_rate * 60)
            for i in range(num_inbound):
                depart_time = hour * 3600 + random.randint(0, 3599)
                departures.append(
                    {
                        "id": f"veh_in_{vehicle_id}",
                        "depart": depart_time,
                        "type": "inbound",
                        "from": random.choice(self.entry_points)
                        if self.entry_points
                        else "entry_0",
                        "to": random.choice(list(self.parking_edges.values()))
                        if self.parking_edges
                        else "parking_0",
                    }
                )
                vehicle_id += 1

            # Generate outbound vehicles
            num_outbound = int(demand.outbound_rate * 60)
            for i in range(num_outbound):
                depart_time = hour * 3600 + random.randint(0, 3599)
                departures.append(
                    {
                        "id": f"veh_out_{vehicle_id}",
                        "depart": depart_time,
                        "type": "outbound",
                        "from": random.choice(list(self.parking_edges.values()))
                        if self.parking_edges
                        else "parking_0",
                        "to": random.choice(self.exit_points)
                        if self.exit_points
                        else "exit_0",
                    }
                )
                vehicle_id += 1

        # Sort by departure time
        departures.sort(key=lambda x: x["depart"])

        return departures

    def generate_routes_xml(
        self,
        departures: List[Dict],
        output_path: str,
    ):
        """Generate SUMO routes XML file from departures."""
        xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<routes xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
        xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/routes_file.xsd">

    <vType id="car" accel="2.6" decel="4.5" sigma="0.5" length="4.5"
           minGap="2.5" maxSpeed="50" guiShape="passenger"/>

"""

        for dep in departures:
            xml_content += f"""    <trip id="{dep['id']}" type="car" depart="{dep['depart']}"
          from="{dep['from']}" to="{dep['to']}"/>
"""

        xml_content += "\n</routes>\n"

        with open(output_path, "w") as f:
            f.write(xml_content)

        return output_path


def estimate_traffic_from_parking(
    parking_changes: List[Tuple[str, float, float]],
) -> Dict[str, float]:
    """
    Estimate traffic flow from parking occupancy changes.

    Args:
        parking_changes: List of (lot_id, previous_occupancy, current_occupancy)

    Returns:
        Dict with 'inbound' and 'outbound' estimated vehicle counts
    """
    total_inbound = 0
    total_outbound = 0

    for lot_id, prev, curr in parking_changes:
        delta = curr - prev

        if delta > 0:
            # Parking filling up = inbound traffic
            total_inbound += abs(delta)
        else:
            # Parking emptying = outbound traffic
            total_outbound += abs(delta)

    return {
        "inbound": total_inbound,
        "outbound": total_outbound,
        "net": total_inbound - total_outbound,
    }
