"""Page views for the Disaster.AI Emergency Operations Center."""

from __future__ import annotations

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .api_views import _parse_bool, _parse_float, _parse_int, build_dashboard_stats
from .models import DisasterReport
from .services.ai_engine import analyze_incident, check_ai_health
from .services.geospatial import fetch_nearby_facilities, fetch_weather_telemetry, reverse_geocode


def index(request):
    """Command Intake & Multimodal AI Triage Workbench."""
    initial_report = None
    form_error = None

    if request.method == "POST":
        description = (request.POST.get("text") or "").strip()
        lat = _parse_float(request.POST.get("latitude"))
        lon = _parse_float(request.POST.get("longitude"))
        location_name = (request.POST.get("location_name") or "").strip()
        people_affected = _parse_int(request.POST.get("people_affected"), default=1)
        injuries_reported = _parse_bool(request.POST.get("injuries_reported"))
        trapped_reported = _parse_bool(request.POST.get("trapped_reported"))
        engine_mode = (request.POST.get("engine_mode") or "auto").strip().lower()
        image_file = request.FILES.get("image")

        if not description and not image_file:
            form_error = "Please describe the emergency or upload a scene image."
        else:
            image_bytes = None
            image_mime = None
            if image_file:
                image_bytes = image_file.read()
                image_mime = getattr(image_file, "content_type", "image/jpeg")
                image_file.seek(0)

            weather = {}
            facilities = []
            if lat is not None and lon is not None:
                weather = fetch_weather_telemetry(lat, lon)
                if not location_name:
                    location_name = reverse_geocode(lat, lon).get("short_name", "")
                facilities = fetch_nearby_facilities(lat, lon)

            triage = analyze_incident(
                description=description or "Visual emergency scene uploaded.",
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
            initial_report = report.to_dict()

    prefill = {
        "text": (request.GET.get("prefill") or "").strip(),
        "lat": _parse_float(request.GET.get("lat")),
        "lon": _parse_float(request.GET.get("lon")),
        "location_name": (request.GET.get("location") or "").strip(),
    }

    return render(
        request,
        "index.html",
        {
            "active_nav": "home",
            "ai_health": check_ai_health(),
            "initial_report": initial_report,
            "form_error": form_error,
            "prefill": prefill,
        },
    )


def dashboard(request):
    """Real-Time Emergency Operations Command Dashboard."""
    stats = build_dashboard_stats(days=14)
    distinct_types = list(
        DisasterReport.objects.values_list("disaster_type", flat=True).distinct().order_by("disaster_type")
    )
    return render(
        request,
        "dashboard.html",
        {
            "active_nav": "dashboard",
            "stats": stats,
            "distinct_types": distinct_types,
            "ai_health": check_ai_health(),
        },
    )


def history(request):
    """Searchable Incident Archive, Workflow Management, and GIS Exports."""
    reports = DisasterReport.objects.all().order_by("-created_at", "-id")
    distinct_types = list(
        DisasterReport.objects.values_list("disaster_type", flat=True).distinct().order_by("disaster_type")
    )
    legacy_unknown_count = DisasterReport.objects.filter(
        Q(disaster_type__iexact="Unknown") | Q(severity__iexact="Unknown")
    ).count()
    serialized = [r.to_dict() for r in reports]
    return render(
        request,
        "history.html",
        {
            "active_nav": "history",
            "reports_data": serialized,
            "total_count": reports.count(),
            "distinct_types": distinct_types,
            "legacy_unknown_count": legacy_unknown_count,
            "ai_health": check_ai_health(),
        },
    )


def radar(request):
    """Live Global & Local Hazard Radar (USGS Seismic + NASA EONET + Weather Risk)."""
    return render(
        request,
        "radar.html",
        {
            "active_nav": "radar",
            "ai_health": check_ai_health(),
        },
    )


def incident_detail(request, report_id: int):
    """Standalone printable Incident Command Brief & Survival Copilot thread."""
    report = get_object_or_404(DisasterReport, pk=report_id)
    chat_messages = [m.to_dict() for m in report.chat_messages.all()]
    return render(
        request,
        "incident_detail.html",
        {
            "active_nav": "history",
            "report": report,
            "report_data": report.to_dict(),
            "chat_messages": chat_messages,
            "ai_health": check_ai_health(),
        },
    )


def login_view(request):
    """Operator Login & Registration Portal with live EOC telemetry summary."""
    if request.user.is_authenticated and request.method == "GET":
        return redirect("home")

    auth_error = None
    active_tab = request.POST.get("mode", request.GET.get("mode", "login"))

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""

        if active_tab == "register":
            email = (request.POST.get("email") or "").strip()
            confirm = request.POST.get("confirm_password") or ""
            if len(username) < 3:
                auth_error = "Username must be at least 3 characters."
            elif len(password) < 6:
                auth_error = "Password must be at least 6 characters."
            elif password != confirm:
                auth_error = "Passwords do not match."
            elif User.objects.filter(username__iexact=username).exists():
                auth_error = f"Operator ID '{username}' is already registered."
            else:
                user = User.objects.create_user(username=username, email=email, password=password)
                login(request, user)
                return redirect(request.GET.get("next") or "home")
        else:
            user = authenticate(request, username=username, password=password)
            if user is not None:
                login(request, user)
                return redirect(request.GET.get("next") or "home")
            auth_error = "Invalid operator credentials. Verify username and password."

    total_reports = DisasterReport.objects.count()
    active_urgent = (
        DisasterReport.objects.filter(severity__in=["Critical", "High"])
        .exclude(status="resolved")
        .count()
    )

    return render(
        request,
        "login.html",
        {
            "active_nav": "login",
            "active_tab": active_tab,
            "auth_error": auth_error,
            "total_reports": total_reports,
            "active_urgent": active_urgent,
            "ai_health": check_ai_health(),
        },
    )


def logout_view(request):
    """Sign out current operator and return to Login portal."""
    logout(request)
    return redirect("login")
