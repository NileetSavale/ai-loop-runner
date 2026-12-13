"""A passed session's commits go up on their own branch and become a pull request; nothing committed, no request."""
import stat
import subprocess
import sys

from core.pull_request import open_pull_request


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def _setup(tmp_path, monkeypatch):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "a.txt").write_text("1\n")
    _git(repo, "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    _git(repo, "remote", "add", "origin", str(remote))
    _git(repo, "push", "-q", "origin", "main")
    # A stand-in gh: knows the default branch, records the pull request it was asked for
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(f"#!{sys.executable}\nimport sys, json\n"
                  "a = sys.argv[1:]\n"
                  "if a[:2] == ['repo', 'view']: print('main')\n"
                  f"elif a[:2] == ['pr', 'create']: json.dump(a, open({str(tmp_path / 'pr.json')!r}, 'w')); print('https://github.com/o/r/pull/7')\n")
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}:{__import__('os').environ['PATH']}")
    return repo, remote


def test_opens_a_pull_request_from_its_own_branch(tmp_path, monkeypatch):
    import json
    repo, remote = _setup(tmp_path, monkeypatch)
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_text("2\n")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "loop-runner: change")

    url, note = open_pull_request(str(repo), base, "abcdef1234", "Fix the thing!", "body")

    assert url == "https://github.com/o/r/pull/7"
    branch = "loop-runner/fix-the-thing-abcdef12"
    assert _git(remote, "rev-parse", branch) == _git(repo, "rev-parse", "HEAD")
    pr = json.loads((tmp_path / "pr.json").read_text())
    assert pr[pr.index("--head") + 1] == branch and pr[pr.index("--base") + 1] == "main"


def test_no_commits_no_pull_request(tmp_path, monkeypatch):
    repo, _ = _setup(tmp_path, monkeypatch)
    url, note = open_pull_request(str(repo), _git(repo, "rev-parse", "HEAD"), "abcdef1234", "x", "y")
    assert url is None and "Nothing was committed" in note


def test_a_persons_token_opens_the_pull_request_instead_of_the_machines_login():
    import base64
    from core.pull_request import _token_env
    env = _token_env("github_pat_abc")
    assert env["GH_TOKEN"] == "github_pat_abc"  # gh
    assert env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraheader"  # git push, to github.com only
    assert base64.b64encode(b"x-access-token:github_pat_abc").decode() in env["GIT_CONFIG_VALUE_0"]
