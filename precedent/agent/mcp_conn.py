"""One long-lived connection to the ContextFabric MCP server, shared by quick paths.

Starting the MCP server takes a few seconds (a new Python process), so Ask Prism
and /chart reuse one connection instead of starting a server per request. The
full agent run (agent.runner) still opens its own session.
"""
from __future__ import annotations

import atexit
import json
import threading

_lock = threading.Lock()
_client = None
_tools: dict | None = None
_env_key: str | None = None


def _close():
    global _client, _tools
    if _client is not None:
        try:
            _client.disconnect()
        except Exception:
            pass
    _client, _tools = None, None


atexit.register(_close)


def tools(mcp_env: dict | None = None) -> dict:
    """Name -> smolagents Tool for the MCP server, connecting on first use."""
    global _client, _tools, _env_key
    from smolagents import MCPClient

    from agent.runner import mcp_server_params
    key = json.dumps(mcp_env or {}, sort_keys=True)
    with _lock:
        if _tools is None or key != _env_key:
            _close()
            _client = MCPClient(mcp_server_params(mcp_env), structured_output=False)
            _tools = {t.name: t for t in _client.get_tools()}
            _env_key = key
        return _tools


def call(name: str, mcp_env: dict | None = None, **kwargs) -> dict:
    """Call one MCP tool and parse its JSON summary; reconnects once if the server went away."""
    for attempt in (1, 2):
        try:
            raw = tools(mcp_env)[name](**kwargs)
            break
        except Exception:
            if attempt == 2:
                raise
            with _lock:
                _close()
    text = raw if isinstance(raw, str) else json.dumps(raw)
    if text.startswith("Error executing tool"):
        raise ValueError(text.split(":", 1)[1].strip())
    return json.loads(text)
