# 💼 Resume & Technical Interview Guide — Disaster.AI EOC

Use these verified engineering facts and architectural highlights from this codebase on your resume, GitHub portfolio, and technical interviews.

---

## 🏆 High-Impact Resume Bullet Points

Pick 3–4 tailored to the role you are applying for:

- **Full-Stack / AI Engineer**:
  > Architected **Disaster.AI EOC**, a fault-tolerant emergency response platform using **Django**, **Google GenAI SDK (`gemini-3.8-flash`)**, and **Ollama (`llava`/`llama3`)**, featuring **Pydantic-enforced structured JSON outputs**, multimodal damage photo analysis, and a deterministic **zero-connectivity offline triage fallback** ensuring 100% uptime in degraded networks.
- **Backend / Systems Engineer**:
  > Built a real-time geospatial telemetry pipeline integrating **Open-Meteo**, **OpenStreetMap Overpass**, **Nominatim**, **USGS Seismic GeoJSON**, and **NASA EONET** with `LocMemCache` TTL caching, Haversine nearest-facility routing, **CSV/GeoJSON GIS exports**, and an automated Django unit/integration test suite.
- **Frontend / Product Engineer**:
  > Designed a dark-mode **Mission Control UI** with **Leaflet.js**, **Chart.js**, asynchronous multi-stage triage progress feedback, XSS-safe DOM rendering, multilingual Web Speech dictation, text-to-speech readout, and an offline-ready **SOS Dispatch Modal** with GPS SMS/WhatsApp sharing.

---

## 🧠 Key Engineering Decisions (Great for Interviews!)

1. **Why replace regex text parsing with Pydantic JSON Schema (`response_json_schema`)?**
   - Legacy string parsing produced frequent `Unknown` classifications when LLM formatting drifted. Enforcing `TriageSchema` via `google-genai` guarantees machine-validated fields (`disaster_type`, `severity`, `risk_score`, `resources_needed`).
2. **How did you solve the "Offline / Low-Connectivity Disaster" USP?**
   - Added a 1.5s fast-fail Ollama probe (preventing 30s socket hangs) and a deterministic `offline_triage()` NLP + domain playbook engine with life-safety guardrails (auto-escalating trapped/injured incidents to `Critical`/`High`).
3. **What security & concurrency bugs did you fix?**
   - Eliminated `{{ result|safe }}` XSS exposure by moving to structured JSON + Django `json_script` + client-side HTML escaping (`EOC.escapeHtml`), and replaced the shared `"temp.jpg"` file race condition with in-memory `Part.from_bytes` + Django `ImageField` storage.
4. **How do you make the platform actually productive in real emergencies?**
   - Beyond passive classification, every incident automatically resolves nearby **hospitals, fire stations, and shelters** with Haversine distance + turn-by-turn routing links, tracks responder workflow (`Reported` → `Verified` → `Dispatched` → `Resolved`), and provides a context-locked **Survival Copilot** chat.

---

## 💡 Future Extension Ideas (If Taking Further to Enterprise Scale)

- **WebSockets (Django Channels + Redis)**: Push live incident alerts to all connected dispatchers without 15s polling.
- **PostgreSQL + PostGIS**: Enable spatial radius queries (`ST_DWithin`) and clustering for 100k+ historical incidents.
- **Twilio / WhatsApp Cloud API Webhook**: Allow field citizens to text emergencies over SMS/WhatsApp directly into the triage queue.
- **Role-Based Auth**: Separate Citizen Intake vs Verified First-Responder Dispatch consoles.
