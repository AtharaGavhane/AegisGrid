import os
from datetime import datetime
import joblib
import numpy as np
import pandas as pd

MODEL_PATH = os.path.join("backend", "core", "surge_model.pkl")

_bundle = None
if os.path.exists(MODEL_PATH):
    try:
        _bundle = joblib.load(MODEL_PATH)
    except Exception:
        _bundle = None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lon1)
    dp = np.radians(lat2 - lat1)
    dl = np.radians(lon2 - lon1)
    a = np.sin(dp / 2.0) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2.0) ** 2
    return float(2 * r * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0))))


def monte_carlo_surge_risk(
    available_beds: int,
    severity_level: int,
    total_beds: int = 20,
    doctors_count: int = 5,
    nurses_count: int = 10,
    monthly_footfall: int = 500,
    hour_of_day: int | None = None,
    is_rainy: int = 0,
    iterations: int = 2000,
) -> float:
    if available_beds <= 0:
        return 100.0

    # Use custom-trained Random Forest model (surge_model.pkl) when available
    if _bundle is not None:
        if hour_of_day is None:
            hour_of_day = datetime.now().hour

        features = pd.DataFrame([{
            "available_beds": int(available_beds),
            "total_beds": int(total_beds or 0),
            "doctors_count": int(doctors_count or 0),
            "nurses_count": int(nurses_count or 0),
            "monthly_footfall": int(monthly_footfall or 0),
            "severity_level": int(severity_level),
            "hour_of_day": int(hour_of_day),
            "is_rainy": int(is_rainy),
        }])[_bundle["features"]]

        pred = float(_bundle["model"].predict(features)[0])
        return round(float(np.clip(pred, 2.0, 99.5)), 1)

    # Fallback Monte Carlo formula if .pkl is missing
    lam = max(0.5, severity_level * 1.4)
    rng = np.random.default_rng(42)
    simulated_demand = rng.poisson(lam=lam, size=iterations)
    overflow_prob = np.mean(simulated_demand >= available_beds) * 100.0
    return round(float(overflow_prob), 1)
