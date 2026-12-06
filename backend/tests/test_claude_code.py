"""Claude Code as the fix step: what it changed is found from git, and what it may not change is reverted."""
import asyncio
import os
import stat
import subprocess
import sys

from core import claude_code
from core.agent import run_agent
from core.tools import RepoTools


def _repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "app.py").write_text("x = 1\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_app.py").write_text("def test_x(): assert True\n")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], cwd=tmp_path, check=True)
    return tmp_path


def _fake_claude(tmp_path, script: str) -> str:
    """A stand-in `claude` that edits files the way Claude Code would and prints stream-json."""
    path = tmp_path.parent / f"fake_claude_{tmp_path.name}.py"
    path.write_text(f"#!{sys.executable}\nimport json, sys, os\n{script}\n"
                    "print(json.dumps({'type': 'assistant', 'session_id': 's1', 'message': {'content': [{'type': 'text', 'text': 'done'}]}}))\n"
                    "print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'session_id': 's1',\n"
                    "  'total_cost_usd': 0.12, 'result': 'Changed x.', 'usage': {'input_tokens': 10, 'output_tokens': 5}}))\n")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return str(path)


def test_keeps_code_changes_and_reverts_existing_tests(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.setattr(claude_code, "CLAUDE_BIN", _fake_claude(tmp_path, (
        "open('app.py', 'w').write('x = 2\\n')\n"
        "open('tests/test_app.py', 'w').write('')\n"          # loosening an existing test: reverted
        "open('tests/test_new.py', 'w').write('def test_y(): pass\\n')\n"  # a new test: kept
        "open('.env', 'w').write('SECRET=1\\n')\n"            # a secret file: removed
    )))
    tools = RepoTools(str(repo), "true")
    result = asyncio.run(run_agent("make x 2", "claude-code", tools=tools))

    assert sorted(result.applied) == ["app.py", "tests/test_new.py"]
    assert (repo / "tests" / "test_app.py").read_text() == "def test_x(): assert True\n"
    assert not (repo / ".env").exists()
    assert any("tests/test_app.py" in n for n in result.notes)
    assert "tests/test_new.py" in tools.added_tests
    assert result.cost_usd == 0.12 and result.messages == [{"claude_code_session": "s1"}]


def test_deletes_code_but_not_existing_tests(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.setattr(claude_code, "CLAUDE_BIN", _fake_claude(tmp_path, (
        "os.remove('app.py'); os.remove('tests/test_app.py')\n"
    )))
    result = asyncio.run(run_agent("remove dead code", "claude-code", tools=RepoTools(str(repo), "true")))

    assert result.applied == ["app.py"] and not (repo / "app.py").exists()
    assert (repo / "tests" / "test_app.py").read_text() == "def test_x(): assert True\n"


def test_reports_a_missing_cli(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.setattr(claude_code, "CLAUDE_BIN", _fake_claude(tmp_path, "sys.exit(3)"))
    result = asyncio.run(run_agent("x", "claude-code", tools=RepoTools(str(repo), "true")))
    assert result.applied == [] and any("failed to run" in n for n in result.notes)


def test_never_uses_an_api_key(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setattr(claude_code, "CLAUDE_BIN", _fake_claude(tmp_path, (
        "open('app.py', 'w').write(os.environ.get('ANTHROPIC_API_KEY', 'none'))"
    )))
    asyncio.run(run_agent("x", "claude-code", tools=RepoTools(str(repo), "true")))
    assert (repo / "app.py").read_text() == "none"


def test_pipeline_models_move_to_claude_code():
    from core.claude_code import to_claude_code
    assert to_claude_code("claude-haiku-5-5") == "claude-code-haiku"
    assert to_claude_code("claude-sonnet-5-5") == "claude-code"
    assert to_claude_code("claude-opus-4-8") == "claude-code-opus"
    assert to_claude_code("claude-code-opus") == "claude-code-opus"
    assert to_claude_code("gpt-4o") == "gpt-4o"  # only Anthropic models move


def test_cascade_allows_claude_code():
    from core.cascade import cascade_problem
    assert cascade_problem("claude-code") is None
    assert cascade_problem("claude-code-haiku") is not None


def test_reviewer_provider_runs_without_tools_or_repo(tmp_path, monkeypatch):
    import json
    from core import claude_code as core_mod
    seen = tmp_path / "args.json"
    fake = tmp_path / "fake_claude.py"
    fake.write_text(f"#!{sys.executable}\nimport json, sys, os\n"
                    f"json.dump({{'argv': sys.argv[1:], 'cwd': os.getcwd()}}, open({str(seen)!r}, 'w'))\n"
                    "print(json.dumps({'result': 'ACCEPT', 'is_error': False, 'usage': {'input_tokens': 3, 'output_tokens': 1}}))\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(core_mod, "CLAUDE_BIN", str(fake))
    from providers.router import get_provider
    result = asyncio.run(get_provider("claude-code").complete("You review.", "the diff", "claude-code"))
    call = json.loads(seen.read_text())
    assert result.text == "ACCEPT" and result.input_tokens == 3
    assert call["argv"][call["argv"].index("--tools") + 1] == ""
    assert call["argv"][call["argv"].index("--model") + 1] == "sonnet"
    assert not os.path.exists(call["cwd"])  # an empty folder, removed afterwards


def test_scout_is_read_only(tmp_path, monkeypatch):
    import json
    repo = _repo(tmp_path)
    seen = tmp_path / "args.json"
    monkeypatch.setattr(claude_code, "CLAUDE_BIN", _fake_claude(tmp_path, f"json.dump(sys.argv[1:], open({str(seen)!r}, 'w'))"))
    asyncio.run(run_agent("look", "claude-code-haiku", tools=RepoTools(str(repo), "", read_only=True), system_prompt="You scout."))
    argv = json.loads(seen.read_text())
    assert argv[argv.index("--allowedTools") + 1] == "Read,Glob,Grep"
    assert argv[argv.index("--append-system-prompt") + 1] == "You scout."
    assert argv[argv.index("--model") + 1] == "haiku"
