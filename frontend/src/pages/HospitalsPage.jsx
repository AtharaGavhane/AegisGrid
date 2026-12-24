import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { API } from "../api";

export default function HospitalsPage({ state, refreshState }) {
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [filterClass, setFilterClass] = useState("ALL");
  const [hospForm, setHospForm] = useState({
    facility_name: "",
    zone_name: "Pune Central",
    facility_class: "Private",
    latitude: 18.5204,
    longitude: 73.8567,
    cardiac_icu: 4,
    trauma_icu: 4,
    general_icu: 6,
  });

  const addHospital = async (e) => {
    e.preventDefault();
    const res = await fetch(`${API}/api/hospitals`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(hospForm),
    });
    if (res.ok) {
      setHospForm({ ...hospForm, facility_name: "" });
      await refreshState();
    }
  };

  const filtered = state.hospitals.filter((h) => {
    const matchText = `${h.facility_name} ${h.zone_name}`.toLowerCase().includes(search.toLowerCase());
    const matchClass = filterClass === "ALL" || (h.facility_class || "").toUpperCase() === filterClass;
    return matchText && matchClass;
  });

  return (
    <div style={{ padding: 24, overflowY: "auto", height: "calc(100vh - 56px)", maxWidth: 1200, margin: "0 auto", width: "100%" }}>
      <h2 style={{ marginTop: 0 }}>Hospitals Directory</h2>
      <form onSubmit={addHospital} style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1fr 1fr 1fr auto", gap: 8, marginBottom: 16 }}>
        <input className="field-input" required placeholder="Hospital Name" value={hospForm.facility_name} onChange={(e) => setHospForm({ ...hospForm, facility_name: e.target.value })} />
        <input className="field-input" placeholder="Zone" value={hospForm.zone_name} onChange={(e) => setHospForm({ ...hospForm, zone_name: e.target.value })} />
        <select className="field-select" value={hospForm.facility_class} onChange={(e) => setHospForm({ ...hospForm, facility_class: e.target.value })}>
          <option value="Private">Private</option>
          <option value="Public">Public</option>
        </select>
        <input className="field-input" type="number" step="0.0001" value={hospForm.latitude} onChange={(e) => setHospForm({ ...hospForm, latitude: +e.target.value })} />
        <input className="field-input" type="number" step="0.0001" value={hospForm.longitude} onChange={(e) => setHospForm({ ...hospForm, longitude: +e.target.value })} />
        <button className="btn btn-primary" type="submit">+ Add</button>
      </form>

      <div style={{ display: "flex", gap: 10, marginBottom: 16 }}>
        <input className="field-input" placeholder="Search hospital or zone..." value={search} onChange={(e) => setSearch(e.target.value)} style={{ maxWidth: 340 }} />
        <select className="field-select" value={filterClass} onChange={(e) => setFilterClass(e.target.value)} style={{ maxWidth: 160 }}>
          <option value="ALL">All Types</option>
          <option value="PUBLIC">Public</option>
          <option value="PRIVATE">Private</option>
        </select>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: 14 }}>
        {filtered.map((h) => {
          const free = Object.values(h.beds || {}).reduce((s, b) => s + (b.available || 0), 0);
          return (
            <div
              key={h.hospital_id}
              className="kpi-card"
              style={{ cursor: "pointer" }}
              onClick={() => navigate(`/hospitals/${h.hospital_id}`)}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <b style={{ fontSize: 15 }}>{h.facility_name}</b>
                <span style={{ fontSize: 11, color: "#38bdf8" }}>{h.facility_class}</span>
              </div>
              <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 4 }}>{h.zone_name}</div>
              <div style={{ marginTop: 10, fontSize: 13, color: "#10b981", fontWeight: 700 }}>
                {free} free ICU beds → Open Portal
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
