# 🚨 Disaster.AI EOC — Real-Time AI Emergency Operations Platform

An end-to-end **Emergency Operations Center (EOC)** and **Hybrid Multimodal AI Disaster Triage System** built with Django, `google-genai` (Gemini 3.8 Flash), local Ollama (`llava` / `llama3`), Leaflet geospatial intelligence, and live public hazard APIs (Open-Meteo, OpenStreetMap Overpass & Nominatim, USGS Earthquakes, and NASA EONET).

---

## 🌟 What Makes This Real-Time & Productive

1. **Resilient 3-Tier Hybrid AI Triage Engine (`app/services/ai_engine.py`)**
   - **Cloud Tier (`google-genai` SDK)**: Uses `gemini-3.8-flash` (fallback `gemini-3.5-flash-lite`) with **strict Pydantic JSON Schema outputs** (`TriageSchema`) and **multimodal scene image inspection** (`types.Part.from_bytes`) — eliminating brittle regex parsing and `Unknown` fallbacks.
   - **Local Edge Tier (Ollama)**: Fast 1.5s health probe routes image reports to `llava` (vision) and text reports to `llama3` without blocking when Ollama is offline.
   - **Zero-Connectivity Offline Triage Engine (`app/services/triage_rules.py`)**: Deterministic NLP hazard classifier, composite risk scorer (0–100), life-safety guardrail escalation (auto-escalates trapped/injured cases), and region-aware helplines (`112/108/101/100` in India, `911/999` globally).

2. **Hyperlocal Live Geospatial & Environmental Telemetry (`app/services/geospatial.py`)**
   - **Live Weather Risk (Open-Meteo)**: Real-time temperature, wind gusts, precipitation rate, and automated weather hazard warnings at incident coordinates.
   - **Nearest Rescue Infrastructure (OSM Overpass + Haversine Routing)**: Finds closest hospitals, clinics, fire stations, police stations, and relief shelters with distance (`km`), compass bearing, and one-click turn-by-turn directions.
   - **Click-to-Pin & Address Geocoding (Nominatim)**: Works reliably even if browser GPS permission is denied.

3. **Live Global & Local Hazard Radar (`/radar/`)**
   - Aggregates **USGS Live M2.5+ Earthquakes (24h)** and **NASA EONET Open Natural Events** alongside a local city hazard scanner, with one-click **"AI Triage →"** prefill into Command Intake.

4. **Real-Time Operations Dashboard (`/dashboard/`) & Archive (`/history/`)**
   - **Real Database Aggregations**: Live Chart.js velocity trends (`total` vs `Critical/High`), severity split, and top hazard categories (zero hardcoded mock arrays).
   - **Responder Dispatch Workflow**: Inline status progression (`Reported` → `Verified` → `Dispatched` → `Resolved`) and persisted responder notes.
   - **GIS & BI Exports**: Filtered **CSV** (`/api/export/csv/`) and **GeoJSON** (`FeatureCollection` at `/api/export/geojson/`).

5. **Survivor Productivity Tools**
   - **Universal Offline SOS Mode**: One-click modal on every page with live GPS copy, SMS/WhatsApp prefilled SOS broadcast, tap-to-call numbers, and offline CPR/bleeding/quake/flood flashcards.
   - **Hands-Free Voice Input & Read-Aloud TTS**: Multilingual Web Speech dictation + browser text-to-speech playback of action checklists.
   - **Persisted Follow-Up Survival Copilot (`/api/incidents/<id>/chat/`)**: Context-locked Q&A grounded in the active incident's hazard, severity, and coordinates.
   - **Executive Print / PDF Brief**: Dedicated `@media print` stylesheet on Command Brief pages.

---

## 🏗 System Architecture

```mermaid
flowchart LR
    U["Citizen / Operator UI (Intake, Dashboard, Radar, Archive)"] --> API["Django REST & Page Layer (views.py / api_views.py)"]
    API --> GEO["Geospatial Telemetry (Open-Meteo, Overpass, Nominatim, USGS, NASA EONET)"]
    API --> AI["Hybrid AI Orchestrator (ai_engine.py)"]
    AI -->|Primary Cloud| GEM["Google GenAI SDK (gemini-3.8-flash + Pydantic JSON)"]
    AI -->|Local Edge| OLL["Ollama (llava Vision / llama3 Text)"]
    AI -->|Offline Fallback| RULE["Deterministic Triage Rules (triage_rules.py)"]
    API --> DB[("SQLite / Django ORM + LocMemCache")]
```

---

## 📡 Core REST API Endpoints

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/api/health/` | `GET` | Live Cloud Gemini, Local Ollama & Offline Engine availability + active counts |
| `/api/telemetry/?lat=&lon=` | `GET` | Weather, reverse geocode, nearest hospitals/fire/shelters & nearby USGS quakes |
| `/api/geocode/?q=` | `GET` | Forward address/city search |
| `/api/radar/` | `GET` | Live USGS M2.5+ earthquakes & NASA EONET natural hazards |
| `/api/analyze/` | `POST` | Multimodal emergency triage + DB persistence |
| `/api/incidents/` | `GET` | Searchable, filterable incident feed |
| `/api/incidents/<id>/status/` | `PATCH` | Update workflow status (`reported`/`verified`/`dispatched`/`resolved`) & notes |
| `/api/incidents/<id>/chat/` | `POST` | Context-grounded Survival Copilot follow-up Q&A |
| `/api/incidents/retriage-unknown/` | `POST` | Upgrade legacy `Unknown` DB rows using deterministic NLP triage |
| `/api/dashboard-stats/` | `GET` | Real-time KPIs, daily trends, severity counts & Geo markers |
| `/api/export/csv/` | `GET` | Export filtered incidents as CSV |
| `/api/export/geojson/` | `GET` | Export geolocated incidents as RFC-7946 GeoJSON |

---

## 🚀 Setup & Running Locally

```powershell
# 1. Activate virtual environment
.\venv\Scripts\Activate.ps1

# 2. Configure environment variables
Copy-Item .env.example .env
# Add your GEMINI_API_KEY in .env (optional — offline engine & Ollama work without it)

# 3. Apply database migrations
python manage.py migrate

# 4. (Optional) Upgrade any legacy 'Unknown' records
python manage.py retriage_unknown

# 5. Run automated tests
python manage.py test

# 6. Start the server
python manage.py runserver
```

---

## 💼 Resume & Portfolio Value

See [RESUME_AND_INTERVIEW_GUIDE.md](docs/RESUME_AND_INTERVIEW_GUIDE.md) for high-impact resume bullet points, technical interview talking points, and system design highlights.
