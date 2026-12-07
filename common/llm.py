"""The LLM boundary.

The app only ever talks to `call_llm(messages, tools)`.

  messages: [{"role": "system"|"user"|"assistant"|"tool", ...}, ...]
  tools:    [{"name": str, "description": str, "parameters": {...}}, ...]
  returns:  {"content": str | None,
             "tool_calls": [{"name": str, "arguments": dict}, ...]}

To use a real provider, replace the body below with an SDK call that maps
to this shape. Nothing else in the demo changes. By default it uses a
deterministic mock, so the demo is offline and reproducible.
"""
import os

from common.mock_llm import mock_llm


def call_llm(messages, tools):
    backend = os.environ.get("LLM_BACKEND", "mock")
    if backend == "mock":
        return mock_llm(messages, tools)
    raise NotImplementedError(
        "Wire a real provider here; the demo only ships the mock."
    )
