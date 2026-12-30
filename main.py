"""CLI entrypoint for the DevOps AI Agent."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from devops_agent.config import AgentConfig
from devops_agent.core import DevOpsAgent
from devops_agent.llm import NvidiaNIMError, ToolCall

# ANSI styling helpers
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"


def _enable_windows_ansi() -> None:
    if os.name == "nt":
        os.system("")


def _confirm_action(action: str, detail: str) -> bool:
    print(f"\n{YELLOW}[Confirm {action}]{RESET} {detail}")
    try:
        answer = input(f"{YELLOW}Allow? [y/N]: {RESET}").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    return answer in {"y", "yes"}


def _print_banner(config: AgentConfig) -> None:
    print(f"{BOLD}{CYAN}=== DevOps AI Agent (NVIDIA NIM) ==={RESET}")
    print(f"{DIM}Model: {config.model} | Dir: {config.working_dir}{RESET}")
    print(
        f"{DIM}Thinking: {'on' if config.show_thinking else 'off'} | "
        f"Auto-approve: {'on' if config.auto_approve else 'off'}{RESET}"
    )
    print(f"{DIM}Type /help for commands, /scan to inspect project, /exit to quit.{RESET}\n")


def _print_help() -> None:
    print(
        f"""
{BOLD}Commands:{RESET}
  {CYAN}/scan{RESET}         Inspect OS, installed DevOps CLIs, and project files
  {CYAN}/cd <path>{RESET}    Change target project directory
  {CYAN}/thinking{RESET}     Toggle displaying model thinking/reasoning
  {CYAN}/auto{RESET}         Toggle auto-approve for file writes & shell commands
  {CYAN}/clear{RESET}        Clear conversation history
  {CYAN}/exit{RESET}         Exit the agent
"""
    )


def _run_prompt(agent: DevOpsAgent, prompt: str) -> None:
    state = {"in_thinking": False, "in_content": False}

    def on_thinking(chunk: str) -> None:
        if not agent.config.show_thinking:
            return
        if not state["in_thinking"]:
            print(f"\n{DIM}[Thinking]{RESET}\n{DIM}", end="", flush=True)
            state["in_thinking"] = True
        print(chunk, end="", flush=True)

    def on_content(chunk: str) -> None:
        if state["in_thinking"]:
            print(f"{RESET}\n")
            state["in_thinking"] = False
        if not state["in_content"]:
            print(f"\n{GREEN}Agent:{RESET} ", end="", flush=True)
            state["in_content"] = True
        print(chunk, end="", flush=True)

    def on_tool_start(tc: ToolCall) -> None:
        if state["in_thinking"]:
            print(f"{RESET}")
            state["in_thinking"] = False
        if state["in_content"]:
            print()
            state["in_content"] = False
        print(f"\n{CYAN}[Tool -> {tc.name}]{RESET} {DIM}{tc.arguments_json}{RESET}")

    def on_tool_end(tc: ToolCall, result: str) -> None:
        preview = result if len(result) <= 240 else result[:240] + "..."
        print(f"{DIM}[Result <- {tc.name}] {preview}{RESET}")

    try:
        agent.run_turn(
            prompt,
            on_thinking=on_thinking,
            on_content=on_content,
            on_tool_start=on_tool_start,
            on_tool_end=on_tool_end,
        )
    finally:
        if state["in_thinking"]:
            print(RESET)
        elif state["in_content"]:
            print()
    print()


def main(argv: list[str] | None = None) -> int:
    _enable_windows_ansi()
    parser = argparse.ArgumentParser(
        description="DevOps AI Agent powered by NVIDIA NIM (nemotron-3.5-bolt-e4b)."
    )
    parser.add_argument("prompt", nargs="*", help="Optional one-shot prompt to run and exit.")
    parser.add_argument("--dir", "-d", type=Path, default=Path.cwd(), help="Target project directory.")
    parser.add_argument("--auto", "-y", action="store_true", help="Auto-approve all tool actions.")
    parser.add_argument("--no-thinking", action="store_true", help="Hide model thinking output.")
    parser.add_argument("--no-stream", action="store_true", help="Disable streaming responses.")
    args = parser.parse_args(argv)

    try:
        config = AgentConfig.from_env(
            working_dir=args.dir,
            auto_approve=args.auto,
            show_thinking=not args.no_thinking,
        )
    except ValueError as exc:
        print(f"{RED}Configuration error:{RESET} {exc}", file=sys.stderr)
        return 1

    if args.no_stream:
        config.stream = False

    agent = DevOpsAgent(config=config, confirm_fn=_confirm_action)

    if args.prompt:
        try:
            _run_prompt(agent, " ".join(args.prompt))
            return 0
        except NvidiaNIMError as exc:
            print(f"\n{RED}API error:{RESET} {exc}", file=sys.stderr)
            return 1

    _print_banner(config)

    while True:
        try:
            user_input = input(f"{BOLD}You:{RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_input:
            continue

        if user_input.startswith("/"):
            cmd, _, arg = user_input.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in {"/exit", "/quit"}:
                print("Goodbye!")
                break
            if cmd == "/help":
                _print_help()
            elif cmd == "/clear":
                agent.reset()
                print(f"{DIM}Conversation cleared.{RESET}\n")
            elif cmd == "/thinking":
                config.show_thinking = not config.show_thinking
                print(f"{DIM}Show thinking: {'on' if config.show_thinking else 'off'}{RESET}\n")
            elif cmd == "/auto":
                agent.set_auto_approve(not config.auto_approve)
                print(f"{DIM}Auto-approve: {'on' if config.auto_approve else 'off'}{RESET}\n")
            elif cmd == "/cd":
                if not arg:
                    print(f"{DIM}Current dir: {config.working_dir}{RESET}\n")
                else:
                    target = (config.working_dir / arg).resolve() if not Path(arg).is_absolute() else Path(arg).resolve()
                    if target.is_dir():
                        agent.set_working_dir(target)
                        print(f"{DIM}Switched working dir to: {target}{RESET}\n")
                    else:
                        print(f"{RED}Directory not found:{RESET} {target}\n")
            elif cmd == "/scan":
                info = json.loads(agent.toolbox.execute("inspect_devops_env", {}))
                print(f"{CYAN}Environment Scan:{RESET}")
                print(json.dumps(info, indent=2))
                print()
            else:
                print(f"{RED}Unknown command:{RESET} {cmd}. Type /help.\n")
            continue

        try:
            _run_prompt(agent, user_input)
        except NvidiaNIMError as exc:
            print(f"\n{RED}API error:{RESET} {exc}\n")
        except KeyboardInterrupt:
            print(f"\n{YELLOW}Interrupted.{RESET}\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
