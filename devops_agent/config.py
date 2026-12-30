"""Configuration and .env loader for the DevOps AI Agent."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(env_path: Path | None = None) -> None:
    """Load key=value pairs from a .env file into os.environ without overriding existing vars."""
    target = env_path or (Path(__file__).resolve().parent.parent / ".env")
    if not target.is_file():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _env_bool(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class AgentConfig:
    """Runtime configuration for the NVIDIA NIM DevOps Agent."""

    api_key: str
    invoke_url: str = "https://integrate.api.nvidia.com/v1/chat/completions"
    model: str = "nvidia/nemotron-3.5-bolt-e4b"
    fallback_model: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
    stream: bool = True
    enable_thinking: bool = True
    parallel_tool_calls: bool = True
    temperature: float = 1.0
    top_p: float = 0.95
    max_tokens: int = 4096
    seed: int = 42
    max_iterations: int = 15
    request_timeout: int = 45
    working_dir: Path = Path(".")
    auto_approve: bool = False
    show_thinking: bool = True

    @classmethod
    def from_env(
        cls,
        working_dir: Path | None = None,
        auto_approve: bool = False,
        show_thinking: bool = True,
    ) -> "AgentConfig":
        """Build AgentConfig from environment variables (loading .env first)."""
        load_dotenv()
        api_key = os.environ.get("NVIDIA_API_KEY", "").strip()
        if not api_key:
            raise ValueError(
                "NVIDIA_API_KEY is not set. Add it to .env or export it in your environment."
            )
        return cls(
            api_key=api_key,
            invoke_url=os.environ.get(
                "NVIDIA_INVOKE_URL", "https://integrate.api.nvidia.com/v1/chat/completions"
            ),
            model=os.environ.get("NVIDIA_MODEL", "nvidia/nemotron-3.5-bolt-e4b"),
            fallback_model=os.environ.get(
                "NVIDIA_FALLBACK_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b"
            ),
            stream=_env_bool("STREAM_RESPONSE", True),
            enable_thinking=_env_bool("ENABLE_THINKING", True),
            temperature=float(os.environ.get("TEMPERATURE", "1.0")),
            top_p=float(os.environ.get("TOP_P", "0.95")),
            max_tokens=int(os.environ.get("MAX_TOKENS", "4096")),
            seed=int(os.environ.get("SEED", "42")),
            working_dir=(working_dir or Path.cwd()).resolve(),
            auto_approve=auto_approve,
            show_thinking=show_thinking,
        )
