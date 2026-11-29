"""InTell router: turns a guest's free-text message into a routing decision.

Order of operations:
  1. Emergency check (plain keyword match, never waits on AI).
  2. AI classification (Claude) when ANTHROPIC_API_KEY is set.
  3. Rule-based fallback when there is no key or the AI call fails.
  4. Low-confidence results go to the front desk for a person to route.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass, asdict

DEPARTMENTS = {
    "it": "IT (Playbook)",
    "housekeeping": "Housekeeping",
    "engineering": "Engineering",
    "front_desk": "Front desk",
}

URGENCY_LEVELS = ["low", "normal", "high", "emergency"]

CONFIDENCE_THRESHOLD = float(os.getenv("INTELL_CONFIDENCE_THRESHOLD", "0.6"))

# Phrases that page a person immediately, in English and Spanish.
EMERGENCY_TERMS = [
    "fire", "smoke", "smell gas", "gas leak", "medical", "ambulance", "heart attack",
    "can't breathe", "cant breathe", "not breathing", "unconscious", "bleeding",
    "flood", "flooding", "intruder", "someone broke in", "call 911", "emergency",
    "fuego", "incendio", "humo", "fuga de gas", "ambulancia", "no puede respirar",
    "no puedo respirar", "inconsciente", "sangrando", "inundacion", "emergencia",
    "ayuda urgente",
]

# Keyword rules for the fallback classifier: department -> (category, keywords).
RULES: dict[str, list[tuple[str, list[str]]]] = {
    "it": [
        ("tv", ["tv", "television", "remote", "channel", "netflix", "chromecast",
                "screen", "hdmi", "streaming", "television", "tele", "control remoto",
                "canal"]),
        ("wifi", ["wifi", "wi-fi", "internet", "network", "connect", "password",
                  "ethernet", "signal", "red", "conexion", "contrasena"]),
        ("phone", ["phone", "telephone", "voicemail", "dial", "telefono"]),
        ("device", ["tablet", "ipad", "printer", "print", "bluetooth", "speaker",
                    "charger", "usb", "laptop", "keycard reader", "impresora",
                    "cargador", "imprimir", "altavoz"]),
    ],
    "housekeeping": [
        ("linens", ["towel", "towels", "sheets", "pillow", "pillows", "blanket",
                    "robe", "slippers", "toalla", "toallas", "sabanas", "almohada",
                    "almohadas", "manta", "cobija", "bata"]),
        ("amenities", ["toothbrush", "toothpaste", "shampoo", "soap", "toilet paper",
                       "tissues", "razor", "conditioner", "lotion", "cepillo",
                       "pasta de dientes", "champu", "jabon", "papel higienico"]),
        ("cleaning", ["clean", "cleaning", "dirty", "trash", "garbage", "vacuum",
                      "turndown", "make up the room", "stain", "limpiar", "limpieza",
                      "sucio", "sucia", "basura"]),
        ("laundry", ["laundry", "dry cleaning", "iron", "ironing", "pressing",
                     "pressed", "press my", "steam", "lavanderia", "planchar", "plancha"]),
    ],
    "engineering": [
        ("hvac", ["ac", "a/c", "air conditioning", "air conditioner", "heat", "heater",
                  "heating", "thermostat", "too hot", "too cold", "freezing",
                  "aire acondicionado", "calefaccion", "termostato", "mucho calor",
                  "mucho frio"]),
        ("plumbing", ["leak", "leaking", "toilet", "clogged", "drain", "shower",
                      "faucet", "sink", "water pressure", "hot water", "bathtub",
                      "fuga", "inodoro", "ducha", "lavabo", "agua caliente", "tapado"]),
        ("electrical", ["light", "lights", "lamp", "bulb", "outlet", "power",
                        "socket", "electricity", "luz", "luces", "lampara", "enchufe",
                        "electricidad"]),
        ("room_repair", ["door", "lock", "window", "curtain", "curtains", "stuck", "blinds", "safe",
                         "minibar fridge", "fridge", "broken", "noise", "noisy",
                         "puerta", "cerradura", "ventana", "cortina", "caja fuerte",
                         "roto", "rota", "ruido", "nevera"]),
    ],
    "front_desk": [
        ("billing", ["bill", "invoice", "charge", "charged", "receipt", "payment",
                     "refund", "folio", "factura", "cobro", "cargo", "recibo", "pago"]),
        ("checkout", ["check out", "checkout", "late checkout", "check in",
                      "check-in", "extend", "extra night", "salida", "extender",
                      "noche extra"]),
        ("concierge", ["restaurant", "reservation", "taxi", "car", "tickets", "spa",
                       "recommend", "recommendation", "directions", "airport", "tour",
                       "dinner", "restaurante", "reserva", "aeropuerto",
                       "recomendacion", "cena"]),
        ("dining", ["room service", "breakfast", "food", "menu", "order", "coffee",
                    "wine", "hungry", "desayuno", "comida", "servicio a la habitacion",
                    "cafe", "pedir"]),
        ("keys", ["key", "keycard", "locked out", "room key", "llave", "tarjeta"]),
    ],
}

HIGH_URGENCY_TERMS = [
    "urgent", "asap", "right now", "immediately", "locked out", "no hot water",
    "won't stop", "overflowing", "urgente", "ahora mismo", "inmediatamente",
]
LOW_URGENCY_TERMS = [
    "whenever", "no rush", "tomorrow", "later", "when you can", "cuando puedan",
    "manana", "sin prisa",
]


@dataclass
class RoutingDecision:
    department: str
    department_label: str
    category: str
    urgency: str
    confidence: float
    summary: str
    language: str
    engine: str          # "emergency", "ai", or "rules"
    needs_human: bool
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def _normalize(text: str) -> str:
    """Lowercase and strip accents so 'Inundación' matches 'inundacion'."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _contains(text: str, term: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", text) is not None


def _guess_language(text: str) -> str:
    spanish_markers = ["por favor", "gracias", "necesito", "no funciona", "habitacion",
                       "hola", "quiero", "puede", "esta", "mas", "toallas", "hay", "el", "los",
                       "las", "del", "mi", "tengo", "pueden", "habitacion"]
    t = _normalize(text)
    hits = sum(_contains(t, m) for m in spanish_markers)
    return "es" if hits >= 1 or any(c in text for c in "ñ¿¡") else "en"


def _urgency_from_text(text: str) -> str:
    if any(_contains(text, t) for t in HIGH_URGENCY_TERMS):
        return "high"
    if any(_contains(text, t) for t in LOW_URGENCY_TERMS):
        return "low"
    return "normal"


def check_emergency(message: str) -> str | None:
    """Return the matched emergency term, or None."""
    t = _normalize(message)
    for term in EMERGENCY_TERMS:
        if _contains(t, _normalize(term)):
            return term
    return None


def classify_with_rules(message: str) -> RoutingDecision:
    t = _normalize(message)
    scores: dict[tuple[str, str], int] = {}
    for dept, cats in RULES.items():
        for cat, words in cats:
            score = sum(len(w.split()) for w in words if _contains(t, _normalize(w)))
            if score:
                scores[(dept, cat)] = score

    language = _guess_language(message)
    urgency = _urgency_from_text(t)

    if not scores:
        return RoutingDecision(
            department="front_desk", department_label=DEPARTMENTS["front_desk"],
            category="general", urgency=urgency, confidence=0.3,
            summary=message.strip()[:120], language=language, engine="rules",
            needs_human=True, reason="No known keywords; sent to front desk to route.",
        )

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    (dept, cat), best = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0
    total = sum(scores.values())
    # Confidence: share of keyword weight the winner holds, nudged down on ties.
    confidence = round(min(0.95, 0.5 + 0.45 * (best / total) - (0.15 if best == runner_up else 0)), 2)

    return RoutingDecision(
        department=dept, department_label=DEPARTMENTS[dept], category=cat,
        urgency=urgency, confidence=confidence, summary=message.strip()[:120],
        language=language, engine="rules", needs_human=False,
        reason=f"Matched {cat} keywords.",
    )


AI_SYSTEM_PROMPT = """You route hotel guest requests to the right department.
Departments:
- it: TVs, remotes, streaming, Wi-Fi/internet, room phones, tablets, printers, chargers, Bluetooth.
- housekeeping: towels, linens, pillows, amenities (toiletries), cleaning, trash, turndown, laundry.
- engineering: heating/AC, plumbing, leaks, toilets, showers, lights, power outlets, doors, locks, windows, safes, broken fixtures, noise from equipment.
- front_desk: billing, check-in/out, keys/locked out, concierge, reservations, transport, room service/dining, anything unclear.
Urgency: low, normal, high, emergency (danger to people or property).
Guests may write in any language (often English or Spanish).
Reply with ONLY a JSON object:
{"department": "...", "category": "short_snake_case", "urgency": "...",
 "confidence": 0.0-1.0, "summary": "one short English sentence for staff",
 "language": "ISO code", "reason": "why this department"}"""


def classify_with_ai(message: str, room: str | None) -> RoutingDecision:
    import anthropic  # imported lazily so the app runs without the SDK configured

    client = anthropic.Anthropic()
    model = os.getenv("INTELL_MODEL", "claude-haiku-5-5")
    user = f"Room: {room or 'unknown'}\nGuest message: {message}"
    resp = client.messages.create(
        model=model, max_tokens=300, system=AI_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user}],
    )
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError(f"AI reply had no JSON: {text[:200]}")
    data = json.loads(match.group(0))

    dept = data.get("department", "front_desk")
    if dept not in DEPARTMENTS:
        dept = "front_desk"
    urgency = data.get("urgency", "normal")
    if urgency not in URGENCY_LEVELS:
        urgency = "normal"
    return RoutingDecision(
        department=dept, department_label=DEPARTMENTS[dept],
        category=str(data.get("category", "general")),
        urgency=urgency, confidence=float(data.get("confidence", 0.5)),
        summary=str(data.get("summary", message[:120])),
        language=str(data.get("language", _guess_language(message))),
        engine="ai", needs_human=False, reason=str(data.get("reason", "")),
    )


def route(message: str, room: str | None = None, use_ai: bool | None = None) -> RoutingDecision:
    """Main entry point: decide where a guest message goes."""
    message = (message or "").strip()
    if not message:
        raise ValueError("Message is empty")

    term = check_emergency(message)
    if term:
        return RoutingDecision(
            department="front_desk", department_label=DEPARTMENTS["front_desk"],
            category="emergency", urgency="emergency", confidence=1.0,
            summary=f"EMERGENCY reported: {message[:100]}",
            language=_guess_language(message), engine="emergency", needs_human=True,
            reason=f'Emergency phrase "{term}" detected; staff paged immediately.',
        )

    if use_ai is None:
        use_ai = bool(os.getenv("ANTHROPIC_API_KEY"))

    decision = None
    if use_ai:
        try:
            decision = classify_with_ai(message, room)
        except Exception as exc:  # network, quota, bad JSON: fall back, don't fail the guest
            decision = classify_with_rules(message)
            decision.reason += f" (AI unavailable: {type(exc).__name__})"
    if decision is None:
        decision = classify_with_rules(message)

    if decision.confidence < CONFIDENCE_THRESHOLD and decision.department != "front_desk":
        decision.reason += (f" Low confidence ({decision.confidence}); front desk will "
                            f"confirm before it goes to {decision.department_label}.")
        decision.needs_human = True
    return decision
