from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional, Literal
from pathlib import Path
from app.simulation.manager import get_simulation_manager
from app.simulation.graph_visualizer import (
    regenerate_graph_visualization,
    get_graph_json,
    GRAPH_HTML_PATH,
    GRAPH_JSON_PATH,
)

router = APIRouter()


class SimulationControlRequest(BaseModel):
    action: Literal["play", "pause", "stop", "reset"]
    speed: Optional[float] = None
    jump_to_time: Optional[str] = None


class SimulationConfigRequest(BaseModel):
    day_of_week: int = 0  # 0=Monday, 6=Sunday
    start_hour: int = 8
    traffic_multiplier: float = 1.0


@router.get("/status")
async def get_simulation_status():
    """Get current simulation state."""
    return get_simulation_manager().get_status()


@router.post("/control")
async def control_simulation(request: SimulationControlRequest):
    """Control simulation playback (play/pause/stop/reset)."""
    try:
        sim = get_simulation_manager()
        if request.action == "play":
            sim.play(speed=request.speed)
            # Regenerate graph on first play (when simulation starts fresh)
            if sim.current_step == 0:
                try:
                    regenerate_graph_visualization()
                except Exception as e:
                    pass  # Don't fail simulation if graph generation fails
        elif request.action == "pause":
            sim.pause()
        elif request.action == "stop":
            sim.stop()
        elif request.action == "reset":
            sim.reset()
            # Regenerate graph after reset
            try:
                regenerate_graph_visualization()
            except Exception as e:
                pass

        return {"status": "success", "action": request.action}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/configure")
async def configure_simulation(request: SimulationConfigRequest):
    """Configure simulation parameters."""
    try:
        get_simulation_manager().configure(
            day_of_week=request.day_of_week,
            start_hour=request.start_hour,
            traffic_multiplier=request.traffic_multiplier,
        )
        return {"status": "configured", "config": request.model_dump()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/vehicles")
async def get_vehicles():
    """Get current vehicle positions."""
    return {"vehicles": get_simulation_manager().get_vehicles()}


@router.get("/traffic-density")
async def get_traffic_density():
    """Get traffic density by road segment."""
    return {"segments": get_simulation_manager().get_traffic_density()}


# === Graph Visualization Endpoints ===

@router.post("/graph/regenerate")
async def regenerate_graph():
    """
    Regenerate the integrated graph visualization.

    This rebuilds the graph from the current road network and parking lots,
    then generates both HTML and JSON visualization files.
    """
    try:
        result = regenerate_graph_visualization()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/graph/view")
async def view_graph():
    """
    Get the graph visualization HTML file.

    Returns the interactive Folium map. Regenerates if not exists.
    """
    if not GRAPH_HTML_PATH.exists():
        regenerate_graph_visualization()

    if GRAPH_HTML_PATH.exists():
        return FileResponse(
            GRAPH_HTML_PATH,
            media_type="text/html",
            filename="graph_visualization.html"
        )
    else:
        raise HTTPException(status_code=404, detail="Graph visualization not available")


@router.get("/graph/json")
async def get_graph_data():
    """
    Get the graph data as JSON.

    Returns nodes, edges, and statistics. Regenerates if not exists.
    """
    data = get_graph_json()
    if data is None:
        result = regenerate_graph_visualization()
        data = get_graph_json()

    if data:
        return JSONResponse(content=data)
    else:
        raise HTTPException(status_code=404, detail="Graph data not available")


@router.get("/graph/stats")
async def get_graph_stats():
    """Get graph statistics without regenerating."""
    data = get_graph_json()
    if data:
        return {
            "stats": data.get("stats", {}),
            "generated_at": data.get("generated_at"),
            "bounds": data.get("bounds"),
        }
    else:
        # Generate if doesn't exist
        result = regenerate_graph_visualization()
        return {
            "stats": result.get("stats", {}),
            "generated_at": result.get("generated_at"),
        }
