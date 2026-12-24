import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { API } from "../api";

export default function SosPage({ refreshState }) {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    title: "",
    description: "",
    incident_type: "HIGHWAY_PILEUP",
    severity_level: 5,
    latitude: 18.5204,
    longitude: 73.8567,
    zone_name: "Pune",
  });
  const [placeQuery, setPlaceQuery] = useState("");
  const [placeResults, setPlaceResults] = useState([]);
  const [searchingPlace, setSearchingPlace] = useState(false);
  const [placeError, setPlaceError] = useState("");
  const [locationSource, setLocationSource] = useState("Default (Pune)");
  const [lang, setLang] = useState("mr-IN");
  const [listening, setListening] = useState(false);
  const [photoStatus, setPhotoStatus] = useState(null);
  const [firstAid, setFirstAid] = useState(null);
  const [status, setStatus] = useState("");
  const [plan, setPlan] = useState(null);
  const [busy, setBusy] = useState(false);

  const selectPlace = (p, closeList = true) => {
    const label = p.display_name.split(",").slice(0, 2).join(", ");
    setForm((prev) => ({
      ...prev,
      latitude: Number(parseFloat(p.lat).toFixed(6)),
      longitude: Number(parseFloat(p.lon).toFixed(6)),
      zone_name: p.display_name.split(",")[0],
    }));
    setPlaceQuery(label);
    setLocationSource(`Search: ${label}`);
    setPlaceError("");
    if (closeList) setPlaceResults([]);
  };

  const searchPlace = async () => {
    const q = placeQuery.trim();
    if (!q) return;
    setSearchingPlace(true);
    setPlaceError("");
    try {
      const url = `https://nominatim.openstreetmap.org/search?format=json&limit=4&q=${encodeURIComponent(
        q + ", Maharashtra, India"
      )}`;
      const res = await fetch(url);
      if (!res.ok) throw new Error("Location lookup failed");
      const data = await res.json();
      if (!data.length) {
        setPlaceResults([]);
        setPlaceError("Location not found. Try a simpler area or city name.");
        return;
      }
      setPlaceResults(data);
      // Immediately lock the top match so Find always overrides old GPS coordinates
      selectPlace(data[0], false);
    } catch {
      setPlaceError("Could not search location. Check internet connection and try again.");
    } finally {
      setSearchingPlace(false);
    }
  };

  const grabGPS = () => {
    if (!navigator.geolocation) {
      setPlaceError("Geolocation is not supported in this browser.");
      return;
    }
    setPlaceError("");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setForm((p) => ({
          ...p,
          latitude: Number(pos.coords.latitude.toFixed(6)),
          longitude: Number(pos.coords.longitude.toFixed(6)),
        }));
        setPlaceResults([]);
        setLocationSource("Live GPS");
      },
      () => setPlaceError("Unable to get GPS. Allow location permission in browser settings.")
    );
  };

  const startVoice = () => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) return setStatus("Voice input not supported in this browser (use Chrome/Edge).");
    const rec = new SpeechRecognition();
    rec.lang = lang;
    rec.interimResults = false;
    setListening(true);
    rec.onresult = (e) => {
      const text = e.results[0][0].transcript;
      setForm((p) => ({
        ...p,
        title: p.title || text.slice(0, 48),
        description: p.description ? `${p.description} ${text}` : text,
      }));
      setListening(false);
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    rec.start();
  };

  const uploadPhoto = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`${API}/api/incidents/verify-photo`, { method: "POST", body: fd });
    if (res.ok) setPhotoStatus(await res.json());
  };

  const sendSOS = async (e) => {
    e.preventDefault();
    setBusy(true);
    setPlan(null);
    try {
      const [incRes, faRes] = await Promise.all([
        fetch(`${API}/api/incidents`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(form),
        }),
        fetch(`${API}/api/first-aid/${form.incident_type}`),
      ]);
      if (!incRes.ok) throw new Error("SOS logging failed");
      const data = await incRes.json();
      if (faRes.ok) setFirstAid(await faRes.json());
      setStatus(`SOS Logged: ${data.incident_code}`);

      const pRes = await fetch(`${API}/api/incidents/${data.incident_id}/plan`, { method: "POST" });
      if (pRes.ok) setPlan(await pRes.json());
      await refreshState();
    } catch (err) {
      setStatus(`Error: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ padding: 24, maxWidth: 720, margin: "12px auto", width: "100%", overflowY: "auto", height: "calc(100vh - 56px)" }}>
      <div className="agent-card" style={{ borderLeftColor: "#ef4444", marginBottom: 16 }}>
        <h2 style={{ margin: "0 0 8px", color: "#ef4444" }}>Citizen SOS — Uber-Style Emergency Dispatch</h2>
        <p className="hint-text" style={{ marginBottom: 12 }}>
          Search the patient's exact town/area (even if you are calling from another city), speak in Marathi/Hindi/English, attach a photo, and trigger AI hospital & ambulance dispatch.
        </p>

        <div style={{ display: "flex", gap: 8, marginBottom: 6 }}>
          <input
            className="field-input"
            placeholder="Incident place (e.g. Kothrud, Hadapsar, Lonavala)..."
            value={placeQuery}
            onChange={(e) => setPlaceQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                searchPlace();
              }
            }}
          />
          <button type="button" className="btn btn-ghost" onClick={searchPlace} disabled={searchingPlace}>
            {searchingPlace ? "Finding..." : "Find"}
          </button>
        </div>

        <div style={{ fontSize: 12, color: "#94a3b8", marginBottom: 8 }}>
          Active Location: <strong style={{ color: "#38bdf8" }}>{locationSource}</strong> ({form.latitude}, {form.longitude})
        </div>
        {placeError && (
          <div style={{ fontSize: 12, color: "#f87171", marginBottom: 8 }}>{placeError}</div>
        )}

        {placeResults.length > 0 && (
          <div style={{ display: "grid", gap: 6, marginBottom: 10 }}>
            {placeResults.map((p, i) => (
              <div
                key={i}
                className="agent-card"
                style={{ padding: "8px 10px", cursor: "pointer", fontSize: 12 }}
                onClick={() => selectPlace(p, true)}
              >
                {p.display_name}
              </div>
            ))}
          </div>
        )}

        <form onSubmit={sendSOS} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div style={{ display: "flex", gap: 8 }}>
            <select className="field-select" style={{ maxWidth: 150 }} value={lang} onChange={(e) => setLang(e.target.value)}>
              <option value="mr-IN">Marathi</option>
              <option value="hi-IN">Hindi</option>
              <option value="en-IN">English</option>
            </select>
            <button type="button" className="btn btn-ghost" onClick={startVoice} style={{ flex: 1 }}>
              {listening ? "Listening..." : "Speak Incident (Voice)"}
            </button>
          </div>

          <input className="field-input" required placeholder="What happened?" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <textarea className="field-textarea" required placeholder="People injured, bleeding, water depth, landmarks..." value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />

          <select className="field-select" value={form.incident_type} onChange={(e) => setForm({ ...form, incident_type: e.target.value })}>
            <option value="HIGHWAY_PILEUP">Highway Pileup / Accident</option>
            <option value="FLOOD">Urban Flood</option>
            <option value="CROWD_STAMPEDE">Crowd Stampede</option>
            <option value="CARDIAC_SURGE">Cardiac Emergency</option>
          </select>

          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <button type="button" className="btn btn-ghost" onClick={grabGPS}>
              Use My GPS
            </button>
            <label className="btn btn-ghost" style={{ cursor: "pointer" }}>
              Attach Photo
              <input type="file" accept="image/*" hidden onChange={uploadPhoto} />
            </label>
          </div>
          {photoStatus && (
            <div style={{ fontSize: 12, color: "#10b981" }}>
              Photo verified ({Math.round(photoStatus.confidence * 100)}% • {photoStatus.size_kb} KB): {photoStatus.note}
            </div>
          )}

          <button type="submit" className="btn btn-primary" disabled={busy} style={{ background: "linear-gradient(135deg,#dc2626,#f87171)", color: "#fff" }}>
            {busy ? "Dispatching AI Agents..." : "Send SOS & Run AI Dispatch"}
          </button>
        </form>

        {status && (
          <div style={{ marginTop: 10, color: "#10b981", fontSize: 13 }}>
            {status} — <span style={{ textDecoration: "underline", cursor: "pointer" }} onClick={() => navigate("/")}>Open on Command Map</span>
          </div>
        )}
      </div>

      {firstAid && (
        <div className="agent-card" style={{ borderLeftColor: "#f59e0b", marginBottom: 12 }}>
          <div className="agent-name" style={{ color: "#f59e0b" }}>Immediate First-Aid &amp; Precautions</div>
          <ul style={{ margin: "6px 0 8px", paddingLeft: 18, fontSize: 12.5, lineHeight: 1.55, color: "#e2e8f0" }}>
            {firstAid.steps.map((s, i) => <li key={i}>{s}</li>)}
          </ul>
          <div style={{ display: "flex", gap: 8 }}>
            <a className="btn btn-ghost" style={{ textDecoration: "none", fontSize: 12 }} href="tel:108">Call 108 Ambulance</a>
            <a className="btn btn-ghost" style={{ textDecoration: "none", fontSize: 12 }} href="tel:112">Call 112 Emergency</a>
          </div>
        </div>
      )}

      {plan && (
        <div style={{ display: "grid", gap: 10 }}>
          <div className="metrics-box">
            <div><span className="kpi-label">Ground</span><span className="metric-num kpi-cyan">{plan.groundedness_score}</span></div>
            <div><span className="kpi-label">Safety</span><span className="metric-num kpi-green">{plan.safety_score}</span></div>
            <div><span className="kpi-label">Surge 2h</span><span className="metric-num kpi-amber">{plan.surge_risk_pct}%</span></div>
          </div>

          {plan.steps.map((s, idx) => (
            <div key={idx} className="agent-card">
              <div className="agent-name">{s.agent}</div>
              <div className="agent-msg">{s.message}</div>
            </div>
          ))}

          {plan.hospital_coords && (
            <a
              className="btn btn-primary"
              style={{ textAlign: "center", textDecoration: "none" }}
              href={`https://www.google.com/maps/dir/?api=1&origin=${form.latitude},${form.longitude}&destination=${plan.hospital_coords[0]},${plan.hospital_coords[1]}&travelmode=driving`}
              target="_blank"
              rel="noreferrer"
            >
              Navigate to {plan.hospital_name} ({plan.distance_km} km) ↗
            </a>
          )}
        </div>
      )}
    </div>
  );
}
