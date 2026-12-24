# PAANI ALERT — 3-Minute Live Demonstration Script

**Goal:** Show every official Paani Alert requirement plus meaningful Google Gemini intelligence cleanly in under 3 minutes.

> **Before starting:**
> - Run `.\run_local.ps1` (or `docker compose up --build`).
> - If presenting live Gemini, confirm the top bar badge reads **Gemini Live** (meaning `GEMINI_API_KEY` is loaded in the backend). If not set, explain honestly that the app gracefully uses **Heuristic Fallback**.
> - Have 1 sample Karachi waterlogging or pipe-leak image ready on your desktop.

---

## Timeline

### 0:00 – 0:20 | Open PAANI ALERT Dashboard
- Open `http://localhost:8000`.
- Highlight the civic blue-and-white design, real database KPIs, the **Intelligent Incident Briefing** generated from live DB records, and the clear **DEMO** evaluation notice.

### 0:20 – 1:05 | Photo Upload + Gemini Multimodal Analysis + Submit
1. Click **Report Issue**.
2. Upload your waterlogging/pipe-leak photo (point out automatic EXIF/GPS stripping).
3. Enter a realistic headline & Roman Urdu or English description, e.g.:
   - Headline: *Flooded intersection near Hyderi Market*
   - Description: *North Nazimabad mein pani jama hai, motorcycles struggling to cross.*
4. Click **Use My GPS** (or tap/drag the Karachi Leaflet map pin).
5. Click **Analyze Photo with Gemini AI**.
6. Walk judges through the structured JSON result: detected category, severity & urgency score, safety concerns, confidence estimate, and AI limitations note. Notice any **Nearby Similar Reports** duplicate warning!
7. Click **Submit Official Report** → show the generated **Complaint ID** and **Explainable Priority Breakdown**.

### 1:05 – 1:30 | Interactive Karachi Incident Map
1. Click **View on Karachi Map**.
2. Show New (red), In Progress (amber), and Fixed (green) markers.
3. Demonstrate filtering by category, status, and urgency.
4. Click a marker to open the popup and detail drawer showing photo, description, AI assessment, privacy-masked location, and priority score.

### 1:30 – 2:00 | Protected Admin Verification & Status Update
1. Click **Admin Panel** → show RBAC protection → click **Sign in** → click **Fill Admin** → **Sign In**.
2. Locate the newly submitted complaint (or `PA-2026-1003` with its duplicate warning).
3. Inspect the photo, Gemini analysis, and duplicate alert.
4. Click **Verify Report**, switch status to **In Progress**, add a note (*"Inspection crew assigned"*), and click **Save Note**.
5. Point out the **Audit Logs** tab recording who changed what and when.

### 2:00 – 2:25 | Water Tanker Request & Live Queue
1. Click **Request Tanker**.
2. Choose area (e.g., *Orangi Town*), location, and *2,000 gallons* → submit.
3. Highlight the unique **Request ID (`TK-2026-XXXX`)**, live **Queue Position**, estimated wait, and masked phone privacy.
4. Click **Track Live Queue** to show it inside the ordered queue table.

### 2:25 – 2:50 | Multilingual Gemini Assistant (Urdu / Roman Urdu / English)
1. Click **AI Assistant**.
2. Click or type:
   - `"PA-2026-1001 ka status kya hai?"` → shows tool trace `lookup_complaint_by_id` returning live DB status in Roman Urdu.
   - `"North Nazimabad mein pani jama hai."` → drafts a structured report and searches real active area complaints.
   - `"Check status of PA-2099-9999"` → proves the assistant **never invents** fake complaint records.

### 2:50 – 3:00 | Analytics Wrap-Up
- Quickly click **Analytics** to show Recharts visualizations computed live from the database (areas, 7-day trend, categories, tanker demand, avg resolution time).
- Close with tagline: *"PAANI ALERT — Every Drop Matters. Every Report Counts."*

---

## Live Demonstration Checklist

- [ ] Backend responds cleanly at `/api/health`
- [ ] Frontend loads with zero console errors
- [ ] Photo upload + EXIF sanitization works
- [ ] Gemini structured analysis (or labeled fallback) returns category, urgency, safety concerns
- [ ] Complaint submission generates unique `PA-YYYY-XXXX` ID
- [ ] New complaint appears on the Leaflet/OpenStreetMap Karachi map
- [ ] Filters (`category`, `status`, `urgency`, `area`) update markers dynamically
- [ ] Unauthenticated / citizen access to `/admin` is blocked (401/403)
- [ ] Admin can verify report, change status, add notes, and assign a tanker code
- [ ] Tanker request generates `TK-YYYY-XXXX` and calculates exact queue position
- [ ] Multilingual assistant answers English, Urdu, and Roman Urdu using real read-only tools
- [ ] Analytics charts load from live DB records
