"""Automated test suite for Disaster.AI EOC services, APIs, exports, and views."""

from __future__ import annotations

import json
from io import BytesIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from PIL import Image

from app.models import DisasterReport, IncidentChatMessage
from app.services.geospatial import bearing_compass, haversine_km
from app.services.triage_rules import offline_triage


class TriageAndGeospatialTests(TestCase):
    def test_offline_triage_flood_escalation(self):
        res = offline_triage(
            description="Flash flood water rising into ground floor, people trapped inside",
            lat=12.9716,
            lon=77.5946,
            people_affected=6,
            injuries_reported=True,
            trapped_reported=True,
        )
        self.assertEqual(res["disaster_type"], "Flood")
        self.assertEqual(res["severity"], "Critical")
        self.assertGreaterEqual(res["risk_score"], 82)
        self.assertTrue(len(res["immediate_actions"]) >= 2)
        self.assertTrue(len(res["critical_warnings"]) >= 1)
        self.assertEqual(res["emergency_contacts"][0]["number"], "112")

    def test_haversine_and_bearing(self):
        dist = haversine_km(12.9716, 77.5946, 13.0827, 80.2707)
        self.assertGreater(dist, 280)
        self.assertLess(dist, 310)
        self.assertEqual(bearing_compass(12.9716, 77.5946, 13.0827, 80.2707), "E")


class ApiAndViewIntegrationTests(TestCase):
    def setUp(self):
        self.client = Client()

    def _mock_telemetry(self):
        return (
            patch("app.api_views.fetch_weather_telemetry", return_value={"available": True, "temperature_c": 29, "wind_kmh": 18, "wind_gusts_kmh": 26, "precipitation_mm": 12.0, "humidity_pct": 85, "condition": "Moderate Rain", "risk_level": "Flood / Rain Advisory"}),
            patch("app.api_views.reverse_geocode", return_value={"available": True, "short_name": "Bengaluru, Karnataka, India"}),
            patch("app.api_views.fetch_nearby_facilities", return_value=[{"name": "City General Hospital", "category": "Hospital", "lat": 12.98, "lon": 77.60, "distance_km": 1.2, "bearing": "NE", "directions_url": "https://maps.google.com"}]),
            patch("app.api_views.fetch_usgs_earthquakes", return_value={"available": True, "nearby": [], "events": [], "count": 0}),
        )

    def test_analyze_validation_empty_fails(self):
        resp = self.client.post("/api/analyze/", data={"text": "   "})
        self.assertEqual(resp.status_code, 400)

    def test_analyze_offline_and_image_upload(self):
        img_buf = BytesIO()
        Image.new("RGB", (32, 32), color="red").save(img_buf, format="JPEG")
        img_buf.seek(0)
        uploaded = SimpleUploadedFile("scene.jpg", img_buf.read(), content_type="image/jpeg")

        p1, p2, p3, p4 = self._mock_telemetry()
        with p1, p2, p3, p4:
            resp = self.client.post(
                "/api/analyze/",
                data={
                    "text": "Severe building fire with thick black smoke and trapped workers",
                    "latitude": "12.9716",
                    "longitude": "77.5946",
                    "people_affected": "4",
                    "injuries_reported": "true",
                    "trapped_reported": "true",
                    "engine_mode": "offline",
                    "image": uploaded,
                },
            )
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertTrue(data["ok"])
        report = data["report"]
        self.assertEqual(report["disaster_type"], "Fire")
        self.assertEqual(report["severity"], "Critical")
        self.assertEqual(report["location_name"], "Bengaluru, Karnataka, India")
        self.assertTrue(bool(report["image_url"]))

        # Clean up uploaded test image from media
        obj = DisasterReport.objects.get(pk=report["id"])
        if obj.image:
            obj.image.delete(save=False)

    def test_status_chat_dashboard_exports_and_retriage(self):
        legacy = DisasterReport.objects.create(
            disaster_type="Unknown",
            severity="Unknown",
            description="Earthquake tremor cracked apartment walls",
            latitude="13.04",
            longitude="77.48",
        )
        # Re-triage legacy unknown
        rt_resp = self.client.post("/api/incidents/retriage-unknown/")
        self.assertEqual(rt_resp.status_code, 200)
        self.assertEqual(rt_resp.json()["upgraded_count"], 1)
        legacy.refresh_from_db()
        self.assertEqual(legacy.disaster_type, "Earthquake")

        # Update status & responder notes
        st_resp = self.client.patch(
            f"/api/incidents/{legacy.id}/status/",
            data=json.dumps({"status": "dispatched", "responder_notes": "USAR squad en route"}),
            content_type="application/json",
        )
        self.assertEqual(st_resp.status_code, 200)
        self.assertEqual(st_resp.json()["report"]["status"], "dispatched")

        # Follow-up Copilot chat (force offline by mocking Gemini/Ollama)
        with patch("app.services.ai_engine._get_gemini_api_key", return_value=""), patch(
            "app.services.ai_engine.probe_ollama_models", return_value=[]
        ):
            chat_resp = self.client.post(
                f"/api/incidents/{legacy.id}/chat/",
                data=json.dumps({"message": "People are trapped under debris, what should we do?"}),
                content_type="application/json",
            )
        self.assertEqual(chat_resp.status_code, 201)
        self.assertEqual(IncidentChatMessage.objects.filter(report=legacy).count(), 2)

        # Dashboard stats
        dash_resp = self.client.get("/api/dashboard-stats/?days=7")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        self.assertEqual(len(dash_data["trend"]["labels"]), 7)
        self.assertEqual(dash_data["status_counts"]["dispatched"], 1)

        # Exports
        csv_resp = self.client.get("/api/export/csv/")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp["Content-Type"])

        geo_resp = self.client.get("/api/export/geojson/")
        self.assertEqual(geo_resp.status_code, 200)
        geo_json = json.loads(geo_resp.content.decode("utf-8"))
        self.assertEqual(geo_json["type"], "FeatureCollection")
        self.assertEqual(len(geo_json["features"]), 1)

        # Pages return 200
        for url in ("/", "/dashboard/", "/history/", "/radar/", f"/incidents/{legacy.id}/"):
            page = self.client.get(url)
            self.assertEqual(page.status_code, 200, f"Failed on {url}")

        # Delete
        del_resp = self.client.delete(f"/api/incidents/{legacy.id}/delete/")
        self.assertEqual(del_resp.status_code, 200)
        self.assertFalse(DisasterReport.objects.filter(pk=legacy.id).exists())

    def test_telemetry_and_radar_endpoints(self):
        p1, p2, p3, p4 = self._mock_telemetry()
        with p1, p2, p3, p4, patch("app.api_views.fetch_nasa_eonet_events", return_value={"available": True, "events": []}):
            t_resp = self.client.get("/api/telemetry/?lat=12.97&lon=77.59")
            self.assertEqual(t_resp.status_code, 200)
            self.assertEqual(t_resp.json()["location"]["short_name"], "Bengaluru, Karnataka, India")

            r_resp = self.client.get("/api/radar/?lat=12.97&lon=77.59")
            self.assertEqual(r_resp.status_code, 200)
            self.assertTrue(r_resp.json()["ok"])

    def test_tile_proxy_endpoint(self):
        fake_png = b"\x89PNG\r\n\x1a\n"
        with patch("app.api_views.requests.get") as mock_get:
            mock_get.return_value.status_code = 200
            mock_get.return_value.content = fake_png
            mock_get.return_value.headers = {"Content-Type": "image/png"}
            mock_get.return_value.raise_for_status = lambda: None
            resp = self.client.get("/api/tiles/dark/2/1/1.png")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "image/png")
        self.assertEqual(resp.content, fake_png)

        bad_resp = self.client.get("/api/tiles/invalid/2/1/1.png")
        self.assertEqual(bad_resp.status_code, 404)

    def test_operator_login_registration_and_logout(self):
        login_page = self.client.get("/login/")
        self.assertEqual(login_page.status_code, 200)
        self.assertContains(login_page, "Operator Access Portal")

        # Register a new operator
        reg_resp = self.client.post(
            "/login/",
            data={
                "mode": "register",
                "username": "responder_one",
                "email": "responder@eoc.org",
                "password": "SafePassword123",
                "confirm_password": "SafePassword123",
            },
        )
        self.assertEqual(reg_resp.status_code, 302)
        self.assertEqual(reg_resp["Location"], "/")

        # Report submitted while authenticated attaches reported_by
        p1, p2, p3, p4 = self._mock_telemetry()
        with p1, p2, p3, p4:
            rep = self.client.post(
                "/api/analyze/",
                data={
                    "text": "Highway landslide blocking mountain road",
                    "latitude": "12.9716",
                    "longitude": "77.5946",
                    "engine_mode": "offline",
                },
            )
        self.assertEqual(rep.status_code, 201)
        self.assertEqual(rep.json()["report"]["reported_by"], "responder_one")

        # Logout and re-login
        out_resp = self.client.get("/logout/")
        self.assertEqual(out_resp.status_code, 302)

        in_resp = self.client.post(
            "/login/",
            data={"mode": "login", "username": "responder_one", "password": "SafePassword123"},
        )
        self.assertEqual(in_resp.status_code, 302)
