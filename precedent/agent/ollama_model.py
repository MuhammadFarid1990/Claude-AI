"""smolagents Model backed by a local Ollama server (no hosted inference).

Talks to Ollama's native /api/chat with the standard library, so no extra client
package is needed.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from smolagents.models import ChatMessage, MessageRole, Model, TokenUsage

import config

NUM_CTX = 16384  # Ollama's default context is too small for the CodeAgent system prompt
TEMPERATURE = 0.1
# One model call on a laptop CPU can take many minutes (most of it reading the long agent prompt), so the
# limit is generous; override with PRECEDENT_OLLAMA_TIMEOUT (seconds).
TIMEOUT_S = int(os.getenv("PRECEDENT_OLLAMA_TIMEOUT", "2400"))
KEEP_ALIVE = "30m"  # keep the model loaded between agent steps so it is not reloaded each time


class OllamaUnreachable(RuntimeError):
    pass


class OllamaModel(Model):
    def __init__(self, model_id: str | None = None, base_url: str | None = None, num_ctx: int = NUM_CTX,
                 temperature: float = TEMPERATURE):
        super().__init__(flatten_messages_as_text=True, model_id=model_id or config.OLLAMA_MODEL)
        self.base_url = (base_url or config.OLLAMA_BASE_URL).rstrip("/")
        self.num_ctx = num_ctx
        self.temperature = temperature

    def generate(self, messages, stop_sequences=None, response_format=None, tools_to_call_from=None, **kwargs):
        kw = self._prepare_completion_kwargs(messages=messages, stop_sequences=stop_sequences)
        payload = {
            "model": self.model_id,
            "messages": kw["messages"],
            "stream": False,
            "keep_alive": KEEP_ALIVE,
            "options": {"temperature": self.temperature, "num_ctx": self.num_ctx,
                        **({"stop": stop_sequences} if stop_sequences else {})},
        }
        req = urllib.request.Request(f"{self.base_url}/api/chat", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
                out = json.loads(r.read())
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")
            raise OllamaUnreachable(f"Ollama returned HTTP {e.code}: {detail[:300]}. "
                                    f"Did you run: ollama pull {self.model_id}?") from e
        except Exception as e:
            if "timed out" in str(e):
                raise OllamaUnreachable(f"Ollama at {self.base_url} did not answer within {TIMEOUT_S // 60} minutes "
                                        f"(one model step). The model is running too slowly on this machine: close other "
                                        f"apps to free memory, or raise PRECEDENT_OLLAMA_TIMEOUT.") from e
            raise OllamaUnreachable(f"Could not reach Ollama at {self.base_url} ({e}). Is `ollama serve` running?") from e
        return ChatMessage(
            role=MessageRole.ASSISTANT,
            content=out.get("message", {}).get("content", ""),
            raw=out,
            token_usage=TokenUsage(input_tokens=out.get("prompt_eval_count", 0),
                                   output_tokens=out.get("eval_count", 0)),
        )
