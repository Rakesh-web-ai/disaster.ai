"""Management command to upgrade legacy Unknown reports with the deterministic triage engine."""

from django.core.management.base import BaseCommand
from django.db.models import Q

from app.models import DisasterReport
from app.services.triage_rules import offline_triage


class Command(BaseCommand):
    help = "Re-triage legacy DisasterReport records with Unknown type or severity."

    def handle(self, *args, **options):
        qs = DisasterReport.objects.filter(
            Q(disaster_type__iexact="Unknown") | Q(severity__iexact="Unknown")
        )
        count = 0
        for r in qs:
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
            r.ai_summary = r.ai_summary or triage["summary"]
            r.actions_json = r.actions_json or triage["immediate_actions"]
            r.warnings_json = r.warnings_json or triage["critical_warnings"]
            r.resources_json = r.resources_json or triage["resources_needed"]
            r.first_aid_json = r.first_aid_json or triage["first_aid_steps"]
            r.emergency_contacts_json = r.emergency_contacts_json or triage["emergency_contacts"]
            r.ai_provider = "Offline Triage Engine (Upgraded)"
            r.save()
            count += 1
        self.stdout.write(self.style.SUCCESS(f"Successfully re-triaged {count} legacy report(s)."))
