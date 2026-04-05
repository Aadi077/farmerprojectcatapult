# Animal IDS (Animal Intrusion Detection System)

**Video in → animal identification out.** Upload a video or connect a live stream, then review detections with confidence scores and timestamps on a map, event history, and real-time alerts (WebSocket + optional webhook, email, or SMS).

## Prerequisites

- **Python 3.11+**
- **Node.js 18+** (for the Vite frontend)
- **(Optional)** Redis if you run Celery with `CELERY_TASK_ALWAYS_EAGER=false` in production

## Quick start (development, no Docker)

**Terminal 1 — API**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

**Terminal 2 — UI**

```bash
cd frontend
cp ../.env.example .env.local   # add VITE_GOOGLE_MAPS_API_KEY
npm install
npm run dev
```

Open the URL Vite prints (usually port **5173**). The UI talks to the API using **your machine’s hostname** and `VITE_DEV_API_PORT` (default **8000**), so `localhost` and `127.0.0.1` both work without hardcoding.

**Optional — synthetic CV feed (mock mode, no camera)**

```bash
cd cv_engine
pip install -r requirements.txt
export BACKEND_URL=http://127.0.0.1:8000
export CAMERA_ID=1
export CV_MODE=mock
python main.py
```

On first API start, a **Demo field cam** is created if the database has no cameras, so `CAMERA_ID=1` matches out of the box.

## Quick start (Docker)

Build the frontend assets first (the API serves `frontend/dist` as `frontend_dist`):

```bash
cd frontend && npm install && npm run build && cd ..
docker compose up --build
```

- API: [http://localhost:8000](http://localhost:8000) (includes SPA when `dist` is mounted)
- `cv_engine` posts mock detections to the backend every few seconds

## Cameras (video upload)

1. Open **Cameras** in the UI (with the API running and OpenCV + Ultralytics installed on the server).
2. Choose a short `.mp4` / `.mov` / similar clip and click **Analyze**.
3. You should see a JSON-backed response with `animals[]` (species, confidence, frame index, time in seconds, bounding boxes), `total_frames_scanned`, `video_duration_seconds`, `model_weights`, and a non-empty `warnings` list describing sampling and filters.

If no animals are found, the UI shows **No animals detected** and lists `warnings` (for example COCO class filtering or confidence thresholds).

## Custom model

1. Prepare a YOLO-format dataset; see [ml/README.md](ml/README.md).
2. Train:

   ```bash
   cd ml
   pip install -r requirements.txt
   python train_animal_model.py --data /path/to/data.yaml --epochs 50 --imgsz 640 --output runs/train
   ```

3. Note the printed path to `best.pt` and set **`YOLO_WEIGHTS`** in the backend environment to that file (or copy the weights next to the backend and use a relative path).

## Troubleshooting

| Issue | What to do |
| --- | --- |
| `GET /videos/analyze/ready` returns `ready: false` | Install OpenCV and Ultralytics in the **backend** environment: `pip install opencv-python-headless ultralytics` |
| No animals in video results | Raise `VIDEO_MIN_CONFIDENCE`, try `VIDEO_YOLO_ALLOW_ALL_CLASSES=true`, or train a custom model for your species (see `ml/`) |
| Browser CORS errors | Ensure `CORS_ORIGINS` includes the exact origin you use (`http://localhost:5173` **and** `http://127.0.0.1:5173` in dev). Prefer the same hostname for UI and API. |
| WebSocket not connecting | Confirm the API mounts `/ws/alerts`; check the browser console and network tab. In dev, the WS URL uses your page hostname and `VITE_DEV_API_PORT`. |
| Docker UI is blank | Run `npm run build` in `frontend/` so `dist/` exists before `docker compose up`. |

## Security

- Never commit **`.env`** files or API keys. Use **`.env.example`** as a template only.
- Tighten **`CORS_ORIGINS`** and **`CORS_ORIGIN_REGEX`** for production.
- Restrict **`WEBHOOK_URL`**, SMTP, and Twilio credentials to trusted operators.

## Repository layout

```
animal-ids/
├── backend/       # FastAPI, SQLite, Celery tasks, YOLO video API
├── frontend/      # Vite + TypeScript SPA
├── cv_engine/     # Mock or live stream → POST /events/process
├── ml/            # YOLOv8 training scripts
├── docker-compose.yml
├── .env.example
└── README.md
```
