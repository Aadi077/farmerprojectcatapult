export interface Camera {
  id: number;
  name: string;
  location_lat: number;
  location_lng: number;
  stream_url: string | null;
  zone_polygon: Array<{ lat: number; lng: number }> | null;
  last_event_species: string | null;
  last_event_at: string | null;
}

export interface EventRow {
  id: number;
  camera_id: number;
  camera_name: string;
  species: string;
  confidence: number;
  location_lat: number;
  location_lng: number;
  track_id: string | null;
  created_at: string;
  alert_acknowledged: boolean;
}

export interface AlertRow {
  id: number;
  event_id: number;
  acknowledged: boolean;
  created_at: string;
  payload_json: Record<string, unknown> | null;
}

export interface AnimalDetection {
  species: string;
  confidence: number;
  frame_index: number;
  timestamp_seconds: number;
  raw_class_name: string;
  bounding_box: number[];
}

export interface AnalyzeResponse {
  animals: AnimalDetection[];
  total_frames_scanned: number;
  video_duration_seconds: number;
  model_weights: string;
  warnings: string[];
}

export interface ReadyResponse {
  ready: boolean;
  missing: string[];
}

export interface MetaConfig {
  yolo_weights: string;
  video_min_confidence: number;
  video_frame_stride: number;
  video_max_frames_sample: number;
  min_confidence_intrusion: number;
}

export interface StreamTrack {
  track_id: string;
  species: string;
  location_lat: number;
  location_lng: number;
}
