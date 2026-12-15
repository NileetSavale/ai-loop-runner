"""Pipelines: a session's steps written as data instead of code, so which model does which step, and what happens
next on each outcome, can change without touching the engine.

A pipeline is a YAML file in backend/pipelines/:

    name: reviewed-cascade
    start: scout
    steps:
      scout:   {kind: scout, model: cheap, budget_usd: 0.05, next: cheap}
      cheap:   {kind: fix, model: cheap, on_pass: review, on_fail: escalated}
      review:  {kind: review, model: claude-sonnet-5-5, on_accept: done, on_reject: escalated}
      escalated: {kind: fix, model: main, undo: true, on_pass: done, on_fail: done}

Step kinds and the outcomes each one leads on:
- scout: a cheap model notes which code matters; `next`.
- fix: one model's verify-and-retry loop (run_loop); `on_pass` / `on_fail`. `undo: true` first resets the repo to the
  commit the session started from and hands the model what the earlier attempt tried.
- review: a second model reads the last fix's diff against the task; `on_accept` / `on_reject`.
- command: runs `run` (a shell command: a linter, a type checker, more tests) in the repo the way the session's own
  test command runs, in its sandbox if it has one; `on_pass` / `on_fail` by the exit code. It takes no model.
- approve: waits for a person to accept or reject the last fix (from the app, or POST /sessions/{id}/approval);
  `on_accept` / `on_reject`. No answer within `timeout_hours` (default 24) counts as a rejection. No model.

`model` is a model id, or `cheap` (the cheap model) or `main` (the session's own model). `done` ends the session.
A pipeline is checked when it is loaded: unknown kinds, models or fields, an edge to a missing step, a step nothing
reaches, and a cycle are refused with the reason. Cycles wait for a step budget, so every pipeline ends.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from providers.base import SUPPORTED_MODELS

PIPELINES = Path(__file__).resolve().parent.parent / "pipelines"
DONE = "done"
ALIASES = ("cheap", "main")
OUTCOMES = {"scout": ("next",), "fix": ("on_pass", "on_fail"), "review": ("on_accept", "on_reject"),
            "command": ("on_pass", "on_fail"), "approve": ("on_accept", "on_reject")}
OPTIONS = {"scout": {"budget_usd"}, "fix": {"undo"}, "review": set(), "command": {"run"}, "approve": {"timeout_hours"}}
NO_MODEL = {"command", "approve"}  # kinds that run no model
# The pipelines Loop Runner ships with: read-only, so the study's results stay reproducible and every user sees the same
BUILT_IN = {"reviewed-cascade", "quick", "careful", "with-approval"}
_MODELS = {m["id"] for models in SUPPORTED_MODELS.values() for m in models}


class PipelineError(ValueError):
    pass


@dataclass(frozen=True)
class Step:
    id: str
    kind: str
    model: str
    edges: dict[str, str]
    options: dict = field(default_factory=dict)

    def after(self, outcome: str) -> str:
        """The step that follows this outcome, or "done"."""
        return self.edges[outcome]


@dataclass(frozen=True)
class Pipeline:
    name: str
    start: str
    steps: dict[str, Step]
    description: str = ""

    def to_json(self) -> dict:
        return {"name": self.name, "description": self.description, "start": self.start,
                "built_in": self.name in BUILT_IN,
                "steps": [{"id": s.id, "kind": s.kind, "model": s.model, "edges": s.edges, "options": s.options}
                          for s in self.steps.values()]}


def parse(document: dict, source: str = "pipeline") -> Pipeline:
    """Build a pipeline from its YAML document, refusing anything the engine can't run as written."""
    def refuse(reason: str):
        raise PipelineError(f"{source}: {reason}")

    if not isinstance(document, dict):
        refuse("expected a mapping with name, start and steps")
    unknown = set(document) - {"name", "start", "steps", "description"}
    if unknown:
        refuse(f"unknown fields {sorted(unknown)}")
    name, start, raw = document.get("name"), document.get("start"), document.get("steps")
    if not isinstance(name, str) or not name:
        refuse("name is missing")
    if not isinstance(raw, dict) or not raw:
        refuse("steps is missing or empty")
    if DONE in raw:
        refuse(f'"{DONE}" ends a pipeline, so no step may be called that')

    steps: dict[str, Step] = {}
    for step_id, spec in raw.items():
        if not isinstance(spec, dict):
            refuse(f"step {step_id!r} is not a mapping")
        kind = spec.get("kind")
        if kind not in OUTCOMES:
            refuse(f"step {step_id!r} has kind {kind!r}; the kinds are {sorted(OUTCOMES)}")
        model = spec.get("model", "")
        if kind in NO_MODEL:
            if model:
                refuse(f"step {step_id!r} ({kind}) runs no model, so it takes none")
        elif model not in ALIASES and model not in _MODELS:
            refuse(f"step {step_id!r} has model {model!r}: use a supported model id, or cheap or main")
        timeout = spec.get("timeout_hours", 24)
        if kind == "approve" and not (isinstance(timeout, (int, float)) and 0 < timeout <= 24 * 30):
            refuse(f"step {step_id!r} (approve) timeout_hours must be a number of hours, at most 30 days")
        if kind == "command" and not (isinstance(spec.get("run"), str) and spec["run"].strip()):
            refuse(f"step {step_id!r} (command) needs `run`: the shell command to run in the repo")
        allowed = {"kind", "model", *OUTCOMES[kind], *OPTIONS[kind]}
        extra = set(spec) - allowed
        if extra:
            refuse(f"step {step_id!r} ({kind}) has unknown fields {sorted(extra)}; it takes {sorted(allowed)}")
        missing = [outcome for outcome in OUTCOMES[kind] if outcome not in spec]
        if missing:
            refuse(f"step {step_id!r} ({kind}) doesn't say where {missing} lead")
        steps[step_id] = Step(step_id, kind, model, {o: spec[o] for o in OUTCOMES[kind]},
                              {k: spec[k] for k in OPTIONS[kind] if k in spec})

    if start not in steps:
        refuse(f"start {start!r} is not a step")
    for step in steps.values():
        for outcome, target in step.edges.items():
            if target != DONE and target not in steps:
                refuse(f"step {step.id!r} sends {outcome} to {target!r}, which is not a step or {DONE}")

    # Every step reachable from start, and no path that comes back to a step it left
    reached: set[str] = set()

    def walk(step_id: str, path: tuple[str, ...]):
        if step_id == DONE:
            return
        if step_id in path:
            refuse(f"steps form a cycle: {' -> '.join(path[path.index(step_id):] + (step_id,))}")
        reached.add(step_id)
        for target in steps[step_id].edges.values():
            walk(target, path + (step_id,))

    walk(start, ())
    unreached = sorted(set(steps) - reached)
    if unreached:
        refuse(f"nothing leads to steps {unreached}")
    description = document.get("description") or ""
    return Pipeline(name, start, steps, description.strip() if isinstance(description, str) else "")


def load(name: str) -> Pipeline:
    """A pipeline from backend/pipelines/<name>.yaml."""
    path = PIPELINES / f"{name}.yaml"
    if not path.is_file():
        raise PipelineError(f"no pipeline {name!r} in {PIPELINES}")
    return parse(yaml.safe_load(path.read_text()), path.name)


NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


def document(pipeline: Pipeline) -> dict:
    """A pipeline as its YAML file holds it."""
    steps = {}
    for step in pipeline.steps.values():
        spec = {"kind": step.kind, **({"model": step.model} if step.model else {}), **step.options, **step.edges}
        steps[step.id] = spec
    return {"name": pipeline.name, **({"description": pipeline.description} if pipeline.description else {}),
            "start": pipeline.start, "steps": steps}


def save(name: str, doc: dict) -> Pipeline:
    """Check a pipeline and write it to backend/pipelines/<name>.yaml. The file's name and the pipeline's name are
    the same, the name is a short lowercase slug, and a built-in pipeline is never overwritten."""
    if not NAME.match(name):
        raise PipelineError("the name must be 1-40 lowercase letters, digits and hyphens, starting with a letter or digit")
    if name in BUILT_IN:
        raise PipelineError(f"{name!r} is built in and read-only; save a copy under another name")
    pipeline = parse({**doc, "name": name}, f"{name}.yaml")
    (PIPELINES / f"{name}.yaml").write_text(yaml.safe_dump(document(pipeline), sort_keys=False))
    return pipeline


def delete(name: str) -> None:
    if name in BUILT_IN:
        raise PipelineError(f"{name!r} is built in and can't be deleted")
    path = PIPELINES / f"{name}.yaml"
    if name not in names():
        raise PipelineError(f"no pipeline {name!r}")
    path.unlink()


def names() -> list[str]:
    """Every pipeline in backend/pipelines/, by name."""
    return sorted(path.stem for path in PIPELINES.glob("*.yaml"))


def resolve(model: str, cheap: str, main: str) -> str:
    return {"cheap": cheap, "main": main}.get(model, model)


# A person's own pipelines (the website's Pipelines page), kept in the database. Theirs come first: a name they use
# hides a server file of the same name for them only. Built-in names can't be taken.

def user_names(user_id: str) -> list[str]:
    from database import get_session
    from models import UserPipeline
    from sqlmodel import select
    with get_session() as db:
        return sorted(p.name for p in db.exec(select(UserPipeline).where(UserPipeline.user_id == user_id)))


# Shared pipelines: a person shares one of theirs with their company, meaning everyone signed in with the same work
# email domain. Colleagues see it as "owner/name" (the owner's email before the @): they can run it, or copy it to
# change it; only the owner edits it. Public email domains share with no one.

PUBLIC_DOMAINS = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "msn.com", "yahoo.com",
                  "icloud.com", "me.com", "mac.com", "aol.com", "proton.me", "protonmail.com", "gmx.com", "mail.com",
                  "yandex.com", "zoho.com", "qq.com", "163.com"}


def company(email: str | None) -> str | None:
    """The company a person belongs to for sharing: their work email's domain, or None for a personal address."""
    if not email or "@" not in email:
        return None
    domain = email.rsplit("@", 1)[1].strip().lower()
    return None if domain in PUBLIC_DOMAINS else domain


def _shared(domain: str | None, exclude_owner: str | None = None) -> dict[str, "object"]:
    """Pipelines shared in this company, by their "owner/name" name."""
    if not domain:
        return {}
    from database import get_session
    from models import SharedPipeline, UserPipeline
    from sqlmodel import select
    with get_session() as db:
        rows = db.exec(select(UserPipeline, SharedPipeline).where(
            SharedPipeline.domain == domain, SharedPipeline.pipeline_id == UserPipeline.id)).all()
    return {f"{share.owner_email.split('@')[0]}/{pipe.name}": (pipe, share) for pipe, share in rows
            if pipe.user_id != exclude_owner}


def shared_with(user_id: str | None, email: str | None) -> dict[str, str]:
    """The pipelines colleagues share with this person: "owner/name" to the owner's email."""
    return {name: share.owner_email for name, (_, share) in _shared(company(email), user_id).items()}


def shared_names(user_id: str) -> set[str]:
    """Which of this person's own pipelines they share."""
    from database import get_session
    from models import SharedPipeline, UserPipeline
    from sqlmodel import select
    with get_session() as db:
        return set(db.exec(select(UserPipeline.name).where(
            UserPipeline.user_id == user_id, SharedPipeline.pipeline_id == UserPipeline.id)).all())


def set_shared(user_id: str, email: str | None, name: str, shared: bool) -> None:
    """Share one of this person's pipelines with their company, or stop sharing it."""
    from database import get_session
    from models import SharedPipeline, UserPipeline
    from sqlmodel import select
    domain = company(email)
    if shared and not domain:
        raise PipelineError("sharing works with a work email: you signed in with a personal address, so there's no "
                            "company to share with")
    with get_session() as db:
        row = db.exec(select(UserPipeline).where(UserPipeline.user_id == user_id, UserPipeline.name == name)).first()
        if not row:
            raise PipelineError(f"no pipeline {name!r} of yours")
        share = db.get(SharedPipeline, row.id)
        if shared and not share:
            db.add(SharedPipeline(pipeline_id=row.id, owner_id=user_id, owner_email=email, domain=domain))
        elif not shared and share:
            db.delete(share)
        db.commit()


def load_for(name: str, user_id: str | None, email: str | None = None, check_company: bool = True) -> Pipeline:
    """The pipeline a session of this person runs: one of theirs, one a colleague shares ("owner/name"), else one on
    the server. check_company=False reloads a shared one a session already started with (after a restart)."""
    if "/" in name:
        import json
        found = None
        if check_company:
            found = _shared(company(email), user_id).get(name)
        else:
            from database import get_session
            from models import SharedPipeline
            from sqlmodel import select
            with get_session() as db:
                domains = set(db.exec(select(SharedPipeline.domain)).all())
            found = next((hit for d in domains if (hit := _shared(d).get(name))), None)
        if not found:
            raise PipelineError(f"no shared pipeline {name!r}")
        return parse({**json.loads(found[0].document), "name": name}, f"the shared pipeline {name!r}")
    if user_id:
        from database import get_session
        from models import UserPipeline
        from sqlmodel import select
        import json
        with get_session() as db:
            row = db.exec(select(UserPipeline).where(UserPipeline.user_id == user_id, UserPipeline.name == name)).first()
        if row:
            return parse({**json.loads(row.document), "name": name}, f"your pipeline {name!r}")
    return load(name)


def names_for(user_id: str | None, email: str | None = None) -> list[str]:
    return sorted(set(names()) | set(user_names(user_id) if user_id else []) | set(shared_with(user_id, email)))


def save_for(user_id: str, name: str, doc: dict) -> Pipeline:
    """Check a pipeline and keep it as this person's. Same rules as save(): a slug name, never a built-in one."""
    import json
    import uuid
    from datetime import datetime
    from database import get_session
    from models import UserPipeline
    from sqlmodel import select
    if not NAME.match(name):
        raise PipelineError("the name must be 1-40 lowercase letters, digits and hyphens, starting with a letter or digit")
    if name in BUILT_IN:
        raise PipelineError(f"{name!r} is built in and read-only; save a copy under another name")
    pipeline = parse({**doc, "name": name}, f"your pipeline {name!r}")
    with get_session() as db:
        row = db.exec(select(UserPipeline).where(UserPipeline.user_id == user_id, UserPipeline.name == name)).first()
        row = row or UserPipeline(id=str(uuid.uuid4()), user_id=user_id, name=name, document="")
        row.document, row.updated_at = json.dumps(document(pipeline)), datetime.utcnow()
        db.add(row)
        db.commit()
    return pipeline


def delete_for(user_id: str, name: str) -> None:
    from database import get_session
    from models import SharedPipeline, UserPipeline
    from sqlmodel import select
    with get_session() as db:
        row = db.exec(select(UserPipeline).where(UserPipeline.user_id == user_id, UserPipeline.name == name)).first()
        if not row:
            raise PipelineError(f"no pipeline {name!r}")
        if share := db.get(SharedPipeline, row.id):
            db.delete(share)
        db.delete(row)
        db.commit()
