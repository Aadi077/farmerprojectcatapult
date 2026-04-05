import type {
  AlertRow,
  AnalyzeResponse,
  Camera,
  EventRow,
  MetaConfig,
  ReadyResponse,
} from "./types";

export function getApiBase(): string {
  if (import.meta.env.VITE_API_URL) {
    return import.meta.env.VITE_API_URL.replace(/\/$/, "");
  }
  if (import.meta.env.DEV) {
    const port = import.meta.env.VITE_DEV_API_PORT ?? "8000";
    return `${window.location.protocol}//${window.location.hostname}:${port}`;
  }
  return "";
}

async function parseError(res: Response): Promise<string> {
  try {
    const j = (await res.json()) as { detail?: unknown; error?: string };
    if (typeof j.detail === "string") return j.detail;
    if (j.error) return j.error;
    return res.statusText;
  } catch {
    return res.statusText;
  }
}

export async function fetchCameras(): Promise<Camera[]> {
  const r = await fetch(`${getApiBase()}/cameras`);
  if (!r.ok) throw new Error(await parseError(r));
  return (await r.json()) as Camera[];
}

export async function createCamera(body: {
  name: string;
  location_lat: number;
  location_lng: number;
  stream_url?: string | null;
  zone_polygon?: Array<{ lat: number; lng: number }> | null;
}): Promise<Camera> {
  const r = await fetch(`${getApiBase()}/cameras`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await parseError(r));
  return (await r.json()) as Camera;
}

export async function updateCamera(
  id: number,
  body: Partial<{
    name: string;
    location_lat: number;
    location_lng: number;
    stream_url: string | null;
    zone_polygon: Array<{ lat: number; lng: number }> | null;
  }>,
): Promise<Camera> {
  const r = await fetch(`${getApiBase()}/cameras/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await parseError(r));
  return (await r.json()) as Camera;
}

export async function deleteCamera(id: number): Promise<void> {
  const r = await fetch(`${getApiBase()}/cameras/${id}`, { method: "DELETE" });
  if (!r.ok) throw new Error(await parseError(r));
}

export async function fetchEvents(params: {
  camera_id?: number;
  species?: string;
  start?: string;
  end?: string;
  skip?: number;
  limit?: number;
}): Promise<EventRow[]> {
  const u = new URL(`${getApiBase()}/events`);
  if (params.camera_id != null) u.searchParams.set("camera_id", String(params.camera_id));
  if (params.species) u.searchParams.set("species", params.species);
  if (params.start) u.searchParams.set("start", params.start);
  if (params.end) u.searchParams.set("end", params.end);
  u.searchParams.set("skip", String(params.skip ?? 0));
  u.searchParams.set("limit", String(params.limit ?? 50));
  const r = await fetch(u.toString());
  if (!r.ok) throw new Error(await parseError(r));
  return (await r.json()) as EventRow[];
}

export async function fetchAlerts(): Promise<AlertRow[]> {
  const r = await fetch(`${getApiBase()}/alerts`);
  if (!r.ok) throw new Error(await parseError(r));
  return (await r.json()) as AlertRow[];
}

export async function acknowledgeAlert(id: number): Promise<void> {
  const r = await fetch(`${getApiBase()}/alerts/${id}/acknowledge`, {
    method: "POST",
  });
  if (!r.ok) throw new Error(await parseError(r));
}

export async function fetchAnalyzeReady(): Promise<ReadyResponse> {
  const r = await fetch(`${getApiBase()}/videos/analyze/ready`);
  if (!r.ok) throw new Error(await parseError(r));
  return (await r.json()) as ReadyResponse;
}

export async function analyzeVideo(file: File): Promise<AnalyzeResponse> {
  const fd = new FormData();
  fd.append("file", file);
  const r = await fetch(`${getApiBase()}/videos/analyze`, {
    method: "POST",
    body: fd,
  });
  const j = (await r.json()) as AnalyzeResponse & { error?: string; detail?: string };
  if (!r.ok) {
    throw new Error(j.detail ?? j.error ?? "Video analysis failed");
  }
  return j as AnalyzeResponse;
}

export async function fetchMetaConfig(): Promise<MetaConfig> {
  const r = await fetch(`${getApiBase()}/meta/config`);
  if (!r.ok) throw new Error(await parseError(r));
  return (await r.json()) as MetaConfig;
}
