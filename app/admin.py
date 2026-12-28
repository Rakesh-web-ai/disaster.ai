from django.contrib import admin
from .models import DisasterReport, IncidentChatMessage


@admin.register(DisasterReport)
class DisasterReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "disaster_type",
        "severity",
        "status",
        "risk_score",
        "ai_provider",
        "location_name",
        "people_affected",
        "created_at",
    )
    list_filter = ("severity", "status", "disaster_type", "ai_provider", "created_at")
    search_fields = ("disaster_type", "description", "location_name", "responder_notes")
    readonly_fields = ("created_at", "updated_at", "latency_ms")


@admin.register(IncidentChatMessage)
class IncidentChatMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "report", "role", "provider", "created_at")
    list_filter = ("role", "provider", "created_at")
    search_fields = ("content",)
