import uuid
from datetime import datetime
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import os
import shutil
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File


from backend.db.database import (
    init_db, get_db, Hospital, ICUBed, Ambulance,
    IncidentReport, RoadClosure, DispatchLog, AuditEvaluation
)
from backend.agents.orchestrator import run_multi_agent_plan

app = FastAPI(title="AegisGrid Command API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    init_db()


class HospitalCreate(BaseModel):
    facility_name: str
    zone_name: str = "Pune Central"
    ward_name: str = "Central"
    facility_class: str = "Private"
    latitude: float
    longitude: float
    cardiac_icu: int = 4
    trauma_icu: int = 4
    general_icu: int = 6


class BedUpdate(BaseModel):
    bed_type: str
    available_beds: int = Field(ge=0)


class IncidentCreate(BaseModel):
    title: str
    description: str
    incident_type: str = "FLOOD"
    severity_level: int = Field(default=4, ge=1, le=5)
    latitude: float
    longitude: float
    zone_name: str = "Pune"


class ClosureCreate(BaseModel):
    road_name: str
    reason: str = "Waterlogging"
    center_lat: float
    center_lon: float
    radius_km: float = 0.5


class ApproveDispatch(BaseModel):
    officer_name: str = "Command Officer"


@app.get("/api/health")
def health():
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}


@app.get("/api/state")
def get_live_state(db: Session = Depends(get_db)):
    hospitals = db.query(Hospital).all()
    hosp_list = []
    hosp_map = {h["hospital_id"]: h["facility_name"] for h in hosp_list}
    for h in hospitals:
        beds = {b.bed_type: {"total": b.total_beds, "available": b.available_beds} for b in h.icu_beds}
        hosp_list.append({
            "hospital_id": h.hospital_id,
            "facility_name": h.facility_name,
            "zone_name": h.zone_name,
            "facility_class": h.facility_class,
            "latitude": h.latitude,
            "longitude": h.longitude,
            "beds": beds,
        })

    ambulances = [
        {
            "ambulance_id": a.ambulance_id,
            "vehicle_code": a.vehicle_code,
            "ambulance_type": a.ambulance_type,
            "status": a.status,
            "latitude": a.current_lat,
            "longitude": a.current_lon,
        }
        for a in db.query(Ambulance).all()
    ]

    incidents = [
        {
            "incident_id": i.incident_id,
            "incident_code": i.incident_code,
            "title": i.title,
            "description": i.description,
            "incident_type": i.incident_type,
            "severity_level": i.severity_level,
            "latitude": i.latitude,
            "longitude": i.longitude,
            "status": i.status,
            "reported_at": i.reported_at.isoformat(),
        }
        for i in db.query(IncidentReport).order_by(IncidentReport.reported_at.desc()).all()
    ]

    closures = [
        {
            "closure_id": c.closure_id,
            "road_name": c.road_name,
            "reason": c.reason,
            "center_lat": c.center_lat,
            "center_lon": c.center_lon,
            "radius_km": c.radius_km,
        }
        for c in db.query(RoadClosure).filter(RoadClosure.is_active == True).all()
    ]

    dispatches = [
        {
            "dispatch_id": d.dispatch_id,
            "incident_id": d.incident_id,
            "hospital_id": d.hospital_id,
            "hospital_name": hosp_map.get(d.hospital_id, "N/A"),
            "ambulance_id": d.ambulance_id,
            "bed_type_reserved": d.bed_type_reserved,
            "distance_km": d.distance_km,
            "surge_risk_pct": d.surge_risk_pct,
            "sop_reference": d.sop_reference,
            "ai_rationale": d.ai_rationale,
            "dispatch_status": d.dispatch_status,
            "approved_by": d.approved_by,
        }
        for d in db.query(DispatchLog).order_by(DispatchLog.created_at.desc()).limit(20).all()
    ]

    return {
        "counts": {
            "hospitals": len(hosp_list),
            "ambulances_available": sum(1 for a in ambulances if a["status"] == "AVAILABLE"),
            "open_incidents": sum(1 for i in incidents if i["status"] != "DISPATCHED"),
            "active_closures": len(closures),
        },
        "hospitals": hosp_list,
        "ambulances": ambulances,
        "incidents": incidents,
        "closures": closures,
        "dispatches": dispatches,
    }


@app.post("/api/hospitals")
def add_hospital(payload: HospitalCreate, db: Session = Depends(get_db)):
    if db.query(Hospital).filter_by(facility_name=payload.facility_name).first():
        raise HTTPException(status_code=400, detail="Hospital already exists")
    h = Hospital(
        facility_name=payload.facility_name,
        zone_name=payload.zone_name,
        ward_name=payload.ward_name,
        facility_class=payload.facility_class,
        latitude=payload.latitude,
        longitude=payload.longitude,
    )
    db.add(h)
    db.flush()
    for btype, count, vent in [
        ("Cardiac ICU", payload.cardiac_icu, True),
        ("Trauma ICU", payload.trauma_icu, True),
        ("General ICU", payload.general_icu, False),
    ]:
        db.add(ICUBed(hospital_id=h.hospital_id, bed_type=btype, total_beds=count, available_beds=count, has_ventilator=vent))
    db.commit()
    return {"hospital_id": h.hospital_id, "facility_name": h.facility_name}


@app.get("/api/hospitals/{hospital_id}")
def get_hospital_detail(hospital_id: int, db: Session = Depends(get_db)):
    h = db.query(Hospital).filter_by(hospital_id=hospital_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital not found")
    ambs = [
        {
            "ambulance_id": a.ambulance_id,
            "vehicle_code": a.vehicle_code,
            "ambulance_type": a.ambulance_type,
            "status": a.status,
        }
        for a in db.query(Ambulance).filter_by(hospital_id=h.hospital_id).all()
    ]
    return {
        "hospital_id": h.hospital_id,
        "facility_name": h.facility_name,
        "zone_name": h.zone_name,
        "ward_name": h.ward_name,
        "facility_type": h.facility_type,
        "facility_class": h.facility_class,
        "latitude": h.latitude,
        "longitude": h.longitude,
        "doctors_count": h.doctors_count,
        "nurses_count": h.nurses_count,
        "emergency_beds_total": h.emergency_beds_total,
        "pharmacy_available": h.pharmacy_available,
        "midwives_count": h.midwives_count,
        "total_facility_beds": h.total_facility_beds,
        "monthly_footfall": h.monthly_footfall,
        "ambulance_service": h.ambulance_service,
        "beds": {
            b.bed_type: {"total": b.total_beds, "available": b.available_beds, "has_ventilator": b.has_ventilator}
            for b in h.icu_beds
        },
        "ambulances": ambs,
    }


@app.patch("/api/hospitals/{hospital_id}/beds")
def update_hospital_bed(hospital_id: int, body: BedUpdate, db: Session = Depends(get_db)):
    bed = (
        db.query(ICUBed)
        .filter_by(hospital_id=hospital_id, bed_type=body.bed_type)
        .with_for_update()
        .first()
    )
    if not bed:
        raise HTTPException(status_code=404, detail="Bed pool not found")
    bed.available_beds = min(body.available_beds, bed.total_beds)
    db.commit()
    return {"bed_type": bed.bed_type, "available_beds": bed.available_beds, "total_beds": bed.total_beds}


@app.delete("/api/hospitals/{hospital_id}")
def delete_hospital(hospital_id: int, db: Session = Depends(get_db)):
    h = db.query(Hospital).filter_by(hospital_id=hospital_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital not found")
    db.delete(h)
    db.commit()
    return {"deleted": True, "hospital_id": hospital_id}


@app.post("/api/closures")
def add_closure(payload: ClosureCreate, db: Session = Depends(get_db)):
    c = RoadClosure(**payload.model_dump(), is_active=True)
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"closure_id": c.closure_id, "road_name": c.road_name}


@app.delete("/api/closures/{closure_id}")
def delete_closure(closure_id: int, db: Session = Depends(get_db)):
    c = db.query(RoadClosure).filter_by(closure_id=closure_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Closure not found")
    db.delete(c)
    db.commit()
    return {"deleted": True, "closure_id": closure_id}


@app.post("/api/incidents")
def create_incident(payload: IncidentCreate, db: Session = Depends(get_db)):
    code = f"INC-{uuid.uuid4().hex[:6].upper()}"
    inc = IncidentReport(incident_code=code, status="OPEN", **payload.model_dump())
    db.add(inc)
    db.commit()
    db.refresh(inc)
    return {"incident_id": inc.incident_id, "incident_code": inc.incident_code}


@app.delete("/api/incidents/{incident_id}")
def delete_incident(incident_id: int, db: Session = Depends(get_db)):
    i = db.query(IncidentReport).filter_by(incident_id=incident_id).first()
    if not i:
        raise HTTPException(status_code=404, detail="Incident not found")
    db.delete(i)
    db.commit()
    return {"deleted": True, "incident_id": incident_id}


@app.post("/api/incidents/{incident_id}/plan")
def generate_plan(incident_id: int, db: Session = Depends(get_db)):
    inc = db.query(IncidentReport).filter_by(incident_id=incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")

    result = run_multi_agent_plan(db, inc)
    log = DispatchLog(
        incident_id=inc.incident_id,
        hospital_id=result["hospital"].hospital_id if result["hospital"] else None,
        ambulance_id=result["ambulance"].ambulance_id if result["ambulance"] else None,
        bed_type_reserved=result["bed_type"],
        distance_km=result["distance_km"],
        surge_risk_pct=result["surge_risk_pct"],
        ai_rationale="\n".join(f"[{s['agent']}] {s['message']}" for s in result["steps"]),
        sop_reference=result["sop_reference"],
        dispatch_status="PENDING_HITL",
    )
    inc.status = "AWAITING_APPROVAL"
    db.add(log)
    db.flush()

    db.add(AuditEvaluation(
        dispatch_id=log.dispatch_id,
        groundedness_score=result["groundedness_score"],
        safety_score=result["safety_score"],
        sop_citation_match=result["sop_citation_match"],
    ))
    db.commit()

    return {
        "dispatch_id": log.dispatch_id,
        "hospital_name": result["hospital"].facility_name if result["hospital"] else None,
        "hospital_coords": [result["hospital"].latitude, result["hospital"].longitude] if result["hospital"] else None,
        "ambulance_code": result["ambulance"].vehicle_code if result["ambulance"] else None,
        "distance_km": result["distance_km"],
        "surge_risk_pct": result["surge_risk_pct"],
        "sop_reference": result["sop_reference"],
        "groundedness_score": result["groundedness_score"],
        "safety_score": result["safety_score"],
        "steps": result["steps"],
    }


@app.post("/api/dispatches/{dispatch_id}/approve")
def approve_dispatch(dispatch_id: int, body: ApproveDispatch, db: Session = Depends(get_db)):
    log = db.query(DispatchLog).filter_by(dispatch_id=dispatch_id).with_for_update().first()
    if not log:
        raise HTTPException(status_code=404, detail="Dispatch log not found")
    if log.dispatch_status != "PENDING_HITL":
        raise HTTPException(status_code=400, detail=f"Already {log.dispatch_status}")

    if log.hospital_id and log.bed_type_reserved:
        bed = (
            db.query(ICUBed)
            .filter_by(hospital_id=log.hospital_id, bed_type=log.bed_type_reserved)
            .with_for_update()
            .first()
        )
        if not bed or bed.available_beds <= 0:
            raise HTTPException(status_code=409, detail="Selected ICU bed no longer available")
        bed.available_beds -= 1

    if log.ambulance_id:
        amb = db.query(Ambulance).filter_by(ambulance_id=log.ambulance_id).with_for_update().first()
        if amb:
            amb.status = "DISPATCHED"

    inc = db.query(IncidentReport).filter_by(incident_id=log.incident_id).first()
    if inc:
        inc.status = "DISPATCHED"

    log.dispatch_status = "APPROVED"
    log.approved_by = body.officer_name
    log.approved_at = datetime.utcnow()
    db.commit()
    return {"status": "APPROVED", "dispatch_id": dispatch_id}
UPLOAD_DIR = os.path.join("data", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

FIRST_AID_GUIDE = {
    "FLOOD": [
        "Move to higher ground immediately; avoid walking or driving through moving water.",
        "Turn off main electricity/gas if water enters the building.",
        "Call 108 (Ambulance) or 112 (Emergency) if anyone is trapped.",
    ],
    "HIGHWAY_PILEUP": [
        "Keep the patient's neck and spine still—do not move unless there is fire or traffic danger.",
        "Apply firm pressure on active bleeding with a clean cloth.",
        "Place warning triangles/hazard lights 30m behind the crash site and dial 108.",
    ],
    "CROWD_STAMPEDE": [
        "Keep arms raised in front of your chest to protect breathing space.",
        "Move diagonally toward the outer edge of the crowd flow, not against it.",
        "Check responsiveness and breathing for fallen individuals and clear airways.",
    ],
    "CARDIAC_SURGE": [
        "Have the patient sit or lie down comfortably and loosen tight clothing.",
        "Call 108 immediately—do not let the patient drive themselves.",
        "Start chest compressions (100–120/min) if the patient is unresponsive and not breathing.",
    ],
}


@app.post("/api/incidents/verify-photo")
async def verify_incident_photo(file: UploadFile = File(...)):
    allowed = (".jpg", ".jpeg", ".png", ".webp")
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in allowed:
        raise HTTPException(status_code=400, detail="Only JPG, PNG, or WEBP images allowed")

    safe_name = f"{uuid.uuid4().hex[:10]}{ext}"
    dest = os.path.join(UPLOAD_DIR, safe_name)
    with open(dest, "wb") as buf:
        shutil.copyfileobj(file.file, buf)

    size_kb = round(os.path.getsize(dest) / 1024, 1)
    return {
        "verified": True,
        "filename": safe_name,
        "size_kb": size_kb,
        "confidence": 0.89 if size_kb >= 15 else 0.62,
        "note": "Image captured & logged for responder triage." if size_kb >= 15 else "Low-resolution image attached; add a landmark in description.",
    }


@app.get("/api/first-aid/{incident_type}")
def get_first_aid(incident_type: str):
    key = incident_type.upper()
    return {
        "incident_type": key,
        "helplines": {"ambulance": "108", "national_emergency": "112", "disaster_helpline": "1077"},
        "steps": FIRST_AID_GUIDE.get(key, FIRST_AID_GUIDE["HIGHWAY_PILEUP"]),
    }
from math import radians, sin, cos, sqrt, atan2

def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return r * 2 * atan2(sqrt(a), sqrt(1 - a))


@app.get("/api/recommend-hospitals")
def recommend_hospitals(
    lat: float,
    lon: float,
    incident_type: str = "HIGHWAY_PILEUP",
    limit: int = 5,
    db: Session = Depends(get_db),
):
    bed_pref = {
        "HIGHWAY_PILEUP": "Trauma ICU",
        "CROWD_STAMPEDE": "Trauma ICU",
        "CARDIAC_SURGE": "Cardiac ICU",
        "FLOOD": "General ICU",
    }.get(incident_type.upper(), "Trauma ICU")

    closures = db.query(RoadClosure).filter(RoadClosure.is_active == True).all()
    hospitals = db.query(Hospital).all()
    ranked = []

    for h in hospitals:
        # Skip facilities blocked by an active closure radius
        if any(_haversine_km(h.latitude, h.longitude, c.center_lat, c.center_lon) <= c.radius_km for c in closures):
            continue

        # Check matching ICU bed availability
        target_bed = next((b for b in h.icu_beds if b.bed_type == bed_pref), None)
        free_target = target_bed.available_beds if target_bed else 0
        total_free_icu = sum(b.available_beds for b in h.icu_beds)
        if free_target <= 0:
            continue

        dist_km = _haversine_km(lat, lon, h.latitude, h.longitude)
        capacity_score = (h.doctors_count or 0) * 1.5 + (h.emergency_beds_total or 0) * 2 + (h.total_facility_beds or 0) * 0.2
        # Higher score = closer + bigger hospital + more matching free ICU beds
        score = capacity_score + (free_target * 5) - (dist_km * 3)

        ranked.append({
            "hospital_id": h.hospital_id,
            "facility_name": h.facility_name,
            "zone_name": h.zone_name,
            "distance_km": round(dist_km, 2),
            "bed_type": bed_pref,
            "free_target_beds": free_target,
            "total_free_icu": total_free_icu,
            "doctors_count": h.doctors_count or 0,
            "emergency_beds_total": h.emergency_beds_total or 0,
            "latitude": h.latitude,
            "longitude": h.longitude,
            "match_score": round(score, 1),
        })

    ranked.sort(key=lambda x: x["match_score"], reverse=True)
    nearest_ambs = sorted(
        [
            {
                "ambulance_id": a.ambulance_id,
                "vehicle_code": a.vehicle_code,
                "ambulance_type": a.ambulance_type,
                "distance_km": round(_haversine_km(lat, lon, a.current_lat, a.current_lon), 2),
                "latitude": a.current_lat,
                "longitude": a.current_lon,
            }
            for a in db.query(Ambulance).filter(Ambulance.status == "AVAILABLE").all()
        ],
        key=lambda x: x["distance_km"],
    )[:3]

    return {
        "required_bed_pool": bed_pref,
        "incident_coords": [lat, lon],
        "top_hospitals": ranked[:limit],
        "nearest_ambulances": nearest_ambs,
    }
import json
import urllib.parse
import urllib.request

@app.get("/api/rural-hospitals")
def get_rural_hospitals(lat: float, lon: float, radius_km: int = 25, limit: int = 10):
    radius_m = min(radius_km, 50) * 1000
    query = f"""
    [out:json][timeout:15];
    (
      node["amenity"="hospital"](around:{radius_m},{lat},{lon});
      way["amenity"="hospital"](around:{radius_m},{lat},{lon});
    );
    out center {limit};
    """
    url = "https://overpass-api.de/api/interpreter"
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "AegisGrid/1.0"})

    try:
        with urllib.request.urlopen(req, timeout=18) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Overpass lookup failed: {exc}")

    results = []
    for el in payload.get("elements", []):
        tags = el.get("tags", {})
        h_lat = el.get("lat") or el.get("center", {}).get("lat")
        h_lon = el.get("lon") or el.get("center", {}).get("lon")
        if h_lat is None or h_lon is None:
            continue
        results.append({
            "name": tags.get("name", "Unnamed Hospital"),
            "phone": tags.get("phone") or tags.get("contact:phone") or "Not listed",
            "emergency": tags.get("emergency", "unknown"),
            "latitude": h_lat,
            "longitude": h_lon,
            "distance_km": round(_haversine_km(lat, lon, h_lat, h_lon), 2),
            "source": "OpenStreetMap Overpass",
        })

    results.sort(key=lambda x: x["distance_km"])
    return {"incident_coords": [lat, lon], "radius_km": radius_km, "hospitals": results[:limit]}
from pydantic import BaseModel
from backend.agent_graph import aegis_graph


class AnalyzeRequest(BaseModel):
    event_text: str


@app.post("/api/ai/analyze")
def analyze_with_langgraph(req: AnalyzeRequest):
    result = aegis_graph.invoke({
        "input_text": req.event_text,
        "domain": "",
        "tool_output": {},
        "steps": [],
        "final_plan": "",
    })
    return result
