from django.conf import settings
from django.db import models


class DisasterReport(models.Model):
    """Persisted emergency incident with structured AI triage and geospatial context."""

    STATUS_CHOICES = [
        ("reported", "Reported"),
        ("verified", "Verified"),
        ("dispatched", "Dispatched"),
        ("resolved", "Resolved"),
    ]

    disaster_type = models.CharField(max_length=100)
    severity = models.CharField(max_length=20)
    description = models.TextField()
    latitude = models.CharField(max_length=50, null=True, blank=True)
    longitude = models.CharField(max_length=50, null=True, blank=True)
    location_name = models.CharField(max_length=255, blank=True, default="")

    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="disaster_reports",
    )

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="reported")
    risk_score = models.IntegerField(default=50)
    confidence = models.FloatField(default=0.85)
    evacuation_posture = models.CharField(max_length=80, blank=True, default="Assess & Monitor")
    people_affected = models.IntegerField(default=1)
    injuries_reported = models.BooleanField(default=False)
    trapped_reported = models.BooleanField(default=False)

    ai_provider = models.CharField(max_length=80, blank=True, default="Offline Triage Engine")
    ai_summary = models.TextField(blank=True, default="")
    actions_json = models.JSONField(default=list, blank=True)
    warnings_json = models.JSONField(default=list, blank=True)
    resources_json = models.JSONField(default=list, blank=True)
    first_aid_json = models.JSONField(default=list, blank=True)
    emergency_contacts_json = models.JSONField(default=list, blank=True)
    weather_snapshot = models.JSONField(default=dict, blank=True)
    nearby_facilities_json = models.JSONField(default=list, blank=True)

    image = models.ImageField(upload_to="incident_images/%Y/%m/", null=True, blank=True)
    responder_notes = models.TextField(blank=True, default="")
    latency_ms = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.disaster_type} ({self.severity}) #{self.id}"

    @property
    def lat_float(self):
        try:
            return float(self.latitude) if self.latitude not in (None, "") else None
        except (TypeError, ValueError):
            return None

    @property
    def lon_float(self):
        try:
            return float(self.longitude) if self.longitude not in (None, "") else None
        except (TypeError, ValueError):
            return None

    def to_dict(self):
        """Serialize incident into JSON-safe dictionary for APIs and frontend views."""
        return {
            "id": self.id,
            "disaster_type": self.disaster_type,
            "severity": self.severity,
            "description": self.description,
            "latitude": self.lat_float,
            "longitude": self.lon_float,
            "location_name": self.location_name,
            "status": self.status,
            "status_label": self.get_status_display(),
            "risk_score": self.risk_score,
            "confidence": round(float(self.confidence or 0.0), 2),
            "evacuation_posture": self.evacuation_posture,
            "people_affected": self.people_affected,
            "injuries_reported": self.injuries_reported,
            "trapped_reported": self.trapped_reported,
            "ai_provider": self.ai_provider,
            "ai_summary": self.ai_summary,
            "actions": self.actions_json or [],
            "warnings": self.warnings_json or [],
            "resources": self.resources_json or [],
            "first_aid": self.first_aid_json or [],
            "emergency_contacts": self.emergency_contacts_json or [],
            "weather_snapshot": self.weather_snapshot or {},
            "nearby_facilities": self.nearby_facilities_json or [],
            "image_url": self.image.url if self.image else None,
            "reported_by": self.reported_by.username if self.reported_by else "Citizen Guest",
            "responder_notes": self.responder_notes,
            "latency_ms": self.latency_ms,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class IncidentChatMessage(models.Model):
    """Persisted real-time follow-up survival copilot messages for an incident."""

    ROLE_CHOICES = [
        ("user", "User"),
        ("assistant", "Assistant"),
    ]

    report = models.ForeignKey(
        DisasterReport, on_delete=models.CASCADE, related_name="chat_messages"
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    content = models.TextField()
    provider = models.CharField(max_length=80, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"Chat #{self.id} on Incident #{self.report_id} ({self.role})"

    def to_dict(self):
        return {
            "id": self.id,
            "role": self.role,
            "content": self.content,
            "provider": self.provider,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
