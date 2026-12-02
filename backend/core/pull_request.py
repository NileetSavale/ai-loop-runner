"""A passed session ends as a pull request for a person to review. Loop Runner never merges.

Pushes with the machine's own git login and opens the request with the GitHub CLI (gh), so it runs where the person's
access already is: their own computer for Claude Code sessions."""
import re
import subprocess


def _run(repo: str, *args: str) -> str:
    return subprocess.run(args, cwd=repo, capture_output=True, text=True, check=True, timeout=120).stdout.strip()


def open_pull_request(repo: str, base_commit: str, session_id: str, title: str, body: str) -> tuple[str | None, str]:
    """Returns (url, note). url is None when no request was opened; note says why or what happened."""
    try:
        if not _run(repo, "git", "rev-list", f"{base_commit}..HEAD"):
            return None, "Nothing was committed, so there's no pull request."
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "change"
        branch = f"loop-runner/{slug}-{session_id[:8]}"
        default = _run(repo, "gh", "repo", "view", "--json", "defaultBranchRef", "-q", ".defaultBranchRef.name")
        _run(repo, "git", "branch", "-f", branch, "HEAD")
        _run(repo, "git", "push", "-u", "origin", f"{branch}:{branch}")
        url = _run(repo, "gh", "pr", "create", "--head", branch, "--base", default, "--title", title, "--body", body)
        return url.splitlines()[-1], f"Opened a pull request from {branch} into {default}."
    except FileNotFoundError as e:
        return None, f"Couldn't open a pull request: {e.filename} isn't installed."
    except subprocess.CalledProcessError as e:
        return None, f"Couldn't open a pull request: {(e.stderr or e.stdout or '').strip()[-300:]}"
    except subprocess.TimeoutExpired:
        return None, "Couldn't open a pull request: GitHub didn't answer within 2 minutes."
