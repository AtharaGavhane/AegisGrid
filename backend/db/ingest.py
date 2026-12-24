import os
import re
import hashlib
import pandas as pd
from backend.db.database import init_db, SessionLocal, Hospital, ICUBed, Ambulance

CSV_PATH = os.path.join("data", "datasets", "PMC Hospital Infrastructure.csv")

PUNE_ZONE_CENTERS = {
    "kasba": (18.5196, 73.8553),
    "vishrambagwada": (18.5196, 73.8553),
    "aundh": (18.5580, 73.8075),
    "baner": (18.5590, 73.7868),
    "shivajinagar": (18.5314, 73.8446),
    "ghole road": (18.5246, 73.8350),
    "dhole patil": (18.5335, 73.8774),
    "kothrud": (18.5074, 73.8077),
    "bavdhan": (18.5135, 73.7711),
    "warje": (18.4865, 73.7968),
    "karvenagar": (18.4910, 73.8215),
    "sinhagad": (18.4770, 73.8270),
    "bibwewadi": (18.4716, 73.8636),
    "bhawani peth": (18.5079, 73.8712),
    "dhankawadi": (18.4648, 73.8588),
    "sahakarnagar": (18.4910, 73.8530),
    "hadapsar": (18.5089, 73.9259),
    "mundhwa": (18.5301, 73.9301),
    "kondhwa": (18.4695, 73.8890),
    "yewalewadi": (18.4450, 73.8960),
    "wanawadi": (18.4926, 73.8980),
    "ramtekdi": (18.4970, 73.9110),
    "yerawada": (18.5529, 73.8797),
    "kalas": (18.5730, 73.8770),
    "dhanori": (18.5900, 73.8960),
    "nagar road": (18.5582, 73.9165),
    "wadgaonsheri": (18.5528, 73.9260),
    "kharadi": (18.5515, 73.9375),
}


def deterministic_offset(key: str, scale: float = 0.016):
    h = int(hashlib.md5(key.encode("utf-8")).hexdigest()[:8], 16)
    lat_off = (((h % 1000) / 1000.0) - 0.5) * 2 * scale
    lon_off = ((((h // 1000) % 1000) / 1000.0) - 0.5) * 2 * scale
    return lat_off, lon_off


def parse_int(val, default=0):
    m = re.search(r"\d+", str(val).replace(",", ""))
    return int(m.group()) if m else default


def run_ingestion():
    if not os.path.exists(CSV_PATH):
        raise FileNotFoundError(f"Real dataset not found at {CSV_PATH}")

    init_db()
    df = pd.read_csv(CSV_PATH).fillna("")
    df.columns = [c.strip() for c in df.columns]

    db = SessionLocal()
    inserted = 0
    amb_total = 0
    try:
        # Compare lowercased keys because MySQL's default collation is case-insensitive
        seen = {r[0].strip().lower() for r in db.query(Hospital.facility_name).all() if r[0]}

        for idx, row in df.iterrows():
            fname = str(row.get("Facility Name", "")).strip()[:255]
            if not fname:
                continue
            if fname.lower() in seen:
                ward_suffix = str(row.get("Ward Name", "")).strip() or str(idx)
                fname = f"{fname} ({ward_suffix})"[:255]
            if fname.lower() in seen:
                fname = f"{fname} #{idx}"[:255]
            if fname.lower() in seen:
                continue
            seen.add(fname.lower())

            city_raw = str(row.get("City Name", "Pune")).strip() or "Pune"
            zone_raw = str(row.get("Zone Name", "Pune Central")).strip() or "Pune Central"
            ward_raw = str(row.get("Ward Name", "General")).strip() or "General"
            zone_no = str(row.get("Zone No.", "")).strip()
            ward_no = str(row.get("Ward No.", "")).strip()
            ftype = str(row.get("Type  (Hospital / Nursing Home / Lab)", "Hospital")).strip() or "Hospital"
            fclass = str(row.get("Class : (Public / Private)", "Public")).strip() or "Public"
            pharmacy = str(row.get("Pharmacy Available : Yes/No", "No")).strip() or "No"
            amb_avail = str(row.get("Ambulance Service Available", "No")).strip() or "No"

            emg_beds = parse_int(row.get("Number of Beds in Emergency Wards", 0))
            total_beds = parse_int(row.get("Number of Beds in facility type", 0))
            doctors = parse_int(row.get("Number of Doctors / Physicians", 0))
            nurses = parse_int(row.get("Number of Nurses", 0))
            midwives = parse_int(row.get("Number of Midwives Professional", 0))
            footfall = parse_int(row.get("Average Monthly Patient Footfall", 0))
            amb_count = parse_int(row.get("Count of Ambulance", 0))

            base = (18.5204, 73.8567)
            lookup = f"{zone_raw} {ward_raw}".lower()
            for k, coords in PUNE_ZONE_CENTERS.items():
                if k in lookup:
                    base = coords
                    break
            off_lat, off_lon = deterministic_offset(fname)
            lat, lon = round(base[0] + off_lat, 6), round(base[1] + off_lon, 6)

            h = Hospital(
                facility_name=fname[:255],
                city_name=city_raw[:100],
                zone_name=zone_raw[:100],
                ward_name=ward_raw[:100],
                zone_no=zone_no[:20],
                ward_no=ward_no[:20],
                facility_type=ftype[:120],
                facility_class=fclass[:50],
                pharmacy_available=pharmacy[:20],
                latitude=lat,
                longitude=lon,
                doctors_count=doctors,
                nurses_count=nurses,
                midwives_count=midwives,
                emergency_beds_total=emg_beds,
                total_facility_beds=total_beds,
                monthly_footfall=footfall,
                ambulance_service=amb_avail[:20],
            )
            db.add(h)
            db.flush()
            inserted += 1

            if emg_beds > 0:
                cardiac = max(1, emg_beds // 3)
                trauma = max(1, emg_beds // 3)
                general = max(1, emg_beds - cardiac - trauma)
            elif total_beds >= 10:
                cardiac = max(1, total_beds // 10)
                trauma = max(1, total_beds // 10)
                general = max(2, total_beds // 5)
            else:
                cardiac, trauma, general = 0, 0, max(0, total_beds // 4)

            for btype, count, vent in [
                ("Cardiac ICU", cardiac, cardiac > 0),
                ("Trauma ICU", trauma, trauma > 0),
                ("General ICU", general, False),
            ]:
                if count > 0:
                    db.add(ICUBed(
                        hospital_id=h.hospital_id,
                        bed_type=btype,
                        total_beds=count,
                        available_beds=count,
                        has_ventilator=vent,
                    ))

            for a_idx in range(min(amb_count, 5)):
                db.add(Ambulance(
                    vehicle_code=f"MH12-{h.hospital_id}-{a_idx + 1}",
                    hospital_id=h.hospital_id,
                    ambulance_type="ALS" if a_idx == 0 else "BLS",
                    status="AVAILABLE",
                    current_lat=lat,
                    current_lon=lon,
                ))
                amb_total += 1

        db.commit()
        print(f"INGESTION COMPLETE: {inserted} real facilities, {amb_total} ambulances loaded from PMC dataset.")
    finally:
        db.close()


if __name__ == "__main__":
    run_ingestion()
