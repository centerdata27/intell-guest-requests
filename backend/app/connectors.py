"""Connectors: deliver a routed request to the department's own system.

Each connector has one job: take a routed request and hand it to the system
that department already uses. In this demo:
  - IT goes to Playbook over HTTP if PLAYBOOK_API_URL is set, otherwise it
    is queued locally (so the demo works without Playbook running).
  - Other departments are queued on the InTell staff dashboard. In a real
    hotel you would add connectors for the PMS, work-order tool, Slack, etc.
  - Emergencies also trigger an alert hook (ALERT_WEBHOOK_URL, e.g. Slack/Teams).
"""

from __future__ import annotations

import os
import uuid

import httpx

ETA_MINUTES = {"it": 20, "housekeeping": 15, "engineering": 25, "front_desk": 10}


def _post(url: str, payload: dict, headers: dict | None = None) -> dict:
    r = httpx.post(url, json=payload, headers=headers or {}, timeout=5.0)
    r.raise_for_status()
    try:
        return r.json()
    except ValueError:
        return {}


def send_to_playbook(room, message, decision: dict) -> tuple[str, dict]:
    url = os.getenv("PLAYBOOK_API_URL")
    payload = {
        "source": "InTell",
        "room": room,
        "title": decision["summary"],
        "description": message,
        "category": decision["category"],
        "priority": decision["urgency"],
    }
    if not url:
        ref = "PB-LOCAL-" + uuid.uuid4().hex[:6].upper()
        return ref, {"channel": "playbook", "mode": "local_queue",
                     "note": "PLAYBOOK_API_URL not set; queued locally", "payload": payload}
    try:
        token = os.getenv("PLAYBOOK_API_TOKEN")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        data = _post(url, payload, headers)
        ref = str(data.get("ticket_id") or data.get("id") or "PB-" + uuid.uuid4().hex[:6].upper())
        return ref, {"channel": "playbook", "mode": "api", "status": "delivered"}
    except Exception as exc:
        ref = "PB-RETRY-" + uuid.uuid4().hex[:6].upper()
        return ref, {"channel": "playbook", "mode": "local_queue", "status": "retry_pending",
                     "error": f"{type(exc).__name__}: {exc}"[:200], "payload": payload}


def send_to_queue(room, message, decision: dict) -> tuple[str, dict]:
    dept = decision["department"]
    ref = dept[:3].upper() + "-" + uuid.uuid4().hex[:6].upper()
    return ref, {"channel": "dashboard_queue", "department": dept, "status": "queued"}


def send_alert(room, message, decision: dict) -> dict:
    url = os.getenv("ALERT_WEBHOOK_URL")
    text = f":rotating_light: InTell EMERGENCY, room {room or '?'}: {message}"
    if not url:
        return {"alert": "logged_only", "note": "ALERT_WEBHOOK_URL not set", "text": text}
    try:
        _post(url, {"text": text})
        return {"alert": "sent"}
    except Exception as exc:
        return {"alert": "failed", "error": f"{type(exc).__name__}"}


def deliver(room, message, decision: dict) -> tuple[str, dict]:
    if decision["department"] == "it":
        ref, info = send_to_playbook(room, message, decision)
    else:
        ref, info = send_to_queue(room, message, decision)
    if decision["urgency"] == "emergency":
        info["alert"] = send_alert(room, message, decision)
    info["eta_minutes"] = 0 if decision["urgency"] == "emergency" else ETA_MINUTES[decision["department"]]
    return ref, info
