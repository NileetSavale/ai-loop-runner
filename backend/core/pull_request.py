"""A passed session ends as a pull request for a person to review. Loop Runner never merges.

Pushes with the machine's own git login and opens the request with the GitHub CLI (gh), so it runs where the person's
access already is: their own computer for Claude Code sessions."""
import base64
import os
import re
import subprocess


def _run(repo: str, *args: str, env: dict | None = None) -> str:
    return subprocess.run(args, cwd=repo, capture_output=True, text=True, check=True, timeout=120, env=env).stdout.strip()


def _token_env(token: str) -> dict:
    """git and gh acting with this token instead of the machine's login: gh reads GH_TOKEN, git sends it to github.com."""
    auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return {**os.environ, "GH_TOKEN": token, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader", "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {auth}"}


def open_pull_request(repo: str, base_commit: str, session_id: str, title: str, body: str,
                      token: str | None = None) -> tuple[str | None, str]:
    """Returns (url, note). url is None when no request was opened; note says why or what happened.
    token: the session owner's GitHub token (Settings > API Keys); without one, the machine's own login."""
    env = _token_env(token) if token else None
    try:
        if not _run(repo, "git", "rev-list", f"{base_commit}..HEAD"):
            return None, "Nothing was committed, so there's no pull request."
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "change"
        branch = f"loop-runner/{slug}-{session_id[:8]}"
        default = _run(repo, "gh", "repo", "view", "--json", "defaultBranchRef", "-q", ".defaultBranchRef.name", env=env)
        _run(repo, "git", "branch", "-f", branch, "HEAD")
        _run(repo, "git", "push", "-u", "origin", f"{branch}:{branch}", env=env)
        url = _run(repo, "gh", "pr", "create", "--head", branch, "--base", default, "--title", title, "--body", body, env=env)
        return url.splitlines()[-1], f"Opened a pull request from {branch} into {default}."
    except FileNotFoundError as e:
        return None, f"Couldn't open a pull request: {e.filename} isn't installed."
    except subprocess.CalledProcessError as e:
        return None, f"Couldn't open a pull request: {(e.stderr or e.stdout or '').strip()[-300:]}"
    except subprocess.TimeoutExpired:
        return None, "Couldn't open a pull request: GitHub didn't answer within 2 minutes."
