"""Real-time external geospatial, weather, hazard radar, and facility lookup services."""

from __future__ import annotations

import math
from typing import Any
import requests
from django.core.cache import cache

USER_AGENT = "DisasterAI-EOC/2.0 (emergency-response-platform)"

WMO_CODES = {
    0: "Clear Sky",
    1: "Mainly Clear",
    2: "Partly Cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing Rime Fog",
    51: "Light Drizzle",
    53: "Moderate Drizzle",
    55: "Dense Drizzle",
    61: "Slight Rain",
    63: "Moderate Rain",
    65: "Heavy Rain",
    71: "Slight Snow",
    73: "Moderate Snow",
    75: "Heavy Snow",
    80: "Slight Rain Showers",
    81: "Moderate Rain Showers",
    82: "Violent Rain Showers",
    95: "Thunderstorm",
    96: "Thunderstorm w/ Slight Hail",
    99: "Thunderstorm w/ Heavy Hail",
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometers between two lat/lon points."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def bearing_compass(lat1: float, lon1: float, lat2: float, lon2: float) -> str:
    """Return 8-point compass direction from point 1 to point 2."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    deg = (math.degrees(math.atan2(y, x)) + 360) % 360
    dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    return dirs[int((deg + 22.5) // 45) % 8]


def fetch_weather_telemetry(lat: float, lon: float) -> dict[str, Any]:
    """Fetch live weather and hazard risk from Open-Meteo (free, no API key)."""
    cache_key = f"weather:{round(lat, 2)}:{round(lon, 2)}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,rain,weather_code,wind_speed_10m,wind_gusts_10m",
        "hourly": "precipitation_probability,precipitation,wind_speed_10m",
        "forecast_days": 1,
        "timezone": "auto",
    }
    try:
        resp = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=4)
        resp.raise_for_status()
        payload = resp.json()
        cur = payload.get("current", {})
        wcode = int(cur.get("weather_code", 0) or 0)
        precip = float(cur.get("precipitation") or 0.0)
        wind = float(cur.get("wind_speed_10m") or 0.0)
        gusts = float(cur.get("wind_gusts_10m") or 0.0)
        temp = float(cur.get("temperature_2m") or 0.0)

        risk_level = "Normal"
        risk_note = "Standard atmospheric conditions"
        if wcode >= 95 or gusts >= 75:
            risk_level = "Severe Storm"
            risk_note = "Active thunderstorm or dangerous wind gusts detected"
        elif precip >= 10:
            risk_level = "Flood / Rain Advisory"
            risk_note = f"Heavy rainfall ({precip} mm/h) increases flash-flood & slide risk"
        elif wind >= 45:
            risk_level = "High Wind Advisory"
            risk_note = f"Strong surface winds ({wind} km/h)"
        elif temp >= 41:
            risk_level = "Extreme Heat"
            risk_note = f"Hazardous heat index ({temp}°C)"

        hourly = payload.get("hourly", {})
        result = {
            "available": True,
            "temperature_c": temp,
            "apparent_c": cur.get("apparent_temperature"),
            "humidity_pct": cur.get("relative_humidity_2m"),
            "precipitation_mm": precip,
            "wind_kmh": wind,
            "wind_gusts_kmh": gusts,
            "weather_code": wcode,
            "condition": WMO_CODES.get(wcode, "Observed Weather"),
            "risk_level": risk_level,
            "risk_note": risk_note,
            "hourly_times": (hourly.get("time") or [])[:12],
            "hourly_precip": (hourly.get("precipitation") or [])[:12],
            "hourly_precip_prob": (hourly.get("precipitation_probability") or [])[:12],
        }
        cache.set(cache_key, result, 300)
        return result
    except Exception as exc:
        return {"available": False, "reason": str(exc)}


def reverse_geocode(lat: float, lon: float) -> dict[str, Any]:
    """Resolve coordinates into a human-readable place name via OpenStreetMap Nominatim."""
    cache_key = f"revgeo:{round(lat, 3)}:{round(lon, 3)}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": lat, "lon": lon, "format": "jsonv2", "zoom": 14},
            headers={"User-Agent": USER_AGENT},
            timeout=4,
        )
        resp.raise_for_status()
        data = resp.json()
        addr = data.get("address", {})
        parts = [
            addr.get("suburb") or addr.get("neighbourhood") or addr.get("village") or addr.get("town") or addr.get("city"),
            addr.get("state_district") or addr.get("county") or addr.get("state"),
            addr.get("country"),
        ]
        short_name = ", ".join(p for p in parts if p) or data.get("display_name", "")
        result = {
            "available": True,
            "short_name": short_name[:250],
            "display_name": data.get("display_name", short_name)[:250],
            "country_code": (addr.get("country_code") or "").upper(),
        }
        cache.set(cache_key, result, 3600)
        return result
    except Exception as exc:
        return {"available": False, "short_name": "", "reason": str(exc)}


def forward_geocode(query: str) -> list[dict[str, Any]]:
    """Search locations by name via Nominatim."""
    q = (query or "").strip()
    if len(q) < 2:
        return []
    cache_key = f"fwdgeo:{q.lower()}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": q, "format": "jsonv2", "limit": 5},
            headers={"User-Agent": USER_AGENT},
            timeout=4,
        )
        resp.raise_for_status()
        hits = [
            {
                "name": item.get("display_name", ""),
                "lat": float(item["lat"]),
                "lon": float(item["lon"]),
                "type": item.get("type", "place"),
            }
            for item in resp.json()
        ]
        cache.set(cache_key, hits, 3600)
        return hits
    except Exception:
        return []


def fetch_nearby_facilities(lat: float, lon: float, radius_m: int = 8000) -> list[dict[str, Any]]:
    """Locate nearest hospitals, fire stations, police, and shelters via OSM Overpass API."""
    cache_key = f"facilities:{round(lat, 2)}:{round(lon, 2)}:{radius_m}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    query = f"""
    [out:json][timeout:6];
    (
      node["amenity"~"hospital|clinic|fire_station|police|shelter|community_centre"](around:{radius_m},{lat},{lon});
      way["amenity"~"hospital|clinic|fire_station|police|shelter|community_centre"](around:{radius_m},{lat},{lon});
    );
    out center 25;
    """
    try:
        resp = requests.post(
            "https://overpass-api.de/api/interpreter",
            data={"data": query},
            headers={"User-Agent": USER_AGENT},
            timeout=6,
        )
        resp.raise_for_status()
        elements = resp.json().get("elements", [])
        facilities = []
        seen = set()
        for el in elements:
            tags = el.get("tags", {})
            amenity = tags.get("amenity", "")
            name = tags.get("name") or f"Unnamed {amenity.replace('_', ' ').title()}"
            f_lat = el.get("lat") or (el.get("center") or {}).get("lat")
            f_lon = el.get("lon") or (el.get("center") or {}).get("lon")
            if f_lat is None or f_lon is None:
                continue
            dedupe_key = (amenity, name.lower())
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)

            dist = haversine_km(lat, lon, float(f_lat), float(f_lon))
            bearing = bearing_compass(lat, lon, float(f_lat), float(f_lon))
            category_map = {
                "hospital": "Hospital",
                "clinic": "Clinic",
                "fire_station": "Fire Station",
                "police": "Police",
                "shelter": "Shelter",
                "community_centre": "Relief Shelter",
            }
            facilities.append({
                "name": name,
                "category": category_map.get(amenity, amenity.title()),
                "amenity": amenity,
                "lat": float(f_lat),
                "lon": float(f_lon),
                "distance_km": dist,
                "bearing": bearing,
                "phone": tags.get("phone") or tags.get("contact:phone") or "",
                "directions_url": f"https://www.google.com/maps/dir/?api=1&origin={lat},{lon}&destination={f_lat},{f_lon}",
            })

        facilities.sort(key=lambda f: f["distance_km"])
        top = facilities[:12]
        cache.set(cache_key, top, 900)
        return top
    except Exception:
        return []


def fetch_usgs_earthquakes(lat: float | None = None, lon: float | None = None, limit: int = 25) -> dict[str, Any]:
    """Fetch live global M2.5+ earthquakes in past 24 hours from USGS GeoJSON feed."""
    cache_key = "usgs:2.5_day"
    events = cache.get(cache_key)
    error_reason = ""
    if events is None:
        try:
            resp = requests.get(
                "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson",
                headers={"User-Agent": USER_AGENT},
                timeout=5,
            )
            resp.raise_for_status()
            features = resp.json().get("features", [])
            events = []
            for feat in features:
                props = feat.get("properties", {})
                coords = (feat.get("geometry") or {}).get("coordinates") or [None, None, None]
                if coords[0] is None or coords[1] is None:
                    continue
                events.append({
                    "id": feat.get("id"),
                    "title": props.get("title") or props.get("place") or "Seismic Event",
                    "place": props.get("place") or "Unknown Region",
                    "mag": float(props.get("mag") or 0.0),
                    "depth_km": round(float(coords[2] or 0.0), 1),
                    "lat": float(coords[1]),
                    "lon": float(coords[0]),
                    "time_ms": props.get("time"),
                    "tsunami": bool(props.get("tsunami")),
                    "url": props.get("url") or "",
                })
            cache.set(cache_key, events, 180)
        except Exception as exc:
            events = []
            error_reason = str(exc)

    annotated = []
    nearby = []
    for ev in events:
        item = dict(ev)
        if lat is not None and lon is not None:
            dist = haversine_km(lat, lon, ev["lat"], ev["lon"])
            item["distance_km"] = dist
            if dist <= 500:
                nearby.append(item)
        annotated.append(item)

    if lat is not None and lon is not None:
        nearby.sort(key=lambda x: x["distance_km"])

    return {
        "available": not bool(error_reason),
        "reason": error_reason,
        "count": len(annotated),
        "nearby": nearby[:6],
        "events": annotated[:limit],
    }


def fetch_nasa_eonet_events(limit: int = 15) -> dict[str, Any]:
    """Fetch open global natural hazard events from NASA EONET v3."""
    cache_key = f"nasa:eonet:{limit}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    try:
        resp = requests.get(
            "https://eonet.gsfc.nasa.gov/api/v3/events",
            params={"status": "open", "limit": limit},
            headers={"User-Agent": USER_AGENT},
            timeout=5,
        )
        resp.raise_for_status()
        raw_events = resp.json().get("events", [])
        parsed = []
        for ev in raw_events:
            geometries = ev.get("geometry") or []
            latest_geom = geometries[-1] if geometries else {}
            coords = latest_geom.get("coordinates")
            # EONET Point is [lon, lat]; Polygon skips or uses first coordinate
            lat_val, lon_val = None, None
            if isinstance(coords, list) and len(coords) >= 2 and isinstance(coords[0], (int, float)):
                lon_val, lat_val = float(coords[0]), float(coords[1])
            cats = [c.get("title", "Hazard") for c in (ev.get("categories") or [])]
            parsed.append({
                "id": ev.get("id"),
                "title": ev.get("title"),
                "category": cats[0] if cats else "Natural Hazard",
                "date": latest_geom.get("date"),
                "lat": lat_val,
                "lon": lon_val,
                "link": ev.get("link"),
            })
        result = {"available": True, "events": parsed}
        cache.set(cache_key, result, 300)
        return result
    except Exception as exc:
        return {"available": False, "events": [], "reason": str(exc)}
