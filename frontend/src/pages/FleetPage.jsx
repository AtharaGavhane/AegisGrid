import React, { useState } from "react";

export default function FleetPage({ state }) {
  const [filter, setFilter] = useState("ALL");
  const list = state.ambulances.filter((a) => filter === "ALL" || a.status === filter);

  return (
    <div style={{ padding: 24, overflowY: "auto", height: "calc(100vh - 56px)", maxWidth: 1100, margin: "0 auto", width: "100%" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <h2 style={{ margin: 0 }}>Ambulance Fleet Tracker ({list.length})</h2>
        <select className="field-select" value={filter} onChange={(e) => setFilter(e.target.value)} style={{ maxWidth: 180 }}>
          <option value="ALL">All Status</option>
          <option value="AVAILABLE">Available</option>
          <option value="DISPATCHED">Dispatched</option>
        </select>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))", gap: 12 }}>
        {list.map((a) => (
          <div key={a.ambulance_id} className="kpi-card">
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <b>{a.vehicle_code}</b>
              <span style={{ fontSize: 11, color: "#38bdf8" }}>{a.ambulance_type}</span>
            </div>
            <div style={{ marginTop: 8, fontWeight: 700, color: a.status === "AVAILABLE" ? "#10b981" : "#f59e0b" }}>
              {a.status}
            </div>
            <div style={{ fontSize: 11, color: "#94a3b8", marginTop: 4, fontFamily: "JetBrains Mono" }}>
              {a.latitude.toFixed(4)}, {a.longitude.toFixed(4)}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
