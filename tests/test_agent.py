"""Unit tests for the DevOps AI Agent."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import requests

from devops_agent.config import AgentConfig
from devops_agent.core import DevOpsAgent
from devops_agent.llm import LLMResponse, NvidiaNIMClient, ToolCall
from devops_agent.tools import DevOpsToolbox, _is_safe_readonly_command


class FakeStreamResponse:
    status_code = 200

    def __init__(self, lines: list[str]) -> None:
        self._lines = [line.encode("utf-8") for line in lines]

    def iter_lines(self):
        return iter(self._lines)


class TestLLMStreaming(unittest.TestCase):
    def test_parse_stream_thinking_content_and_tool_calls(self) -> None:
        sse_lines = [
            'data: {"choices":[{"delta":{"reasoning_content":"Check files "}}]}',
            'data: {"choices":[{"delta":{"reasoning_content":"first."}}]}',
            'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_1","function":{"name":"list_dir","arguments":"{\\"path\\":"}}]}}]}',
            'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"\\".\\"}"}}]},"finish_reason":"tool_calls"}]}',
            "data: [DONE]",
        ]
        session = MagicMock()
        session.post.return_value = FakeStreamResponse(sse_lines)

        config = AgentConfig(api_key="test-key", stream=True)
        client = NvidiaNIMClient(config, session=session)

        thinking_chunks: list[str] = []
        resp = client.chat(
            messages=[{"role": "user", "content": "hi"}],
            on_thinking=thinking_chunks.append,
        )

        self.assertEqual(resp.thinking, "Check files first.")
        self.assertEqual("".join(thinking_chunks), "Check files first.")
        self.assertEqual(len(resp.tool_calls), 1)
        self.assertEqual(resp.tool_calls[0].name, "list_dir")
        self.assertEqual(resp.tool_calls[0].parsed_arguments(), {"path": "."})
        self.assertEqual(resp.finish_reason, "tool_calls")

    def test_timeout_triggers_fallback_model(self) -> None:
        sse_lines = [
            'data: {"choices":[{"delta":{"content":"Fallback OK"},"finish_reason":"stop"}]}',
            "data: [DONE]",
        ]
        session = MagicMock()
        session.post.side_effect = [
            requests.ReadTimeout("timed out"),
            FakeStreamResponse(sse_lines),
        ]
        config = AgentConfig(
            api_key="test-key",
            model="nvidia/nemotron-3.5-bolt-e4b",
            fallback_model="nvidia/nemotron-3.5-lightning-30b-a3b",
            stream=True,
        )
        client = NvidiaNIMClient(config, session=session)
        resp = client.chat(messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(resp.content, "Fallback OK")
        self.assertEqual(session.post.call_count, 2)


class TestToolbox(unittest.TestCase):
    def test_safe_readonly_command_detection(self) -> None:
        self.assertTrue(_is_safe_readonly_command("git status"))
        self.assertTrue(_is_safe_readonly_command("kubectl get pods -A"))
        self.assertTrue(_is_safe_readonly_command("kubectl diff -f k8s/"))
        self.assertTrue(_is_safe_readonly_command("kubectl auth can-i create deployments"))
        self.assertTrue(_is_safe_readonly_command("minikube status"))
        self.assertTrue(_is_safe_readonly_command("minikube addons list"))
        self.assertTrue(_is_safe_readonly_command("kind get clusters"))
        self.assertTrue(_is_safe_readonly_command("kind get kubeconfig --name dev"))
        self.assertTrue(_is_safe_readonly_command("eksctl get cluster"))
        self.assertTrue(_is_safe_readonly_command("aws eks describe-cluster --name prod"))
        self.assertFalse(_is_safe_readonly_command("kubectl apply -f k8s/"))
        self.assertFalse(_is_safe_readonly_command("minikube start"))
        self.assertFalse(_is_safe_readonly_command("kind create cluster --config kind-config.yaml"))
        self.assertFalse(_is_safe_readonly_command("eksctl create cluster -f cluster.yaml"))
        self.assertFalse(_is_safe_readonly_command("aws eks update-kubeconfig --name prod"))
        self.assertTrue(_is_safe_readonly_command("argocd app list"))
        self.assertTrue(_is_safe_readonly_command("argocd app manifests my-app"))
        self.assertTrue(_is_safe_readonly_command("argocd app logs my-app"))
        self.assertTrue(_is_safe_readonly_command("argocd proj list"))
        self.assertTrue(_is_safe_readonly_command("argocd context"))
        self.assertFalse(_is_safe_readonly_command("argocd app sync my-app"))
        self.assertFalse(_is_safe_readonly_command("argocd app create my-app"))
        self.assertFalse(_is_safe_readonly_command("argocd app delete my-app"))
        self.assertTrue(_is_safe_readonly_command("gh workflow list"))
        self.assertTrue(_is_safe_readonly_command("gh workflow view ci.yml"))
        self.assertTrue(_is_safe_readonly_command("gh auth status"))
        self.assertTrue(_is_safe_readonly_command("gh secret list"))
        self.assertTrue(_is_safe_readonly_command("act --list"))
        self.assertTrue(_is_safe_readonly_command("actionlint"))
        self.assertTrue(_is_safe_readonly_command("terraform validate"))
        self.assertTrue(_is_safe_readonly_command("terraform plan"))
        self.assertTrue(_is_safe_readonly_command("terraform output"))
        self.assertTrue(_is_safe_readonly_command("terraform state show aws_vpc.main"))
        self.assertTrue(_is_safe_readonly_command("terraform fmt -check -recursive"))
        self.assertTrue(_is_safe_readonly_command("tflint"))
        self.assertTrue(_is_safe_readonly_command("ng lint"))
        self.assertTrue(_is_safe_readonly_command("npm run lint"))
        self.assertTrue(_is_safe_readonly_command("mvn validate"))
        self.assertTrue(_is_safe_readonly_command("mvn test"))
        self.assertTrue(_is_safe_readonly_command("./gradlew check"))
        self.assertFalse(_is_safe_readonly_command("terraform init"))
        self.assertFalse(_is_safe_readonly_command("terraform apply -auto-approve"))
        self.assertFalse(_is_safe_readonly_command("terraform destroy"))
        self.assertFalse(_is_safe_readonly_command("gh workflow run ci.yml"))
        self.assertFalse(_is_safe_readonly_command("gh secret set AWS_ACCESS_KEY_ID"))
        self.assertFalse(_is_safe_readonly_command("act push"))
        self.assertTrue(_is_safe_readonly_command("docker compose config"))
        self.assertTrue(_is_safe_readonly_command("docker compose images"))
        self.assertTrue(_is_safe_readonly_command("docker history my-app:latest"))
        self.assertTrue(_is_safe_readonly_command("docker buildx ls"))
        self.assertFalse(_is_safe_readonly_command("docker build -t my-app ."))
        self.assertFalse(_is_safe_readonly_command("docker compose up -d"))
        self.assertFalse(_is_safe_readonly_command("docker rm -f my-container"))
        self.assertTrue(_is_safe_readonly_command("aws --version"))
        self.assertTrue(_is_safe_readonly_command("aws sts get-caller-identity"))
        self.assertTrue(_is_safe_readonly_command("aws ec2 describe-instances"))
        self.assertTrue(_is_safe_readonly_command("aws eks list-clusters"))
        self.assertTrue(_is_safe_readonly_command("aws s3 ls s3://my-bucket"))
        self.assertFalse(_is_safe_readonly_command("aws ec2 terminate-instances --instance-ids i-123"))
        self.assertFalse(_is_safe_readonly_command("aws s3 rm s3://my-bucket/file"))
        self.assertFalse(_is_safe_readonly_command("aws secretsmanager get-secret-value --secret-id prod"))
        self.assertFalse(_is_safe_readonly_command("rm -rf /tmp/test"))
        self.assertFalse(_is_safe_readonly_command("git status && rm -rf ."))

    def test_write_edit_read_and_search(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Confirm denied -> cancelled
            tb_deny = DevOpsToolbox(root, auto_approve=False, confirm_fn=lambda a, d: False)
            res = json.loads(tb_deny.execute("write_file", {"path": "Dockerfile", "content": "FROM alpine\n"}))
            self.assertTrue(res.get("cancelled"))
            self.assertFalse((root / "Dockerfile").exists())

            # Auto-approve -> writes, edits, reads, searches
            tb = DevOpsToolbox(root, auto_approve=True)
            write_res = json.loads(
                tb.execute("write_file", {"path": "Dockerfile", "content": "FROM python:3.12-slim\nWORKDIR /app\n"})
            )
            self.assertEqual(write_res["status"], "ok")

            edit_res = json.loads(
                tb.execute(
                    "edit_file",
                    {"path": "Dockerfile", "target": "WORKDIR /app", "replacement": "WORKDIR /srv"},
                )
            )
            self.assertEqual(edit_res["status"], "ok")

            read_res = json.loads(tb.execute("read_file", {"path": "Dockerfile"}))
            self.assertIn("WORKDIR /srv", read_res["content"])

            search_res = json.loads(tb.execute("search_files", {"pattern": "WORKDIR"}))
            self.assertEqual(len(search_res["matches"]), 1)

            env_res = json.loads(tb.execute("inspect_devops_env", {}))
            self.assertIn("Dockerfile", env_res["detected_devops_files"])

    def test_validate_yaml_and_devops_file_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tb = DevOpsToolbox(root, auto_approve=True)

            # Create multi-doc Kubernetes + ArgoCD manifest, Jenkinsfile, Grafana provisioning, GitHub Actions
            tb.execute(
                "write_file",
                {
                    "path": "argocd/app.yaml",
                    "content": (
                        "apiVersion: argoproj.io/v1alpha1\n"
                        "kind: Application\n"
                        "metadata:\n"
                        "  name: demo\n"
                        "---\n"
                        "apiVersion: apps/v1\n"
                        "kind: Deployment\n"
                        "metadata:\n"
                        "  name: demo\n"
                    ),
                },
            )
            tb.execute("write_file", {"path": "Jenkinsfile", "content": "pipeline { agent any }\n"})
            tb.execute("write_file", {"path": "grafana/datasources.yml", "content": "apiVersion: 1\n"})
            tb.execute("write_file", {"path": ".github/workflows/ci.yml", "content": "name: CI\non: [push]\n"})
            tb.execute("write_file", {"path": "bad.yaml", "content": "foo: [unclosed\n"})

            val_ok = json.loads(tb.execute("validate_yaml", {"path": "argocd/app.yaml"}))
            self.assertTrue(val_ok["valid"])
            self.assertEqual(val_ok["document_count"], 2)
            self.assertEqual(val_ok["documents"][0]["kind"], "Application")
            self.assertEqual(val_ok["documents"][1]["kind"], "Deployment")

            val_bad = json.loads(tb.execute("validate_yaml", {"path": "bad.yaml"}))
            self.assertFalse(val_bad["valid"])

            env_res = json.loads(tb.execute("inspect_devops_env", {}))
            detected = env_res["detected_devops_files"]
            self.assertIn("argocd/app.yaml", detected)
            self.assertIn("Jenkinsfile", detected)
            self.assertIn("grafana/datasources.yml", detected)
            self.assertIn(".github/workflows/ci.yml", detected)

            # Verify editing Jenkinsfile to add additional stages
            edit_jf = json.loads(
                tb.execute(
                    "edit_file",
                    {
                        "path": "Jenkinsfile",
                        "target": "pipeline { agent any }",
                        "replacement": (
                            "pipeline {\n"
                            "  agent any\n"
                            "  stages {\n"
                            "    stage('Build') { steps { sh 'docker build -t app .' } }\n"
                            "    stage('Test') { steps { sh 'pytest' } }\n"
                            "    stage('Deploy') { steps { sh 'kubectl apply -f k8s/' } }\n"
                            "  }\n"
                            "}"
                        ),
                    },
                )
            )
            self.assertEqual(edit_jf["status"], "ok")
            jf_read = json.loads(tb.execute("read_file", {"path": "Jenkinsfile"}))
            self.assertIn("stage('Deploy')", jf_read["content"])

    def test_inspect_angular_and_springboot_stack(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tb = DevOpsToolbox(root, auto_approve=True)

            # Angular frontend
            tb.execute(
                "write_file",
                {
                    "path": "frontend/package.json",
                    "content": json.dumps(
                        {
                            "name": "web-ui",
                            "scripts": {"build": "ng build", "lint": "ng lint"},
                            "dependencies": {"@angular/core": "^18.0.0"},
                        }
                    ),
                },
            )
            tb.execute(
                "write_file",
                {
                    "path": "frontend/angular.json",
                    "content": json.dumps({"projects": {"web-ui": {}}}),
                },
            )

            # Spring Boot backend
            tb.execute(
                "write_file",
                {
                    "path": "backend/pom.xml",
                    "content": (
                        "<project><dependencies>"
                        "<dependency><artifactId>spring-boot-starter-web</artifactId></dependency>"
                        "<dependency><artifactId>spring-boot-starter-actuator</artifactId></dependency>"
                        "</dependencies></project>"
                    ),
                },
            )
            tb.execute(
                "write_file",
                {
                    "path": "backend/src/main/resources/application.yml",
                    "content": "server:\n  port: 8080\n",
                },
            )
            tb.execute("write_file", {"path": "backend/mvnw", "content": "#!/bin/sh\n"})

            env_res = json.loads(tb.execute("inspect_devops_env", {}))
            stacks = env_res["app_stacks"]
            self.assertEqual(len(stacks["angular"]), 1)
            self.assertEqual(stacks["angular"][0]["root"], "frontend")
            self.assertEqual(stacks["angular"][0]["projects"], ["web-ui"])
            self.assertEqual(len(stacks["spring_boot"]), 1)
            self.assertEqual(stacks["spring_boot"][0]["build_tool"], "maven")
            self.assertTrue(stacks["spring_boot"][0]["has_wrapper"])
            self.assertTrue(stacks["spring_boot"][0]["has_actuator"])
            self.assertEqual(
                stacks["spring_boot"][0]["config_file"],
                "backend/src/main/resources/application.yml",
            )


class TestAgentLoop(unittest.TestCase):
    def test_agent_executes_tool_call_and_returns_final_answer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "requirements.txt").write_text("fastapi\n", encoding="utf-8")

            config = AgentConfig(api_key="test-key", working_dir=root, auto_approve=True)
            mock_client = MagicMock()
            mock_client.chat.side_effect = [
                LLMResponse(
                    thinking="Let's inspect the directory.",
                    tool_calls=[ToolCall(id="call_1", name="list_dir", arguments_json='{"path": "."}')],
                ),
                LLMResponse(content="Found requirements.txt with fastapi."),
            ]

            agent = DevOpsAgent(config=config, client=mock_client)
            output = agent.run_turn("What is in this project?")
            self.assertEqual(output, "Found requirements.txt with fastapi.")
            self.assertEqual(mock_client.chat.call_count, 2)


if __name__ == "__main__":
    unittest.main()
