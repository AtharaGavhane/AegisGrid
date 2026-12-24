import React from "react";
import { API } from "../api";

export default function AnalyticsPage({ state, refreshState }) {
  const approveFromLog = async (dispatchId) => {
    const res = await fetch(`${API}/api/dispatches/${dispatchId}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ officer_name: "Pune Control Commander" }),
    });
    if (!res.ok) {
      alert(`Approve failed: ${await res.text()}`);
      return;
    }
    await refreshState();
  };

  return (
    <div style={{ padding: 24, overflowY: "auto", height: "calc(100vh - 56px)", maxWidth: 1200, margin: "0 auto", width: "100%" }}>
      <h2 style={{ marginTop: 0 }}>Audit Logs &amp; Full AI Agent Reasoning</h2>
      <div className="kpi-grid" style={{ gridTemplateColumns: "repeat(4, 1fr)", marginBottom: 20 }}>
        <div className="kpi-card"><div className="kpi-label">Total Hospitals</div><div className="kpi-value kpi-green">{state.counts.hospitals || 0}</div></div>
        <div className="kpi-card"><div className="kpi-label">Fleet Available</div><div className="kpi-value kpi-cyan">{state.counts.ambulances_available || 0}</div></div>
        <div className="kpi-card"><div className="kpi-label">Total Incidents</div><div className="kpi-value kpi-amber">{state.incidents.length}</div></div>
        <div className="kpi-card"><div className="kpi-label">Dispatch Logs</div><div className="kpi-value">{state.dispatches.length}</div></div>
      </div>

      {state.dispatches.length === 0 && <p style={{ color: "#94a3b8" }}>No dispatch records yet.</p>}
      <div style={{ display: "grid", gap: 12 }}>
        {state.dispatches.map((d) => (
          <div key={d.dispatch_id} className="agent-card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <div>
                <b>Dispatch #{d.dispatch_id}</b> • Incident #{d.incident_id} • <span style={{ color: "#38bdf8" }}>{d.hospital_name || "No Hospital Matched"}</span>
              </div>
              <span style={{ color: d.dispatch_status === "APPROVED" ? "#10b981" : "#f59e0b", fontWeight: 700 }}>
                {d.dispatch_status}
              </span>
            </div>
            <div style={{ fontSize: 12.5, color: "#cbd5e1", marginBottom: 8 }}>
              Bed: <b>{d.bed_type_reserved}</b> | Distance: <b>{d.distance_km ?? "n/a"} km</b> | Surge 2h: <b>{d.surge_risk_pct}%</b> | SOP: <b>{d.sop_reference}</b>
            </div>
            {d.ai_rationale && (
              <div style={{ background: "rgba(2, 6, 23, 0.75)", borderRadius: 8, padding: 10, fontSize: 12, color: "#e2e8f0", whiteSpace: "pre-line", lineHeight: 1.5, marginBottom: 8 }}>
                {d.ai_rationale}
              </div>
            )}
            {d.dispatch_status === "PENDING_HITL" && d.hospital_id && (
              <button className="btn btn-approve" onClick={() => approveFromLog(d.dispatch_id)}>
                Approve &amp; Lock ICU Bed (HITL)
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
