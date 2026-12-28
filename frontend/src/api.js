export const API = import.meta.env.VITE_API_URL || "https://aegisgrid-1.onrender.com";

export async function fetchRoadRoute(lat1, lon1, lat2, lon2) {
  const url = `https://router.project-osrm.org/route/v1/driving/${lon1},${lat1};${lon2},${lat2}?overview=full&geometries=geojson`;
  const res = await fetch(url);
  if (!res.ok) throw new Error("OSRM routing failed");
  const data = await res.json();
  const route = data.routes?.[0];
  if (!route) return null;
  return {
    coords: route.geometry.coordinates.map(([lon, lat]) => [lat, lon]),
    distanceKm: Number((route.distance / 1000).toFixed(2)),
    etaMins: Math.max(1, Math.round(route.duration / 60)),
  };
}
