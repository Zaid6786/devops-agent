# DevOps AI Agent (NVIDIA NIM)

A local, tool-using **DevOps AI Agent** powered by NVIDIA NIM (`nvidia/nemotron-3.5-bolt-e4b`). It combines real-time streaming and model reasoning (`enable_thinking`) with parallel function calling (`parallel_tool_calls`) and a built-in DevOps toolbox to **validate application projects first** (such as **Angular** and **Spring Boot**) and then inspect, build, edit, validate, and automate your entire DevOps stack directly from your terminal.

---

## Table of Contents

1. [Features & Supported DevOps Stack](#features--supported-devops-stack)
2. [Validate-First Workflow (Angular & Spring Boot)](#validate-first-workflow-angular--spring-boot)
3. [Domain-by-Domain Capabilities](#domain-by-domain-capabilities)
4. [Project Architecture](#project-architecture)
5. [Installation & Configuration](#installation--configuration)
6. [Global CLI Setup (`devops-agent`)](#global-cli-setup-devops-agent)
7. [How to Use (Full Guide)](#how-to-use-full-guide)
   - [Interactive Mode](#1-interactive-mode)
   - [One-Shot Mode](#2-one-shot-mode)
   - [CLI Flags](#3-cli-flags)
   - [Interactive Slash Commands](#4-interactive-slash-commands)
   - [Practical End-to-End Prompts](#5-practical-end-to-end-prompts)
8. [Built-in DevOps Toolbox Reference](#built-in-devops-toolbox-reference)
9. [Safety & Confirmation Model](#safety--confirmation-model)
10. [Running Tests](#running-tests)
11. [Troubleshooting](#troubleshooting)

---

## Features & Supported DevOps Stack

- **NVIDIA NIM Streaming + Thinking**: Connects to `https://integrate.api.nvidia.com/v1/chat/completions` using `nvidia/nemotron-3.5-bolt-e4b`, streaming both `reasoning_content` (thinking) and `content` tokens in real time with `parallel_tool_calls: True`.
- **Application Validation First**: Automatically detects and validates **Angular** and **Spring Boot** projects (`app_stacks` in `inspect_devops_env`) before generating tailored DevOps files.
- **Supported DevOps & Cloud Technologies**:
  - **Docker & Docker Compose**: Multi-stage Dockerfiles for large apps, `.dockerignore`, `compose.yaml` / `docker-compose.yml`, `hadolint`, `docker`, `docker buildx`.
  - **Kubernetes (EKS, Minikube, KIND)**: `kubectl`, `kustomize`, `helm`, `eksctl`, `minikube`, `kind`, multi-doc YAML validation.
  - **GitOps (ArgoCD)**: `Application`, `ApplicationSet`, `AppProject` (`argoproj.io/v1alpha1`), `argocd` CLI.
  - **CI/CD**: **Jenkins** (`Jenkinsfile` declarative/scripted pipelines with all required stages) and **GitHub Actions** (`.github/workflows/*.yml`, `.github/actions/*/action.yml`, `gh`, `act`, `actionlint`).
  - **IaC & Cloud**: **Terraform / OpenTofu** (`*.tf`, `*.tfvars`, `*.hcl`, `tflint`, `tfsec`, `checkov`), **AWS CLI** (`aws`, `eksctl`, `sam`, `cdk`), **Ansible**.
  - **Observability**: **Grafana**, **Prometheus**, **Loki**, **Alertmanager** (`http_health_check`, provisioning YAML, scrape configs).

---

## Validate-First Workflow (Angular & Spring Boot)

Before writing Dockerfiles, Kubernetes manifests, or CI/CD pipelines, the agent follows a **validate-first** workflow:

1. **Stack Detection (`inspect_devops_env`)**:
   - **Angular**: Scans `package.json` (`@angular/core`, scripts) and `angular.json` (project names, build output paths, SSR/SPA setup).
   - **Spring Boot**: Scans `pom.xml`, `build.gradle`, and `build.gradle.kts` for `spring-boot`, detects Maven vs. Gradle, checks for wrappers (`mvnw`, `mvnw.cmd`, `gradlew`, `gradlew.bat`), detects `spring-boot-starter-actuator`, and locates `src/main/resources/application.{yml,yaml,properties}`.
2. **Pre-DevOps Application Validation**:
   - **Angular**: Runs `ng version`, `ng lint` / `npm run lint`, tests, and build checks when available.
   - **Spring Boot**: Runs `mvn validate` / `mvn test` (or `./mvnw` / `mvnw.cmd`) or `gradle check` / `gradle test` (or `./gradlew` / `gradlew.bat`) when available.
3. **Tailored DevOps File Generation Based on Validation**:
   - **For Angular**:
     - Multi-stage `Dockerfile` (Node builder stage → Nginx Alpine runtime serving the validated `dist/` path)
     - Custom `nginx.conf` (SPA `try_files $uri $uri/ /index.html`, gzip, security headers)
     - `.dockerignore`, `compose.yaml`, K8s Deployment/Service/Ingress, CI/CD (`.github/workflows/` or `Jenkinsfile`), and ArgoCD `Application` when requested.
   - **For Spring Boot**:
     - Multi-stage `Dockerfile` (Maven/Gradle dependency-cached builder → minimal JRE runtime such as `eclipse-temurin:21-jre-alpine`, non-root `USER`, `HEALTHCHECK` on `/actuator/health` or configured port)
     - `.dockerignore`, `compose.yaml` (including detected DB/Redis services), K8s Deployment/Service/ConfigMap with `readinessProbe` & `livenessProbe`, Prometheus/Grafana scrape config when Actuator is present, CI/CD, and ArgoCD `Application` when requested.

---

## Domain-by-Domain Capabilities

| Domain | Create / Edit / Validate | Auto-Allowed Read-Only Commands | Prompted Mutating Commands (or `--auto`) |
| :--- | :--- | :--- | :--- |
| **Docker & Compose** | Multi-stage `Dockerfile`, `.dockerignore`, `compose.yaml`, `validate_yaml` | `docker ps`, `images`, `version`, `info`, `inspect`, `logs`, `stats --no-stream`, `top`, `port`, `history`, `network ls/inspect`, `volume ls/inspect`, `context ls`, `buildx ls`, `docker compose ps/config/logs/images/top/version`, `hadolint` | `docker build`, `buildx build`, `run`, `exec`, `push`, `pull`, `rm`, `docker compose up/down/build/restart` |
| **Kubernetes (EKS, Minikube, KIND)** | `k8s/`, `kubernetes/`, `eks/`, `kind-config*`, `Chart.yaml`, `values.yaml`, `kustomization.yaml`, `eksctl*`, `validate_yaml` | `kubectl get/describe/logs/version/config/cluster-info/top/api-resources/api-versions/explain/auth can-i/diff`, `kustomize build`, `helm list/version/status/get/template/lint/repo list/show`, `minikube status/profile list/ip/service list/version/addons list/logs/docker-env`, `kind get clusters/nodes/kubeconfig/version`, `eksctl version/get .../utils describe-stacks` | `kubectl apply/delete/rollout/scale/exec`, `minikube start/stop/addons enable/image load`, `kind create/delete cluster/load docker-image`, `eksctl create/delete/scale`, `aws eks update-kubeconfig` |
| **ArgoCD** | `Application`, `ApplicationSet`, `AppProject` (`argocd/`), `validate_yaml`, `http_health_check` (`/healthz`) | `argocd version/context`, `argocd app list/get/diff/history/logs/manifests/resources`, `argocd cluster list/get`, `argocd repo list/get`, `argocd proj list/get`, `argocd account list/get-user-info` | `argocd login`, `argocd app create/set/sync/delete/rollback/terminate-op`, `argocd cluster add`, `argocd repo add`, `argocd proj create` |
| **Jenkins** | Declarative & Scripted `Jenkinsfile` (all user-requested stages, `withCredentials`, `when`, `parallel`, `post`), `http_health_check` (`/login`) | `java -version`, `groovy --version` | Jenkins CLI / build / curl triggers |
| **GitHub Actions** | `.github/workflows/*.yml`, `.github/actions/*/action.yml`, `validate_yaml` | `gh status/--version/auth status/workflow list/workflow view/run list/run view/run watch/secret list/variable list/cache list/release list/release view/pr list/pr view/pr checks/pr diff/issue list/issue view/repo view`, `act --version/--list/-l`, `actionlint` | `gh workflow run/enable/disable`, `gh run rerun/cancel`, `gh secret set`, `gh variable set`, `gh pr create/merge`, `act <event>` |
| **Terraform / OpenTofu** | `*.tf`, `*.tfvars`, `*.hcl`, `modules/` | `terraform` & `tofu` (`version`, `validate`, `show`, `plan`, `providers`, `graph`, `output`, `workspace list/show`, `state list/show`, `fmt -check`), `tflint`, `tfsec`, `checkov` | `terraform init`, `apply`, `destroy`, `import`, `state mv/rm`, `fmt -write`, `workspace new/select/delete` |
| **AWS CLI** | `buildspec.yml`, `samconfig.toml`, `cdk.json`, IAM/EKS/ECS/CFN templates | `aws --version`, `aws help`, `aws configure list`, `aws s3 ls`, `aws <service> describe-*/list-*/get-*` (except `secretsmanager get-secret-value`), `aws logs filter-log-events` | `aws` `create-*`, `delete-*`, `put-*`, `update-*`, `s3 cp/sync/rm`, `eks update-kubeconfig`, `cloudformation deploy`, `secretsmanager get-secret-value` |
| **Angular & Spring Boot** | `package.json`, `angular.json`, `pom.xml`, `build.gradle*`, `application.*` | `ng version`, `ng lint`, `npm run lint`, `mvn --version/validate/test` (`./mvnw`, `mvnw.cmd`), `gradle --version/check/test` (`./gradlew`, `gradlew.bat`) | `npm install`, `ng build`, `mvn package`, `gradle build` |

---

## Project Architecture

```text
AI Agent/
├── main.py                      # CLI entrypoint (REPL, one-shot mode, ANSI output, confirmations)
├── bin/
│   └── devops-agent.cmd         # Windows global launcher (runs main.py in your current directory)
├── devops_agent/
│   ├── __init__.py              # Package metadata
│   ├── config.py                # .env loader and AgentConfig dataclass
│   ├── llm.py                   # NvidiaNIMClient (SSE streaming, thinking, tool-call accumulation)
│   ├── prompts.py               # DEVOPS_SYSTEM_PROMPT (DevOps/SRE + validate-first instructions)
│   ├── tools.py                 # DevOpsToolbox, app stack detector, & OpenAI function schemas
│   └── core.py                  # DevOpsAgent multi-turn tool-execution loop (up to 15 iterations)
├── tests/
│   └── test_agent.py            # Unit tests (streaming, toolbox, YAML validation, Angular/Spring Boot, CLI checks)
├── .env                         # Local API key and runtime configuration (git-ignored)
├── .env.example                 # Template for environment variables
├── .gitignore                   # Ignores .env, __pycache__, .venv, etc.
└── requirements.txt             # Python dependencies (requests, PyYAML)
```

### How a Turn Works
1. You enter a prompt in the CLI (or pass it as an argument).
2. `DevOpsAgent` sends the conversation history, `DEVOPS_SYSTEM_PROMPT`, and `TOOL_SCHEMAS` to `NvidiaNIMClient`.
3. The model streams its thinking (`reasoning_content`) and either a direct answer or one or more `tool_calls`.
4. `DevOpsToolbox` executes each requested tool (prompting you for confirmation on mutating actions unless `--auto` / `/auto` is enabled) and returns JSON results back to the model.
5. The loop continues until the model produces a final response (guarded by `max_iterations = 15`).

---

## Installation & Configuration

### Prerequisites
- **Python 3.10+** (verified on Python 3.13.1)
- **Dependencies**:
  ```bash
  pip install -r requirements.txt
  ```
  (`requests>=2.31.0` and `PyYAML>=6.0`)

### Environment Variables (`.env`)
Settings are loaded from `.env` in the agent's root directory (`d:\beast projects\AI Agent\.env`) without overriding variables already exported in your shell. See `.env.example` for the template:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `NVIDIA_API_KEY` | *(required)* | Your NVIDIA NIM Bearer API key (`nvapi-...`). |
| `NVIDIA_INVOKE_URL` | `https://integrate.api.nvidia.com/v1/chat/completions` | NVIDIA NIM chat completions endpoint. |
| `NVIDIA_MODEL` | `nvidia/nemotron-3.5-bolt-e4b` | Model identifier. |
| `ENABLE_THINKING` | `true` | Enables `chat_template_kwargs.enable_thinking`. |
| `STREAM_RESPONSE` | `true` | Streams SSE chunks (`text/event-stream`). |
| `TEMPERATURE` | `1.0` | Sampling temperature. |
| `TOP_P` | `0.95` | Nucleus sampling parameter. |
| `MAX_TOKENS` | `4096` | Maximum tokens per completion. |
| `SEED` | `42` | Random seed for reproducibility. |

---

## Global CLI Setup (`devops-agent`)

A global launcher is configured for Windows:
- **Launcher script**: `bin/devops-agent.cmd` invokes Python on `main.py` while preserving **whatever directory you run it from** as the active project directory.
- **User `PATH`**: `d:\beast projects\AI Agent\bin` is registered in your Windows User `Path`.

> [!NOTE]
> Always open a **new** terminal window after `Path` changes so your shell picks up `devops-agent`.

---

## How to Use (Full Guide)

### 1. Interactive Mode

Navigate (`cd`) into **any** local GitHub or DevOps project and start the agent:

```bash
cd D:\path\to\your-github-project
devops-agent
```

Or specify the target directory from anywhere using `--dir` (`-d`):

```bash
devops-agent --dir "D:\path\to\your-github-project"
```

### 2. One-Shot Mode

Pass a prompt directly on the command line to execute a single task and exit:

```bash
devops-agent "Validate this Angular and Spring Boot project, then generate multi-stage Dockerfiles, compose.yaml, and K8s manifests"
```

With a target directory and auto-approve:

```bash
devops-agent --dir "D:\projects\my-app" --auto "Create a Jenkinsfile with Build, Test, Trivy Scan, Docker Push, and EKS Deploy stages"
```

### 3. CLI Flags

| Flag | Short | Description |
| :--- | :--- | :--- |
| `--dir <path>` | `-d` | Target project directory (defaults to your current working directory). |
| `--auto` | `-y` | Auto-approve all file writes, edits, and shell commands without prompting. |
| `--no-thinking` | — | Hide the model's `[Thinking]` output in the terminal. |
| `--no-stream` | — | Disable SSE streaming and wait for the complete JSON response. |
| `--help` | `-h` | Show CLI usage and exit. |

### 4. Interactive Slash Commands

Inside interactive mode, use these built-in commands:

| Command | Description |
| :--- | :--- |
| `/scan` | Immediately inspect OS, Python version, installed DevOps CLIs, detected DevOps files, and `app_stacks` (Angular/Spring Boot). |
| `/cd <path>` | Switch the active target project directory without restarting the agent. |
| `/thinking` | Toggle displaying `[Thinking]` reasoning tokens on/off. |
| `/auto` | Toggle auto-approve on/off for file writes, edits, and non-readonly shell commands. |
| `/clear` | Clear conversation history (keeps the system prompt). |
| `/help` | Display the command reference. |
| `/exit` or `/quit` | Exit the agent. |

### 5. Practical End-to-End Prompts

- **Angular + Spring Boot Full DevOps Setup**:
  > *"Validate the Angular frontend and Spring Boot backend first. Based on the validated setup, create multi-stage Dockerfiles, `.dockerignore`, `nginx.conf`, `compose.yaml`, Kubernetes manifests in `k8s/`, and a GitHub Actions CI/CD workflow."*
- **Kubernetes (EKS / Minikube / KIND)**:
  > *"Check my current cluster (`kind` / `minikube` / `aws eks`), update `k8s/deployment.yaml` to add readiness/liveness probes and resource limits, validate the YAML, and dry-run with `kubectl apply --dry-run=client`."*
- **ArgoCD GitOps**:
  > *"Create an ArgoCD `Application` manifest in `argocd/app.yaml` pointing to `k8s/` with automated sync, prune, and self-heal enabled, then validate it."*
- **Jenkins Pipeline**:
  > *"Update `Jenkinsfile` to add stages for Checkout, Maven Test, Trivy Image Scan, Docker Build & Push to ECR, and EKS Deploy using `withCredentials`."*
- **Terraform Infrastructure**:
  > *"Create modular Terraform files in `infra/` for an EKS cluster with remote S3 state, then run `terraform fmt -check` and `terraform validate`."*
- **Grafana & Prometheus**:
  > *"Set up Prometheus scrape configs for Spring Boot Actuator (`/actuator/prometheus`) and Grafana provisioning files (`datasources.yml`, `dashboards.yml`), and check `http://localhost:3000/api/health`."*

---

## Built-in DevOps Toolbox Reference

| Tool | Purpose | Confirmation Needed? |
| :--- | :--- | :--- |
| `inspect_devops_env` | Detects OS, installed CLIs, DevOps files, and `app_stacks` (Angular & Spring Boot metadata). | No (read-only) |
| `list_dir` | Lists files and folders up to depth 4 (ignoring `.git`, `node_modules`, `.venv`, `__pycache__`, etc.). | No (read-only) |
| `read_file` | Reads file contents with optional `start_line` / `end_line`. | No (read-only) |
| `search_files` | Regex/text search across project files. | No (read-only) |
| `validate_yaml` | Validates single- or multi-document YAML files and summarizes document `kind` / `apiVersion`. | No (read-only) |
| `http_health_check` | Performs an HTTP GET health check (Grafana, Prometheus, ArgoCD, Jenkins, Spring Boot `/actuator/health`). | No (read-only) |
| `write_file` | Creates or overwrites a file (creates parent directories automatically). | Yes (`[y/N]`), unless `--auto` |
| `edit_file` | Performs an exact, unique target-string replacement in an existing file. | Yes (`[y/N]`), unless `--auto` |
| `run_shell` | Runs a shell command in the active working directory (60s default timeout, max 300s). | Only for non-readonly commands |

---

## Safety & Confirmation Model

- **Read-Only Auto-Allow**: Commands matching `SAFE_COMMAND_PREFIXES` or `_is_safe_aws_readonly` run automatically **only if** they contain no shell chaining or redirection (`&&`, `||`, `;`, `|`, `>`, `<`, `$(`, `` ` ``).
- **Mutating Actions Prompt**: Any `write_file`, `edit_file`, or non-allowlisted `run_shell` command prompts `[Confirm ...] Allow? [y/N]:` before executing, unless you pass `--auto` or toggle `/auto`.
- **Secret Hygiene**: `.env` is listed in `.gitignore`, `aws secretsmanager get-secret-value` is excluded from auto-allow, and the system prompt instructs the agent never to hardcode real credentials in generated files.

---

## Running Tests

Run the unit test suite from the agent's root directory:

```bash
python -m unittest discover -s tests -v
```

The test suite (`6` tests) verifies:
- SSE streaming parsing (`reasoning_content`, `content`, and incremental `tool_calls`)
- Safe vs. mutating command classification across Docker, Kubernetes, EKS, Minikube, KIND, ArgoCD, GitHub Actions, Terraform, AWS CLI, Angular, and Spring Boot
- `write_file`, `edit_file`, `read_file`, `search_files`, and confirmation rejection
- Multi-document `validate_yaml` and `Jenkinsfile` stage-editing
- Angular & Spring Boot stack detection (`app_stacks`) in `inspect_devops_env`
- Multi-turn `DevOpsAgent` loop execution

---

## Troubleshooting

- **`devops-agent` is not recognized**: Open a **new** terminal window so Windows reloads your updated User `PATH`, or run `python "d:\beast projects\AI Agent\main.py"` directly.
- **`Configuration error: NVIDIA_API_KEY is not set`**: Ensure `d:\beast projects\AI Agent\.env` exists and contains a valid `NVIDIA_API_KEY=nvapi-...` line.
- **`Network error calling NVIDIA NIM` / `ReadTimeoutError`**: Your machine could not reach `https://integrate.api.nvidia.com/v1/chat/completions` within `request_timeout` (120s). Check your internet connection, VPN, or firewall/proxy settings, or verify the API key is active on NVIDIA NIM.
