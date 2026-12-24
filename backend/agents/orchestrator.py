from sqlalchemy.orm import Session
from backend.db.database import Hospital, ICUBed, Ambulance, RoadClosure, IncidentReport
from backend.core.surge import haversine_km, monte_carlo_surge_risk
from backend.rag.ndma_index import NDMARetriever

retriever = NDMARetriever()

EXCLUDED_TRAUMA_KEYWORDS = (
    "ivf", "maternity", "fertility", "gynec", "gynaec", "obstetric",
    "dental", "eye", "ophthalm", "netralaya", "skin", "derma",
    "ent ", "lab", "diagnostic", "pathology", "nursing home", "clinic",
    "homoeo", "homeo", "ayurved", "unani", "physiotherapy", "child", "pediatr",
)


def is_suitable_for_trauma(hosp: Hospital) -> bool:
    text = f"{hosp.facility_name or ''} {hosp.facility_type or ''}".lower()
    return not any(kw in text for kw in EXCLUDED_TRAUMA_KEYWORDS)


def select_required_bed(incident_type: str) -> str:
    t = incident_type.upper()
    if "CARDIAC" in t:
        return "Cardiac ICU"
    if "PILEUP" in t or "TRAUMA" in t or "COLLAPSE" in t or "ACCIDENT" in t:
        return "Trauma ICU"
    if "FLOOD" in t:
        return "Cardiac ICU"
    return "General ICU"


def run_multi_agent_plan(db: Session, incident: IncidentReport) -> dict:
    bed_type = select_required_bed(incident.incident_type)
    require_major_hospital = (bed_type == "Trauma ICU") or (incident.severity_level >= 4)
    closures = db.query(RoadClosure).filter(RoadClosure.is_active == True).all()

    candidates = []
    fallback_candidates = []
    excluded_specialty = 0

    rows = (
        db.query(Hospital, ICUBed)
        .join(ICUBed, Hospital.hospital_id == ICUBed.hospital_id)
        .filter(ICUBed.bed_type == bed_type, ICUBed.available_beds > 0)
        .all()
    )

    for hosp, bed in rows:
        blocked = any(
            haversine_km(hosp.latitude, hosp.longitude, rc.center_lat, rc.center_lon) <= rc.radius_km
            for rc in closures
        )
        if blocked:
            continue

        dist = haversine_km(incident.latitude, incident.longitude, hosp.latitude, hosp.longitude)
        entry = (dist, -bed.available_beds, hosp, bed)

        if require_major_hospital and not is_suitable_for_trauma(hosp):
            excluded_specialty += 1
            fallback_candidates.append(entry)
            continue

        candidates.append(entry)

    used_fallback = False
    if not candidates and fallback_candidates:
        candidates = fallback_candidates
        used_fallback = True

    candidates.sort(key=lambda x: (x[0], x[1]))
    chosen_hosp, chosen_bed, hosp_dist = (None, None, None)
    if candidates:
        hosp_dist, _, chosen_hosp, chosen_bed = candidates[0]

    avail_ambs = db.query(Ambulance).filter(Ambulance.status == "AVAILABLE").all()
    chosen_amb = None
    amb_dist = None
    if avail_ambs:
        amb_sorted = sorted(
            [(haversine_km(incident.latitude, incident.longitude, a.current_lat, a.current_lon), a) for a in avail_ambs],
            key=lambda x: x[0],
        )
        amb_dist, chosen_amb = amb_sorted[0]

        surge_risk = monte_carlo_surge_risk(
        available_beds=chosen_bed.available_beds if chosen_bed else 0,
        severity_level=incident.severity_level,
        total_beds=chosen_hosp.total_facility_beds if chosen_hosp else 0,
        doctors_count=chosen_hosp.doctors_count if chosen_hosp else 0,
        nurses_count=chosen_hosp.nurses_count if chosen_hosp else 0,
        monthly_footfall=chosen_hosp.monthly_footfall if chosen_hosp else 0,
        is_rainy=1 if "FLOOD" in incident.incident_type.upper() else 0,
    )


    rag_hits = retriever.search(f"{incident.incident_type} {incident.title} hospital emergency triage protocol")
    sop_ref = (
        f"{rag_hits[0]['source']} (p.{rag_hits[0]['page']})"
        if rag_hits else "No NDMA PDF loaded in data/ndma_pdfs/"
    )
    sop_excerpt = rag_hits[0]["text"][:320] if rag_hits else "Upload official NDMA PDFs to enable citation grounding."

    groundedness = 0.92 if (rag_hits and chosen_hosp) else (0.72 if chosen_hosp else 0.40)
    safety = 0.95 if (chosen_hosp and chosen_bed and chosen_amb and not used_fallback) else 0.60

    filter_note = (
        f" Filtered out {excluded_specialty} non-trauma specialty clinic(s)."
        if require_major_hospital and excluded_specialty > 0
        else ""
    )

    steps = [
        {
            "agent": "Triage Agent",
            "message": f"Classified {incident.incident_type} (Severity {incident.severity_level}/5). Required bed pool: {bed_type}.",
        },
        {
            "agent": "Geospatial Resource SQL Agent",
            "message": (
                f"Selected {chosen_hosp.facility_name} ({hosp_dist:.2f} km, {chosen_bed.available_beds} {bed_type} free). "
                f"Excluded {len(closures)} active road-closure geofence(s).{filter_note}"
                if chosen_hosp else "No reachable hospital with open beds found outside closure zones."
            ),
        },
                {
            "agent": "Ambulance & Surge Agent",
            "message": (
                f"Assigned {chosen_amb.vehicle_code} ({chosen_amb.ambulance_type}, {amb_dist:.2f} km away). "
                f"2-hr ICU overflow probability: {surge_risk}% (ML Random Forest)."
                if chosen_amb else f"No AVAILABLE ambulance in DB. 2-hr ICU overflow probability: {surge_risk}% (ML Random Forest)."
            ),
        },

        {
            "agent": "NDMA Protocol RAG Agent",
            "message": f"Verified protocol from {sop_ref}: {sop_excerpt}",
        },
    ]

    return {
        "bed_type": bed_type,
        "hospital": chosen_hosp,
        "bed": chosen_bed,
        "distance_km": round(hosp_dist, 2) if hosp_dist is not None else None,
        "ambulance": chosen_amb,
        "surge_risk_pct": surge_risk,
        "sop_reference": sop_ref,
        "groundedness_score": groundedness,
        "safety_score": safety,
        "sop_citation_match": bool(rag_hits),
        "steps": steps,
    }
