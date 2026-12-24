# PAANI ALERT — Devpost / MLH Submission Kit

## Project Title
**PAANI ALERT — AI-Powered Karachi Water Intelligence**

## Tagline
Every Drop Matters. Every Report Counts.

## Concise Project Description (Short Pitch)
PAANI ALERT is an AI-powered civic technology platform for Karachi that lets citizens report water leaks, broken pipelines, and flooded streets with photos and GPS/map pins, visualize incidents on an interactive Leaflet map, request water tankers with transparent live queue tracking, and interact in English, Urdu, or Roman Urdu through a grounded Google Gemini assistant.

## Official Challenge Track
- **Primary:** Paani Alert – Water & Rain (CodeStorm Karachi – Hack Day 2026)
- **Secondary:** Best Use of the Google Gemini API

## Problem & Solution
- **Problem:** Across Karachi, burst water lines, rain-induced street flooding, and chronic tanker shortages affect millions daily. Reports are fragmented across phone calls and social posts with no visual triage, no duplicate consolidation, no multilingual assistant, and opaque tanker queues.
- **Solution:** PAANI ALERT provides a unified civic web app built on FastAPI, SQLAlchemy/PostgreSQL+PostGIS, React/TypeScript, Leaflet, and Recharts. Every uploaded photo is sanitized and analyzed by Google Gemini using structured JSON outputs to identify the water issue, assess urgency and safety risks, flag limitations honestly, and feed an explainable priority scoring engine. Citizens also get transparent tanker queue positions and a multilingual Urdu/Roman Urdu/English assistant backed by controlled read-only database tools.

## Key Features
- Multimodal photo & GPS/map water incident reporting with unique Complaint IDs (`PA-YYYY-XXXX`)
- Automatic EXIF/GPS metadata stripping & public coordinate privacy masking
- Interactive Karachi Leaflet + OpenStreetMap map with `New`, `In Progress`, and `Fixed` markers + multi-criteria filtering
- Water tanker request workflow (`TK-YYYY-XXXX`), priority flagging, phone masking, and live queue calculation
- Official `google-genai` Gemini integration (structured vision triage, urgency scoring, multilingual assistant with read-only DB tool tracing, duplicate comparison, and DB-grounded executive summaries)
- Honest `Heuristic Fallback` mode when no `GEMINI_API_KEY` is present so AI outages never break the app
- Explainable weighted Priority Score breakdown (`40% AI + 20% Category + 20% Impact + 15% Cluster + 5% Age`)
- JWT + PBKDF2-HMAC-SHA256 protected Admin Operations Console with verification, status updates, municipal notes, tanker dispatch, and audit logs
- Real-time Recharts Analytics Dashboard sourced exclusively from database records

## How Google Gemini Drives Core Functionality
Rather than a decorative chatbot, Google Gemini is integrated directly into the backend triage pipeline:
1. **Multimodal Inspection:** Evaluates uploaded incident images and text descriptions into a Pydantic-enforced JSON schema.
2. **Urgency & Safety Assessment:** Produces urgency score, confidence estimate, visible evidence, safety hazards, and limitations.
3. **Multilingual Citizen Support:** Understands English, Urdu script, and Roman Urdu while invoking controlled read-only database tools to answer status and queue queries accurately.
4. **Duplicate Detection Support:** Assists geographical + token similarity matching to surface likely duplicate reports for admin review.
5. **Operational Briefings:** Summarizes actual database records into area hotspots and actionable recommendations.

## Honest Scope & Disclosures
- Seeded evaluation records and illustrative sample images are explicitly labeled `DEMO`.
- PAANI ALERT is a hackathon prototype and does not claim official integration or partnership with KW&SC or any municipal authority.
- Analytics reflect actual recorded database entries; no predictive flood forecasting is claimed without validated historical datasets.
