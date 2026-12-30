"""DevOps tool implementations and OpenAI function-calling schemas."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

import requests
import yaml

ConfirmCallback = Callable[[str, str], bool]

IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".terraform",
    "dist",
    "build",
}

SAFE_COMMAND_PREFIXES = (
    "git status",
    "git log",
    "git diff",
    "git branch",
    "git remote -v",
    "docker ps",
    "docker images",
    "docker version",
    "docker info",
    "docker inspect",
    "docker logs",
    "docker stats --no-stream",
    "docker top",
    "docker port",
    "docker history",
    "docker network ls",
    "docker network inspect",
    "docker volume ls",
    "docker volume inspect",
    "docker context ls",
    "docker buildx ls",
    "docker compose ps",
    "docker compose config",
    "docker compose logs",
    "docker compose images",
    "docker compose top",
    "docker compose version",
    "docker-compose ps",
    "docker-compose config",
    "docker-compose logs",
    "docker-compose images",
    "docker-compose version",
    "kubectl get",
    "kubectl describe",
    "kubectl logs",
    "kubectl version",
    "kubectl config current-context",
    "kubectl config get-contexts",
    "kubectl config view",
    "kubectl cluster-info",
    "kubectl top",
    "kubectl api-resources",
    "kubectl api-versions",
    "kubectl explain",
    "kubectl auth can-i",
    "kubectl diff",
    "kustomize build",
    "minikube status",
    "minikube profile list",
    "minikube ip",
    "minikube service list",
    "minikube version",
    "minikube addons list",
    "minikube logs",
    "minikube docker-env",
    "kind get clusters",
    "kind get nodes",
    "kind get kubeconfig",
    "kind version",
    "eksctl version",
    "eksctl get cluster",
    "eksctl get nodegroup",
    "eksctl get iamidentitymapping",
    "eksctl get addon",
    "eksctl utils describe-stacks",
    "argocd version",
    "argocd context",
    "argocd app list",
    "argocd app get",
    "argocd app diff",
    "argocd app history",
    "argocd app logs",
    "argocd app manifests",
    "argocd app resources",
    "argocd cluster list",
    "argocd cluster get",
    "argocd repo list",
    "argocd repo get",
    "argocd proj list",
    "argocd proj get",
    "argocd account list",
    "argocd account get-user-info",
    "helm list",
    "helm version",
    "helm status",
    "helm get",
    "helm template",
    "helm lint",
    "helm repo list",
    "helm show",
    "gh status",
    "gh --version",
    "gh auth status",
    "gh workflow list",
    "gh workflow view",
    "gh run list",
    "gh run view",
    "gh run watch",
    "gh secret list",
    "gh variable list",
    "gh cache list",
    "gh release list",
    "gh release view",
    "gh pr list",
    "gh pr view",
    "gh pr checks",
    "gh pr diff",
    "gh issue list",
    "gh issue view",
    "gh repo view",
    "act --version",
    "act --list",
    "act -l",
    "actionlint",
    "terraform version",
    "terraform validate",
    "terraform show",
    "terraform plan",
    "terraform providers",
    "terraform graph",
    "terraform output",
    "terraform workspace list",
    "terraform workspace show",
    "terraform state list",
    "terraform state show",
    "terraform fmt -check",
    "tofu version",
    "tofu validate",
    "tofu show",
    "tofu plan",
    "tofu providers",
    "tofu graph",
    "tofu output",
    "tofu workspace list",
    "tofu workspace show",
    "tofu state list",
    "tofu state show",
    "tofu fmt -check",
    "tflint",
    "tfsec",
    "checkov",
    "python --version",
    "node --version",
    "npm --version",
    "npm run lint",
    "ng version",
    "ng lint",
    "java -version",
    "mvn --version",
    "mvn validate",
    "mvn test",
    "./mvnw --version",
    "./mvnw validate",
    "./mvnw test",
    "mvnw.cmd --version",
    "mvnw.cmd validate",
    "mvnw.cmd test",
    "gradle --version",
    "gradle check",
    "gradle test",
    "./gradlew --version",
    "./gradlew check",
    "./gradlew test",
    "gradlew.bat --version",
    "gradlew.bat check",
    "gradlew.bat test",
    "groovy --version",
    "pwd",
    "ls",
    "dir",
)

DEVOPS_CLIS = [
    "git",
    "docker",
    "docker-compose",
    "kubectl",
    "kustomize",
    "minikube",
    "kind",
    "helm",
    "argocd",
    "gh",
    "act",
    "actionlint",
    "terraform",
    "tofu",
    "tflint",
    "tfsec",
    "checkov",
    "ansible",
    "aws",
    "eksctl",
    "sam",
    "cdk",
    "az",
    "gcloud",
    "trivy",
    "hadolint",
    "yamllint",
    "groovy",
    "node",
    "npm",
    "ng",
    "npx",
    "java",
    "mvn",
    "gradle",
    "python",
    "pytest",
]

DEVOPS_FILE_PATTERNS = (
    "dockerfile",
    ".dockerignore",
    "docker-compose",
    "compose.y",
    ".gitlab-ci.yml",
    "jenkinsfile",
    "chart.yaml",
    "values.y",
    "kustomization.y",
    "kind-config",
    "kind.y",
    "eksctl",
    "argocd",
    "applicationset",
    "appproject",
    "prometheus",
    "grafana",
    "loki",
    "alertmanager",
    "makefile",
    "buildspec.y",
    "samconfig.toml",
    "cdk.json",
    "pyproject.toml",
    "package.json",
    "angular.json",
    "nx.json",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "application.properties",
    "application.yml",
    "application.yaml",
    "requirements.txt",
    "go.mod",
    "cargo.toml",
    ".env.example",
)


def _is_safe_aws_readonly(cmd: str) -> bool:
    parts = cmd.split()
    if len(parts) < 2 or parts[0] != "aws":
        return False
    if parts[1] in {"--version", "help"}:
        return True
    if parts[1] == "configure" and len(parts) >= 3 and parts[2] == "list":
        return True
    if parts[1] == "s3" and len(parts) >= 3 and parts[2] == "ls":
        return True
    if len(parts) >= 3:
        service, subcmd = parts[1], parts[2]
        # Avoid auto-printing secret values without explicit user confirmation.
        if service == "secretsmanager" and subcmd == "get-secret-value":
            return False
        if subcmd.startswith(("describe-", "list-", "get-")):
            return True
        if service == "logs" and subcmd == "filter-log-events":
            return True
    return False


def _is_safe_readonly_command(command: str) -> bool:
    cmd = " ".join(command.strip().split()).lower()
    if not cmd:
        return False
    # Disallow chaining, subshells, or redirection for auto-approved read-only commands.
    if any(tok in cmd for tok in ("&&", "||", ";", "|", ">", "<", "$(", "`")):
        return False
    if _is_safe_aws_readonly(cmd):
        return True
    return any(cmd == prefix or cmd.startswith(prefix + " ") for prefix in SAFE_COMMAND_PREFIXES)


def _truncate(text: str, limit: int = 12000) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    return (
        text[:half]
        + f"\n... [truncated {len(text) - limit} chars] ...\n"
        + text[-half:]
    )


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "inspect_devops_env",
            "description": (
                "Inspect the local DevOps environment: OS, installed CLI tools "
                "(docker, kubectl, terraform, git, helm, etc.), and DevOps-related "
                "files in the current project directory."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List files and directories inside a project path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative or absolute directory path. Defaults to '.'.",
                    },
                    "max_depth": {
                        "type": "integer",
                        "description": "Maximum directory traversal depth (1-4). Defaults to 2.",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a file with optional 1-indexed line range.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file to read.",
                    },
                    "start_line": {
                        "type": "integer",
                        "description": "Optional 1-indexed start line.",
                    },
                    "end_line": {
                        "type": "integer",
                        "description": "Optional 1-indexed inclusive end line.",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": (
                "Create a new file or overwrite an existing file (e.g., Dockerfile, "
                "GitHub Actions workflow, Terraform config, Kubernetes manifest)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Target file path.",
                    },
                    "content": {
                        "type": "string",
                        "description": "Complete file contents to write.",
                    },
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace an exact target string with a replacement in an existing file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file to edit.",
                    },
                    "target": {
                        "type": "string",
                        "description": "Exact existing text to replace.",
                    },
                    "replacement": {
                        "type": "string",
                        "description": "New text to substitute in place of target.",
                    },
                },
                "required": ["path", "target", "replacement"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Search for a regex or text pattern across files in the project.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": "Text or regular expression to search for.",
                    },
                    "path": {
                        "type": "string",
                        "description": "Directory to search in. Defaults to '.'.",
                    },
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "validate_yaml",
            "description": (
                "Validate YAML syntax (including multi-document Kubernetes, ArgoCD, "
                "KIND, Helm, GitHub Actions, Docker Compose, Prometheus, or Grafana "
                "YAML files) and report document count, kinds, and any syntax errors."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the YAML file to validate.",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "http_health_check",
            "description": (
                "Perform an HTTP GET health check against a local or remote DevOps "
                "service endpoint (e.g., Grafana /api/health, Prometheus /-/healthy, "
                "ArgoCD /healthz, Jenkins /login, or an app /health endpoint)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "Full HTTP/HTTPS URL to check.",
                    },
                    "timeout": {
                        "type": "integer",
                        "description": "Request timeout in seconds. Defaults to 10.",
                    },
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": (
                "Execute a shell command in the project working directory "
                "(e.g., git, docker, kubectl, terraform, helm, pytest, linters)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "Shell command to execute.",
                    },
                    "timeout": {
                        "type": "integer",
                        "description": "Timeout in seconds. Defaults to 60.",
                    },
                },
                "required": ["command"],
            },
        },
    },
]


class DevOpsToolbox:
    """Executes DevOps tools safely within a configured working directory."""

    def __init__(
        self,
        working_dir: Path,
        auto_approve: bool = False,
        confirm_fn: ConfirmCallback | None = None,
    ) -> None:
        self.working_dir = working_dir.resolve()
        self.auto_approve = auto_approve
        self.confirm_fn = confirm_fn

    def _resolve_path(self, raw_path: str) -> Path:
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = self.working_dir / candidate
        return candidate.resolve()

    def _confirm(self, action: str, detail: str) -> bool:
        if self.auto_approve:
            return True
        if self.confirm_fn is not None:
            return self.confirm_fn(action, detail)
        return False

    def execute(self, name: str, arguments: dict[str, Any]) -> str:
        """Dispatch a tool call by name and return a JSON-formatted result string."""
        handlers = {
            "inspect_devops_env": self._inspect_devops_env,
            "list_dir": self._list_dir,
            "read_file": self._read_file,
            "write_file": self._write_file,
            "edit_file": self._edit_file,
            "search_files": self._search_files,
            "validate_yaml": self._validate_yaml,
            "http_health_check": self._http_health_check,
            "run_shell": self._run_shell,
        }
        handler = handlers.get(name)
        if handler is None:
            return json.dumps({"error": f"Unknown tool: {name}"})
        try:
            result = handler(**arguments)
            return json.dumps(result, ensure_ascii=False)
        except TypeError as exc:
            return json.dumps({"error": f"Invalid arguments for {name}: {exc}"})
        except Exception as exc:
            return json.dumps({"error": f"{type(exc).__name__}: {exc}"})

    def _inspect_devops_env(self) -> dict[str, Any]:
        available_tools: dict[str, str] = {}
        for cli in DEVOPS_CLIS:
            found = shutil.which(cli)
            if found:
                available_tools[cli] = found

        detected_files: list[str] = []
        for root, dirs, files in os.walk(self.working_dir):
            dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
            rel_root = Path(root).relative_to(self.working_dir)
            if len(rel_root.parts) > 3:
                dirs[:] = []
                continue
            for fname in sorted(files):
                rel_path = (rel_root / fname).as_posix()
                lower = fname.lower()
                rel_lower = rel_path.lower()
                if (
                    any(pat in lower for pat in DEVOPS_FILE_PATTERNS)
                    or lower.endswith((".tf", ".tfvars", ".hcl"))
                    or any(
                        folder in rel_lower
                        for folder in (
                            ".github/workflows/",
                            ".github/actions/",
                            "k8s/",
                            "kubernetes/",
                            "eks/",
                            "argocd/",
                            "jenkins/",
                            "grafana/",
                            "monitoring/",
                            "dashboards/",
                        )
                    )
                ):
                    detected_files.append(rel_path)

        return {
            "os": platform.platform(),
            "python": platform.python_version(),
            "working_dir": str(self.working_dir),
            "available_clis": available_tools,
            "detected_devops_files": detected_files[:100],
            "app_stacks": self._detect_app_stacks(),
        }

    def _detect_app_stacks(self) -> dict[str, Any]:
        """Detect Angular and Spring Boot project metadata for pre-DevOps validation."""
        stacks: dict[str, Any] = {}

        # Detect Angular
        for pkg_path in self.working_dir.rglob("package.json"):
            if any(part in IGNORED_DIRS for part in pkg_path.parts):
                continue
            try:
                pkg = json.loads(pkg_path.read_text(encoding="utf-8", errors="replace"))
            except (OSError, json.JSONDecodeError):
                continue
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            angular_json = pkg_path.parent / "angular.json"
            if "@angular/core" in deps or angular_json.is_file():
                ng_info: dict[str, Any] = {
                    "root": pkg_path.parent.relative_to(self.working_dir).as_posix(),
                    "angular_core": deps.get("@angular/core"),
                    "scripts": list((pkg.get("scripts") or {}).keys()),
                }
                if angular_json.is_file():
                    try:
                        ng_cfg = json.loads(
                            angular_json.read_text(encoding="utf-8", errors="replace")
                        )
                        projects = ng_cfg.get("projects") or {}
                        ng_info["projects"] = list(projects.keys())
                    except (OSError, json.JSONDecodeError):
                        pass
                stacks.setdefault("angular", []).append(ng_info)

        # Detect Spring Boot (Maven / Gradle)
        for build_name in ("pom.xml", "build.gradle", "build.gradle.kts"):
            for build_path in self.working_dir.rglob(build_name):
                if any(part in IGNORED_DIRS for part in build_path.parts):
                    continue
                try:
                    text = build_path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                if "spring-boot" not in text.lower():
                    continue
                proj_dir = build_path.parent
                sb_info: dict[str, Any] = {
                    "root": proj_dir.relative_to(self.working_dir).as_posix(),
                    "build_tool": "maven" if build_name == "pom.xml" else "gradle",
                    "has_wrapper": (
                        (proj_dir / "mvnw").is_file()
                        or (proj_dir / "mvnw.cmd").is_file()
                        or (proj_dir / "gradlew").is_file()
                        or (proj_dir / "gradlew.bat").is_file()
                    ),
                    "has_actuator": "spring-boot-starter-actuator" in text,
                }
                for cfg_name in (
                    "application.yml",
                    "application.yaml",
                    "application.properties",
                ):
                    cfg_path = proj_dir / "src" / "main" / "resources" / cfg_name
                    if cfg_path.is_file():
                        sb_info["config_file"] = cfg_path.relative_to(
                            self.working_dir
                        ).as_posix()
                        break
                stacks.setdefault("spring_boot", []).append(sb_info)

        return stacks

    def _list_dir(self, path: str = ".", max_depth: int = 2) -> dict[str, Any]:
        target = self._resolve_path(path)
        if not target.exists():
            return {"error": f"Path does not exist: {target}"}
        if not target.is_dir():
            return {"error": f"Not a directory: {target}"}

        depth_limit = max(1, min(int(max_depth), 4))
        entries: list[str] = []
        for root, dirs, files in os.walk(target):
            dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
            rel_root = Path(root).relative_to(target)
            if len(rel_root.parts) >= depth_limit:
                dirs[:] = []
            for d in dirs:
                entries.append((rel_root / d).as_posix() + "/")
            for f in sorted(files):
                entries.append((rel_root / f).as_posix())
            if len(entries) >= 250:
                break

        return {
            "directory": str(target),
            "entries": entries[:250],
            "truncated": len(entries) >= 250,
        }

    def _read_file(
        self,
        path: str,
        start_line: int | None = None,
        end_line: int | None = None,
    ) -> dict[str, Any]:
        target = self._resolve_path(path)
        if not target.is_file():
            return {"error": f"File not found: {target}"}

        text = target.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        start = max(1, start_line or 1)
        end = min(len(lines), end_line or len(lines))
        selected = lines[start - 1 : end]
        numbered = "\n".join(f"{i}: {line}" for i, line in enumerate(selected, start=start))
        return {
            "path": str(target),
            "total_lines": len(lines),
            "start_line": start,
            "end_line": end,
            "content": _truncate(numbered),
        }

    def _write_file(self, path: str, content: str) -> dict[str, Any]:
        target = self._resolve_path(path)
        action = "overwrite" if target.exists() else "create"
        if not self._confirm("write_file", f"{action} {target} ({len(content)} chars)"):
            return {"cancelled": True, "reason": "User declined file write."}

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {
            "status": "ok",
            "action": action,
            "path": str(target),
            "bytes_written": len(content.encode("utf-8")),
        }

    def _edit_file(self, path: str, target: str, replacement: str) -> dict[str, Any]:
        file_path = self._resolve_path(path)
        if not file_path.is_file():
            return {"error": f"File not found: {file_path}"}

        original = file_path.read_text(encoding="utf-8", errors="replace")
        count = original.count(target)
        if count == 0:
            return {"error": "Target string not found in file."}
        if count > 1:
            return {
                "error": f"Target string matched {count} times; provide more surrounding context."
            }

        if not self._confirm("edit_file", f"edit {file_path}"):
            return {"cancelled": True, "reason": "User declined file edit."}

        updated = original.replace(target, replacement, 1)
        file_path.write_text(updated, encoding="utf-8")
        return {"status": "ok", "path": str(file_path)}

    def _search_files(self, pattern: str, path: str = ".") -> dict[str, Any]:
        target = self._resolve_path(path)
        if not target.exists():
            return {"error": f"Path does not exist: {target}"}

        try:
            regex = re.compile(pattern)
        except re.error:
            regex = re.compile(re.escape(pattern))

        matches: list[dict[str, Any]] = []
        for root, dirs, files in os.walk(target):
            dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
            for fname in sorted(files):
                fpath = Path(root) / fname
                try:
                    if fpath.stat().st_size > 512_000:
                        continue
                    text = fpath.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for idx, line in enumerate(text.splitlines(), start=1):
                    if regex.search(line):
                        matches.append(
                            {
                                "file": fpath.relative_to(self.working_dir).as_posix()
                                if fpath.is_relative_to(self.working_dir)
                                else str(fpath),
                                "line": idx,
                                "text": line[:200],
                            }
                        )
                        if len(matches) >= 80:
                            return {"matches": matches, "truncated": True}
        return {"matches": matches, "truncated": False}

    def _validate_yaml(self, path: str) -> dict[str, Any]:
        target = self._resolve_path(path)
        if not target.is_file():
            return {"valid": False, "error": f"File not found: {target}"}

        text = target.read_text(encoding="utf-8", errors="replace")
        try:
            docs = list(yaml.safe_load_all(text))
        except yaml.YAMLError as exc:
            return {"valid": False, "path": str(target), "error": str(exc)}

        summaries = []
        for idx, doc in enumerate(docs):
            if isinstance(doc, dict):
                entry: dict[str, Any] = {"index": idx, "keys": list(doc.keys())[:10]}
                if "kind" in doc:
                    entry["kind"] = doc["kind"]
                if "apiVersion" in doc:
                    entry["apiVersion"] = doc["apiVersion"]
                summaries.append(entry)
            elif doc is not None:
                summaries.append({"index": idx, "type": type(doc).__name__})

        return {
            "valid": True,
            "path": str(target),
            "document_count": len(summaries),
            "documents": summaries,
        }

    def _http_health_check(self, url: str, timeout: int = 10) -> dict[str, Any]:
        try:
            resp = requests.get(
                url,
                timeout=max(1, min(int(timeout), 30)),
            )
            return {
                "url": url,
                "status_code": resp.status_code,
                "ok": resp.ok,
                "body_preview": _truncate(resp.text.strip(), 500),
            }
        except requests.RequestException as exc:
            return {"url": url, "ok": False, "error": str(exc)}

    def _run_shell(self, command: str, timeout: int = 60) -> dict[str, Any]:
        if not _is_safe_readonly_command(command):
            if not self._confirm("run_shell", command):
                return {"cancelled": True, "reason": "User declined command execution."}

        proc = subprocess.run(
            command,
            shell=True,
            cwd=str(self.working_dir),
            capture_output=True,
            text=True,
            timeout=max(1, min(int(timeout), 300)),
        )
        return {
            "command": command,
            "exit_code": proc.returncode,
            "stdout": _truncate(proc.stdout.strip(), 8000),
            "stderr": _truncate(proc.stderr.strip(), 4000),
        }
