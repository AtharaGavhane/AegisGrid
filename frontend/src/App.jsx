import React, { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { API } from "./api";
import CommandMap from "./pages/CommandMap";
import HospitalsPage from "./pages/HospitalsPage";
import HospitalDetailPage from "./pages/HospitalDetailPage";
import FleetPage from "./pages/FleetPage";
import AnalyticsPage from "./pages/AnalyticsPage";
import SosPage from "./pages/SosPage";

export default function App() {
  const [state, setState] = useState({
    counts: {},
    hospitals: [],
    ambulances: [],
    incidents: [],
    closures: [],
    dispatches: [],
  });
  const [weather, setWeather] = useState(null);

  const refreshState = async () => {
    try {
      const res = await fetch(`${API}/api/state`);
      if (res.ok) setState(await res.json());
    } catch (err) {
      console.error("API error:", err);
    }
  };

  const fetchWeather = async (lat = 18.5204, lon = 73.8567) => {
    try {
      const res = await fetch(
        `https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}&current=temperature_2m,wind_speed_10m`
      );
      if (res.ok) {
        const data = await res.json();
        setWeather(data.current);
      }
    } catch {
      setWeather(null);
    }
  };

  useEffect(() => {
    refreshState();
    fetchWeather();
    const t = setInterval(refreshState, 6000);
    return () => clearInterval(t);
  }, []);

  const navClass = ({ isActive }) => `hud-pill ${isActive ? "active" : ""}`;

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100vh", width: "100vw" }}>
      <header
        style={{
          height: 56,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "0 20px",
          background: "rgba(8,13,26,0.92)",
          borderBottom: "1px solid rgba(148,163,184,0.16)",
          zIndex: 50,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <h1 className="brand-title" style={{ fontSize: 18 }}>AegisGrid</h1>
          <span className="live-badge">
            <span className="live-dot" />
            LIVE
          </span>
          {weather && (
            <span style={{ fontSize: 12, color: "#38bdf8", fontFamily: "JetBrains Mono, monospace" }}>
              {weather.temperature_2m}°C | {weather.wind_speed_10m} km/h
            </span>
          )}
        </div>
        <nav style={{ display: "flex", gap: 6 }}>
          <NavLink to="/" end className={navClass}>Command Map</NavLink>
          <NavLink to="/hospitals" className={navClass}>Hospitals ({state.counts.hospitals || 0})</NavLink>
          <NavLink to="/fleet" className={navClass}>Fleet ({state.ambulances.length})</NavLink>
          <NavLink to="/sos" className={navClass}>Citizen SOS</NavLink>
          <NavLink to="/analytics" className={navClass}>Analytics</NavLink>
        </nav>
      </header>

      <Routes>
        <Route path="/" element={<CommandMap state={state} refreshState={refreshState} weather={weather} onCoordsChange={fetchWeather} />} />
        <Route path="/hospitals" element={<HospitalsPage state={state} refreshState={refreshState} />} />
        <Route path="/hospitals/:id" element={<HospitalDetailPage refreshState={refreshState} />} />
        <Route path="/fleet" element={<FleetPage state={state} />} />
        <Route path="/sos" element={<SosPage refreshState={refreshState} />} />
        <Route path="/analytics" element={<AnalyticsPage state={state} />} />
      </Routes>
    </div>
  );
}
