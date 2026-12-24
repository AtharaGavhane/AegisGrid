import React, { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { API } from "../api";

export default function HospitalDetailPage({ refreshState }) {
  const { id } = useParams();
  const navigate = useNavigate();
  const [hosp, setHosp] = useState(null);
  const [msg, setMsg] = useState("");

  const load = async () => {
    const res = await fetch(`${API}/api/hospitals/${id}`);
    if (res.ok) setHosp(await res.json());
  };

  useEffect(() => {
    load();
  }, [id]);

  const adjustBed = async (bedType, nextVal) => {
    if (nextVal < 0) return;
    const res = await fetch(`${API}/api/hospitals/${id}/beds`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ bed_type: bedType, available_beds: nextVal }),
    });
    if (res.ok) {
      setMsg(`Updated ${bedType} live count in MySQL.`);
      await load();
      await refreshState();
    }
  };

  if (!hosp) return <div style={{ padding: 24 }}>Loading hospital profile...</div>;

  return (
    <div style={{ padding: 24, overflowY: "auto", height: "calc(100vh - 56px)", maxWidth: 1000, margin: "0 auto", width: "100%" }}>
      <button className="btn btn-ghost" onClick={() => navigate("/hospitals")} style={{ marginBottom: 16 }}>
        ← Back to Hospitals
      </button>

      <div className="agent-card" style={{ marginBottom: 16 }}>
        <h2 style={{ margin: "0 0 6px" }}>{hosp.facility_name}</h2>
        <div style={{ color: "#94a3b8", fontSize: 13 }}>
          Zone: {hosp.zone_name} | Ward: {hosp.ward_name} | Class: {hosp.facility_class}
        </div>
        <div style={{ display: "flex", gap: 16, marginTop: 12, fontSize: 13 }}>
          <span>Doctors: <b>{hosp.doctors_count}</b></span>
          <span>Nurses: <b>{hosp.nurses_count}</b></span>
          <span>Emergency Beds: <b>{hosp.emergency_beds_total}</b></span>
        </div>
        <a
          className="btn btn-ghost"
          style={{ display: "inline-block", marginTop: 12, textDecoration: "none" }}
          href={`https://www.google.com/maps/dir/?api=1&destination=${hosp.latitude},${hosp.longitude}`}
          target="_blank"
          rel="noreferrer"
        >
          Open Directions in Google Maps
        </a>
      </div>

      {msg && <div style={{ color: "#10b981", marginBottom: 12, fontSize: 13 }}>{msg}</div>}

      <h3>Live ICU Capacity Control</h3>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 12, marginBottom: 20 }}>
        {Object.entries(hosp.beds || {}).map(([type, info]) => (
          <div key={type} className="kpi-card">
            <div className="kpi-label">{type} {info.has_ventilator ? "• Ventilator" : ""}</div>
            <div className="kpi-value kpi-green">{info.available} / {info.total}</div>
            <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
              <button className="btn btn-ghost" onClick={() => adjustBed(type, info.available - 1)}>-1 Bed</button>
              <button className="btn btn-ghost" onClick={() => adjustBed(type, Math.min(info.total, info.available + 1))}>+1 Bed</button>
            </div>
          </div>
        ))}
      </div>

      <h3>Assigned Ambulances ({hosp.ambulances?.length || 0})</h3>
      <div style={{ display: "grid", gap: 8 }}>
        {(hosp.ambulances || []).map((a) => (
          <div key={a.ambulance_id} className="agent-card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span><b>{a.vehicle_code}</b> ({a.ambulance_type})</span>
            <span style={{ color: a.status === "AVAILABLE" ? "#10b981" : "#f59e0b", fontWeight: 700 }}>{a.status}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
