const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(options.headers || {}),
    },
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.detail || `Erreur API ${response.status}`);
  }
  return response.json();
}

export const api = {
  base: API_BASE,
  wsUrl: `${API_BASE.replace("http", "ws")}/ws/live`,
  getConfig: () => request("/api/config"),
  getStatus: () => request("/api/status"),
  getChart: (parameterId, formatId, limit = 50) =>
    request(`/api/charts/${parameterId}?format_id=${encodeURIComponent(formatId)}&limit=${encodeURIComponent(limit)}`),
  getNormsDecree: () => request("/api/norms/decree-78-166?line_id=1"),
  getAlarms: (status = "", limit = 100, offset = 0) =>
    request(`/api/alarms?${new URLSearchParams({ ...(status ? { status } : {}), limit, offset }).toString()}`),
  getAlarmStats: () => request("/api/alarms/stats"),
  updateAlarm: (id, body) => request(`/api/alarms/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  setActiveFormat: (formatId) =>
    request("/api/settings/active-format", { method: "POST", body: JSON.stringify({ format_id: formatId }) }),
  stopLine: () => request("/api/line/stop", { method: "POST" }),
  startLine: () => request("/api/line/start", { method: "POST" }),
  setDataMode: (mode) => request("/api/settings/data-mode", { method: "POST", body: JSON.stringify({ mode }) }),
  updateSpec: (id, body) => request(`/api/specs/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  updateRule: (id, body) => request(`/api/rules/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  createFormat: (body) => request("/api/formats", { method: "POST", body: JSON.stringify(body) }),
  updateFormat: (id, body) => request(`/api/formats/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  createWorkstation: (body) => request("/api/workstations", { method: "POST", body: JSON.stringify(body) }),
  updateWorkstation: (id, body) => request(`/api/workstations/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  createParameter: (body) => request("/api/parameters", { method: "POST", body: JSON.stringify(body) }),
  updateParameter: (id, body) => request(`/api/parameters/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  addDrift: (body) => request("/api/simulation/drifts", { method: "POST", body: JSON.stringify(body) }),
  resetDrifts: () => request("/api/simulation/reset", { method: "POST" }),
  tick: () => request("/api/simulation/tick", { method: "POST" }),
  previewImport: (formData) => request("/api/import/preview", { method: "POST", body: formData }),
  commitImport: (formData) => request("/api/import/commit", { method: "POST", body: formData }),
};
