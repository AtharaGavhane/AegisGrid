import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import L from "leaflet";
import { API, fetchRoadRoute } from "../api";

function haversineKm(lat1, lon1, lat2, lon2) {
  const R = 6371;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function makeHospitalIcon(isSelected = false, isNearest = false) {
  const bg = isSelected ? "#2563eb" : isNearest ? "#059669" : "#0ea5e9";
  const ring = isSelected ? "0 0 0 4px rgba(59,130,246,0.45)" : "0 2px 6px rgba(0,0,0,0.45)";
  const size = isSelected ? 28 : isNearest ? 24 : 20;
  return L.divIcon({
    className: "hosp-pin-wrapper",
    html: `<div style="width:${size}px;height:${size}px;border-radius:50%;background:${bg};border:2px solid #ffffff;box-shadow:${ring};display:flex;align-items:center;justify-content:center;color:#ffffff;font-weight:800;font-size:${isSelected ? 13 : 11}px;font-family:Inter,sans-serif;">H</div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

const TILE_LAYERS = {
  STREET: {
    url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    attr: "&copy; OpenStreetMap",
  },
  DARK: {
    url: "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png",
    attr: "&copy; OpenStreetMap &copy; CARTO",
  },
  SATELLITE: {
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attr: "&copy; Esri",
  },
};

export default function CommandMap({ state, refreshState, weather, onCoordsChange }) {
  const navigate = useNavigate();
  const mapRef = useRef(null);
  const mapInstance = useRef(null);
  const tileLayerRef = useRef(null);
  const layerGroup = useRef(null);

  const [form, setForm] = useState({
    title: "",
    description: "",
    incident_type: "FLOOD",
    severity_level: 5,
    latitude: 18.5204,
    longitude: 73.8567,
  });
  const [plan, setPlan] = useState(null);
  const [routeInfo, setRouteInfo] = useState(null);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [tilt3D, setTilt3D] = useState(false);
  const [fullMap, setFullMap] = useState(false);
  const [mapStyle, setMapStyle] = useState("STREET"); // STREET | DARK | SATELLITE
  const [selectedItem, setSelectedItem] = useState(null);

  useEffect(() => {
    if (!mapRef.current || mapInstance.current) return;
    const map = L.map(mapRef.current, { zoomControl: false }).setView([18.5204, 73.8567], 13);
    L.control.zoom({ position: "bottomright" }).addTo(map);
    tileLayerRef.current = L.tileLayer(TILE_LAYERS.STREET.url, {
      attribution: TILE_LAYERS.STREET.attr,
      maxZoom: 19,
    }).addTo(map);

    map.on("click", (e) => {
      const lat = Number(e.latlng.lat.toFixed(6));
      const lon = Number(e.latlng.lng.toFixed(6));
      setForm((prev) => ({ ...prev, latitude: lat, longitude: lon }));
      onCoordsChange?.(lat, lon);
    });

    layerGroup.current = L.layerGroup().addTo(map);
    mapInstance.current = map;
    return () => {
      map.remove();
      mapInstance.current = null;
    };
  }, []);

  useEffect(() => {
    if (!mapInstance.current) return;
    setTimeout(() => mapInstance.current.invalidateSize(), 250);
  }, [fullMap]);

  useEffect(() => {
    if (!mapInstance.current || !tileLayerRef.current) return;
    mapInstance.current.removeLayer(tileLayerRef.current);
    const t = TILE_LAYERS[mapStyle];
    tileLayerRef.current = L.tileLayer(t.url, { attribution: t.attr, maxZoom: 19 }).addTo(mapInstance.current);
  }, [mapStyle]);

  const routeToHospital = async (h, freeBeds) => {
    setErrorMsg("");
    setSelectedItem({ type: "HOSPITAL", data: h, freeBeds });
    try {
      const r = await fetchRoadRoute(form.latitude, form.longitude, h.latitude, h.longitude);
      if (r) {
        setRouteInfo({ ...r, destName: h.facility_name, destLat: h.latitude, destLon: h.longitude });
      }
    } catch {
      const dist = Number(haversineKm(form.latitude, form.longitude, h.latitude, h.longitude).toFixed(2));
      setRouteInfo({
        coords: [
          [form.latitude, form.longitude],
          [h.latitude, h.longitude],
        ],
        distanceKm: dist,
        etaMins: Math.max(1, Math.round(dist * 2.5)),
        destName: h.facility_name,
        destLat: h.latitude,
        destLon: h.longitude,
      });
    }
  };

  useEffect(() => {
    if (!layerGroup.current) return;
    layerGroup.current.clearLayers();

    // User / Incident live pin
    L.circleMarker([form.latitude, form.longitude], {
      radius: 8,
      color: "#ffffff",
      weight: 2.5,
      fillColor: "#2563eb",
      fillOpacity: 1,
    })
      .bindTooltip("Your Live / Incident GPS", { direction: "top" })
      .addTo(layerGroup.current);

    // Find 5 nearest hospitals for highlight
    const sortedIds = new Set(
      [...state.hospitals]
        .sort(
          (a, b) =>
            haversineKm(form.latitude, form.longitude, a.latitude, a.longitude) -
            haversineKm(form.latitude, form.longitude, b.latitude, b.longitude)
        )
        .slice(0, 5)
        .map((h) => h.hospital_id)
    );

    const selectedHospId = selectedItem?.type === "HOSPITAL" ? selectedItem.data.hospital_id : null;

    state.hospitals.forEach((h) => {
      const avail = Object.values(h.beds || {}).reduce((s, b) => s + (b.available || 0), 0);
      const isSelected = h.hospital_id === selectedHospId;
      const isNearest = sortedIds.has(h.hospital_id);
      L.marker([h.latitude, h.longitude], {
        icon: makeHospitalIcon(isSelected, isNearest),
        zIndexOffset: isSelected ? 1000 : isNearest ? 500 : 0,
      })
        .bindTooltip(`<b>${h.facility_name}</b><br/>${avail} ICU free • Click for route`, { direction: "top" })
        .on("click", (ev) => {
          L.DomEvent.stopPropagation(ev);
          routeToHospital(h, avail);
        })
        .addTo(layerGroup.current);
    });

    state.closures.forEach((c) => {
      L.circle([c.center_lat, c.center_lon], {
        radius: c.radius_km * 1000,
        color: "#ef4444",
        weight: 2,
        fillColor: "#ef4444",
        fillOpacity: 0.2,
      })
        .on("click", (ev) => {
          L.DomEvent.stopPropagation(ev);
          setSelectedItem({ type: "CLOSURE", data: c });
        })
        .addTo(layerGroup.current);
    });

    state.incidents.forEach((i) => {
      L.circleMarker([i.latitude, i.longitude], {
        radius: 10,
        color: "#ffffff",
        weight: 2,
        fillColor: "#f59e0b",
        fillOpacity: 0.95,
      })
        .bindTooltip(`${i.incident_code}: ${i.title}`, { direction: "top" })
        .on("click", (ev) => {
          L.DomEvent.stopPropagation(ev);
          setSelectedItem({ type: "INCIDENT", data: i });
        })
        .addTo(layerGroup.current);
    });

    if (routeInfo?.coords?.length) {
      L.polyline(routeInfo.coords, {
        color: "#1e3a8a",
        weight: 8,
        opacity: 0.55,
      }).addTo(layerGroup.current);

      const line = L.polyline(routeInfo.coords, {
        color: "#3b82f6",
        weight: 4.5,
        opacity: 0.98,
      }).addTo(layerGroup.current);

      mapInstance.current?.fitBounds(line.getBounds(), { padding: [70, 70] });
    }
  }, [state, routeInfo, form.latitude, form.longitude, selectedItem]);

  const useLiveGPS = () => {
    if (!navigator.geolocation) return setErrorMsg("GPS not supported in this browser");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = Number(pos.coords.latitude.toFixed(6));
        const lon = Number(pos.coords.longitude.toFixed(6));
        setForm((prev) => ({ ...prev, latitude: lat, longitude: lon }));
        mapInstance.current?.setView([lat, lon], 14);
        onCoordsChange?.(lat, lon);
      },
      (err) => setErrorMsg("GPS error: " + err.message)
    );
  };

  const triggerDrill = () => {
    setForm({
      title: "Pune-Solapur Highway Pileup Drill",
      description: "Multi-vehicle collision near Hadapsar bypass, 4 trauma patients requiring ICU beds.",
      incident_type: "HIGHWAY_PILEUP",
      severity_level: 5,
      latitude: 18.5089,
      longitude: 73.9259,
    });
    mapInstance.current?.setView([18.5089, 73.9259], 13);
  };

  const runDispatch = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg("");
    setPlan(null);
    setRouteInfo(null);
    try {
      const res = await fetch(`${API}/api/incidents`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });
      if (!res.ok) throw new Error(`Incident API failed (${res.status}): ${await res.text()}`);
      const created = await res.json();

      const pRes = await fetch(`${API}/api/incidents/${created.incident_id}/plan`, { method: "POST" });
      if (!pRes.ok) throw new Error(`Dispatch failed (${pRes.status}): ${await pRes.text()}`);
      const planData = await pRes.json();
      setPlan(planData);

      if (planData.hospital_coords) {
        try {
          const r = await fetchRoadRoute(
            form.latitude,
            form.longitude,
            planData.hospital_coords[0],
            planData.hospital_coords[1]
          );
          if (r) {
            setRouteInfo({
              ...r,
              destName: planData.hospital_name,
              destLat: planData.hospital_coords[0],
              destLon: planData.hospital_coords[1],
            });
          }
        } catch {
          setRouteInfo({
            coords: [[form.latitude, form.longitude], planData.hospital_coords],
            distanceKm: planData.distance_km,
            etaMins: null,
            destName: planData.hospital_name,
            destLat: planData.hospital_coords[0],
            destLon: planData.hospital_coords[1],
          });
        }
      }
      await refreshState();
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const approvePlan = async () => {
    if (!plan) return;
    const res = await fetch(`${API}/api/dispatches/${plan.dispatch_id}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ officer_name: "Pune Control Commander" }),
    });
    if (!res.ok) {
      setErrorMsg(`Approve failed (${res.status}): ${await res.text()}`);
      return;
    }
    setPlan(null);
    await refreshState();
  };

  const navUrl = routeInfo?.destLat
    ? `https://www.google.com/maps/dir/?api=1&origin=${form.latitude},${form.longitude}&destination=${routeInfo.destLat},${routeInfo.destLon}&travelmode=driving`
    : `https://www.google.com/maps?q=${form.latitude},${form.longitude}`;

  return (
    <div
      className="app-shell"
      style={{
        height: "calc(100vh - 56px)",
        gridTemplateColumns: fullMap ? "1fr" : "300px 1fr 310px",
      }}
    >
      {!fullMap && (
        <aside className="sidebar sidebar-left">
          <div className="kpi-grid">
            <div className="kpi-card" onClick={() => navigate("/hospitals")} style={{ cursor: "pointer" }}>
              <div className="kpi-label">Hospitals</div>
              <div className="kpi-value kpi-green">{state.counts.hospitals || 0}</div>
            </div>
            <div className="kpi-card" onClick={() => navigate("/fleet")} style={{ cursor: "pointer" }}>
              <div className="kpi-label">Free Amb.</div>
              <div className="kpi-value kpi-cyan">{state.counts.ambulances_available || 0}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Open Alerts</div>
              <div className="kpi-value kpi-amber">{state.counts.open_incidents || 0}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Closures</div>
              <div className="kpi-value kpi-red">{state.counts.active_closures || 0}</div>
            </div>
          </div>

          <div>
            <p className="section-label">Incident Dispatch Console</p>
            <form className="dispatch-form" onSubmit={runDispatch}>
              <input className="field-input" required placeholder="Incident Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
              <textarea className="field-textarea" required placeholder="Emergency description..." value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
              <select className="field-select" value={form.incident_type} onChange={(e) => setForm({ ...form, incident_type: e.target.value })}>
                <option value="FLOOD">Urban Flood</option>
                <option value="HIGHWAY_PILEUP">Highway Pileup</option>
                <option value="CROWD_STAMPEDE">Crowd Stampede</option>
                <option value="CARDIAC_SURGE">Cardiac Surge</option>
              </select>
              <div className="coord-row">
                <input className="field-input" type="number" step="0.000001" value={form.latitude} onChange={(e) => setForm({ ...form, latitude: +e.target.value })} />
                <input className="field-input" type="number" step="0.000001" value={form.longitude} onChange={(e) => setForm({ ...form, longitude: +e.target.value })} />
              </div>
              <button type="button" className="btn btn-ghost" onClick={useLiveGPS}>Use My Live GPS</button>
              <button type="button" className="btn btn-ghost" onClick={triggerDrill}>
                Load Demo Drill Scenario
              </button>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? "Routing & Running Agents..." : "Log Incident & Run AI Dispatch"}
              </button>
            </form>
          </div>

          <p className="hint-text">
            Click any <b>H</b> hospital pin on the map to draw its road route and launch Google Maps navigation.
            {weather ? ` Live Weather: ${weather.temperature_2m}°C, Wind ${weather.wind_speed_10m} km/h.` : ""}
          </p>
        </aside>
      )}

      <main className="map-stage">
        <div className="map-hud-top">
          <button className={`hud-pill ${fullMap ? "active" : ""}`} onClick={() => setFullMap((v) => !v)}>
            {fullMap ? "Show Panels" : "Full Map"}
          </button>
          <button className={`hud-pill ${mapStyle === "STREET" ? "active" : ""}`} onClick={() => setMapStyle("STREET")}>
            Street
          </button>
          <button className={`hud-pill ${mapStyle === "SATELLITE" ? "active" : ""}`} onClick={() => setMapStyle("SATELLITE")}>
            Satellite
          </button>
          <button className={`hud-pill ${mapStyle === "DARK" ? "active" : ""}`} onClick={() => setMapStyle("DARK")}>
            Dark
          </button>
          <button className={`hud-pill ${tilt3D ? "active" : ""}`} onClick={() => setTilt3D((v) => !v)}>
            {tilt3D ? "2D" : "3D"}
          </button>
        </div>

        {/* Bottom Floating Route & Navigation Bar */}
        {routeInfo && (
          <div
            style={{
              position: "absolute",
              bottom: 20,
              left: "50%",
              transform: "translateX(-50%)",
              zIndex: 450,
              display: "flex",
              alignItems: "center",
              gap: 14,
              background: "rgba(11, 17, 32, 0.94)",
              border: "1px solid rgba(56, 189, 248, 0.55)",
              borderRadius: 14,
              padding: "10px 16px",
              boxShadow: "0 12px 32px rgba(0,0,0,0.65)",
            }}
          >
            <div>
              <div style={{ fontSize: 13, fontWeight: 700, color: "#f8fafc" }}>{routeInfo.destName}</div>
              <div style={{ fontSize: 12, color: "#38bdf8" }}>
                {routeInfo.distanceKm} km {routeInfo.etaMins ? `• ~${routeInfo.etaMins} min drive` : ""}
              </div>
            </div>
            <a
              className="btn btn-primary"
              style={{ textDecoration: "none", padding: "8px 14px", fontSize: 12.5 }}
              href={navUrl}
              target="_blank"
              rel="noreferrer"
            >
              Start Navigation ↗
            </a>
            <button
              className="modal-close"
              onClick={() => setRouteInfo(null)}
              title="Clear route"
            >
              ×
            </button>
          </div>
        )}

        <div ref={mapRef} className={`map-container ${tilt3D ? "tilt-3d" : ""}`} />
      </main>

      {!fullMap && (
        <aside className="sidebar sidebar-right">
          <div>
            <p className="section-label">AI Agent Reasoning</p>
            {errorMsg && (
              <div className="agent-card" style={{ borderLeftColor: "#ef4444", marginBottom: 10 }}>
                <div className="agent-name" style={{ color: "#ef4444" }}>Error</div>
                <div className="agent-msg">{errorMsg}</div>
              </div>
            )}
            {!plan && !errorMsg && (
              <div className="agent-card">
                <div className="agent-msg">
                  Submit an incident or click any <b>H</b> hospital pin on the map to inspect route distance, ETA, NDMA SOP citations, and surge risk.
                </div>
              </div>
            )}
          </div>

          {plan && (
            <>
              {plan.steps.map((s, idx) => (
                <div key={idx} className="agent-card">
                  <div className="agent-name">{s.agent}</div>
                  <div className="agent-msg">{s.message}</div>
                </div>
              ))}

              <div className="metrics-box">
                <div><span className="kpi-label">Ground</span><span className="metric-num kpi-cyan">{plan.groundedness_score}</span></div>
                <div><span className="kpi-label">Safety</span><span className="metric-num kpi-green">{plan.safety_score}</span></div>
                <div><span className="kpi-label">Surge 2h</span><span className="metric-num kpi-amber">{plan.surge_risk_pct}%</span></div>
              </div>

              <button className="btn btn-approve" onClick={approvePlan}>
                Approve &amp; Lock ICU Bed (HITL)
              </button>
            </>
          )}
        </aside>
      )}

      {selectedItem && (
        <div className="modal-backdrop" onClick={() => setSelectedItem(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3 className="modal-title">
                {selectedItem.type === "HOSPITAL" && selectedItem.data.facility_name}
                {selectedItem.type === "INCIDENT" && `${selectedItem.data.incident_code} — ${selectedItem.data.title}`}
                {selectedItem.type === "CLOSURE" && `Road Closed: ${selectedItem.data.road_name}`}
              </h3>
              <button className="modal-close" onClick={() => setSelectedItem(null)}>×</button>
            </div>
            {selectedItem.type === "HOSPITAL" && (
              <div className="agent-msg">
                <p><b>Zone:</b> {selectedItem.data.zone_name} ({selectedItem.data.facility_class})</p>
                <p><b>Free ICU Beds:</b> {selectedItem.freeBeds}</p>
                <div style={{ display: "grid", gap: 8, marginTop: 12 }}>
                  <a
                    className="btn btn-primary"
                    style={{ textAlign: "center", textDecoration: "none" }}
                    href={`https://www.google.com/maps/dir/?api=1&origin=${form.latitude},${form.longitude}&destination=${selectedItem.data.latitude},${selectedItem.data.longitude}&travelmode=driving`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Start Navigation in Google Maps ↗
                  </a>
                  <button
                    className="btn btn-ghost"
                    onClick={() => navigate(`/hospitals/${selectedItem.data.hospital_id}`)}
                  >
                    Open Dedicated Hospital Portal
                  </button>
                </div>
              </div>
            )}
            {selectedItem.type === "INCIDENT" && (
              <div className="agent-msg">
                <p><b>Type:</b> {selectedItem.data.incident_type} | <b>Severity:</b> {selectedItem.data.severity_level}/5</p>
                <p><b>Status:</b> {selectedItem.data.status}</p>
                <p>{selectedItem.data.description}</p>
              </div>
            )}
            {selectedItem.type === "CLOSURE" && (
              <div className="agent-msg">
                <p><b>Reason:</b> {selectedItem.data.reason}</p>
                <p><b>Blocked Radius:</b> {selectedItem.data.radius_km} km</p>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
