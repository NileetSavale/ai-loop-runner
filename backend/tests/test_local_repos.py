"""Each session gets its own worktree of the branch's latest commit, from one cached clone; setup runs only when the
lockfiles change, and the worktree links to the clone's node_modules without committing them."""
import subprocess

from core import local_repos


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def test_worktree_per_session_and_setup_once(tmp_path, monkeypatch):
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    (origin / "package-lock.json").write_text("{}")
    _git(origin, "add", ".")
    _git(origin, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    monkeypatch.setattr(local_repos, "REPOS", tmp_path / "repos")
    monkeypatch.setattr(local_repos, "github_repo", lambda url: str(origin))  # a local origin instead of GitHub
    calls = tmp_path / "calls"
    setup = f"mkdir -p node_modules && echo x >> {calls}"

    base = local_repos.local_workspace("https://github.com/o/r", "main", tmp_path / "ws" / "one", setup)
    local_repos.local_workspace("https://github.com/o/r", "main", tmp_path / "ws" / "two", setup)

    assert base == _git(origin, "rev-parse", "HEAD")
    assert calls.read_text().count("x") == 1  # same lockfiles: setup ran once
    one = tmp_path / "ws" / "one"
    assert (one / "node_modules").is_symlink()
    assert _git(one, "status", "--porcelain") == ""  # the link isn't something to commit
