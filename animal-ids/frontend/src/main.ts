import "./style.css";
import {
  acknowledgeAlert,
  analyzeVideo,
  createCamera,
  deleteCamera,
  fetchAlerts,
  fetchAnalyzeReady,
  fetchCameras,
  fetchEvents,
  fetchMetaConfig,
  updateCamera,
} from "./api";
import type { AnimalDetection, Camera } from "./types";

const DEFAULT_CENTER = { lat: 40.4259, lng: -86.9081 };

let map: google.maps.Map | null = null;
let cameraMarkers: google.maps.Marker[] = [];
let zonePolygons: google.maps.Polygon[] = [];
let alertMarkers: { marker: google.maps.Marker; timer: number }[] = [];
let ws: WebSocket | null = null;
let wsReconnectTimer: number | undefined;

function showView(hash: string): void {
  const h = hash.replace(/^#/, "") || "map";
  document.querySelectorAll(".view").forEach((el) => {
    el.classList.toggle("visible", el.id === `view-${h}`);
  });
  document.querySelectorAll(".nav a").forEach((el) => {
    const href = el.getAttribute("href") ?? "";
    el.classList.toggle("active", href === `#${h}`);
  });
  if (h === "map" && map) {
    google.maps.event.trigger(map, "resize");
  }
  if (h === "events") void loadEventsTable();
  if (h === "alerts") void loadAlertsList();
  if (h === "settings") void loadSettings();
  if (h === "analyze") void checkAnalyzeSection();
}

function loadGoogleMaps(): Promise<void> {
  const key = import.meta.env.VITE_GOOGLE_MAPS_API_KEY?.trim();
  if (!key) {
    return Promise.reject(new Error("VITE_GOOGLE_MAPS_API_KEY is not set"));
  }
  if (globalThis.google?.maps) {
    return Promise.resolve();
  }
  return new Promise((resolve, reject) => {
    const cb = `gm_cb_${Math.random().toString(36).slice(2)}`;
    (globalThis as unknown as Record<string, () => void>)[cb] = () => {
      delete (globalThis as unknown as Record<string, unknown>)[cb];
      resolve();
    };
    const s = document.createElement("script");
    s.async = true;
    s.defer = true;
    s.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&callback=${cb}`;
    s.onerror = () => reject(new Error("Failed to load Google Maps script"));
    document.head.appendChild(s);
  });
}

function connectWebSocket(onAlert: (p: Record<string, unknown>) => void): void {
  if (wsReconnectTimer != null) {
    window.clearTimeout(wsReconnectTimer);
    wsReconnectTimer = undefined;
  }
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const port = import.meta.env.DEV
    ? (import.meta.env.VITE_DEV_API_PORT ?? "8000")
    : location.port;
  const hostPart = port ? `${location.hostname}:${port}` : location.hostname;
  const url = `${proto}://${hostPart}/ws/alerts`;
  ws = new WebSocket(url);
  ws.onmessage = (e) => {
    try {
      onAlert(JSON.parse(e.data as string) as Record<string, unknown>);
    } catch {
      /* ignore malformed */
    }
  };
  ws.onclose = () => {
    ws = null;
    wsReconnectTimer = window.setTimeout(() => connectWebSocket(onAlert), 3000);
  };
}

function updateBadge(count: number): void {
  const el = document.getElementById("alert-badge");
  if (!el) return;
  el.textContent = String(count);
  el.dataset.count = String(count);
}

async function refreshAlertCount(): Promise<void> {
  try {
    const list = await fetchAlerts();
    updateBadge(list.length);
  } catch {
    /* ignore */
  }
}

function prependLiveAlertRow(payload: Record<string, unknown>): void {
  if (location.hash.replace(/^#/, "") !== "alerts") return;
  const list = document.getElementById("alerts-list");
  if (!list) return;
  const aid = Number(payload["alert_id"]);
  if (!Number.isFinite(aid)) return;
  if (list.querySelector("p.muted")) {
    list.innerHTML = "";
    list.className = "alert-list";
  }
  const row = document.createElement("div");
  row.className = "alert-item";
  row.innerHTML = `
        <div>
          <strong style="color:var(--accent)">${String(payload["species"] ?? "?")}</strong>
          <span class="muted"> · ${String(payload["camera_name"] ?? "")}</span>
          <div class="muted" style="font-size:0.8rem">just now</div>
        </div>`;
  const btn = document.createElement("button");
  btn.className = "btn";
  btn.textContent = "Acknowledge";
  btn.addEventListener("click", async () => {
    try {
      await acknowledgeAlert(aid);
      row.remove();
      await refreshAlertCount();
    } catch (err) {
      alert((err as Error).message);
    }
  });
  row.appendChild(btn);
  list.insertBefore(row, list.firstChild);
}

function handleWsAlert(payload: Record<string, unknown>): void {
  void refreshAlertCount();
  prependLiveAlertRow(payload);
  const lat = Number(payload["location_lat"]);
  const lng = Number(payload["location_lng"]);
  if (!map || Number.isNaN(lat) || Number.isNaN(lng)) return;
  const marker = new google.maps.Marker({
    position: { lat, lng },
    map,
    title: String(payload["species"] ?? "alert"),
    icon: {
      path: google.maps.SymbolPath.CIRCLE,
      scale: 10,
      fillColor: "#ff6b00",
      fillOpacity: 0.95,
      strokeColor: "#39ff14",
      strokeWeight: 2,
    },
  });
  let pulse = 10;
  const pulseId = window.setInterval(() => {
    pulse = pulse === 10 ? 14 : 10;
    marker.setIcon({
      path: google.maps.SymbolPath.CIRCLE,
      scale: pulse,
      fillColor: "#ff6b00",
      fillOpacity: 0.9,
      strokeColor: "#39ff14",
      strokeWeight: 2,
    });
  }, 400);
  const timer = window.setTimeout(() => {
    window.clearInterval(pulseId);
    marker.setMap(null);
    alertMarkers = alertMarkers.filter((x) => x.timer !== timer);
  }, 30000);
  alertMarkers.push({ marker, timer });
}

async function initMap(): Promise<void> {
  const el = document.getElementById("map-canvas");
  if (!el) return;
  try {
    await loadGoogleMaps();
  } catch (err) {
    el.innerHTML = `<div class="error-box">Map unavailable: ${(err as Error).message}</div>`;
    return;
  }
  let center = DEFAULT_CENTER;
  try {
    const cams = await fetchCameras();
    if (cams[0]) {
      center = { lat: cams[0].location_lat, lng: cams[0].location_lng };
    }
  } catch {
    /* use default */
  }
  map = new google.maps.Map(el, {
    center,
    zoom: 12,
    mapTypeControl: false,
    streetViewControl: false,
    fullscreenControl: true,
    styles: [
      { elementType: "geometry", stylers: [{ color: "#1d2a1d" }] },
      { elementType: "labels.text.stroke", stylers: [{ color: "#0a0f0a" }] },
      { elementType: "labels.text.fill", stylers: [{ color: "#39ff14" }] },
      {
        featureType: "road",
        elementType: "geometry",
        stylers: [{ color: "#253525" }],
      },
      {
        featureType: "water",
        elementType: "geometry",
        stylers: [{ color: "#0c1410" }],
      },
    ],
  });
  await refreshMapCameras();
}

async function refreshMapCameras(): Promise<void> {
  if (!map) return;
  cameraMarkers.forEach((m) => m.setMap(null));
  zonePolygons.forEach((p) => p.setMap(null));
  cameraMarkers = [];
  zonePolygons = [];
  let cams: Camera[];
  try {
    cams = await fetchCameras();
  } catch (e) {
    console.error(e);
    return;
  }
  for (const c of cams) {
    const marker = new google.maps.Marker({
      position: { lat: c.location_lat, lng: c.location_lng },
      map,
      title: c.name,
    });
    const last =
      c.last_event_species && c.last_event_at
        ? `${c.last_event_species} @ ${new Date(c.last_event_at).toLocaleString()}`
        : "No events yet";
    const iw = new google.maps.InfoWindow({
      content: `<div style="font-family:DM Mono,sans-serif;color:#0a0f0a"><strong>${c.name}</strong><br/>${last}</div>`,
    });
    marker.addListener("click", () => {
      iw.open({ map, anchor: marker });
    });
    cameraMarkers.push(marker);
    if (c.zone_polygon && c.zone_polygon.length >= 3) {
      const poly = new google.maps.Polygon({
        paths: c.zone_polygon.map((p) => ({ lat: p.lat, lng: p.lng })),
        strokeColor: "#39ff14",
        strokeOpacity: 0.9,
        strokeWeight: 2,
        fillColor: "#39ff14",
        fillOpacity: 0.12,
        map,
      });
      zonePolygons.push(poly);
    }
  }
}

let eventsSkip = 0;
const EVENTS_PAGE = 20;

async function loadEventsTable(): Promise<void> {
  const tbody = document.querySelector<HTMLTableSectionElement>("#events-tbody");
  const detail = document.getElementById("event-detail");
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="6" class="muted">Loading…</td></tr>`;
  const species = (
    document.getElementById("filter-species") as HTMLInputElement | null
  )?.value.trim();
  const startEl = document.getElementById("filter-start") as HTMLInputElement | null;
  const endEl = document.getElementById("filter-end") as HTMLInputElement | null;
  let start: string | undefined;
  let end: string | undefined;
  if (startEl?.value) start = new Date(startEl.value).toISOString();
  if (endEl?.value) end = new Date(endEl.value).toISOString();
  try {
    const rows = await fetchEvents({
      species: species || undefined,
      start,
      end,
      skip: eventsSkip,
      limit: EVENTS_PAGE,
    });
    tbody.innerHTML = "";
    if (rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="muted">No events</td></tr>`;
    } else {
      for (const ev of rows) {
        const tr = document.createElement("tr");
        tr.dataset.id = String(ev.id);
        tr.innerHTML = `
          <td>${new Date(ev.created_at).toLocaleString()}</td>
          <td>${ev.camera_name}</td>
          <td>${ev.species}</td>
          <td>${(ev.confidence * 100).toFixed(0)}%</td>
          <td>${ev.alert_acknowledged ? "Yes" : "No"}</td>
          <td class="muted">${ev.track_id ?? "—"}</td>`;
        tr.addEventListener("click", () => {
          tbody.querySelectorAll("tr").forEach((r) => r.classList.remove("selected"));
          tr.classList.add("selected");
          if (detail) {
            detail.innerHTML = `
              <div class="card">
                <div class="species-title">${ev.species}</div>
                <p class="muted">Camera: ${ev.camera_name}</p>
                <p class="muted">Confidence: ${(ev.confidence * 100).toFixed(1)}%</p>
                <p class="muted">Time: ${new Date(ev.created_at).toISOString()}</p>
                <p class="muted">Location: ${ev.location_lat.toFixed(5)}, ${ev.location_lng.toFixed(5)}</p>
                <p class="muted">Track: ${ev.track_id ?? "—"}</p>
                <p class="muted">Alert acknowledged: ${ev.alert_acknowledged ? "yes" : "no"}</p>
              </div>`;
          }
        });
        tbody.appendChild(tr);
      }
    }
    const prev = document.getElementById("events-prev");
    const next = document.getElementById("events-next");
    if (prev) prev.toggleAttribute("disabled", eventsSkip === 0);
    if (next) next.toggleAttribute("disabled", rows.length < EVENTS_PAGE);
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="6" class="error-box">Failed to load events: ${(e as Error).message}</td></tr>`;
  }
}

async function loadAlertsList(): Promise<void> {
  const root = document.getElementById("alerts-list");
  if (!root) return;
  root.innerHTML = `<p class="muted">Loading…</p>`;
  try {
    const list = await fetchAlerts();
    updateBadge(list.length);
    if (list.length === 0) {
      root.innerHTML = `<p class="muted">No unacknowledged alerts.</p>`;
      return;
    }
    root.innerHTML = "";
    root.className = "alert-list";
    for (const a of list) {
      const row = document.createElement("div");
      row.className = "alert-item";
      const p = a.payload_json ?? {};
      row.innerHTML = `
        <div>
          <strong style="color:var(--accent)">${String(p["species"] ?? "?")}</strong>
          <span class="muted"> · ${String(p["camera_name"] ?? "")}</span>
          <div class="muted" style="font-size:0.8rem">${new Date(a.created_at).toLocaleString()}</div>
        </div>`;
      const btn = document.createElement("button");
      btn.className = "btn";
      btn.textContent = "Acknowledge";
      btn.addEventListener("click", async () => {
        try {
          await acknowledgeAlert(a.id);
          row.remove();
          await refreshAlertCount();
        } catch (err) {
          alert((err as Error).message);
        }
      });
      row.appendChild(btn);
      root.appendChild(row);
    }
  } catch (e) {
    root.innerHTML = `<div class="error-box">Failed to load alerts: ${(e as Error).message}</div>`;
  }
}

async function checkAnalyzeSection(): Promise<void> {
  const errBox = document.getElementById("analyze-error");
  const form = document.getElementById("analyze-form");
  if (!errBox || !form) return;
  try {
    const r = await fetchAnalyzeReady();
    if (!r.ready) {
      errBox.style.display = "block";
      errBox.innerHTML =
        "<strong>Video analysis unavailable</strong> — OpenCV or Ultralytics is not installed on the server. Contact your admin.";
      form.style.display = "none";
    } else {
      errBox.style.display = "none";
      form.style.display = "block";
    }
  } catch (e) {
    errBox.style.display = "block";
    errBox.textContent = `Could not reach analysis service: ${(e as Error).message}`;
    form.style.display = "none";
  }
}

function confidenceClass(c: number): string {
  if (c >= 0.7) return "confidence-high";
  if (c >= 0.4) return "confidence-mid";
  return "confidence-low";
}

function renderAnalyzeResults(data: {
  animals: AnimalDetection[];
  total_frames_scanned: number;
  video_duration_seconds: number;
  model_weights: string;
  warnings: string[];
}): void {
  const out = document.getElementById("analyze-results");
  if (!out) return;
  const warnings = data.warnings ?? [];
  if (data.animals.length === 0) {
    out.innerHTML = `
      <div class="card">
        <h3 style="margin-top:0;color:var(--alert)">No animals detected</h3>
        <ul>${warnings.map((w) => `<li>${escapeHtml(w)}</li>`).join("")}</ul>
        <p class="muted">Frames scanned: ${data.total_frames_scanned} · Duration: ${data.video_duration_seconds}s · Model: ${escapeHtml(data.model_weights)}</p>
      </div>`;
    return;
  }
  const cards = data.animals
    .map((a) => {
      const pct = Math.round(a.confidence * 1000) / 10;
      const cls = confidenceClass(a.confidence);
      return `
        <div class="card">
          <div class="species-title">${escapeHtml(a.species)}</div>
          <div class="muted">Confidence ${pct}% · Frame ${a.frame_index} · at ${a.timestamp_seconds}s</div>
          <div class="confidence-bar"><div class="confidence-fill ${cls}" style="--pct:${pct}%"></div></div>
        </div>`;
    })
    .join("");
  out.innerHTML = `
    ${cards}
    <div class="card muted">
      <p>Frames scanned: ${data.total_frames_scanned}</p>
      <p>Video duration: ${data.video_duration_seconds}s</p>
      <p>Model weights: ${escapeHtml(data.model_weights)}</p>
      <ul>${warnings.map((w) => `<li>${escapeHtml(w)}</li>`).join("")}</ul>
    </div>`;
}

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function loadSettings(): Promise<void> {
  const listEl = document.getElementById("camera-list");
  const cfgEl = document.getElementById("meta-config");
  if (cfgEl) {
    try {
      const c = await fetchMetaConfig();
      cfgEl.innerHTML = `
        <dl class="config-dl">
          <dt>YOLO weights</dt><dd>${escapeHtml(c.yolo_weights)}</dd>
          <dt>Video min confidence</dt><dd>${c.video_min_confidence}</dd>
          <dt>Frame stride</dt><dd>${c.video_frame_stride}</dd>
          <dt>Max frames sample</dt><dd>${c.video_max_frames_sample}</dd>
          <dt>Intrusion min confidence</dt><dd>${c.min_confidence_intrusion}</dd>
        </dl>`;
    } catch (e) {
      cfgEl.innerHTML = `<div class="error-box">${(e as Error).message}</div>`;
    }
  }
  if (!listEl) return;
  listEl.innerHTML = "Loading cameras…";
  try {
    const cams = await fetchCameras();
    if (cams.length === 0) {
      listEl.innerHTML = "<p class=\"muted\">No cameras yet. Add one below.</p>";
    } else {
      listEl.innerHTML = cams
        .map(
          (c) => `
        <div class="card" data-cam-id="${c.id}">
          <strong>${escapeHtml(c.name)}</strong>
          <span class="muted"> (${c.location_lat}, ${c.location_lng})</span>
          <div style="margin-top:0.5rem;display:flex;gap:0.5rem;flex-wrap:wrap">
            <button type="button" class="btn btn-edit" data-id="${c.id}">Edit</button>
            <button type="button" class="btn btn-danger btn-del" data-id="${c.id}">Delete</button>
          </div>
        </div>`,
        )
        .join("");
      listEl.querySelectorAll(".btn-edit").forEach((btn) => {
        btn.addEventListener("click", () => {
          const id = Number((btn as HTMLButtonElement).dataset.id);
          const cam = cams.find((x) => x.id === id);
          if (!cam) return;
          (document.getElementById("cam-id") as HTMLInputElement).value = String(cam.id);
          (document.getElementById("cam-name") as HTMLInputElement).value = cam.name;
          (document.getElementById("cam-lat") as HTMLInputElement).value = String(cam.location_lat);
          (document.getElementById("cam-lng") as HTMLInputElement).value = String(cam.location_lng);
          (document.getElementById("cam-stream") as HTMLInputElement).value =
            cam.stream_url ?? "";
          (document.getElementById("cam-zone") as HTMLTextAreaElement).value =
            cam.zone_polygon != null ? JSON.stringify(cam.zone_polygon, null, 2) : "";
        });
      });
      listEl.querySelectorAll(".btn-del").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = Number((btn as HTMLButtonElement).dataset.id);
          if (!confirm("Delete this camera?")) return;
          try {
            await deleteCamera(id);
            await loadSettings();
            await refreshMapCameras();
          } catch (e) {
            alert((e as Error).message);
          }
        });
      });
    }
  } catch (e) {
    listEl.innerHTML = `<div class="error-box">${(e as Error).message}</div>`;
  }
}

function mountApp(): void {
  const app = document.getElementById("app");
  if (!app) return;
  app.innerHTML = `
    <header class="shell-header">
      <div class="brand">Animal IDS</div>
      <nav class="nav">
        <a href="#map">Map</a>
        <a href="#analyze">Video analyze</a>
        <a href="#events">Events</a>
        <a href="#alerts">Alerts <span id="alert-badge" class="badge" data-count="0">0</span></a>
        <a href="#settings">Settings</a>
      </nav>
    </header>
    <main>
      <section id="view-map" class="view visible">
        <h2>Map</h2>
        <div id="map-canvas" class="map-wrap"></div>
        <p class="muted" style="margin-top:0.5rem">Cameras, zones, and live alert pulses (30s).</p>
      </section>
      <section id="view-analyze" class="view">
        <h2>Video analyze</h2>
        <div id="analyze-error" class="error-box" style="display:none"></div>
        <div id="analyze-form" style="display:none">
          <div class="form-grid" style="max-width:360px">
            <div>
              <label>Video file</label>
              <input type="file" id="video-file" accept="video/*" />
            </div>
            <button type="button" class="btn" id="btn-analyze">Analyze</button>
          </div>
          <div id="analyze-loading" style="display:none" class="loading-row">
            <div class="spinner"></div>
            <span class="muted">Running YOLO on sampled frames…</span>
          </div>
          <div id="analyze-results"></div>
        </div>
      </section>
      <section id="view-events" class="view">
        <h2>Events</h2>
        <div class="form-grid" style="max-width:640px;margin-bottom:1rem">
          <div><label>Species</label><input type="text" id="filter-species" placeholder="e.g. deer" /></div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:0.5rem">
            <div><label>Start</label><input type="datetime-local" id="filter-start" /></div>
            <div><label>End</label><input type="datetime-local" id="filter-end" /></div>
          </div>
          <button type="button" class="btn" id="btn-filter-events">Apply filters</button>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Time</th><th>Camera</th><th>Species</th><th>Conf.</th><th>Ack</th><th>Track</th></tr></thead>
            <tbody id="events-tbody"></tbody>
          </table>
        </div>
        <div class="pager">
          <button type="button" class="btn" id="events-prev">Previous</button>
          <button type="button" class="btn" id="events-next">Next</button>
        </div>
        <div id="event-detail" style="margin-top:1rem"></div>
      </section>
      <section id="view-alerts" class="view">
        <h2>Alerts</h2>
        <div id="alerts-list"></div>
      </section>
      <section id="view-settings" class="view">
        <h2>Settings</h2>
        <h3 class="muted" style="font-family:var(--font-head);color:var(--accent)">Cameras</h3>
        <div id="camera-list"></div>
        <div class="card">
          <h4 style="margin-top:0">Add / update camera</h4>
          <input type="hidden" id="cam-id" value="" />
          <div class="form-grid">
            <div><label>Name</label><input id="cam-name" /></div>
            <div><label>Latitude</label><input id="cam-lat" type="number" step="any" /></div>
            <div><label>Longitude</label><input id="cam-lng" type="number" step="any" /></div>
            <div><label>Stream URL (optional)</label><input id="cam-stream" /></div>
            <div><label>Zone polygon JSON (optional)</label><textarea id="cam-zone" rows="4" placeholder='[{"lat":40.1,"lng":-86.2},...]'></textarea></div>
            <button type="button" class="btn" id="btn-save-cam">Save camera</button>
          </div>
        </div>
        <h3 class="muted" style="font-family:var(--font-head);color:var(--accent)">Server config (read-only)</h3>
        <div id="meta-config" class="card"></div>
      </section>
    </main>`;

  window.addEventListener("hashchange", () => showView(location.hash));
  showView(location.hash || "#map");

  void initMap();
  connectWebSocket(handleWsAlert);
  void refreshAlertCount();

  document.getElementById("btn-filter-events")?.addEventListener("click", () => {
    eventsSkip = 0;
    void loadEventsTable();
  });
  document.getElementById("events-prev")?.addEventListener("click", () => {
    eventsSkip = Math.max(0, eventsSkip - EVENTS_PAGE);
    void loadEventsTable();
  });
  document.getElementById("events-next")?.addEventListener("click", () => {
    eventsSkip += EVENTS_PAGE;
    void loadEventsTable();
  });

  document.getElementById("btn-analyze")?.addEventListener("click", async () => {
    const input = document.getElementById("video-file") as HTMLInputElement | null;
    const loading = document.getElementById("analyze-loading");
    const file = input?.files?.[0];
    if (!file) {
      alert("Choose a video file first.");
      return;
    }
    if (loading) loading.style.display = "flex";
    try {
      const data = await analyzeVideo(file);
      renderAnalyzeResults(data);
    } catch (e) {
      const out = document.getElementById("analyze-results");
      if (out) {
        out.innerHTML = `<div class="error-box">${escapeHtml((e as Error).message)}</div>`;
      }
    } finally {
      if (loading) loading.style.display = "none";
    }
  });

  document.getElementById("btn-save-cam")?.addEventListener("click", async () => {
    const idVal = (document.getElementById("cam-id") as HTMLInputElement).value;
    const name = (document.getElementById("cam-name") as HTMLInputElement).value.trim();
    const lat = Number((document.getElementById("cam-lat") as HTMLInputElement).value);
    const lng = Number((document.getElementById("cam-lng") as HTMLInputElement).value);
    const stream = (document.getElementById("cam-stream") as HTMLInputElement).value.trim();
    const zoneRaw = (document.getElementById("cam-zone") as HTMLTextAreaElement).value.trim();
    let zone: Array<{ lat: number; lng: number }> | null = null;
    if (zoneRaw) {
      try {
        const parsed = JSON.parse(zoneRaw) as unknown;
        if (!Array.isArray(parsed)) throw new Error("Zone must be a JSON array");
        zone = parsed.map((p: { lat: number; lng: number }) => ({
          lat: Number(p.lat),
          lng: Number(p.lng),
        }));
      } catch (e) {
        alert((e as Error).message);
        return;
      }
    }
    if (!name || Number.isNaN(lat) || Number.isNaN(lng)) {
      alert("Name, latitude, and longitude are required.");
      return;
    }
    try {
      if (idVal) {
        await updateCamera(Number(idVal), {
          name,
          location_lat: lat,
          location_lng: lng,
          stream_url: stream || null,
          zone_polygon: zone,
        });
      } else {
        await createCamera({
          name,
          location_lat: lat,
          location_lng: lng,
          stream_url: stream || null,
          zone_polygon: zone,
        });
      }
      (document.getElementById("cam-id") as HTMLInputElement).value = "";
      (document.getElementById("cam-name") as HTMLInputElement).value = "";
      (document.getElementById("cam-lat") as HTMLInputElement).value = "";
      (document.getElementById("cam-lng") as HTMLInputElement).value = "";
      (document.getElementById("cam-stream") as HTMLInputElement).value = "";
      (document.getElementById("cam-zone") as HTMLTextAreaElement).value = "";
      await loadSettings();
      await refreshMapCameras();
    } catch (e) {
      alert((e as Error).message);
    }
  });
}

mountApp();
