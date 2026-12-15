"""Linking a Jira site to an account (routes/integrations.py) and the Jira server's service credential (auth.py)."""
import uuid
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import auth


@pytest.fixture
def client(monkeypatch):
    from database import init_db
    from main import app
    init_db()  # the link tables (TestClient without a with-block skips startup)
    monkeypatch.setattr(auth, "SERVICE_TOKEN", "service-secret")
    person = {"sub": f"user-{uuid.uuid4()}", "email": "ana@example.com"}
    monkeypatch.setattr(auth, "resolve_user", lambda token: person if token == "person" else None)
    c = TestClient(app)
    c.person = person
    return c


PERSON = {"authorization": "Bearer person"}
SERVICE = {"authorization": "Bearer service-secret"}


def site(installation):
    return {**SERVICE, "x-loop-runner-installation": installation}


def test_a_person_links_a_site_and_its_requests_become_theirs(client):
    installation = f"ari:cloud:ecosystem::installation/{uuid.uuid4()}"
    code = client.post("/integrations/jira/code", headers=PERSON).json()["code"]
    assert len(code) == 9 and code[4] == "-"
    assert client.get(f"/integrations/jira/link?installation={installation}", headers=SERVICE).json() == {"linked": False, "user_label": ""}
    claimed = client.post("/integrations/jira/claim", headers=SERVICE, json={"code": code.lower(), "installation": installation, "site": "https://acme.atlassian.net"})
    assert claimed.json() == {"linked": True, "user_label": "ana@example.com"}
    assert client.get(f"/integrations/jira/link?installation={installation}", headers=SERVICE).json()["linked"] is True
    assert [l["site"] for l in client.get("/integrations/jira", headers=PERSON).json()] == ["https://acme.atlassian.net"]
    # the site's requests now act as the person: their pipelines show up for it
    doc = {"start": "fix", "steps": {"fix": {"kind": "fix", "model": "cheap", "on_pass": "done", "on_fail": "done"}}}
    assert client.put("/pipelines/anas-pipeline", json=doc, headers=PERSON).status_code == 200
    assert "anas-pipeline" in {p["name"] for p in client.get("/pipelines", headers=site(installation)).json()}
    # an unlinked site is the service's own, and doesn't see them
    assert "anas-pipeline" not in {p["name"] for p in client.get("/pipelines", headers=site("ari:other")).json()}
    # a code works once
    assert client.post("/integrations/jira/claim", headers=SERVICE, json={"code": code, "installation": installation}).status_code == 404
    link_id = client.get("/integrations/jira", headers=PERSON).json()[0]["id"]
    assert client.delete(f"/integrations/jira/{link_id}", headers=PERSON).status_code == 200
    assert client.get(f"/integrations/jira/link?installation={installation}", headers=SERVICE).json()["linked"] is False


def test_only_people_make_codes_and_only_the_jira_server_claims_them(client):
    assert client.post("/integrations/jira/code", headers=SERVICE).status_code == 403
    assert client.post("/integrations/jira/code").status_code == 401
    code = client.post("/integrations/jira/code", headers=PERSON).json()["code"]
    assert client.post("/integrations/jira/claim", headers=PERSON, json={"code": code, "installation": "ari:x:1234567890"}).status_code == 403
    assert client.get("/integrations/jira/link?installation=ari:x", headers=PERSON).status_code == 403
    assert client.post("/integrations/jira/claim", headers={"authorization": "Bearer guess"}, json={"code": code, "installation": "ari:x:1234567890"}).status_code == 401


def test_an_expired_or_wrong_code_is_refused(client):
    from database import get_session as db_session
    from models import JiraLinkCode
    code = client.post("/integrations/jira/code", headers=PERSON).json()["code"]
    with db_session() as db:
        row = db.get(JiraLinkCode, code.replace("-", ""))
        row.expires_at = datetime.utcnow() - timedelta(minutes=1)
        db.add(row)
        db.commit()
    assert client.post("/integrations/jira/claim", headers=SERVICE, json={"code": code, "installation": "ari:x:1234567890"}).status_code == 404
    assert client.post("/integrations/jira/claim", headers=SERVICE, json={"code": "ZZZZ-ZZZZ", "installation": "ari:x:1234567890"}).status_code == 404


def test_without_a_service_token_set_nothing_counts_as_the_service(monkeypatch, client):
    monkeypatch.setattr(auth, "SERVICE_TOKEN", "")
    assert client.post("/integrations/jira/claim", headers={"authorization": "Bearer "}, json={"code": "AAAA-AAAA", "installation": "ari:x:1234567890"}).status_code in (401, 403)


def test_a_person_gets_a_few_runs_at_a_time_and_a_few_dozen_a_day(monkeypatch):
    from fastapi import HTTPException
    from database import get_session as db_session, init_db
    from models import Session
    import routes.sessions as sessions
    init_db()
    uid = f"user-{uuid.uuid4()}"
    monkeypatch.setattr(sessions, "MAX_RUNNING_PER_USER", 2)
    monkeypatch.setattr(sessions, "MAX_DAILY_PER_USER", 3)

    def add(status):
        with db_session() as db:
            db.add(Session(id=str(uuid.uuid4()), user_id=uid, name="s", repo_path="/x", verify_command="true", status=status))
            db.commit()
    sessions._within_limits(uid)  # none yet
    add("running"); add("running")
    with pytest.raises(HTTPException) as busy:
        sessions._within_limits(uid)
    assert busy.value.status_code == 429 and "runs going" in busy.value.detail
    with db_session() as db:
        for s in db.exec(sessions.select(Session).where(Session.user_id == uid)):
            s.status = "passed"
            db.add(s)
        db.commit()
    add("passed")
    with pytest.raises(HTTPException) as daily:
        sessions._within_limits(uid)
    assert "today" in daily.value.detail


def test_open_signups_let_any_signed_in_person_in(monkeypatch):
    from fastapi import HTTPException
    monkeypatch.setattr(auth, "ALLOW_ANONYMOUS", False)
    monkeypatch.setattr(auth, "ALLOWED_USER_IDS", set())
    monkeypatch.setattr(auth, "_decode", lambda token: {"sub": "someone-new"})
    monkeypatch.setattr(auth, "OPEN_SIGNUPS", False)
    with pytest.raises(HTTPException) as gate:
        auth.resolve_user("t")
    assert gate.value.status_code == 403
    monkeypatch.setattr(auth, "OPEN_SIGNUPS", True)
    assert auth.resolve_user("t")["sub"] == "someone-new"


def test_a_site_asks_to_connect_from_jira_and_whoever_signs_in_and_accepts_gets_it(client):
    installation = f"ari:cloud:ecosystem::installation/{uuid.uuid4()}"
    assert client.post("/integrations/jira/request", headers=PERSON, json={"installation": installation}).status_code == 403
    token = client.post("/integrations/jira/request", headers=SERVICE, json={"installation": installation, "site": "https://acme.atlassian.net"}).json()["token"]
    assert client.get(f"/integrations/jira/request/{token}", headers=PERSON).json() == {"site": "https://acme.atlassian.net"}
    assert client.get(f"/integrations/jira/request/{token}", headers=SERVICE).status_code == 403  # a person accepts, not the server
    assert client.post(f"/integrations/jira/request/{token}/accept", headers=PERSON).json() == {"linked": True, "site": "https://acme.atlassian.net"}
    assert client.get(f"/integrations/jira/link?installation={installation}", headers=SERVICE).json() == {"linked": True, "user_label": "ana@example.com"}
    assert client.post(f"/integrations/jira/request/{token}/accept", headers=PERSON).status_code == 404  # once


def test_adding_a_key_answers_with_its_id(client):
    r = client.post("/keys", headers=PERSON, json={"provider": "anthropic", "api_key": "sk-ant-test-123", "label": "mine"})
    assert r.status_code == 200 and r.json()["provider"] == "anthropic" and r.json()["id"]
