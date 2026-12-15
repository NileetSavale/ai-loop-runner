"""Pipelines (core/pipeline.py): the ones on the server (backend/pipelines/), and for a signed-in person, their own
(the website's Pipelines page) and the ones colleagues share with their company ("owner/name"). A person edits only
their own; anonymous local use edits the server's files."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from auth import get_optional_user, user_id
from core.pipeline import (PipelineError, company, delete, delete_for, load_for, names_for, save, save_for, set_shared,
                           shared_names, shared_with, user_names)
from core.workspace import HOSTED

router = APIRouter(prefix="/pipelines", tags=["pipelines"])


def _who(user: dict | None) -> tuple[str | None, str | None]:
    return (user_id(user), user.get("email")) if user else (None, None)


# Login like every other route on a hosted server; anonymous in local mode (ALLOW_ANONYMOUS)
@router.get("")
def list_pipelines(user: dict | None = Depends(get_optional_user)):
    """Every pipeline this person can run; one that doesn't load is listed with the reason, so it's visible.
    "owned" marks their own, which they can edit, "shared" the ones of theirs they share, and "shared_by" a
    colleague's. "can_share" says whether they have a company to share with."""
    uid, email = _who(user)
    about_one = _about(uid, email)
    out = []
    for name in names_for(uid, email):
        about = about_one(name)
        try:
            out.append({**load_for(name, uid, email).to_json(), **about})
        except PipelineError as e:
            out.append({"name": name, "error": str(e), **about})
    return out


def _about(uid: str | None, email: str | None):
    """Whose a pipeline is and who it's shared with, for this person."""
    mine = set(user_names(uid)) if uid else set()
    sharing = shared_names(uid) if uid else set()
    colleagues = shared_with(uid, email)
    return lambda name: {"owned": name in mine, "shared": name in sharing, "shared_by": colleagues.get(name),
                         "can_share": bool(company(email))}


class Sharing(BaseModel):
    shared: bool


# Before the {name:path} routes, so ".../sharing" isn't read as a pipeline's name
@router.put("/{name}/sharing")
def share_pipeline(name: str, body: Sharing, user: dict | None = Depends(get_optional_user)):
    """Share one of your pipelines with everyone on your work email's domain, or stop."""
    uid, email = _who(user)
    if not uid:
        raise HTTPException(status_code=401, detail="Sign in to share a pipeline.")
    try:
        set_shared(uid, email, name, body.shared)
    except PipelineError as e:
        raise HTTPException(status_code=404 if "no pipeline" in str(e) else 422, detail=str(e))
    return {"name": name, "shared": body.shared}


@router.get("/{name:path}")
def get_pipeline(name: str, user: dict | None = Depends(get_optional_user)):
    uid, email = _who(user)
    if name not in names_for(uid, email):
        raise HTTPException(status_code=404, detail=f"No pipeline {name!r}")
    try:
        return {**load_for(name, uid, email).to_json(), **_about(uid, email)(name)}
    except PipelineError as e:
        raise HTTPException(status_code=422, detail=str(e))


def _local_only():
    # A pipeline is a file on the server: on a hosted server, one user's edit would change every user's pipelines
    if HOSTED:
        raise HTTPException(status_code=403, detail="Pipelines can only be edited on a local Loop Runner.")


@router.put("/{name:path}")
def save_pipeline(name: str, body: dict, user: dict | None = Depends(get_optional_user)):
    """Check the pipeline and save it: as this person's own when signed in, else as backend/pipelines/<name>.yaml
    (local use only). The reason comes back if it can't run. A colleague's shared pipeline is copied, not edited."""
    try:
        if user:
            return {**save_for(user_id(user), name, body).to_json(), "owned": True}
        _local_only()
        return save(name, body).to_json()
    except PipelineError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.delete("/{name:path}")
def delete_pipeline(name: str, user: dict | None = Depends(get_optional_user)):
    try:
        if user:
            delete_for(user_id(user), name)
        else:
            _local_only()
            delete(name)
    except PipelineError as e:
        raise HTTPException(status_code=404 if "no pipeline" in str(e) else 422, detail=str(e))
    return {"deleted": name}
