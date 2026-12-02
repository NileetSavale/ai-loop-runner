"""Claude Code as a plain text model, for the agents that only read what they're given (reviewers, the tester, the
security audit): the person's own claude CLI with no tools, in an empty folder, so it can't touch the repo.
The fix step and the scout, which work in the repo, go through core/claude_code.py instead."""
import asyncio
import json
import tempfile

from core.claude_code import MODELS, base_args, clean_env
from .base import LLMProvider, LLMResult


class ClaudeCodeProvider(LLMProvider):
    supports_tools = False

    def __init__(self, api_key: str = ""):
        super().__init__("")

    async def complete(self, system: str, prompt: str, model: str, on_token=None, effort: str | None = None) -> LLMResult:
        with tempfile.TemporaryDirectory() as empty:
            proc = await asyncio.create_subprocess_exec(
                *base_args(MODELS.get(model, "sonnet")), prompt, "--system-prompt", system, "--output-format", "json",
                "--tools", "", "--no-session-persistence",
                cwd=empty, env=clean_env(), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            out, err = await proc.communicate()
        try:
            reply = json.loads(out)
        except ValueError:
            raise RuntimeError(f"Claude Code failed to answer: {err.decode(errors='replace')[-300:] or 'no output'}. "
                               "Is it installed and signed in (run `claude` once)?")
        if reply.get("is_error"):
            raise RuntimeError(f"Claude Code stopped with an error: {str(reply.get('result'))[:300]}")
        text = str(reply.get("result") or "")
        if on_token and text:
            await on_token(text)
        usage = reply.get("usage") or {}
        return LLMResult(text=text, input_tokens=usage.get("input_tokens", 0), output_tokens=usage.get("output_tokens", 0),
                         cache_read_tokens=usage.get("cache_read_input_tokens", 0),
                         cache_write_tokens=usage.get("cache_creation_input_tokens", 0))
