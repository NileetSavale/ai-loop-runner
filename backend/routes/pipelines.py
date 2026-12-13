"""Pipelines (core/pipeline.py): the ones on the server (backend/pipelines/) and, for a signed-in person, their own
(the website's Pipelines page). A person edits only their own; anonymous local use edits the server's files."""
from fastapi import APIRouter, Depends, HTTPException

from auth import get_optional_user, user_id
from core.pipeline import PipelineError, delete, delete_for, load_for, names_for, save, save_for, user_names
from core.workspace import HOSTED

router = APIRouter(prefix="/pipelines", tags=["pipelines"])


# Login like every other route on a hosted server; anonymous in local mode (ALLOW_ANONYMOUS)
@router.get("")
def list_pipelines(user: dict | None = Depends(get_optional_user)):
    """Every pipeline this person can run; one that doesn't load is listed with the reason, so it's visible.
    "owned" marks their own, which they can edit."""
    uid = user_id(user) if user else None
    mine = set(user_names(uid)) if uid else set()
    out = []
    for name in names_for(uid):
        try:
            out.append({**load_for(name, uid).to_json(), "owned": name in mine})
        except PipelineError as e:
            out.append({"name": name, "error": str(e), "owned": name in mine})
    return out


@router.get("/{name}")
def get_pipeline(name: str, user: dict | None = Depends(get_optional_user)):
    uid = user_id(user) if user else None
    if name not in names_for(uid):
        raise HTTPException(status_code=404, detail=f"No pipeline {name!r}")
    try:
        return {**load_for(name, uid).to_json(), "owned": bool(uid) and name in user_names(uid)}
    except PipelineError as e:
        raise HTTPException(status_code=422, detail=str(e))


def _local_only():
    # A pipeline is a file on the server: on a hosted server, one user's edit would change every user's pipelines
    if HOSTED:
        raise HTTPException(status_code=403, detail="Pipelines can only be edited on a local Loop Runner.")


@router.put("/{name}")
def save_pipeline(name: str, body: dict, user: dict | None = Depends(get_optional_user)):
    """Check the pipeline and save it: as this person's own when signed in, else as backend/pipelines/<name>.yaml
    (local use only). The reason comes back if it can't run."""
    try:
        if user:
            return {**save_for(user_id(user), name, body).to_json(), "owned": True}
        _local_only()
        return save(name, body).to_json()
    except PipelineError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.delete("/{name}")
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
