"""Domain-expert emergency response playbooks and deterministic offline triage engine."""

from __future__ import annotations

import re
from typing import Any

INDIA_CONTACTS = [
    {"label": "National Emergency (All-in-One)", "number": "112", "category": "Unified"},
    {"label": "Ambulance / Medical Emergency", "number": "108", "category": "Medical"},
    {"label": "Fire & Rescue Services", "number": "101", "category": "Fire"},
    {"label": "Police Control Room", "number": "100", "category": "Police"},
    {"label": "NDMA Disaster Helpline", "number": "1078", "category": "Disaster"},
]

GLOBAL_CONTACTS = [
    {"label": "International Emergency (GSM/EU/IN)", "number": "112", "category": "Unified"},
    {"label": "Emergency Services (US / CA)", "number": "911", "category": "Unified"},
    {"label": "Emergency Services (UK)", "number": "999", "category": "Unified"},
    {"label": "Local Civil Defense / Red Cross", "number": "Local Hotline", "category": "Relief"},
]

PLAYBOOKS: dict[str, dict[str, Any]] = {
    "Flood": {
        "keywords": {
            "flood": 4, "flooding": 4, "submerged": 4, "waterlogged": 4, "water rising": 5,
            "flash flood": 5, "overflow": 3, "dam": 3, "river": 2, "inundated": 4,
            "water entered": 4, "drain": 2, "monsoon": 2, "deluge": 4, "drowning": 5,
        },
        "posture": "Move Immediately to High Ground",
        "actions": [
            "Evacuate ground floors and basements; move immediately to upper levels or elevated terrain.",
            "Shut off main electrical breakers and gas valves before water reaches outlets or appliances.",
            "Keep an emergency go-bag ready with drinking water, flashlight, power bank, IDs, and essential medicines.",
            "Signal rescuers from rooftops or upper windows using bright cloth, whistle, or phone flashlight.",
        ],
        "warnings": [
            "Do NOT walk, swim, or drive through moving floodwater (15 cm can knock you down; 30 cm floats vehicles).",
            "Stay clear of downed power lines, flooded substations, and metal poles.",
            "Do NOT drink tap or floodwater without boiling or chemical purification.",
        ],
        "resources": [
            {"item": "Inflatable Rescue Boats / Swift-Water Team", "quantity": "2 units", "priority": "Critical"},
            {"item": "Life Jackets & Throw Bags", "quantity": "15 sets", "priority": "Critical"},
            {"item": "Potable Water & ORS Packets", "quantity": "50 packs", "priority": "High"},
            {"item": "Submersible Dewatering Pumps", "quantity": "2 units", "priority": "Medium"},
        ],
        "first_aid": [
            "Warm wet/chilled survivors immediately with dry layers to prevent hypothermia.",
            "Wash and disinfect any cuts exposed to floodwater immediately to avoid bacterial infection.",
            "If a drowning survivor is unresponsive and not breathing, begin rescue breaths and chest compressions (CPR).",
        ],
    },
    "Earthquake": {
        "keywords": {
            "earthquake": 5, "quake": 5, "tremor": 4, "seismic": 4, "aftershock": 4,
            "building collapsed": 5, "collapse": 4, "rubble": 4, "debris": 3, "cracks": 2,
            "shaking": 3, "trapped under": 4,
        },
        "posture": "Drop, Cover, Hold On — Evacuate to Open Ground",
        "actions": [
            "If shaking is active: DROP to hands and knees, COVER head/neck under sturdy furniture, HOLD ON.",
            "Once shaking stops, evacuate damaged structures calmly via stairs to an open area away from buildings and power lines.",
            "If trapped under debris: cover mouth with cloth against dust, tap rhythmically on pipes/walls instead of shouting continuously.",
            "Inspect gas lines by smell only; if you hear hissing or smell gas, shut off the main valve and leave immediately.",
        ],
        "warnings": [
            "Do NOT use elevators under any circumstances.",
            "Do NOT re-enter cracked or tilted buildings — strong aftershocks can trigger secondary collapse.",
            "Do NOT light matches, lighters, or flip electrical switches if a gas leak is suspected.",
        ],
        "resources": [
            {"item": "Urban Search & Rescue (USAR) Unit", "quantity": "1 squad", "priority": "Critical"},
            {"item": "Hydraulic Cutters, Jacks & Thermal Sensors", "quantity": "1 kit", "priority": "Critical"},
            {"item": "Advanced Life Support Ambulance", "quantity": "2 units", "priority": "Critical"},
            {"item": "Structural Safety Inspection Team & Tents", "quantity": "1 unit", "priority": "High"},
        ],
        "first_aid": [
            "Apply firm direct pressure with sterile cloth to severe bleeding; elevate limb only if no fracture is suspected.",
            "Do NOT move someone with suspected neck or spinal trauma unless immediate collapse/fire threatens life.",
            "Flush dust-irritated eyes with clean water and provide dust masks to prevent respiratory distress.",
        ],
    },
    "Fire": {
        "keywords": {
            "fire": 4, "flames": 4, "wildfire": 5, "smoke": 3, "burning": 4, "blaze": 5,
            "explosion": 4, "short circuit": 3, "engulfed": 5, "charred": 3, "arson": 4,
        },
        "posture": "Evacuate Immediately — Stay Low Below Smoke",
        "actions": [
            "Trigger the nearest fire alarm, alert everyone nearby, and evacuate immediately via stairwells.",
            "Crawl low under heavy smoke where air is cooler and clearer; cover nose/mouth with a damp cloth.",
            "Feel closed doors with the back of your hand before opening; if hot, use an alternate exit or seal gaps at a window.",
            "Assemble upwind at least 100 meters clear of the structure and report missing persons to arriving firefighters.",
        ],
        "warnings": [
            "Do NOT use elevators during a fire.",
            "Do NOT re-enter a burning structure for valuables or pets.",
            "Do NOT throw water on electrical or grease/oil fires.",
        ],
        "resources": [
            {"item": "Fire Tender & Foam Suppression Unit", "quantity": "2 trucks", "priority": "Critical"},
            {"item": "Breathing Apparatus (SCBA) Rescue Team", "quantity": "1 team", "priority": "Critical"},
            {"item": "Burn & Smoke Inhalation Ambulance", "quantity": "2 units", "priority": "High"},
            {"item": "Thermal Imaging & Perimeter Barriers", "quantity": "1 set", "priority": "Medium"},
        ],
        "first_aid": [
            "If clothing catches fire: STOP, DROP, and ROLL; smother flames with a heavy blanket.",
            "Cool minor/moderate thermal burns with cool running water for 20 minutes; do NOT apply ice, butter, or toothpaste.",
            "Move smoke-inhalation victims to fresh air immediately and monitor breathing until paramedics arrive.",
        ],
    },
    "Cyclone": {
        "keywords": {
            "cyclone": 5, "hurricane": 5, "typhoon": 5, "gale": 4, "storm surge": 5,
            "high wind": 4, "uprooted": 3, "coastal": 2, "tornado": 5, "gusts": 3,
        },
        "posture": "Shelter in Reinforced Interior Room or Cyclone Shelter",
        "actions": [
            "Move to an interior windowless room, stairwell, or designated cyclone shelter on a lower safe level (above surge zone).",
            "Secure or bring indoors loose outdoor objects, LPG cylinders, and reinforce windows if time permits.",
            "Unplug non-essential electronics and charge phones/power banks before grid failure.",
            "Monitor official meteorological bulletins; do not assume the storm has ended during the calm eye.",
        ],
        "warnings": [
            "Do NOT venture outside during the calm eye of the cyclone — violent winds reverse suddenly.",
            "Stay far away from coastal beaches, seawalls, glass windows, and large trees.",
            "Avoid driving until roads are cleared of downed power cables and debris.",
        ],
        "resources": [
            {"item": "Cyclone Shelter Logistics & Backup Generators", "quantity": "2 units", "priority": "Critical"},
            {"item": "Tree Clearing Chainsaws & Road Crews", "quantity": "2 teams", "priority": "High"},
            {"item": "Emergency Food Rations & Clean Water", "quantity": "100 kits", "priority": "High"},
            {"item": "Satellite / VHF Emergency Comms Relay", "quantity": "1 unit", "priority": "Medium"},
        ],
        "first_aid": [
            "Treat flying-debris lacerations with firm sterile pressure; immobilize suspected fractures.",
            "Check vulnerable elderly and children for hypothermia from wind-driven rain.",
        ],
    },
    "Landslide": {
        "keywords": {
            "landslide": 5, "mudslide": 5, "rockfall": 4, "slope": 3, "hill": 2,
            "debris flow": 5, "road blocked": 2, "boulder": 3, "mud": 2,
        },
        "posture": "Evacuate Slope Path Perpendicularly to Stable Ground",
        "actions": [
            "Move rapidly out of the path of the slide — travel sideways/perpendicular away from valleys and drainage channels.",
            "Alert neighbors downstream and block traffic from approaching the unstable road segment.",
            "Watch for secondary slides and sudden changes in stream water clarity or rumbling sounds.",
        ],
        "warnings": [
            "Do NOT attempt to cross active mudflows or steep saturated slopes.",
            "Do NOT park or shelter directly beneath steep embankments or retaining walls.",
        ],
        "resources": [
            {"item": "Earthmoving Excavator & Heavy Loader", "quantity": "2 units", "priority": "Critical"},
            {"item": "K9 & Acoustic Search Team", "quantity": "1 squad", "priority": "Critical"},
            {"item": "Ambulance & Trauma Stretchers", "quantity": "2 units", "priority": "High"},
        ],
        "first_aid": [
            "Clear airway of mud/debris gently before assessing breathing.",
            "Treat crush injuries carefully and alert medical crews about prolonged compression risk.",
        ],
    },
    "Medical Emergency": {
        "keywords": {
            "injured": 3, "bleeding": 4, "unconscious": 5, "cardiac": 5, "heart attack": 5,
            "stroke": 5, "ambulance": 4, "fracture": 3, "medical": 3, "casualty": 4,
            "choking": 5, "seizure": 4, "overdose": 4,
        },
        "posture": "Stabilize Airway/Bleeding & Clear Ambulance Access",
        "actions": [
            "Call emergency medical services immediately and send someone to guide the ambulance at the nearest main junction.",
            "Check scene safety first, then assess responsiveness and breathing.",
            "Control severe bleeding with continuous direct pressure; place unconscious breathing patients in the recovery position.",
            "Gather patient medical conditions, medications, and allergies for paramedics.",
        ],
        "warnings": [
            "Do NOT give food, water, or oral medication to an unconscious or semi-conscious person.",
            "Do NOT move trauma patients unnecessarily if spinal injury is possible.",
        ],
        "resources": [
            {"item": "ALS Ambulance with Paramedic Crew", "quantity": "1 unit", "priority": "Critical"},
            {"item": "Trauma Dressing, Tourniquet & Oxygen Kit", "quantity": "2 kits", "priority": "Critical"},
            {"item": "Automated External Defibrillator (AED)", "quantity": "1 unit", "priority": "High"},
        ],
        "first_aid": [
            "Unresponsive & not breathing normally: start hard, fast chest compressions (100–120/min) in center of chest.",
            "Severe limb hemorrhage that won't stop with direct pressure: apply tourniquet 5–7 cm above wound.",
        ],
    },
    "Chemical / Hazmat": {
        "keywords": {
            "chemical": 5, "gas leak": 5, "toxic": 5, "hazmat": 5, "ammonia": 5,
            "chlorine": 5, "acid": 4, "fumes": 4, "spill": 4, "radiation": 5,
        },
        "posture": "Evacuate Upwind & Crosswind Immediately",
        "actions": [
            "Move immediately upwind and uphill away from the vapor cloud or spill area.",
            "If sheltering indoors is ordered: close all doors/windows, turn off HVAC/fans, and seal gaps with wet towels.",
            "Remove contaminated outer clothing carefully (cut rather than pull over head) and flush skin/eyes for 15+ minutes.",
        ],
        "warnings": [
            "Do NOT touch spilled liquids, inhale fumes, or enter low-lying basements/ditches where heavy gases collect.",
            "Do NOT create sparks, use phones inside explosive vapor zones, or attempt untrained neutralization.",
        ],
        "resources": [
            {"item": "HAZMAT Containment & Decontamination Unit", "quantity": "1 team", "priority": "Critical"},
            {"item": "Gas Detection & Air Monitoring Rig", "quantity": "1 unit", "priority": "Critical"},
            {"item": "Poison Control & Eye-Wash Medical Team", "quantity": "2 units", "priority": "High"},
        ],
        "first_aid": [
            "Flush exposed eyes continuously with clean lukewarm water for at least 15 minutes.",
            "Do NOT induce vomiting if a corrosive or toxic substance was ingested.",
        ],
    },
    "Infrastructure Collapse": {
        "keywords": {
            "bridge": 4, "power outage": 3, "transformer": 4, "road cave": 4, "sinkhole": 5,
            "wall collapsed": 5, "roof collapsed": 5, "rail": 3, "electrocution": 5,
        },
        "posture": "Establish 50m Exclusion Perimeter & Isolate Utilities",
        "actions": [
            "Evacuate the structure/zone immediately and establish a perimeter to keep bystanders and vehicles away.",
            "Report utility hazards (live wires, ruptured water/gas mains) to municipal control immediately.",
            "Document structural hazard boundaries without entering unstable zones.",
        ],
        "warnings": [
            "Do NOT touch metal fences, wet ground, or vehicles near fallen power lines.",
            "Do NOT approach sinkhole edges or compromised bridge spans.",
        ],
        "resources": [
            {"item": "Structural Engineering & Rescue Unit", "quantity": "1 squad", "priority": "Critical"},
            {"item": "Utility Isolation Crew (Power / Gas)", "quantity": "1 team", "priority": "High"},
            {"item": "Traffic Diversion & Perimeter Barricades", "quantity": "10 sets", "priority": "Medium"},
        ],
        "first_aid": [
            "Never touch an electrocution victim until power source is confirmed shut off.",
            "Monitor for cardiac arrest and treat entry/exit burns cleanly once safe.",
        ],
    },
    "Thunderstorm / Lightning": {
        "keywords": {
            "lightning": 5, "thunderstorm": 5, "hail": 4, "thunder": 3, "squall": 4,
        },
        "posture": "Shelter Inside Enclosed Hard-Top Building or Metal Vehicle",
        "actions": [
            "Move indoors immediately into a grounded building or enclosed hard-top vehicle with windows shut.",
            "Unplug sensitive electronics and stay clear of plumbing pipes, corded appliances, and balconies.",
            "Wait at least 30 minutes after the last thunderclap before resuming outdoor activity.",
        ],
        "warnings": [
            "Do NOT shelter under isolated tall trees, open pavilions, or near metal towers/fences.",
            "Do NOT remain in open water, boats, or elevated ridges.",
        ],
        "resources": [
            {"item": "Emergency Medical Unit", "quantity": "1 unit", "priority": "High"},
            {"item": "Power Grid Line Restoration Crew", "quantity": "1 team", "priority": "Medium"},
        ],
        "first_aid": [
            "Lightning victims carry NO residual electric charge and are safe to touch immediately.",
            "If breathing/pulse has stopped, begin CPR immediately — prompt resuscitation saves lives.",
        ],
    },
    "Heatwave / Drought": {
        "keywords": {
            "heatwave": 5, "heatstroke": 5, "heat stroke": 5, "sunstroke": 5,
            "dehydration": 4, "extreme heat": 5, "drought": 4,
        },
        "posture": "Move Victims to Shade/Cooling Zone Immediately",
        "actions": [
            "Move affected individuals into air-conditioned or shaded, ventilated spaces immediately.",
            "Cool body rapidly using cool wet cloths, fanning, and ice/cold packs at neck, armpits, and groin.",
            "Provide cool water or Oral Rehydration Solution (ORS) if alert and able to swallow.",
        ],
        "warnings": [
            "Do NOT leave children, elderly, or pets in parked vehicles even for a minute.",
            "Do NOT force fluids into someone who is confused, vomiting, or unconscious (call ambulance for IV cooling).",
        ],
        "resources": [
            {"item": "Cooling Shelter & Mist Fans", "quantity": "2 units", "priority": "High"},
            {"item": "ORS Hydration Packs & Ambulance", "quantity": "50 kits", "priority": "High"},
        ],
        "first_aid": [
            "High body temp + confusion/no sweating = Heatstroke (medical emergency): cool aggressively and call 108/112.",
        ],
    },
    "Other": {
        "keywords": {},
        "posture": "Assess Scene Safety & Contact Emergency Dispatch",
        "actions": [
            "Ensure your personal safety first and move to a secure, visible location away from immediate danger.",
            "Contact local emergency services (112 / 911) with your exact GPS coordinates and landmark.",
            "Provide clear updates on number of people affected, visible injuries, and access blockages.",
        ],
        "warnings": [
            "Do NOT approach active hazards, unidentified spills, or unstable structures without rescue gear.",
            "Keep phone battery above 20% by dimming screen and disabling non-essential apps.",
        ],
        "resources": [
            {"item": "First Responder Reconnaissance Unit", "quantity": "1 unit", "priority": "High"},
            {"item": "Emergency Medical & Communications Kit", "quantity": "1 kit", "priority": "Medium"},
        ],
        "first_aid": [
            "Check scene safety, assess airway/breathing/bleeding, and keep injured people warm and calm.",
        ],
    },
}


def get_contacts_for_coords(lat: float | None, lon: float | None) -> list[dict[str, str]]:
    """Return regionally relevant emergency numbers based on approximate bounding box."""
    if lat is not None and lon is not None and 6.0 <= lat <= 37.5 and 68.0 <= lon <= 97.5:
        return INDIA_CONTACTS
    return GLOBAL_CONTACTS


def _score_disaster_type(text_lower: str, weather: dict[str, Any] | None) -> tuple[str, int]:
    best_type = "Other"
    best_score = 0
    for dtype, data in PLAYBOOKS.items():
        if dtype == "Other":
            continue
        score = 0
        for kw, weight in data["keywords"].items():
            if kw in text_lower:
                score += weight
        if score > best_score:
            best_score = score
            best_type = dtype

    # Weather-assisted hint when description is vague
    if best_type == "Other" and weather and weather.get("available"):
        precip = float(weather.get("precipitation_mm") or 0)
        wind = float(weather.get("wind_kmh") or 0)
        temp = float(weather.get("temperature_c") or 25)
        if precip >= 15:
            best_type, best_score = "Flood", 2
        elif wind >= 65:
            best_type, best_score = "Cyclone", 2
        elif temp >= 42:
            best_type, best_score = "Heatwave / Drought", 2

    return best_type, best_score


def offline_triage(
    description: str,
    lat: float | None = None,
    lon: float | None = None,
    people_affected: int = 1,
    injuries_reported: bool = False,
    trapped_reported: bool = False,
    weather_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministic zero-dependency emergency triage for offline/low-connectivity zones."""
    text = (description or "").strip()
    text_lower = text.lower()

    disaster_type, kw_score = _score_disaster_type(text_lower, weather_snapshot)
    playbook = PLAYBOOKS.get(disaster_type, PLAYBOOKS["Other"])

    # Compute severity & composite risk score (0-100)
    score = 35
    if disaster_type in ("Earthquake", "Fire", "Chemical / Hazmat", "Cyclone", "Infrastructure Collapse"):
        score += 18
    elif disaster_type in ("Flood", "Landslide", "Medical Emergency"):
        score += 15

    critical_terms = [
        "trapped", "collapsed", "unconscious", "not breathing", "dying", "critical",
        "urgent", "explosion", "engulfed", "submerged", "roof", "multiple", "dead",
        "severe", "heavy bleeding", "panic", "sos", "help immediately",
    ]
    high_terms = ["injured", "damage", "blocked", "rising", "smoke", "emergency", "rescue", "struck", "broken"]
    low_terms = ["minor", "small", "drill", "test", "monitoring", "mild", "light", "resolved"]

    crit_hits = sum(1 for t in critical_terms if t in text_lower)
    high_hits = sum(1 for t in high_terms if t in text_lower)
    low_hits = sum(1 for t in low_terms if t in text_lower)

    score += crit_hits * 12 + high_hits * 7 - low_hits * 14
    if trapped_reported:
        score += 22
    if injuries_reported:
        score += 16
    if people_affected >= 10:
        score += 15
    elif people_affected >= 3:
        score += 8

    if weather_snapshot and weather_snapshot.get("available"):
        if float(weather_snapshot.get("precipitation_mm") or 0) >= 10 and disaster_type in ("Flood", "Landslide"):
            score += 8
        if float(weather_snapshot.get("wind_kmh") or 0) >= 50 and disaster_type in ("Cyclone", "Fire"):
            score += 8

    risk_score = max(15, min(98, score))

    if risk_score >= 82 or trapped_reported:
        severity = "Critical"
    elif risk_score >= 62 or injuries_reported:
        severity = "High"
    elif risk_score >= 38:
        severity = "Medium"
    else:
        severity = "Low"

    # Scale resource quantities with people affected
    scale = max(1, (people_affected + 4) // 5)
    resources = []
    for r in playbook["resources"]:
        resources.append({
            "item": r["item"],
            "quantity": f"{r['quantity']} (×{scale} scale)" if scale > 1 else r["quantity"],
            "priority": r["priority"],
        })
    if injuries_reported and not any("Ambulance" in r["item"] for r in resources):
        resources.insert(0, {"item": "ALS Medical Ambulance", "quantity": f"{scale} unit(s)", "priority": "Critical"})
    if trapped_reported and not any("Search" in r["item"] or "Rescue" in r["item"] for r in resources):
        resources.insert(0, {"item": "Search & Rescue (SAR) Extraction Team", "quantity": "1 squad", "priority": "Critical"})

    confidence = 0.88 if kw_score >= 4 else (0.74 if kw_score >= 2 else 0.58)
    vague_input = len(text.split()) < 3 and kw_score == 0

    if vague_input:
        summary = (
            "Limited incident detail provided. Offline triage protocol activated with baseline emergency life-safety steps; "
            "add specific hazard symptoms, injuries, or an image for sharper dispatch sizing."
        )
    else:
        summary = (
            f"Offline NLP triage classified this incident as {disaster_type} ({severity} severity, risk {risk_score}/100) "
            f"affecting ~{people_affected} person(s). Immediate posture: {playbook['posture']}."
        )

    return {
        "disaster_type": disaster_type,
        "severity": severity,
        "risk_score": risk_score,
        "confidence": round(confidence, 2),
        "evacuation_posture": playbook["posture"],
        "summary": summary,
        "immediate_actions": list(playbook["actions"]),
        "critical_warnings": list(playbook["warnings"]),
        "resources_needed": resources,
        "first_aid_steps": list(playbook["first_aid"]),
        "emergency_contacts": get_contacts_for_coords(lat, lon),
    }


def offline_copilot_reply(report: Any, question: str) -> str:
    """Context-aware offline survival guidance when cloud/local LLMs are unreachable."""
    q = (question or "").lower()
    dtype = getattr(report, "disaster_type", "Emergency")
    severity = getattr(report, "severity", "High")
    playbook = PLAYBOOKS.get(dtype, PLAYBOOKS["Other"])

    if any(w in q for w in ("bleed", "blood", "wound", "cut", "fracture", "cpr", "breath", "unconscious", "burn")):
        steps = "\n".join(f"• {s}" for s in playbook["first_aid"])
        return (
            f"[Offline Survival Protocol — {dtype} / {severity}]\n"
            f"Immediate First Aid:\n{steps}\n"
            "• Call 112 / 108 (or 911) immediately if breathing is absent or bleeding does not slow after 5 minutes of firm pressure."
        )

    if any(w in q for w in ("evacuate", "roof", "stay", "shelter", "leave", "where", "safe")):
        actions = "\n".join(f"• {a}" for a in playbook["actions"][:3])
        warnings = "\n".join(f"• {w}" for w in playbook["warnings"][:2])
        return (
            f"[Offline Posture — {playbook['posture']}]\n"
            f"Recommended steps:\n{actions}\n\n"
            f"Avoid:\n{warnings}"
        )

    if any(w in q for w in ("trapped", "stuck", "debris", "rubble", "rescue", "signal")):
        return (
            "[Offline Trapped-Survivor Protocol]\n"
            "• Conserve oxygen and energy — avoid continuous shouting unless responders are audibly close.\n"
            "• Tap loudly on metal pipes, concrete slabs, or walls in sets of 3 rhythmic knocks.\n"
            "• Cover mouth and nose with cloth to filter dust; flash phone screen light intermittently to preserve battery."
        )

    if re.search(r"\b(kit|pack|bag|water|food|battery|phone)\b", q):
        return (
            "[Offline Emergency Go-Bag & Comms Checklist]\n"
            "• Enable phone Low Power Mode, lower screen brightness, and send one concise SMS with exact GPS coordinates to family/responders (SMS works on weaker signal than voice calls).\n"
            "• Priority items: potable water (3L/person), prescription meds, flashlight, whistle, IDs, cash, and power bank."
        )

    actions = "\n".join(f"• {a}" for a in playbook["actions"])
    return (
        f"[Offline Triage Assistant — {dtype} ({severity})]\n"
        f"Recommended posture: {playbook['posture']}\n"
        f"{actions}\n"
        "Ask about first aid, evacuation vs sheltering, trapped signaling, or nearest hospital routes for specific guidance."
    )
