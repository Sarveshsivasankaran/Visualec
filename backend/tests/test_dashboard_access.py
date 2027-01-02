import pytest
from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def remote(client):
    # Reuse the fixture's running application; do not start a second lifespan.
    test = TestClient(app, base_url="http://127.0.0.1:8000", client=("192.0.2.50", 50000))
    yield test
    test.close()


@pytest.mark.parametrize("path", ["/api/system/status", "/api/settings", "/docs"])
def test_lan_cannot_read_dashboard(remote, path):
    assert remote.get(path, headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 403


def test_lan_cannot_change_settings(client, remote):
    before = client.get("/api/settings").json()["activation_delay_seconds"]
    response = remote.put("/api/settings", json={"activation_delay_seconds": before + 1})
    assert response.status_code == 403
    assert client.get("/api/settings").json()["activation_delay_seconds"] == before


def test_lan_dashboard_ws_denied(remote):
    with pytest.raises(WebSocketDisconnect) as exc:
        with remote.websocket_connect("ws://127.0.0.1:8000/ws"):
            pass
    assert exc.value.code == 1008


def test_lan_authenticated_edge_still_connects(remote):
    with remote.websocket_connect("/ws/edge", headers={"x-device-token": "test-device-only", "Host": "192.0.2.1:8000"}) as ws:
        ws.send_json({"type": "hello", "protocol": 1, "input_width": 288, "input_height": 160})
        assert ws.receive_json()["type"] == "hello_ack"
        assert ws.receive_json()["type"] == "config"
    with pytest.raises(WebSocketDisconnect) as exc:
        with remote.websocket_connect("/ws/edge", headers={"x-device-token": "wrong"}) as ws:
            ws.receive_json()
    assert exc.value.code == 1008


def test_local_dashboard_and_valid_origin(client):
    assert client.get("/api/system/status").status_code == 200
    assert client.get("/api/settings", headers={"Origin": "http://localhost:5173"}).status_code == 200
    with client.websocket_connect("ws://127.0.0.1:8000/ws", headers={"Origin": "http://localhost:5173"}) as ws:
        assert "mode" in ws.receive_json()


def test_local_requests_with_foreign_host_or_origin_are_denied(client):
    assert client.get("/api/settings", headers={"Host": "untrusted.example"}).status_code == 403
    assert client.get("/api/settings", headers={"Origin": "https://untrusted.example"}).status_code == 403
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect("ws://127.0.0.1:8000/ws", headers={"Origin": "https://untrusted.example"}):
            pass
    assert exc.value.code == 1008


def test_only_configured_container_proxy_can_reach_dashboard(remote, monkeypatch):
    from app.main import settings as access_settings
    import app.dashboard_access as access

    monkeypatch.setattr(access_settings, "dashboard_proxy_host", "frontend")
    def resolve_frontend(host, *args, **kwargs):
        assert host == "frontend"
        return [(access.socket.AF_INET, access.socket.SOCK_STREAM, 0, "", ("192.0.2.50", 0))]

    monkeypatch.setattr(access.socket, "getaddrinfo", resolve_frontend)
    assert remote.get("/api/settings", headers={"Host": "localhost:5173"}).status_code == 200
    assert remote.get("/api/settings", headers={"Host": "localhost:5173", "Origin": "https://untrusted.example"}).status_code == 403
    another = TestClient(app, base_url="http://localhost:5173", client=("192.0.2.51", 50000))
    try:
        assert another.get("/api/settings", headers={"X-Forwarded-For": "192.0.2.50"}).status_code == 403
    finally:
        another.close()


def test_proxy_resolution_failure_denies_dashboard(remote, monkeypatch):
    from app.main import settings as access_settings
    import app.dashboard_access as access

    monkeypatch.setattr(access_settings, "dashboard_proxy_host", "frontend")
    def fail_resolution(*args, **kwargs):
        raise OSError("proxy unavailable")

    monkeypatch.setattr(access.socket, "getaddrinfo", fail_resolution)
    assert remote.get("/api/settings").status_code == 403
