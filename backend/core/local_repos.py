"""A fresh copy of a GitHub repo for each session, on this machine, without touching the person's own checkouts.

One cached clone per repo (~/.loop-runner/repos), fetched before each session; the session gets its own git worktree of
the branch's latest commit. The repo's setup (npm ci) runs in the cached clone only when its lockfiles change, and each
worktree links to those node_modules, so starting a session takes seconds. Uses the machine's own git login."""
import hashlib
import os
import re
import subprocess
from pathlib import Path

from core.workspace import CloneError, github_repo, head

REPOS = Path(os.getenv("LOOP_RUNNER_REPOS_DIR", str(Path.home() / ".loop-runner" / "repos")))
LOCKFILES = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "requirements.txt")


def _git(cwd, *args, timeout=300):
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout,
                            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if result.returncode != 0:
        raise CloneError((result.stderr.strip().splitlines() or ["git failed"])[-1])
    return result.stdout.strip()


def _near(root: Path, name: str) -> list[Path]:
    """name at the top of root or one folder down (web/node_modules), never inside another node_modules."""
    found = [root / name] if (root / name).exists() else []
    return found + [d / name for d in sorted(root.iterdir()) if d.is_dir() and d.name not in (".git", "node_modules")
                    and (d / name).exists()]


def _setup(cache: Path, command: str):
    stamp = cache / ".git" / "loop-runner-setup"
    digest = hashlib.sha256(command.encode())
    for lock in sorted(p for name in LOCKFILES for p in _near(cache, name)):
        digest.update(lock.read_bytes())
    if stamp.exists() and stamp.read_text() == digest.hexdigest():
        return
    result = subprocess.run(command, shell=True, cwd=cache, capture_output=True, text=True, timeout=900)
    if result.returncode != 0:
        raise CloneError(f"The setup command failed: {(result.stderr or result.stdout).strip()[-400:]}")
    stamp.write_text(digest.hexdigest())


def local_workspace(url: str, branch: str | None, dest: Path, setup: str | None = None) -> str:
    """Make dest a worktree of the branch's latest commit (the repo's default branch if none). Returns that commit."""
    repo = github_repo(url)
    cache = REPOS / re.sub(r"[^A-Za-z0-9._-]+", "__", repo.removeprefix("https://github.com/").removesuffix(".git")).strip("_")
    if not (cache / ".git").exists():
        REPOS.mkdir(parents=True, exist_ok=True)
        _git(REPOS, "clone", "--quiet", "--", repo, str(cache), timeout=600)
        # The worktrees link to the clone's node_modules; keep those links out of every commit
        with open(cache / ".git" / "info" / "exclude", "a") as f:
            f.write("\nnode_modules\n")
    _git(cache, "fetch", "--quiet", "origin", *([f"+refs/heads/{branch}:refs/remotes/origin/{branch}"] if branch else []))
    ref = f"origin/{branch}" if branch else _git(cache, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    _git(cache, "checkout", "--quiet", "--detach", ref)  # so setup sees the same lockfiles the session will
    if setup:
        _setup(cache, setup)
    dest.parent.mkdir(parents=True, exist_ok=True)
    _git(cache, "worktree", "add", "--quiet", "--detach", str(dest), ref)
    for modules in _near(cache, "node_modules"):
        link = dest / modules.relative_to(cache)
        if link.parent.exists() and not link.exists():
            link.symlink_to(modules, target_is_directory=True)
    return head(str(dest))
