"""REST API endpoints for real-time disaster triage, geospatial telemetry, radar, and exports."""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import timedelta
from io import StringIO
from typing import Any

import requests
from django.core.cache import cache
from django.db.models import Avg, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .models import DisasterReport, IncidentChatMessage
from .services.ai_engine import analyze_incident, check_ai_health, generate_copilot_reply
from .services.geospatial import (
    fetch_nasa_eonet_events,
    fetch_nearby_facilities,
    fetch_usgs_earthquakes,
    fetch_weather_telemetry,
    forward_geocode,
    reverse_geocode,
)
from .services.triage_rules import offline_triage

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024


def _parse_float(value: Any) -> float | None:
    if value in (None, "", "null", "undefined"):
        return None
    try:
        num = float(value)
        if not (-180.0 <= num <= 180.0):
            return None
        return num
    except (TypeError, ValueError):
        return None


def _parse_int(value: Any, default: int = 1, minimum: int = 1, maximum: int = 100000) -> int:
    try:
        val = int(value)
        return max(minimum, min(maximum, val))
    except (TypeError, ValueError):
        return default


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def _extract_payload(request) -> dict[str, Any]:
    content_type = (request.content_type or "").lower()
    if "application/json" in content_type:
        try:
            data = json.loads(request.body.decode("utf-8") or "{}")
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return request.POST.dict()


def _filtered_reports(request):
    qs = DisasterReport.objects.all()
    q = (request.GET.get("q") or "").strip()
    severity = (request.GET.get("severity") or "").strip()
    status = (request.GET.get("status") or "").strip()
    disaster_type = (request.GET.get("disaster_type") or "").strip()
    days_raw = request.GET.get("days")

    if q:
        qs = qs.filter(
            Q(disaster_type__icontains=q)
            | Q(description__icontains=q)
            | Q(location_name__icontains=q)
            | Q(ai_summary__icontains=q)
            | Q(responder_notes__icontains=q)
        )
    if severity and severity.lower() != "all":
        qs = qs.filter(severity__iexact=severity)
    if status and status.lower() != "all":
        qs = qs.filter(status__iexact=status)
    if disaster_type and disaster_type.lower() != "all":
        qs = qs.filter(disaster_type__iexact=disaster_type)
    if days_raw and str(days_raw).isdigit():
        days = int(days_raw)
        if days > 0:
            cutoff = timezone.now() - timedelta(days=days)
            qs = qs.filter(created_at__gte=cutoff)

    sort = (request.GET.get("sort") or "newest").lower()
    if sort == "risk":
        qs = qs.order_by("-risk_score", "-created_at")
    elif sort == "oldest":
        qs = qs.order_by("created_at", "id")
    else:
        qs = qs.order_by("-created_at", "-id")
    return qs


@require_GET
def api_health(request):
    health = check_ai_health()
    return JsonResponse(
        {
            "ok": True,
            "server_time": timezone.now().isoformat(),
            "total_incidents": DisasterReport.objects.count(),
            "active_critical": DisasterReport.objects.filter(
                severity__in=["Critical", "High"]
            )
            .exclude(status="resolved")
            .count(),
            "engines": health,
        }
    )


@require_GET
def api_telemetry(request):
    lat = _parse_float(request.GET.get("lat"))
    lon = _parse_float(request.GET.get("lon"))
    if lat is None or lon is None:
        return JsonResponse({"ok": False, "error": "Valid lat and lon parameters are required."}, status=400)

    weather = fetch_weather_telemetry(lat, lon)
    geo = reverse_geocode(lat, lon)
    facilities = fetch_nearby_facilities(lat, lon)
    quakes = fetch_usgs_earthquakes(lat=lat, lon=lon, limit=10)

    return JsonResponse(
        {
            "ok": True,
            "coordinates": {"lat": lat, "lon": lon},
            "location": geo,
            "weather": weather,
            "facilities": facilities,
            "nearby_earthquakes": quakes.get("nearby", []),
        }
    )


@require_GET
def api_geocode(request):
    query = (request.GET.get("q") or "").strip()
    if len(query) < 2:
        return JsonResponse({"ok": True, "results": []})
    return JsonResponse({"ok": True, "results": forward_geocode(query)})


@require_GET
def api_radar(request):
    lat = _parse_float(request.GET.get("lat"))
    lon = _parse_float(request.GET.get("lon"))
    quakes = fetch_usgs_earthquakes(lat=lat, lon=lon, limit=30)
    eonet = fetch_nasa_eonet_events(limit=16)
    return JsonResponse(
        {
            "ok": True,
            "updated_at": timezone.now().isoformat(),
            "earthquakes": quakes,
            "natural_events": eonet,
        }
    )


@require_POST
def api_analyze(request):
    payload = _extract_payload(request)
    description = (payload.get("text") or payload.get("description") or "").strip()
    lat = _parse_float(payload.get("latitude") if "latitude" in payload else payload.get("lat"))
    lon = _parse_float(payload.get("longitude") if "longitude" in payload else payload.get("lon"))
    location_name = (payload.get("location_name") or "").strip()
    people_affected = _parse_int(payload.get("people_affected"), default=1)
    injuries_reported = _parse_bool(payload.get("injuries_reported"))
    trapped_reported = _parse_bool(payload.get("trapped_reported"))
    engine_mode = (payload.get("engine_mode") or "auto").strip().lower()

    image_file = request.FILES.get("image")
    image_bytes = None
    image_mime = None

    if image_file:
        if image_file.size > MAX_IMAGE_BYTES:
            return JsonResponse({"ok": False, "error": "Image file exceeds 10 MB limit."}, status=400)
        ctype = (getattr(image_file, "content_type", "") or "").lower()
        if ctype and ctype not in ALLOWED_IMAGE_TYPES:
            return JsonResponse({"ok": False, "error": f"Unsupported image format: {ctype}"}, status=400)
        image_bytes = image_file.read()
        image_mime = ctype or "image/jpeg"
        image_file.seek(0)

    if not description and not image_bytes:
        return JsonResponse(
            {"ok": False, "error": "Provide an emergency description or upload an incident image."},
            status=400,
        )

    weather: dict[str, Any] = {}
    facilities: list[dict[str, Any]] = []
    nearby_quakes: list[dict[str, Any]] = []

    if lat is not None and lon is not None:
        weather = fetch_weather_telemetry(lat, lon)
        if not location_name:
            geo = reverse_geocode(lat, lon)
            location_name = geo.get("short_name", "")
        facilities = fetch_nearby_facilities(lat, lon)
        quakes = fetch_usgs_earthquakes(lat=lat, lon=lon, limit=5)
        nearby_quakes = quakes.get("nearby", [])

    triage = analyze_incident(
        description=description or "Visual emergency scene uploaded without text description.",
        lat=lat,
        lon=lon,
        location_name=location_name,
        people_affected=people_affected,
        injuries_reported=injuries_reported,
        trapped_reported=trapped_reported,
        weather_snapshot=weather,
        image_bytes=image_bytes,
        image_mime=image_mime,
        engine_mode=engine_mode,
    )

    report = DisasterReport.objects.create(
        disaster_type=triage["disaster_type"],
        severity=triage["severity"],
        description=description or "[Image-based incident submission]",
        latitude=str(lat) if lat is not None else "",
        longitude=str(lon) if lon is not None else "",
        location_name=location_name,
        status="reported",
        risk_score=triage["risk_score"],
        confidence=triage["confidence"],
        evacuation_posture=triage["evacuation_posture"],
        people_affected=people_affected,
        injuries_reported=injuries_reported,
        trapped_reported=trapped_reported,
        ai_provider=triage["ai_provider"],
        ai_summary=triage["summary"],
        actions_json=triage["immediate_actions"],
        warnings_json=triage["critical_warnings"],
        resources_json=triage["resources_needed"],
        first_aid_json=triage["first_aid_steps"],
        emergency_contacts_json=triage["emergency_contacts"],
        weather_snapshot=weather,
        nearby_facilities_json=facilities,
        image=image_file if image_file else None,
        reported_by=request.user if request.user.is_authenticated else None,
        latency_ms=triage["latency_ms"],
    )

    return JsonResponse(
        {
            "ok": True,
            "report": report.to_dict(),
            "fallback_notes": triage.get("fallback_notes", []),
            "nearby_earthquakes": nearby_quakes,
        },
        status=201,
    )


@require_GET
def api_incidents_list(request):
    qs = _filtered_reports(request)
    limit = _parse_int(request.GET.get("limit"), default=100, minimum=1, maximum=500)
    reports = [r.to_dict() for r in qs[:limit]]
    return JsonResponse({"ok": True, "count": qs.count(), "reports": reports})


@require_GET
def api_incident_detail(request, report_id: int):
    report = get_object_or_404(DisasterReport, pk=report_id)
    messages = [m.to_dict() for m in report.chat_messages.all()]
    return JsonResponse({"ok": True, "report": report.to_dict(), "chat_messages": messages})


@require_http_methods(["POST", "PATCH"])
def api_incident_status(request, report_id: int):
    report = get_object_or_404(DisasterReport, pk=report_id)
    payload = _extract_payload(request)
    new_status = (payload.get("status") or "").strip().lower()
    valid_statuses = {c[0] for c in DisasterReport.STATUS_CHOICES}

    if new_status and new_status not in valid_statuses:
        return JsonResponse({"ok": False, "error": f"Invalid status '{new_status}'."}, status=400)

    if new_status:
        report.status = new_status
    if "responder_notes" in payload:
        report.responder_notes = str(payload.get("responder_notes") or "").strip()
    report.save()
    return JsonResponse({"ok": True, "report": report.to_dict()})


@require_http_methods(["POST", "DELETE"])
def api_incident_delete(request, report_id: int):
    report = get_object_or_404(DisasterReport, pk=report_id)
    if report.image:
        report.image.delete(save=False)
    report.delete()
    return JsonResponse({"ok": True, "deleted_id": report_id})


@require_POST
def api_incident_chat(request, report_id: int):
    report = get_object_or_404(DisasterReport, pk=report_id)
    payload = _extract_payload(request)
    question = (payload.get("message") or payload.get("question") or "").strip()
    if not question:
        return JsonResponse({"ok": False, "error": "Message cannot be empty."}, status=400)

    history = [
        {"role": m.role, "content": m.content}
        for m in report.chat_messages.order_by("created_at", "id")
    ]
    user_msg = IncidentChatMessage.objects.create(
        report=report, role="user", content=question, provider="User"
    )
    reply_text, provider = generate_copilot_reply(report, question, history)
    assistant_msg = IncidentChatMessage.objects.create(
        report=report, role="assistant", content=reply_text, provider=provider
    )

    return JsonResponse(
        {
            "ok": True,
            "user_message": user_msg.to_dict(),
            "assistant_message": assistant_msg.to_dict(),
        },
        status=201,
    )


@require_POST
def api_retriage_unknown(request):
    """Upgrade legacy reports that have Unknown disaster_type or severity using deterministic NLP."""
    legacy_qs = DisasterReport.objects.filter(
        Q(disaster_type__iexact="Unknown") | Q(severity__iexact="Unknown")
    )
    updated = 0
    for r in legacy_qs:
        triage = offline_triage(
            description=r.description,
            lat=r.lat_float,
            lon=r.lon_float,
            people_affected=r.people_affected or 1,
            injuries_reported=r.injuries_reported,
            trapped_reported=r.trapped_reported,
            weather_snapshot=r.weather_snapshot or {},
        )
        r.disaster_type = triage["disaster_type"]
        r.severity = triage["severity"]
        r.risk_score = triage["risk_score"]
        r.confidence = triage["confidence"]
        r.evacuation_posture = triage["evacuation_posture"]
        if not r.ai_summary:
            r.ai_summary = triage["summary"]
        if not r.actions_json:
            r.actions_json = triage["immediate_actions"]
        if not r.warnings_json:
            r.warnings_json = triage["critical_warnings"]
        if not r.resources_json:
            r.resources_json = triage["resources_needed"]
        if not r.first_aid_json:
            r.first_aid_json = triage["first_aid_steps"]
        if not r.emergency_contacts_json:
            r.emergency_contacts_json = triage["emergency_contacts"]
        r.ai_provider = "Offline Triage Engine (Upgraded)"
        r.save()
        updated += 1

    return JsonResponse({"ok": True, "upgraded_count": updated})


def build_dashboard_stats(days: int = 14, severity_filter: str = "", type_filter: str = "") -> dict[str, Any]:
    """Compute real database aggregations for the Operations Command Dashboard."""
    base_qs = DisasterReport.objects.all()
    if severity_filter and severity_filter.lower() != "all":
        base_qs = base_qs.filter(severity__iexact=severity_filter)
    if type_filter and type_filter.lower() != "all":
        base_qs = base_qs.filter(disaster_type__iexact=type_filter)

    total = base_qs.count()
    critical = base_qs.filter(severity__iexact="Critical").count()
    high = base_qs.filter(severity__iexact="High").count()
    medium = base_qs.filter(severity__iexact="Medium").count()
    low = base_qs.filter(severity__iexact="Low").count()
    unknown = total - (critical + high + medium + low)

    status_counts = {
        "reported": base_qs.filter(status="reported").count(),
        "verified": base_qs.filter(status="verified").count(),
        "dispatched": base_qs.filter(status="dispatched").count(),
        "resolved": base_qs.filter(status="resolved").count(),
    }

    aggs = base_qs.aggregate(
        avg_risk=Avg("risk_score"),
        avg_conf=Avg("confidence"),
        avg_latency=Avg("latency_ms"),
    )

    now = timezone.now()
    last_24h = base_qs.filter(created_at__gte=now - timedelta(hours=24)).count()

    # Contiguous daily trend series using real DB timestamps
    today = timezone.localdate()
    date_keys = [(today - timedelta(days=offset)) for offset in range(days - 1, -1, -1)]
    all_by_day: Counter = Counter()
    urgent_by_day: Counter = Counter()
    cutoff = timezone.now() - timedelta(days=days)

    for row in base_qs.filter(created_at__gte=cutoff).values("created_at", "severity"):
        dt = timezone.localtime(row["created_at"]).date()
        all_by_day[dt] += 1
        if (row["severity"] or "").lower() in ("critical", "high"):
            urgent_by_day[dt] += 1

    trend = {
        "labels": [d.strftime("%b %d") for d in date_keys],
        "total": [all_by_day[d] for d in date_keys],
        "urgent": [urgent_by_day[d] for d in date_keys],
    }

    type_counter = Counter(base_qs.values_list("disaster_type", flat=True))
    top_types = type_counter.most_common(8)

    markers = [
        {
            "id": r.id,
            "lat": r.lat_float,
            "lon": r.lon_float,
            "type": r.disaster_type,
            "severity": r.severity,
            "status": r.status,
            "risk_score": r.risk_score,
            "location_name": r.location_name,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in base_qs.order_by("-created_at")[:150]
        if r.lat_float is not None and r.lon_float is not None
    ]

    recent = [r.to_dict() for r in base_qs.order_by("-created_at", "-id")[:12]]
    legacy_unknown = DisasterReport.objects.filter(
        Q(disaster_type__iexact="Unknown") | Q(severity__iexact="Unknown")
    ).count()

    return {
        "total": total,
        "critical": critical,
        "high": high,
        "medium": medium,
        "low": low,
        "unknown": unknown,
        "urgent_active": base_qs.filter(severity__in=["Critical", "High"]).exclude(status="resolved").count(),
        "last_24h": last_24h,
        "status_counts": status_counts,
        "avg_risk_score": round(aggs["avg_risk"] or 0, 1),
        "avg_confidence": round((aggs["avg_conf"] or 0) * 100, 1),
        "avg_latency_ms": round(aggs["avg_latency"] or 0),
        "trend": trend,
        "by_type": {
            "labels": [t[0] for t in top_types],
            "counts": [t[1] for t in top_types],
        },
        "markers": markers,
        "recent_reports": recent,
        "legacy_unknown_count": legacy_unknown,
    }


@require_GET
def api_dashboard_stats(request):
    days = _parse_int(request.GET.get("days"), default=14, minimum=3, maximum=90)
    severity = (request.GET.get("severity") or "").strip()
    dtype = (request.GET.get("disaster_type") or "").strip()
    stats = build_dashboard_stats(days=days, severity_filter=severity, type_filter=dtype)
    return JsonResponse({"ok": True, **stats})


@require_GET
def api_export_csv(request):
    qs = _filtered_reports(request)
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ID",
            "Disaster Type",
            "Severity",
            "Status",
            "Risk Score",
            "Confidence",
            "Evacuation Posture",
            "People Affected",
            "Injuries",
            "Trapped",
            "Location Name",
            "Latitude",
            "Longitude",
            "AI Provider",
            "AI Summary",
            "Description",
            "Responder Notes",
            "Created At",
        ]
    )
    for r in qs:
        writer.writerow(
            [
                r.id,
                r.disaster_type,
                r.severity,
                r.status,
                r.risk_score,
                r.confidence,
                r.evacuation_posture,
                r.people_affected,
                r.injuries_reported,
                r.trapped_reported,
                r.location_name,
                r.latitude,
                r.longitude,
                r.ai_provider,
                r.ai_summary,
                r.description,
                r.responder_notes,
                r.created_at.isoformat() if r.created_at else "",
            ]
        )

    response = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="disaster_ai_incidents.csv"'
    return response


@require_GET
def api_export_geojson(request):
    qs = _filtered_reports(request)
    features = []
    for r in qs:
        lat, lon = r.lat_float, r.lon_float
        if lat is None or lon is None:
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {
                    "id": r.id,
                    "disaster_type": r.disaster_type,
                    "severity": r.severity,
                    "status": r.status,
                    "risk_score": r.risk_score,
                    "location_name": r.location_name,
                    "evacuation_posture": r.evacuation_posture,
                    "ai_provider": r.ai_provider,
                    "description": r.description,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                },
            }
        )
    payload = {"type": "FeatureCollection", "features": features}
    response = HttpResponse(json.dumps(payload, indent=2), content_type="application/geo+json; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="disaster_ai_incidents.geojson"'
    return response


TILE_UPSTREAMS = {
    "dark": "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    "street": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    "satellite": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    "osm": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
}


@require_GET
def api_tile_proxy(request, provider: str, z: int, x: int, y: int):
    """Cached tile relay fallback with proper User-Agent when direct browser tile CDNs fail."""
    template = TILE_UPSTREAMS.get(provider)
    if not template or not (0 <= z <= 19):
        return HttpResponse(status=404)

    cache_key = f"tile:{provider}:{z}:{x}:{y}"
    cached = cache.get(cache_key)
    if cached is not None:
        resp = HttpResponse(cached, content_type="image/png")
        resp["Cache-Control"] = "public, max-age=86400"
        return resp

    url = template.format(z=z, x=x, y=y)
    try:
        upstream = requests.get(
            url,
            headers={"User-Agent": "DisasterAI-EOC/2.0 (emergency-operations-map)"},
            timeout=5,
        )
        upstream.raise_for_status()
        content = upstream.content
        cache.set(cache_key, content, 86400)
        resp = HttpResponse(content, content_type=upstream.headers.get("Content-Type", "image/png"))
        resp["Cache-Control"] = "public, max-age=86400"
        return resp
    except Exception:
        return HttpResponse(status=502)
