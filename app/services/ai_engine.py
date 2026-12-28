"""Hybrid AI disaster triage orchestrator: Cloud Gemini (google-genai) + Local Ollama + Offline NLP."""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Literal

import ollama
import requests
from django.core.cache import cache
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from .triage_rules import get_contacts_for_coords, offline_copilot_reply, offline_triage

load_dotenv()

GEMINI_MODELS = ("gemini-3.8-flash", "gemini-3.5-flash-lite")


class ResourceItem(BaseModel):
    item: str = Field(description="Equipment, responder unit, or relief supply name")
    quantity: str = Field(description="Recommended units or count")
    priority: Literal["Critical", "High", "Medium"] = Field(description="Dispatch urgency")


class TriageSchema(BaseModel):
    disaster_type: Literal[
        "Flood",
        "Earthquake",
        "Fire",
        "Cyclone",
        "Landslide",
        "Medical Emergency",
        "Chemical / Hazmat",
        "Infrastructure Collapse",
        "Thunderstorm / Lightning",
        "Heatwave / Drought",
        "Other",
    ]
    severity: Literal["Critical", "High", "Medium", "Low"]
    risk_score: int = Field(ge=0, le=100, description="Composite emergency risk index 0-100")
    confidence: float = Field(ge=0.0, le=1.0, description="Classification confidence 0.0-1.0")
    evacuation_posture: str = Field(description="Short directive e.g. Move Immediately to High Ground")
    summary: str = Field(description="Concise 1-2 sentence operational situation brief")
    immediate_actions: list[str] = Field(min_length=2, max_length=6)
    critical_warnings: list[str] = Field(min_length=1, max_length=4)
    resources_needed: list[ResourceItem] = Field(min_length=2, max_length=6)
    first_aid_steps: list[str] = Field(min_length=1, max_length=4)


def _get_gemini_api_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or "").strip()


def _get_ollama_host() -> str:
    return (os.getenv("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")


def probe_ollama_models() -> list[str]:
    """Quick 1.5s health probe so offline Ollama never stalls requests."""
    try:
        resp = requests.get(f"{_get_ollama_host()}/api/tags", timeout=1.5)
        resp.raise_for_status()
        return [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
    except Exception:
        return []


def check_ai_health() -> dict[str, Any]:
    """Return cached live availability of Cloud Gemini, Local Ollama, and Offline Triage Engine."""
    cached = cache.get("ai:health")
    if cached is not None:
        return cached

    ollama_models = probe_ollama_models()
    health = {
        "gemini_configured": bool(_get_gemini_api_key()),
        "gemini_primary_model": GEMINI_MODELS[0],
        "ollama_online": bool(ollama_models),
        "ollama_models": ollama_models,
        "offline_engine": True,
    }
    cache.set("ai:health", health, 20)
    return health


def _build_triage_prompt(
    description: str,
    lat: float | None,
    lon: float | None,
    location_name: str,
    people_affected: int,
    injuries_reported: bool,
    trapped_reported: bool,
    weather_snapshot: dict[str, Any] | None,
    has_image: bool,
) -> str:
    weather_str = "Unavailable"
    if weather_snapshot and weather_snapshot.get("available"):
        weather_str = (
            f"{weather_snapshot.get('condition')}, {weather_snapshot.get('temperature_c')}°C, "
            f"wind {weather_snapshot.get('wind_kmh')} km/h (gusts {weather_snapshot.get('wind_gusts_kmh')} km/h), "
            f"precip {weather_snapshot.get('precipitation_mm')} mm/h ({weather_snapshot.get('risk_level')})"
        )

    loc_str = location_name or (f"{lat}, {lon}" if lat is not None and lon is not None else "Unknown coordinates")

    return (
        "Analyze the following emergency incident report and produce an actionable, life-safety triage brief.\n"
        "Be decisive, concise, and practical for civilians and first responders on the ground.\n"
        "If an image is attached, inspect visual damage, water depth, smoke/flames, or structural hazards directly.\n\n"
        f"Location: {loc_str} (lat={lat}, lon={lon})\n"
        f"Live Weather at Coordinates: {weather_str}\n"
        f"Estimated People Affected: {people_affected}\n"
        f"Injuries Reported: {injuries_reported}\n"
        f"People Trapped: {trapped_reported}\n"
        f"Image Attached: {has_image}\n"
        f"Incident Description: {description or 'See attached scene image.'}\n"
    )


def _run_gemini_triage(
    prompt: str,
    image_bytes: bytes | None,
    image_mime: str | None,
) -> tuple[dict[str, Any], str]:
    api_key = _get_gemini_api_key()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not configured")

    client = genai.Client(api_key=api_key)
    contents: list[Any] = [prompt]
    if image_bytes:
        contents.append(
            types.Part.from_bytes(
                data=image_bytes,
                mime_type=image_mime or "image/jpeg",
            )
        )

    last_exc: Exception | None = None
    for model_name in GEMINI_MODELS:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=(
                        "You are an Incident Commander & Emergency Triage AI. "
                        "Prioritize immediate human survival, realistic resource dispatch, and accurate severity grading."
                    ),
                    response_mime_type="application/json",
                    response_json_schema=TriageSchema.model_json_schema(),
                ),
            )
            parsed = TriageSchema.model_validate_json(response.text)
            return parsed.model_dump(), f"Gemini ({model_name})"
        except Exception as exc:
            last_exc = exc
            continue

    raise RuntimeError(f"Gemini triage failed: {last_exc}")


def _extract_json_block(text: str) -> dict[str, Any] | None:
    cleaned = re.sub(r"```(?:json)?|```", "", text or "").strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError:
            return None
    return None


def _run_ollama_triage(
    prompt: str,
    image_bytes: bytes | None,
    available_models: list[str],
) -> tuple[dict[str, Any], str]:
    if not available_models:
        raise RuntimeError("Ollama server offline or no models installed")

    preferred_vision = os.getenv("OLLAMA_VISION_MODEL", "llava")
    preferred_text = os.getenv("OLLAMA_TEXT_MODEL", "llama3")

    if image_bytes:
        vision_match = next((m for m in available_models if "llava" in m.lower() or "vision" in m.lower()), None)
        model_name = vision_match or preferred_vision
        message: dict[str, Any] = {
            "role": "user",
            "content": prompt + "\nReturn valid JSON matching keys: disaster_type, severity, risk_score, confidence, evacuation_posture, summary, immediate_actions, critical_warnings, resources_needed, first_aid_steps.",
            "images": [image_bytes],
        }
    else:
        text_match = next((m for m in available_models if preferred_text in m.lower()), available_models[0])
        model_name = text_match
        message = {
            "role": "user",
            "content": prompt + "\nReturn valid JSON matching keys: disaster_type, severity, risk_score, confidence, evacuation_posture, summary, immediate_actions, critical_warnings, resources_needed, first_aid_steps.",
        }

    client = ollama.Client(host=_get_ollama_host())
    response = client.chat(model=model_name, messages=[message], format="json")
    raw_content = response["message"]["content"]
    raw_json = _extract_json_block(raw_content)
    if not raw_json:
        raise RuntimeError("Ollama returned non-JSON response")

    parsed = TriageSchema.model_validate(raw_json)
    return parsed.model_dump(), f"Ollama ({model_name})"


def _apply_safety_guardrails(
    data: dict[str, Any],
    lat: float | None,
    lon: float | None,
    injuries_reported: bool,
    trapped_reported: bool,
) -> dict[str, Any]:
    """Ensure life-safety minimums and attach localized emergency contacts."""
    risk = int(data.get("risk_score", 50))
    severity = data.get("severity", "Medium")

    if trapped_reported and severity not in ("Critical",):
        severity = "Critical"
        risk = max(risk, 86)
    elif injuries_reported and severity == "Low":
        severity = "High"
        risk = max(risk, 68)

    data["severity"] = severity
    data["risk_score"] = max(0, min(100, risk))
    data["confidence"] = round(max(0.0, min(1.0, float(data.get("confidence", 0.8)))), 2)
    data["emergency_contacts"] = get_contacts_for_coords(lat, lon)
    return data


def analyze_incident(
    description: str,
    lat: float | None = None,
    lon: float | None = None,
    location_name: str = "",
    people_affected: int = 1,
    injuries_reported: bool = False,
    trapped_reported: bool = False,
    weather_snapshot: dict[str, Any] | None = None,
    image_bytes: bytes | None = None,
    image_mime: str | None = None,
    engine_mode: str = "auto",
) -> dict[str, Any]:
    """Execute hybrid triage across Cloud Gemini, Local Ollama, and Offline Triage Engine."""
    t0 = time.perf_counter()
    mode = (engine_mode or "auto").lower()
    prompt = _build_triage_prompt(
        description=description,
        lat=lat,
        lon=lon,
        location_name=location_name,
        people_affected=people_affected,
        injuries_reported=injuries_reported,
        trapped_reported=trapped_reported,
        weather_snapshot=weather_snapshot,
        has_image=bool(image_bytes),
    )

    result: dict[str, Any] | None = None
    provider = "Offline Triage Engine"
    fallback_notes: list[str] = []

    if mode in ("auto", "gemini"):
        if _get_gemini_api_key():
            try:
                result, provider = _run_gemini_triage(prompt, image_bytes, image_mime)
            except Exception as exc:
                fallback_notes.append(f"Cloud Gemini skipped: {exc}")
        else:
            fallback_notes.append("Cloud Gemini key not set")

    if result is None and mode in ("auto", "ollama"):
        models = probe_ollama_models()
        if models:
            try:
                result, provider = _run_ollama_triage(prompt, image_bytes, models)
            except Exception as exc:
                fallback_notes.append(f"Local Ollama skipped: {exc}")
        else:
            fallback_notes.append("Local Ollama not running")

    if result is None:
        result = offline_triage(
            description=description,
            lat=lat,
            lon=lon,
            people_affected=people_affected,
            injuries_reported=injuries_reported,
            trapped_reported=trapped_reported,
            weather_snapshot=weather_snapshot,
        )
        provider = "Offline Triage Engine"

    result = _apply_safety_guardrails(result, lat, lon, injuries_reported, trapped_reported)
    result["ai_provider"] = provider
    result["fallback_notes"] = fallback_notes
    result["latency_ms"] = int((time.perf_counter() - t0) * 1000)
    return result


def generate_copilot_reply(
    report: Any,
    question: str,
    history_messages: list[dict[str, str]] | None = None,
) -> tuple[str, str]:
    """Answer real-time follow-up survival/response questions grounded in the incident context."""
    context_block = (
        f"Active Incident #{report.id}: {report.disaster_type} | Severity: {report.severity} "
        f"(Risk {report.risk_score}/100)\n"
        f"Posture: {report.evacuation_posture}\n"
        f"Location: {report.location_name or f'{report.latitude}, {report.longitude}'}\n"
        f"Description: {report.description}\n"
        f"People Affected: {report.people_affected} | Injuries: {report.injuries_reported} | Trapped: {report.trapped_reported}\n"
    )
    history_txt = ""
    if history_messages:
        recent = history_messages[-6:]
        history_txt = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in recent)

    prompt = (
        f"{context_block}\n"
        f"Conversation history:\n{history_txt}\n\n"
        f"User question: {question}\n"
        "Provide clear, bulleted, calm, life-saving guidance tailored directly to this incident. "
        "Keep it under 180 words and prioritize safety over everything else."
    )

    api_key = _get_gemini_api_key()
    if api_key:
        try:
            client = genai.Client(api_key=api_key)
            resp = client.models.generate_content(
                model=GEMINI_MODELS[0],
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction="You are a real-time Emergency Survival & Dispatch Copilot."
                ),
            )
            if resp.text and resp.text.strip():
                return resp.text.strip(), f"Gemini ({GEMINI_MODELS[0]})"
        except Exception:
            pass

    models = probe_ollama_models()
    if models:
        try:
            client = ollama.Client(host=_get_ollama_host())
            resp = client.chat(
                model=models[0],
                messages=[{"role": "user", "content": prompt}],
            )
            txt = (resp.get("message", {}).get("content") or "").strip()
            if txt:
                return txt, f"Ollama ({models[0]})"
        except Exception:
            pass

    return offline_copilot_reply(report, question), "Offline Triage Engine"
