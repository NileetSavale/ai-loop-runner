"""The admin portal can drive this Loop Runner with its token; other websites can't, websockets included."""
from fastapi.testclient import TestClient

import portal


def _client(tmp_path, monkeypatch):
    monkeypatch.setattr(portal, "TOKEN_FILE", tmp_path / "portal-token")
    from main import app
    return TestClient(app), portal.portal_token()


PORTAL = "https://admin.getstampd.org"


def test_portal_needs_its_token(tmp_path, monkeypatch):
    client, token = _client(tmp_path, monkeypatch)
    unpaired = client.get("/health", headers={"Origin": PORTAL})
    assert unpaired.status_code == 401 and unpaired.headers["access-control-allow-origin"] == PORTAL  # readable by the portal
    assert client.get("/health", headers={"Origin": PORTAL, "x-loop-runner-token": "wrong"}).status_code == 401
    ok = client.get("/health", headers={"Origin": PORTAL, "x-loop-runner-token": token})
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == PORTAL


def test_other_websites_are_refused(tmp_path, monkeypatch):
    client, token = _client(tmp_path, monkeypatch)
    assert client.post("/sessions", headers={"Origin": "https://evil.example", "x-loop-runner-token": token}, json={}).status_code == 403


def test_no_origin_still_works(tmp_path, monkeypatch):
    client, _ = _client(tmp_path, monkeypatch)
    assert client.get("/health").status_code == 200  # the desktop app and curl on this machine


def test_preflight_allows_private_network(tmp_path, monkeypatch):
    client, _ = _client(tmp_path, monkeypatch)
    r = client.options("/sessions", headers={"Origin": PORTAL, "Access-Control-Request-Method": "POST",
                                             "Access-Control-Request-Headers": "x-loop-runner-token,content-type",
                                             "Access-Control-Request-Private-Network": "true"})
    assert r.status_code == 200 and r.headers.get("access-control-allow-private-network") == "true"


def test_websocket_from_another_site_is_closed(tmp_path, monkeypatch):
    import pytest
    from starlette.websockets import WebSocketDisconnect
    client, _ = _client(tmp_path, monkeypatch)
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/sessions/x", headers={"Origin": "https://evil.example"}) as ws:
            ws.receive_text()


def test_token_file_is_private(tmp_path, monkeypatch):
    _client(tmp_path, monkeypatch)
    assert oct((tmp_path / "portal-token").stat().st_mode & 0o777) == "0o600"
