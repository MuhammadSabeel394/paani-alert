# PAANI ALERT — Architecture & Technical Design

## System Overview

```mermaid
flowchart LR
    C["Citizens & Judges\n(Desktop / Mobile)"] --> FE["React 18 + TypeScript\nTailwind CSS · Leaflet · Recharts"]
    A["Administrators\n(JWT RBAC)"] --> FE
    FE -->|"REST / Multipart + Bearer JWT"| BE["FastAPI Backend\nRate Limiting · Validation · EXIF Strip"]
    BE --> GEM["Google Gemini API\n(google-genai SDK)\nStructured JSON + Multilingual"]
    BE --> ENG["Domain Engines\nPriority Score · Geo/Text Duplicates\nTanker Queue Order"]
    BE --> DB[("PostgreSQL + PostGIS\n(Docker) / SQLite (Local Dev)")]
    BE --> FS[("Sanitized Uploads\n(UUID Filenames, EXIF Removed)")]
```

## Database Schema Highlights

- **`users`**: Email, salted PBKDF2-HMAC-SHA256 `password_hash`, `role` (`citizen` | `admin`), active flag.
- **`incidents`**: Unique `complaint_id`, category, status (`new` | `in_progress` | `fixed`), Karachi area, lat/lng (+ PostGIS `geom geography(POINT, 4326)` with GiST index on PostgreSQL+PostGIS), privacy mask toggle, sanitized `photo_filename`, `priority_score`, JSON `priority_breakdown`, duplicate warning metadata, verification fields, `is_demo_data` marker.
- **`ai_analyses`**: One-to-one with `incidents`. Tracks `ai_source` (`gemini` | `fallback_heuristic`), `model_name`, `water_problem_detected`, `detected_category`, `severity_category`, `urgency_score`, `confidence_estimate`, `visible_observations`, `safety_concerns`, `explanation`, `urgency_reasoning`, `recommended_action`, `limitations_note`, and raw structured JSON.
- **`tanker_requests`**: Unique `request_id`, requester info (phone masked on public endpoints), area, location, `quantity_gallons`, `household_count`, `priority_flag`, `status`, assigned tanker code, timestamps.
- **`audit_logs`**: Immutable log of creation, verification, status transitions, and admin updates with actor email and timestamp.

## Security & Privacy Controls

- **Backend-Only AI Credentials:** `GEMINI_API_KEY` is read strictly by FastAPI via environment variables.
- **Upload Hardening:** Checks MIME type, enforces 8 MB limit, validates magic bytes/decodability via Pillow, re-encodes to strip EXIF/GPS metadata, and saves under UUID filenames.
- **Authentication & RBAC:** PBKDF2-HMAC-SHA256 (310,000 iterations, random 16-byte salt, constant-time comparison) + signed HS256 JWT tokens; `/api/admin/*` strictly enforces `role == "admin"`.
- **Privacy Masking:** Public incident responses round coordinates (`PUBLIC_LOCATION_ROUND_DECIMALS=4`); public tanker queue masks phone numbers (`030****567`).
- **Rate Limiting:** Sliding-window per-IP rate limiting on auth, AI preview, incident submission, tanker booking, and assistant endpoints.
- **Safe AI Tooling:** The assistant executes read-only lookups only and cannot mutate records or invent non-existent IDs.

## PostgreSQL + PostGIS Production Path

When deployed via `docker compose up --build`, the backend connects to `postgis/postgis:16-3.4`. On startup (`app/db/database.py`), `init_db()` automatically executes:
- `CREATE EXTENSION IF NOT EXISTS postgis;`
- Adds `geom geography(POINT, 4326)` to `incidents`
- Creates a GiST spatial index (`idx_incidents_geom`) for fast spatial radius queries.

For zero-configuration local evaluation without Postgres credentials, `DATABASE_URL` defaults to SQLite while Haversine great-circle math provides identical distance accuracy for duplicate detection and clustering.
