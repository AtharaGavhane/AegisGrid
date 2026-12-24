from fastmcp import FastMCP
from backend.db.database import SessionLocal, Hospital, Ambulance

mcp = FastMCP("AegisGrid-SOC-MCP")


@mcp.tool
def query_hospital_capacity(bed_type: str = "Trauma ICU", limit: int = 5) -> list[dict]:
    db = SessionLocal()
    try:
        rows = []
        for h in db.query(Hospital).all():
            target = next((b for b in h.icu_beds if b.bed_type == bed_type), None)
            free = target.available_beds if target else 0
            if free > 0:
                rows.append({
                    "hospital_id": h.hospital_id,
                    "name": h.facility_name,
                    "zone": h.zone_name,
                    "free_beds": free,
                    "doctors": h.doctors_count or 0,
                })
        rows.sort(key=lambda x: (x["free_beds"], x["doctors"]), reverse=True)
        return rows[:limit]
    finally:
        db.close()


@mcp.tool
def check_available_ambulances(limit: int = 5) -> list[dict]:
    db = SessionLocal()
    try:
        ambs = db.query(Ambulance).filter(Ambulance.status == "AVAILABLE").limit(limit).all()
        return [
            {
                "vehicle_code": a.vehicle_code,
                "type": a.ambulance_type,
                "lat": a.current_lat,
                "lon": a.current_lon,
            }
            for a in ambs
        ]
    finally:
        db.close()


@mcp.tool
def inspect_soc_threat_signals(event_text: str) -> dict:
    keywords = [
        "ddos",
        "ransomware",
        "breach",
        "unauthorized",
        "sql injection",
        "phishing",
        "malware",
        "failed login",
        "server down",
    ]
    lower = event_text.lower()
    hits = [k for k in keywords if k in lower]
    return {
        "threat_detected": len(hits) > 0,
        "matched_indicators": hits,
        "severity": "CRITICAL" if len(hits) >= 2 else ("HIGH" if len(hits) == 1 else "LOW"),
    }


if __name__ == "__main__":
    mcp.run()
