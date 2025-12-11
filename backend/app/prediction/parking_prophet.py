"""
Parking availability prediction using Facebook Prophet.
"""
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
import logging
import pickle
from pathlib import Path

logger = logging.getLogger(__name__)

# Try to import Prophet
try:
    from prophet import Prophet

    PROPHET_AVAILABLE = True
except ImportError:
    PROPHET_AVAILABLE = False
    logger.warning("Prophet not available. Using fallback pattern-based predictions.")


class ParkingPredictor:
    """Predicts parking availability using Prophet or pattern-based fallback."""

    def __init__(self, lot_id: str, model_dir: str = "models"):
        self.lot_id = lot_id
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.model: Optional[Prophet] = None
        self._data_points = 0

    def train(self, historical_data: pd.DataFrame) -> bool:
        """
        Train the prediction model on historical data.

        Args:
            historical_data: DataFrame with 'time' and 'percent_full' columns

        Returns:
            True if training was successful
        """
        if not PROPHET_AVAILABLE:
            logger.warning("Prophet not available, using pattern-based predictions")
            self._data_points = len(historical_data)
            return False

        if len(historical_data) < 100:
            logger.warning(
                f"Insufficient data for training: {len(historical_data)} points"
            )
            return False

        try:
            # Prepare data for Prophet
            df = historical_data[["time", "percent_full"]].copy()
            df.columns = ["ds", "y"]
            df["ds"] = pd.to_datetime(df["ds"])

            # Create and configure model
            self.model = Prophet(
                daily_seasonality=True,
                weekly_seasonality=True,
                yearly_seasonality=False,  # Not enough data initially
                changepoint_prior_scale=0.05,
                seasonality_mode="multiplicative",
            )

            # Add custom seasonality for academic schedule
            self.model.add_seasonality(
                name="quarter", period=90, fourier_order=3  # Academic quarter
            )

            # Fit model
            self.model.fit(df)
            self._data_points = len(df)

            # Save model
            self._save_model()

            logger.info(f"Trained model for lot {self.lot_id} with {len(df)} points")
            return True

        except Exception as e:
            logger.error(f"Failed to train model: {e}")
            return False

    def predict(
        self,
        target_times: List[datetime],
        include_confidence: bool = True,
    ) -> List[Dict]:
        """
        Predict parking availability for given times.

        Args:
            target_times: List of datetime objects to predict for
            include_confidence: Whether to include confidence intervals

        Returns:
            List of prediction dictionaries
        """
        if self.model and PROPHET_AVAILABLE:
            return self._prophet_predict(target_times, include_confidence)
        else:
            return self._pattern_predict(target_times)

    def _prophet_predict(
        self,
        target_times: List[datetime],
        include_confidence: bool,
    ) -> List[Dict]:
        """Make predictions using Prophet model."""
        try:
            # Create future dataframe
            future = pd.DataFrame({"ds": target_times})

            # Make predictions
            forecast = self.model.predict(future)

            predictions = []
            for _, row in forecast.iterrows():
                pred = {
                    "time": row["ds"].isoformat(),
                    "predicted_percent_full": max(0, min(100, row["yhat"])),
                    "model": "prophet",
                }

                if include_confidence:
                    pred["confidence_lower"] = max(0, row["yhat_lower"])
                    pred["confidence_upper"] = min(100, row["yhat_upper"])

                predictions.append(pred)

            return predictions

        except Exception as e:
            logger.error(f"Prophet prediction failed: {e}")
            return self._pattern_predict(target_times)

    def _pattern_predict(self, target_times: List[datetime]) -> List[Dict]:
        """Fallback pattern-based predictions."""
        # Typical parking patterns by hour
        hourly_pattern = {
            0: 15,
            1: 12,
            2: 10,
            3: 10,
            4: 10,
            5: 12,
            6: 20,
            7: 45,
            8: 70,
            9: 85,
            10: 90,
            11: 88,
            12: 85,
            13: 82,
            14: 78,
            15: 72,
            16: 60,
            17: 45,
            18: 35,
            19: 28,
            20: 22,
            21: 18,
            22: 16,
            23: 15,
        }

        predictions = []
        for t in target_times:
            hour = t.hour
            is_weekend = t.weekday() >= 5

            base_pred = hourly_pattern.get(hour, 50)

            # Adjust for weekend
            if is_weekend:
                base_pred = base_pred * 0.35

            predictions.append(
                {
                    "time": t.isoformat(),
                    "predicted_percent_full": base_pred,
                    "confidence_lower": max(0, base_pred - 15),
                    "confidence_upper": min(100, base_pred + 15),
                    "model": "pattern",
                }
            )

        return predictions

    def predict_next_hours(self, hours: int = 24) -> List[Dict]:
        """Predict parking availability for the next N hours."""
        now = datetime.now()
        target_times = [now + timedelta(hours=h) for h in range(hours)]
        return self.predict(target_times)

    def _save_model(self):
        """Save trained model to disk."""
        if self.model:
            model_path = self.model_dir / f"{self.lot_id}_prophet.pkl"
            with open(model_path, "wb") as f:
                pickle.dump(self.model, f)

    def _load_model(self) -> bool:
        """Load trained model from disk."""
        model_path = self.model_dir / f"{self.lot_id}_prophet.pkl"
        if model_path.exists():
            try:
                with open(model_path, "rb") as f:
                    self.model = pickle.load(f)
                return True
            except Exception as e:
                logger.error(f"Failed to load model: {e}")
        return False

    def get_confidence_level(self) -> str:
        """Return confidence level based on training data quantity."""
        if self._data_points < 100:
            return "low"
        elif self._data_points < 1000:
            return "medium"
        else:
            return "high"


class ParkingPredictionService:
    """Service for managing parking predictions across all lots."""

    def __init__(self):
        self.predictors: Dict[str, ParkingPredictor] = {}

    def get_predictor(self, lot_id: str) -> ParkingPredictor:
        """Get or create predictor for a lot."""
        if lot_id not in self.predictors:
            self.predictors[lot_id] = ParkingPredictor(lot_id)
        return self.predictors[lot_id]

    def predict_all_lots(
        self,
        lot_ids: List[str],
        hours_ahead: int = 4,
    ) -> Dict[str, List[Dict]]:
        """Get predictions for all specified lots."""
        predictions = {}
        for lot_id in lot_ids:
            predictor = self.get_predictor(lot_id)
            predictions[lot_id] = predictor.predict_next_hours(hours_ahead)
        return predictions

    def predict_for_time(
        self,
        lot_ids: List[str],
        target_time: datetime,
    ) -> Dict[str, Dict]:
        """Get predictions for all lots at a specific time."""
        predictions = {}
        for lot_id in lot_ids:
            predictor = self.get_predictor(lot_id)
            preds = predictor.predict([target_time])
            if preds:
                predictions[lot_id] = preds[0]
        return predictions


# Global service instance
_prediction_service: Optional[ParkingPredictionService] = None


def get_prediction_service() -> ParkingPredictionService:
    """Get or create the global prediction service."""
    global _prediction_service
    if _prediction_service is None:
        _prediction_service = ParkingPredictionService()
    return _prediction_service
