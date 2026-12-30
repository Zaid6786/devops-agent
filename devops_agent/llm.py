"""NVIDIA NIM Chat Completions client with streaming, thinking, and tool-call support."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

import requests

from devops_agent.config import AgentConfig


@dataclass
class ToolCall:
    """Represents a single tool invocation requested by the model."""

    id: str
    name: str
    arguments_json: str

    def parsed_arguments(self) -> dict[str, Any]:
        """Parse the JSON arguments string into a dictionary."""
        if not self.arguments_json.strip():
            return {}
        return json.loads(self.arguments_json)

    def to_message_dict(self) -> dict[str, Any]:
        """Serialize back into OpenAI assistant tool_calls message format."""
        return {
            "id": self.id,
            "type": "function",
            "function": {
                "name": self.name,
                "arguments": self.arguments_json,
            },
        }


@dataclass
class LLMResponse:
    """Normalized response from a chat completion turn."""

    content: str = ""
    thinking: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str | None = None

    def to_assistant_message(self) -> dict[str, Any]:
        """Convert response into an OpenAI-compatible assistant message dict."""
        msg: dict[str, Any] = {
            "role": "assistant",
            "content": self.content or None,
        }
        if self.tool_calls:
            msg["tool_calls"] = [tc.to_message_dict() for tc in self.tool_calls]
        return msg


class NvidiaNIMError(RuntimeError):
    """Raised when the NVIDIA NIM API returns an error."""


class NvidiaNIMClient:
    """HTTP client for NVIDIA NIM `/v1/chat/completions`."""

    def __init__(self, config: AgentConfig, session: requests.Session | None = None) -> None:
        self.config = config
        self.session = session or requests.Session()

    def _post_completion(
        self,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
    ) -> requests.Response:
        stream = self.config.stream
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Accept": "text/event-stream" if stream else "application/json",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": self.config.temperature,
            "top_p": self.config.top_p,
            "max_tokens": self.config.max_tokens,
            "seed": self.config.seed,
            "stream": stream,
            "parallel_tool_calls": self.config.parallel_tool_calls,
            "chat_template_kwargs": {
                "enable_thinking": self.config.enable_thinking,
            },
        }
        if tools:
            payload["tools"] = tools

        return self.session.post(
            self.config.invoke_url,
            headers=headers,
            json=payload,
            stream=stream,
            timeout=self.config.request_timeout,
        )

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        on_thinking: Callable[[str], None] | None = None,
        on_content: Callable[[str], None] | None = None,
    ) -> LLMResponse:
        """Send a chat completion request and return the accumulated LLMResponse."""
        stream = self.config.stream
        fallback = (self.config.fallback_model or "").strip()

        try:
            response = self._post_completion(self.config.model, messages, tools)
            if response.status_code >= 500 and fallback and fallback != self.config.model:
                response = self._post_completion(fallback, messages, tools)
        except requests.Timeout as exc:
            if fallback and fallback != self.config.model:
                try:
                    response = self._post_completion(fallback, messages, tools)
                except requests.RequestException as fallback_exc:
                    raise NvidiaNIMError(
                        f"Network error calling NVIDIA NIM: {fallback_exc}"
                    ) from fallback_exc
            else:
                raise NvidiaNIMError(f"Network error calling NVIDIA NIM: {exc}") from exc
        except requests.RequestException as exc:
            raise NvidiaNIMError(f"Network error calling NVIDIA NIM: {exc}") from exc

        if response.status_code >= 400:
            detail = response.text.strip()
            raise NvidiaNIMError(
                f"NVIDIA NIM API error {response.status_code}: {detail[:500]}"
            )

        if stream:
            return self._parse_stream(response, on_thinking=on_thinking, on_content=on_content)
        return self._parse_json(response.json(), on_thinking=on_thinking, on_content=on_content)

    def _parse_stream(
        self,
        response: requests.Response,
        on_thinking: Callable[[str], None] | None = None,
        on_content: Callable[[str], None] | None = None,
    ) -> LLMResponse:
        thinking_parts: list[str] = []
        content_parts: list[str] = []
        tool_acc: dict[int, dict[str, str]] = {}
        finish_reason: str | None = None

        for raw_line in response.iter_lines():
            if not raw_line:
                continue
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break

            try:
                chunk = json.loads(data_str)
            except json.JSONDecodeError:
                continue

            choices = chunk.get("choices") or []
            if not choices:
                continue
            choice = choices[0]
            if choice.get("finish_reason"):
                finish_reason = choice["finish_reason"]

            delta = choice.get("delta") or {}

            reasoning_delta = delta.get("reasoning_content") or delta.get("reasoning") or ""
            if reasoning_delta:
                thinking_parts.append(reasoning_delta)
                if on_thinking:
                    on_thinking(reasoning_delta)

            content_delta = delta.get("content") or ""
            if content_delta:
                content_parts.append(content_delta)
                if on_content:
                    on_content(content_delta)

            for tc_delta in delta.get("tool_calls") or []:
                idx = int(tc_delta.get("index", 0))
                entry = tool_acc.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                if tc_delta.get("id"):
                    entry["id"] = tc_delta["id"]
                fn = tc_delta.get("function") or {}
                if fn.get("name"):
                    entry["name"] += fn["name"]
                if fn.get("arguments"):
                    entry["arguments"] += fn["arguments"]

        tool_calls = [
            ToolCall(
                id=entry["id"] or f"call_{idx}",
                name=entry["name"],
                arguments_json=entry["arguments"],
            )
            for idx, entry in sorted(tool_acc.items())
            if entry["name"]
        ]

        return LLMResponse(
            content="".join(content_parts),
            thinking="".join(thinking_parts),
            tool_calls=tool_calls,
            finish_reason=finish_reason,
        )

    def _parse_json(
        self,
        data: dict[str, Any],
        on_thinking: Callable[[str], None] | None = None,
        on_content: Callable[[str], None] | None = None,
    ) -> LLMResponse:
        choices = data.get("choices") or []
        if not choices:
            return LLMResponse()
        choice = choices[0]
        message = choice.get("message") or {}
        thinking = message.get("reasoning_content") or message.get("reasoning") or ""
        content = message.get("content") or ""

        if thinking and on_thinking:
            on_thinking(thinking)
        if content and on_content:
            on_content(content)

        tool_calls = []
        for idx, tc in enumerate(message.get("tool_calls") or []):
            fn = tc.get("function") or {}
            tool_calls.append(
                ToolCall(
                    id=tc.get("id") or f"call_{idx}",
                    name=fn.get("name", ""),
                    arguments_json=fn.get("arguments", "{}"),
                )
            )

        return LLMResponse(
            content=content,
            thinking=thinking,
            tool_calls=tool_calls,
            finish_reason=choice.get("finish_reason"),
        )
