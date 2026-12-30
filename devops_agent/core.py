"""Core multi-turn DevOps agent loop."""

from __future__ import annotations

import json
from typing import Any, Callable

from devops_agent.config import AgentConfig
from devops_agent.llm import NvidiaNIMClient, ToolCall
from devops_agent.prompts import DEVOPS_SYSTEM_PROMPT
from devops_agent.tools import TOOL_SCHEMAS, DevOpsToolbox


class DevOpsAgent:
    """Agentic loop connecting NVIDIA NIM with local DevOps tools."""

    def __init__(
        self,
        config: AgentConfig,
        client: NvidiaNIMClient | None = None,
        toolbox: DevOpsToolbox | None = None,
        confirm_fn: Callable[[str, str], bool] | None = None,
    ) -> None:
        self.config = config
        self.client = client or NvidiaNIMClient(config)
        self.toolbox = toolbox or DevOpsToolbox(
            working_dir=config.working_dir,
            auto_approve=config.auto_approve,
            confirm_fn=confirm_fn,
        )
        self.messages: list[dict[str, Any]] = [
            {"role": "system", "content": DEVOPS_SYSTEM_PROMPT}
        ]

    def reset(self) -> None:
        """Clear conversation history while keeping the system prompt."""
        self.messages = [{"role": "system", "content": DEVOPS_SYSTEM_PROMPT}]

    def set_working_dir(self, new_dir: Any) -> None:
        """Update the working directory for both config and toolbox."""
        self.config.working_dir = new_dir.resolve()
        self.toolbox.working_dir = self.config.working_dir

    def set_auto_approve(self, enabled: bool) -> None:
        """Toggle auto-approval for mutating tools."""
        self.config.auto_approve = enabled
        self.toolbox.auto_approve = enabled

    def run_turn(
        self,
        user_input: str,
        on_thinking: Callable[[str], None] | None = None,
        on_content: Callable[[str], None] | None = None,
        on_tool_start: Callable[[ToolCall], None] | None = None,
        on_tool_end: Callable[[ToolCall, str], None] | None = None,
    ) -> str:
        """Run a full user turn, executing tool calls until a final response is produced."""
        self.messages.append({"role": "user", "content": user_input})

        final_text = ""
        for _ in range(self.config.max_iterations):
            response = self.client.chat(
                messages=self.messages,
                tools=TOOL_SCHEMAS,
                on_thinking=on_thinking,
                on_content=on_content,
            )
            self.messages.append(response.to_assistant_message())
            final_text = response.content

            if not response.tool_calls:
                return final_text

            for tc in response.tool_calls:
                if on_tool_start:
                    on_tool_start(tc)
                try:
                    args = tc.parsed_arguments()
                except json.JSONDecodeError as exc:
                    result = json.dumps({"error": f"Invalid JSON arguments: {exc}"})
                else:
                    result = self.toolbox.execute(tc.name, args)

                if on_tool_end:
                    on_tool_end(tc, result)

                self.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.name,
                        "content": result,
                    }
                )

        return (
            final_text
            + "\n[Stopped: reached max tool iterations without a final response.]"
        )
