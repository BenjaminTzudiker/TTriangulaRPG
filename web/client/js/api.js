// Thin REST + SSE client for the TTriangulaRPG multiplayer server.

export function getPlayerIdentity() {
  // Use sessionStorage so every browser tab/window has its own distinct player_id
  // (allowing local multi-tab testing and avoiding shared-profile collisions),
  // while refreshing the same tab preserves your identity and claimed seats.
  let id = sessionStorage.getItem("tt_player_id");
  if (!id) {
    id = "p_" + Math.random().toString(36).slice(2, 10);
    sessionStorage.setItem("tt_player_id", id);
  }
  const urlAs = new URLSearchParams(window.location.search).get("as");
  let name = sessionStorage.getItem("tt_player_name");
  if (!name) {
    name = (urlAs && urlAs.trim().slice(0, 28)) || localStorage.getItem("tt_player_name") || "Player";
    sessionStorage.setItem("tt_player_name", name);
  }
  return { id, name };
}

export function savePlayerName(name) {
  const clean = (name || "").trim().slice(0, 28) || "Player";
  sessionStorage.setItem("tt_player_name", clean);
  localStorage.setItem("tt_player_name", clean);
  return clean;
}

async function req(method, url, body = null) {
  const opts = { method, headers: {} };
  if (body !== null) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const text = await res.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { error: text || `HTTP ${res.status}` };
  }
  if (!res.ok) {
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return data;
}

export const api = {
  catalog: () => req("GET", "/api/catalog"),
  listRooms: () => req("GET", "/api/rooms"),
  createRoom: (payload) => req("POST", "/api/rooms", payload),
  getRoom: (roomId, playerId) =>
    req("GET", `/api/rooms/${encodeURIComponent(roomId)}?player_id=${encodeURIComponent(playerId)}`),
  getCover: (roomId, x, y) =>
    req("GET", `/api/rooms/${encodeURIComponent(roomId)}/cover?x=${encodeURIComponent(x)}&y=${encodeURIComponent(y)}`),
  joinRoom: (roomId, playerId, name) =>
    req("POST", `/api/rooms/${encodeURIComponent(roomId)}/join`, { player_id: playerId, name }),
  updateSeat: (roomId, payload) =>
    req("POST", `/api/rooms/${encodeURIComponent(roomId)}/seat`, payload),
  startRoom: (roomId, playerId) =>
    req("POST", `/api/rooms/${encodeURIComponent(roomId)}/start`, { player_id: playerId }),
  submitAnswer: (roomId, payload) =>
    req("POST", `/api/rooms/${encodeURIComponent(roomId)}/answer`, payload),
  dashIntent: (roomId, payload) =>
    req("POST", `/api/rooms/${encodeURIComponent(roomId)}/dash`, payload),
  undo: (roomId, playerId, mode = "human") =>
    req("POST", `/api/rooms/${encodeURIComponent(roomId)}/undo`, { player_id: playerId, mode }),
  tabletopAction: (roomId, payload) =>
    req("POST", `/api/rooms/${encodeURIComponent(roomId)}/tabletop`, payload),
  stepAi: (roomId, playerId) =>
    req("POST", `/api/rooms/${encodeURIComponent(roomId)}/step_ai`, { player_id: playerId }),
  updateSettings: (roomId, playerId, settings) =>
    req("POST", `/api/rooms/${encodeURIComponent(roomId)}/settings`, {
      player_id: playerId,
      ...settings,
    }),
  getRoomSpec: (roomId) => req("GET", `/api/rooms/${encodeURIComponent(roomId)}/spec`),

  // Character & Scenario Creators
  builderSchema: (ruleset = "") =>
    req(
      "GET",
      ruleset ? `/api/builder/schema?ruleset=${encodeURIComponent(ruleset)}` : "/api/builder/schema"
    ),
  getBuiltinBuild: (name) => req("GET", `/api/builds/${encodeURIComponent(name)}`),
  listCharacters: () => req("GET", "/api/characters"),
  getCharacter: (id) => req("GET", `/api/characters/${encodeURIComponent(id)}`),
  createCharacter: (payload) => req("POST", "/api/characters", payload),
  updateCharacter: (id, payload) =>
    req("PUT", `/api/characters/${encodeURIComponent(id)}`, payload),
  deleteCharacter: (id) => req("DELETE", `/api/characters/${encodeURIComponent(id)}`),
  previewCharacter: (payload) => req("POST", "/api/characters/preview", payload),
  importCharacter: (payload) => req("POST", "/api/characters/import", payload),
  characterExportUrl: (id, format = "json") =>
    `/api/characters/${encodeURIComponent(id)}/export?format=${encodeURIComponent(format)}`,

  getBuiltinScenario: (id) => req("GET", `/api/scenarios/builtin/${encodeURIComponent(id)}`),
  listScenarios: () => req("GET", "/api/scenarios"),
  getScenario: (id) => req("GET", `/api/scenarios/${encodeURIComponent(id)}`),
  createScenario: (payload) => req("POST", "/api/scenarios", payload),
  updateScenario: (id, payload) =>
    req("PUT", `/api/scenarios/${encodeURIComponent(id)}`, payload),
  deleteScenario: (id) => req("DELETE", `/api/scenarios/${encodeURIComponent(id)}`),
  previewScenario: (payload) => req("POST", "/api/scenarios/preview", payload),
  previewCover: (payload) => req("POST", "/api/scenarios/cover", payload),
  importScenario: (payload) => req("POST", "/api/scenarios/import", payload),
  scenarioExportUrl: (id, format = "json") =>
    `/api/scenarios/${encodeURIComponent(id)}/export?format=${encodeURIComponent(format)}`,

  subscribe(roomId, playerId, onSnapshot, onStatus) {
    const url = `/api/rooms/${encodeURIComponent(roomId)}/stream?player_id=${encodeURIComponent(playerId)}`;
    const es = new EventSource(url);
    es.addEventListener("snapshot", (ev) => {
      try {
        onSnapshot(JSON.parse(ev.data));
      } catch (err) {
        console.error("SSE parse error:", err);
      }
    });
    es.onopen = () => onStatus && onStatus("connected");
    es.onerror = () => onStatus && onStatus("reconnecting");
    return () => es.close();
  },
};
