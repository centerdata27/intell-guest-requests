import os

import pytest

os.environ["INTELL_DB"] = os.path.join(os.path.dirname(__file__), "test.db")
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("PLAYBOOK_API_URL", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.router import route  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True, scope="session")
def cleanup():
    yield
    if os.path.exists(os.environ["INTELL_DB"]):
        os.remove(os.environ["INTELL_DB"])


@pytest.mark.parametrize("msg,dept", [
    ("The TV won't turn on", "it"),
    ("wifi password?", "it"),
    ("two more towels please", "housekeeping"),
    ("toilet is clogged", "engineering"),
    ("I'm locked out of my room", "front_desk"),
    ("Necesito más toallas", "housekeeping"),
])
def test_routes_common_requests(msg, dept):
    assert route(msg).department == dept


def test_emergency_skips_ai_and_flags_human():
    d = route("I smell smoke near the elevator", use_ai=True)
    assert d.urgency == "emergency" and d.engine == "emergency" and d.needs_human


def test_unknown_message_goes_to_front_desk_for_review():
    d = route("hello there")
    assert d.department == "front_desk" and d.needs_human


def test_empty_message_rejected():
    assert client.post("/api/requests", json={"message": ""}).status_code == 422


def test_it_request_creates_playbook_ticket_and_reply():
    r = client.post("/api/requests", json={"message": "TV remote is dead", "room": "1204"})
    assert r.status_code == 200
    body = r.json()
    assert body["request"]["department"] == "it"
    assert body["request"]["external_ref"].startswith("PB-")
    assert "IT" in body["guest_reply"]


def test_spanish_guest_gets_spanish_reply():
    r = client.post("/api/requests", json={"message": "Necesito más toallas por favor", "room": "803"})
    assert "Gracias" in r.json()["guest_reply"]


def test_dashboard_list_filter_and_status_update():
    rid = client.post("/api/requests", json={"message": "AC not cooling", "room": "512"}).json()["request"]["id"]
    eng = client.get("/api/requests", params={"department": "engineering"}).json()
    assert any(r["id"] == rid for r in eng)
    assert client.patch(f"/api/requests/{rid}", json={"status": "done"}).json()["status"] == "done"
    assert client.patch(f"/api/requests/{rid}", json={"status": "bogus"}).status_code == 422


def test_spanish_emergency_reply_is_spanish():
    r = client.post("/api/requests", json={"message": "Hay humo en el pasillo", "room": "803"})
    body = r.json()
    assert body["request"]["urgency"] == "emergency"
    assert "alertamos" in body["guest_reply"]


def test_help_me_is_not_an_emergency():
    assert route("Can someone help me print my boarding pass?").urgency != "emergency"
