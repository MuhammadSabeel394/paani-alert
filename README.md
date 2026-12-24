# PAANI ALERT 💧

**Every Drop Matters. Every Report Counts.**

An AI-powered civic technology platform built for **CodeStorm Karachi – Hack Day 2026** targeting:
- **Primary Challenge Track:** Paani Alert – Water & Rain
- **Secondary Prize Category:** Best Use of the Google Gemini API

---

## Problem Statement

Karachi regularly faces acute water challenges: ruptured main pipelines, monsoon street flooding, stagnant waterlogging, and prolonged residential supply shortages requiring water tankers. Citizens lack a single transparent way to submit geotagged photo evidence, track repair progress, inspect neighborhood tanker queues, or communicate issues naturally in Urdu and Roman Urdu. Meanwhile, municipal teams lack structured triage tools to prioritize high-risk hazards and spot duplicate complaints in the same block.

## Solution

**PAANI ALERT** combines a fast citizen reporting workflow, an interactive Karachi Leaflet/OpenStreetMap incident map, a transparent water tanker queue tracker, and an RBAC-protected admin console — powered at its core by the **official Google Gemini API (`google-genai` SDK)**.

---

## Core Features

1. **Multi-Image, Video & Google Maps-Style Location Reporting**
   - Upload multiple photos (**JPG, JPEG, PNG, WebP**, up to 5 × 8 MB, EXIF/GPS metadata stripped) and a short video (**MP4, MOV**, up to 35 MB / 90s) with previews, playback, upload progress bars, and validation.
   - **Google Maps-style dynamic place search** powered by OpenStreetMap **Nominatim** bounded to Karachi, Pakistan (`GET /api/incidents/search-places`), supporting neighborhoods, roads, blocks, colleges, mosques, hospitals, markets, and landmarks in English, Urdu, and Roman Urdu — never restricted to a predefined list.
   - Clean 5-tier location hierarchy: **Administrative Area** (`Karachi East`, etc.) → **Locality / Neighborhood** (`Gurumandir`) → **Specific Place / Landmark** (`Islamia College`) → **Street / House Details** → **Coordinates** (`lat`, `lng`).
   - Capture live GPS or click/drag a Leaflet pin with automatic reverse geocoding (`GET /api/incidents/reverse-geocode`).
   - Public location privacy masking (rounds coordinates on public endpoints).
   - Generates a unique Complaint ID (e.g., `PA-2026-1001`).

2. **Interactive Karachi Water Incident Map**
   - Built with **Leaflet + OpenStreetMap** centered on Karachi.
   - Color-coded markers for **New**, **In Progress**, and **Fixed** statuses.
   - Filter by category, status, urgency, and Karachi area.
   - Rich marker popups and detail drawer with uploaded photo, description, AI assessment, duplicate warnings, and explainable priority score.

3. **Water Tanker Requests & Queue Tracking**
   - Citizens request tankers by area, address, water volume (gallons), household count, and optional priority reason.
   - Generates a unique Request ID (e.g., `TK-2026-2001`).
   - Transparent queue ordering: `Dispatched / Approved → Priority-flagged essential need → FIFO timestamp`.
   - Public phone masking (`030****567`) while authorized admins see full contact info and update delivery status / assigned tanker code.

4. **Protected Admin Operations Console**
   - JWT authentication with PBKDF2-HMAC-SHA256 salted password hashing and role-based access control (`citizen` vs `admin`).
   - Verify citizen reports, change incident statuses (`new`, `in_progress`, `fixed`), add municipal notes, inspect uploaded photos & Gemini assessments, review duplicate warnings, manage tanker dispatches, and view audit logs.

5. **Analytics Dashboard (Live DB Metrics)**
   - Built with **Recharts**: reports by area, 7-day reported vs resolved trend, category breakdown, tanker demand by area, New vs In Progress vs Fixed counts, and average resolution time.
   - Computes metrics strictly from database records. Does **not** claim predictive flood forecasting without validated hydrological history.

---

## Google Gemini Integration

All Gemini API calls execute exclusively on the FastAPI backend via `google-genai` using `GEMINI_API_KEY` from environment variables (never exposed to the browser or git).

1. **Multimodal Water Problem Detection (Images & Video Frames)** (`POST /api/incidents/analyze-preview` & `POST /api/incidents`): Sends sanitized photo(s) and/or sampled representative video frames (via OpenCV) to Gemini with a strict Pydantic **structured JSON schema** (`GeminiIncidentAnalysisSchema`). Distinguishes `analysis_mode` (`image`, `video_frames`, `mixed`, `text_only`), `analysis_status` (`succeeded`, `partial`, `failed`), and `subcategory`. Honestly reports `frames_analyzed` and never claims an entire video stream was inspected when only sampled frames were processed.
2. **AI Urgency Assessment**: Returns `severity_category`, `urgency_score` (0–100), `confidence_estimate`, `urgency_reasoning`, and `recommended_action`, clearly distinguished from verified emergency dispatch directives.
3. **Multilingual Citizen Assistant** (`POST /api/assistant/chat`): Understands **English, Urdu (اردو), and Roman Urdu** (e.g., *"Yahan pani ki pipe leak ho rahi hai"*, *"North Nazimabad mein pani jama hai"*, *"PA-2026-1001 ka status kya hai?"*).
4. **Controlled Read-Only Tool Calling**: Connects the assistant to real backend database lookups (`lookup_complaint_by_id`, `lookup_tanker_request`, `search_area_incidents`, `get_tanker_queue_overview`). It cannot invent complaint records or modify statuses without authorization.
5. **AI Duplicate Detection**: Combines Haversine geographical proximity and normalized English/Roman Urdu token similarity, optionally enhanced by pairwise Gemini semantic comparison, with final duplicate flags gated by validated application logic.
6. **Intelligent Incident Summaries** (`GET /api/incidents/summary` & `GET /api/admin/ai-summary`): Generates concise operational briefings and hotspot recommendations strictly from actual database records.

> **Honest Fallback Mode:** If `GEMINI_API_KEY` is not set (or an upstream API call fails/times out), the app continues working cleanly using deterministic rule-based heuristics and **explicitly labels** responses as `Heuristic Fallback` in both the API and UI.

---

## Explainable Priority Engine

`Score = 0.40 × AI Urgency/Severity + 0.20 × Category Risk + 0.20 × Reported Impact + 0.15 × Nearby Cluster + 0.05 × Unresolved Age`

Every incident stores and renders its full weighted breakdown so judges and administrators can inspect why one report ranks above another.

---

## Technology Stack

| Layer | Technologies |
|-------|-------------|
| Backend | Python 3.11+, FastAPI, SQLAlchemy 2.0, Pydantic v2, JWT (PyJWT), Pillow, `google-genai` |
| Database | PostgreSQL + PostGIS (`postgis/postgis:16-3.4` in Docker) with zero-config SQLite fallback for local evaluation |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS v4, Leaflet + OpenStreetMap, Recharts, Lucide Icons |
| Infrastructure | Docker, Docker Compose, Nginx, `.env` configuration |

---

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full system diagram, security model, and PostGIS migration details.

```
Citizens / Judges ──► React + TypeScript + Leaflet + Recharts (Nginx / Vite)
                              │  HTTP / JSON / Multipart + JWT
                              ▼
                      FastAPI Backend (Rate Limiter, EXIF Stripper, RBAC)
                       ├──► Google Gemini API (Structured Multimodal + Multilingual)
                       ├──► Priority Engine & Geo/Text Duplicate Detector
                       ├──► Tanker Queue Calculator
                       └──► PostgreSQL + PostGIS (or SQLite local fallback)
```

---

## Installation & Quick Start

### Option 1: One-Command Local Run (Windows PowerShell)

```powershell
# Optional: create .env from .env.example and add GEMINI_API_KEY
Copy-Item .env.example .env

.\run_local.ps1
```

Open:
- **Application UI:** http://localhost:8000
- **Interactive API Docs (Swagger):** http://localhost:8000/docs

### Option 2: Manual Setup (Recommended with Python virtualenv)

```bash
# 1. Backend
cd backend
python -m venv .venv
.venv\Scripts\activate      # Windows (or: source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# 2. Frontend (separate terminal, dev mode with hot reload)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 (Vite proxies `/api` and `/uploads` to port 8000).

### Option 3: Docker Compose (PostgreSQL + PostGIS + Backend + Frontend)

```bash
cp .env.example .env
# Edit .env: set SECRET_KEY, POSTGRES_PASSWORD, and GEMINI_API_KEY
docker compose up --build
```

Open http://localhost:8080 (frontend) and http://localhost:8000/docs (backend).

---

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | SQLAlchemy DB URL (`postgresql+psycopg://...` or `sqlite:///...`) | `sqlite:///./paani_alert.db` |
| `GEMINI_API_KEY` | Official Google Gemini API key (backend only) | *(empty → honest fallback)* |
| `GEMINI_MODEL` | Primary Gemini model identifier (auto-falls back to `GEMINI_FALLBACK_MODEL` on 404/503/504) | `gemini-3.5-flash` |
| `SECRET_KEY` | JWT signing secret (use strong random string in prod) | dev default |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins | localhost dev URLs |
| `MAX_UPLOAD_MB` | Maximum photo upload size | `8` |
| `MAX_IMAGES_PER_REPORT` | Maximum images per report | `5` |
| `MAX_VIDEO_MB` | Maximum video upload size (MP4/MOV) | `35` |
| `MAX_VIDEO_DURATION_SECONDS` | Maximum video clip length | `90` |
| `VIDEO_FRAMES_TO_ANALYZE` | Representative video frames sent to Gemini | `4` |
| `GEOCODING_PROVIDER` | Configurable geocoding provider | `nominatim` |
| `GEOCODING_BASE_URL` | Geocoding service endpoint | `https://nominatim.openstreetmap.org` |
| `RATE_LIMIT_ENABLED` | Enable per-IP sliding window rate limiter | `true` |
| `SEED_DEMO_DATA` | Seed clearly-labeled Karachi demo records on empty DB | `true` |
| `PUBLIC_LOCATION_ROUND_DECIMALS` | Coordinate rounding for public privacy masking | `4` |

### Evaluation Demo Accounts

- **Admin:** `admin@paanialert.pk` / `AdminPaani2026!`
- **Citizen:** `citizen@paanialert.pk` / `CitizenPaani2026!`

*(Override via `DEMO_ADMIN_EMAIL`, `DEMO_ADMIN_PASSWORD`, etc. in `.env`.)*

---

## Testing

```bash
python -m pytest backend/tests/test_api.py -v
```

```bash
cd frontend
npm run build
```

---

## Demonstration Materials

- **3-Minute Live Demo Script & Checklist:** [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)
- **Devpost / MLH Submission Copy:** [docs/DEVPOST_SUBMISSION.md](docs/DEVPOST_SUBMISSION.md)
- **Architecture & PostGIS Notes:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

---

## Known Limitations & Honest Disclosures

- **Demo Data:** Seeded Karachi incidents, illustrative generated images, and tanker queue entries are clearly tagged `DEMO` for hackathon evaluation. This prototype is **not** currently connected to live Karachi Water & Sewerage Corporation (KW&SC) dispatch systems.
- **No Predictive Flood Forecasting:** Analytics summarize actual database records only; no rainfall/flood prediction model is claimed without historical hydrological datasets and formal evaluation.
- **Fallback AI Mode:** When `GEMINI_API_KEY` is omitted, text-based heuristics run instead of multimodal pixel inspection and are transparently labeled `Heuristic Fallback` in the UI.
- **Single-Instance Rate Limiting:** The in-memory sliding-window rate limiter works cleanly for single-instance demos; multi-replica production deployments should swap in Redis.
- **Visual Assessment Limits:** Even with live Gemini enabled, AI urgency scores are triage estimates and cannot confirm underground pipe defects, water contamination, or exact water depth.
