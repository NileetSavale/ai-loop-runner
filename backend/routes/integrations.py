"""Linking a Jira site to a Loop Runner account.

On the website a person makes a one-time code (valid 15 minutes); in Jira's Project settings > Loop Runner they paste
it, and the Loop Runner for Jira server claims it for that site with its service credential (auth.SERVICE_TOKEN). From
then on the site's runs are that person's: their API key, their pipelines, their history. A site links to one
account; linking again moves it.

The other way round, from Jira: its admin presses Connect, the Jira server asks for a link request (/request), and the
website opens it; whoever signs in and accepts (/request/{token}/accept) gets the site."""
import secrets
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import select

from auth import SERVICE_USER, get_current_user, user_id
from database import get_session as db_session
from models import JiraLink, JiraLinkCode, JiraLinkRequest

router = APIRouter(prefix="/integrations/jira", tags=["integrations"])

CODE_LIFETIME = timedelta(minutes=15)
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I, to read and type


def linked_user(installation: str) -> str | None:
    return (linked_account(installation) or (None, ""))[0]


def linked_account(installation: str) -> tuple[str, str] | None:
    """The account a Jira site is linked to: its user id and the email it was linked with."""
    with db_session() as db:
        link = db.exec(select(JiraLink).where(JiraLink.installation == installation)).first()
        return (link.user_id, link.user_label) if link else None


def _person(user: dict) -> str:
    """A signed-in person, not the Jira server: only people make codes and see their links."""
    if user.get("service") or user_id(user) == SERVICE_USER:
        raise HTTPException(status_code=403, detail="Only a signed-in person can do this.")
    return user_id(user)


@router.post("/code")
def make_code(user: dict = Depends(get_current_user)):
    uid = _person(user)
    code = "".join(secrets.choice(CODE_LETTERS) for _ in range(8))
    expires = datetime.utcnow() + CODE_LIFETIME
    with db_session() as db:
        for old in db.exec(select(JiraLinkCode).where(JiraLinkCode.user_id == uid)):  # one live code per person
            db.delete(old)
        db.add(JiraLinkCode(code=code, user_id=uid, user_label=str(user.get("email") or ""), expires_at=expires))
        db.commit()
    return {"code": f"{code[:4]}-{code[4:]}", "expires_at": expires.isoformat() + "Z"}


class Claim(BaseModel):
    code: str = Field(min_length=8, max_length=12)
    installation: str = Field(min_length=10, max_length=200)
    site: str = Field("", max_length=200)


@router.post("/claim")
def claim(body: Claim, user: dict = Depends(get_current_user)):
    """The Jira server, for the site whose admin pasted the code."""
    if not user.get("service"):
        raise HTTPException(status_code=403, detail="Only Loop Runner for Jira can claim a code.")
    code = body.code.replace("-", "").replace(" ", "").upper()
    with db_session() as db:
        row = db.get(JiraLinkCode, code)
        if not row or row.expires_at < datetime.utcnow():
            raise HTTPException(status_code=404, detail="That code is wrong or has expired. Make a new one on the website.")
        link = db.exec(select(JiraLink).where(JiraLink.installation == body.installation)).first()
        link = link or JiraLink(id=str(uuid.uuid4()), installation=body.installation, user_id=row.user_id)
        link.user_id, link.user_label, link.site, link.created_at = row.user_id, row.user_label, body.site, datetime.utcnow()
        db.add(link)
        db.delete(row)
        db.commit()
        return {"linked": True, "user_label": link.user_label}


@router.get("/link")
def link_for(installation: str, user: dict = Depends(get_current_user)):
    """The Jira server: is this site linked, and to whom (for its settings page)."""
    if not user.get("service"):
        raise HTTPException(status_code=403, detail="Only Loop Runner for Jira can ask this.")
    with db_session() as db:
        link = db.exec(select(JiraLink).where(JiraLink.installation == installation)).first()
        return {"linked": bool(link), "user_label": link.user_label if link else ""}


@router.get("")
def my_links(user: dict = Depends(get_current_user)):
    uid = _person(user)
    with db_session() as db:
        return [{"id": l.id, "site": l.site, "created_at": l.created_at.isoformat() + "Z"}
                for l in db.exec(select(JiraLink).where(JiraLink.user_id == uid))]


@router.delete("/{link_id}")
def unlink(link_id: str, user: dict = Depends(get_current_user)):
    uid = _person(user)
    with db_session() as db:
        link = db.get(JiraLink, link_id)
        if not link or link.user_id != uid:
            raise HTTPException(status_code=404, detail="No such link")
        db.delete(link)
        db.commit()
    return {"unlinked": link_id}


class LinkRequest(BaseModel):
    installation: str = Field(min_length=10, max_length=200)
    site: str = Field("", max_length=200)


def _live_request(db, token: str) -> JiraLinkRequest:
    row = db.get(JiraLinkRequest, token)
    if not row or row.expires_at < datetime.utcnow():
        raise HTTPException(status_code=404, detail="This connect link is wrong or has expired. Press Connect in Jira again.")
    return row


@router.post("/request")
def request_link(body: LinkRequest, user: dict = Depends(get_current_user)):
    """The Jira server, when a site's admin presses Connect: a link for the website, good for one use."""
    if not user.get("service"):
        raise HTTPException(status_code=403, detail="Only Loop Runner for Jira can ask to connect a site.")
    token = secrets.token_urlsafe(24)
    with db_session() as db:
        db.add(JiraLinkRequest(token=token, installation=body.installation, site=body.site,
                               expires_at=datetime.utcnow() + CODE_LIFETIME))
        db.commit()
    return {"token": token}


@router.get("/request/{token}")
def show_request(token: str, user: dict = Depends(get_current_user)):
    _person(user)
    with db_session() as db:
        return {"site": _live_request(db, token).site}


@router.post("/request/{token}/accept")
def accept_request(token: str, user: dict = Depends(get_current_user)):
    uid = _person(user)
    with db_session() as db:
        row = _live_request(db, token)
        link = db.exec(select(JiraLink).where(JiraLink.installation == row.installation)).first()
        link = link or JiraLink(id=str(uuid.uuid4()), installation=row.installation, user_id=uid)
        link.user_id, link.user_label, link.site, link.created_at = uid, str(user.get("email") or ""), row.site, datetime.utcnow()
        db.add(link)
        db.delete(row)
        db.commit()
        return {"linked": True, "site": link.site}
