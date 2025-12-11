from fastapi import APIRouter
from typing import Optional
from datetime import datetime, timedelta

from app.collectors.parking_collector import get_parking_collector
from app.prediction.parking_prophet import get_prediction_service
from app.simulation.manager import get_simulation_manager

router = APIRouter()


@router.get("/lots")
async def get_parking_lots(lot_type: Optional[str] = None, source: Optional[str] = None):
    """
    Get all parking lots with current availability.

    Args:
        lot_type: Filter by lot type (S=Student, V=Visitor)
        source: Data source - "simulation" for live simulation data,
                "collector" for API/mock data (default: auto-detect based on simulation state)
    """
    sim = get_simulation_manager()

    # Use simulation data if running, unless explicitly requesting collector
    if source == "simulation" or (source != "collector" and sim.is_running):
        lots = sim.get_parking_lots()
    else:
        collector = get_parking_collector()
        lots = await collector.get_current_availability()

    # Filter by type if specified
    if lot_type:
        lots = [lot for lot in lots if lot.get("lot_type") == lot_type]

    return {"lots": lots}


@router.get("/lots/{lot_id}")
async def get_parking_lot(lot_id: str):
    """Get detailed info for a specific parking lot."""
    collector = get_parking_collector()
    lots = await collector.get_current_availability()

    for lot in lots:
        if lot["id"] == lot_id:
            # Add predictions
            prediction_service = get_prediction_service()
            predictions = prediction_service.get_predictor(lot_id).predict_next_hours(4)
            lot["predictions"] = predictions
            return lot

    return {"error": "Lot not found"}, 404


@router.get("/predictions")
async def get_parking_predictions(
    day_of_week: Optional[int] = None,
    hour: Optional[int] = None,
):
    """Get parking availability predictions."""
    collector = get_parking_collector()
    lots = await collector.get_current_availability()
    lot_ids = [lot["id"] for lot in lots]

    prediction_service = get_prediction_service()

    # If specific time requested, predict for that time
    if day_of_week is not None and hour is not None:
        # Calculate target datetime
        now = datetime.now()
        days_until = (day_of_week - now.weekday()) % 7
        target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        target = target + timedelta(days=days_until)

        predictions = prediction_service.predict_for_time(lot_ids, target)
    else:
        # Predict for next 4 hours
        predictions = prediction_service.predict_all_lots(lot_ids, hours_ahead=4)

    return {
        "predictions": predictions,
        "model_version": "1.0.0",
        "generated_at": datetime.now().isoformat(),
    }
