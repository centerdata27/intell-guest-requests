"""InTell API: guest requests in, routed tickets out.

Run:  uvicorn app.main:app --reload
Guest page:  http://localhost:8000/?room=1204
Dashboard:   http://localhost:8000/dashboard
API docs:    http://localhost:8000/docs
"""

from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import connectors, store
from .router import DEPARTMENTS, route

STATIC = os.path.join(os.path.dirname(__file__), "static")

app = FastAPI(title="InTell", description="Guest request router for hotels", version="0.1.0")
store.init_db()

GUEST_REPLIES = {
    "en": {
        "emergency": "We've alerted our team right now. If you are in danger, call 911 or dial 0 from your room phone.",
        "normal": "Thanks! {dept} has your request and will be with you in about {eta} minutes.",
        "human": "Thanks! Our front desk is reviewing your request and will follow up shortly.",
    },
    "es": {
        "emergency": "Ya alertamos a nuestro equipo. Si está en peligro, llame al 911 o marque 0 desde el teléfono de su habitación.",
        "normal": "¡Gracias! {dept} recibió su solicitud y llegará en unos {eta} minutos.",
        "human": "¡Gracias! Recepción está revisando su solicitud y le contactará en breve.",
    },
}


class GuestRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    room: str | None = Field(None, max_length=10)
    guest_name: str | None = Field(None, max_length=80)


class StatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(open|in_progress|done)$")


def _guest_reply(decision: dict, eta: int) -> str:
    lang = "es" if decision["language"].startswith("es") else "en"
    t = GUEST_REPLIES[lang]
    if decision["urgency"] == "emergency":
        return t["emergency"]
    if decision["needs_human"]:
        return t["human"]
    return t["normal"].format(dept=decision["department_label"].replace(" (Playbook)", ""), eta=eta)


@app.post("/api/requests")
def create_request(req: GuestRequest):
    try:
        decision = route(req.message, req.room).to_dict()
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    ref, delivery = connectors.deliver(req.room, req.message, decision)
    saved = store.save_request(req.room, req.guest_name, req.message, decision, ref, delivery)
    return {
        "request": saved,
        "guest_reply": _guest_reply(decision, delivery["eta_minutes"]),
    }


@app.post("/api/route")
def preview_route(req: GuestRequest):
    """Classify only (no ticket created). Handy for testing and evals."""
    return route(req.message, req.room).to_dict()


@app.get("/api/requests")
def get_requests(department: str | None = None, status: str | None = None):
    if department and department not in DEPARTMENTS:
        raise HTTPException(400, f"Unknown department. Use one of: {', '.join(DEPARTMENTS)}")
    return store.list_requests(department, status)


@app.get("/api/requests/{rid}")
def get_request(rid: str):
    r = store.get_request(rid)
    if not r:
        raise HTTPException(404, "Request not found")
    return r


@app.patch("/api/requests/{rid}")
def set_status(rid: str, body: StatusUpdate):
    r = store.update_status(rid, body.status)
    if not r:
        raise HTTPException(404, "Request not found")
    return r


@app.get("/api/departments")
def departments():
    return DEPARTMENTS


@app.get("/api/health")
def health():
    return {"ok": True, "ai_enabled": bool(os.getenv("ANTHROPIC_API_KEY")),
            "playbook_connected": bool(os.getenv("PLAYBOOK_API_URL"))}


@app.get("/")
def guest_page():
    return FileResponse(os.path.join(STATIC, "index.html"))


@app.get("/dashboard")
def dashboard_page():
    return FileResponse(os.path.join(STATIC, "dashboard.html"))
