import os
import re
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, r2_score

CSV_PATH = os.path.join("data", "datasets", "PMC Hospital Infrastructure.csv")
MODEL_OUT = os.path.join("backend", "core", "surge_model.pkl")


def parse_int(val, default=0):
    m = re.search(r"\d+", str(val).replace(",", ""))
    return int(m.group()) if m else default


def build_training_data():
    df = pd.read_csv(CSV_PATH).fillna("")
    df.columns = [c.strip() for c in df.columns]

    rng = np.random.default_rng(42)
    rows = []

    for _, r in df.iterrows():
        emg_beds = parse_int(r.get("Number of Beds in Emergency Wards", 0))
        total_beds = parse_int(r.get("Number of Beds in facility type", 0))
        doctors = parse_int(r.get("Number of Doctors / Physicians", 0))
        nurses = parse_int(r.get("Number of Nurses", 0))
        footfall = parse_int(r.get("Average Monthly Patient Footfall", 0))

        base_cap = max(1, emg_beds if emg_beds > 0 else max(1, total_beds // 6))

        # Generate 15 realistic emergency scenarios per hospital
        for _ in range(15):
            available_beds = int(rng.integers(0, base_cap + 1))
            severity_level = int(rng.integers(1, 6))       # 1 to 5
            hour_of_day = int(rng.integers(0, 24))         # 0 to 23
            is_rainy = int(rng.choice([0, 1], p=[0.7, 0.3]))

            # Compute realistic target surge overflow risk (0-100%)
            peak_bonus = 1.25 if (8 <= hour_of_day <= 11 or 18 <= hour_of_day <= 22) else 1.0
            rain_bonus = 1.20 if is_rainy else 1.0
            footfall_pressure = min(1.5, footfall / 5000.0) if footfall > 0 else 0.4
            staff_ratio = (doctors + nurses) / max(1, base_cap)
            staff_relief = max(0.65, min(1.0, 1.0 - (staff_ratio * 0.04)))

            occupancy_ratio = 1.0 - (available_beds / base_cap)
            expected_arrivals = severity_level * 0.85 * peak_bonus * rain_bonus * (0.7 + footfall_pressure * 0.5)
            pressure = (expected_arrivals / max(0.5, available_beds + 0.5)) * 32.0

            risk = (occupancy_ratio * 45.0 + pressure * staff_relief) + rng.normal(0, 4.0)
            risk = float(np.clip(risk, 2.0, 99.5))

            rows.append({
                "available_beds": available_beds,
                "total_beds": total_beds,
                "doctors_count": doctors,
                "nurses_count": nurses,
                "monthly_footfall": footfall,
                "severity_level": severity_level,
                "hour_of_day": hour_of_day,
                "is_rainy": is_rainy,
                "surge_risk_pct": round(risk, 2),
            })

    return pd.DataFrame(rows)


def main():
    if not os.path.exists(CSV_PATH):
        raise FileNotFoundError(f"Dataset not found at {CSV_PATH}")

    data = build_training_data()
    feature_cols = [
        "available_beds",
        "total_beds",
        "doctors_count",
        "nurses_count",
        "monthly_footfall",
        "severity_level",
        "hour_of_day",
        "is_rainy",
    ]
    X = data[feature_cols]
    y = data["surge_risk_pct"]

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    model = RandomForestRegressor(
        n_estimators=150,
        max_depth=12,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_train, y_train)

    preds = model.predict(X_test)
    mae = mean_absolute_error(y_test, preds)
    r2 = r2_score(y_test, preds)

    os.makedirs(os.path.dirname(MODEL_OUT), exist_ok=True)
    joblib.dump({"model": model, "features": feature_cols}, MODEL_OUT)

    print(f"MODEL TRAINED & SAVED: {MODEL_OUT}")
    print(f"Rows trained: {len(X_train)} | Test rows: {len(X_test)}")
    print(f"MAE: {mae:.2f}% | R2 Score: {r2:.4f}")


if __name__ == "__main__":
    main()
