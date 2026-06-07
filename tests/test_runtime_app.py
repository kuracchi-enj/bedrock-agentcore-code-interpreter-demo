import importlib
import sys
from types import ModuleType, SimpleNamespace


class FakeBedrockAgentCoreApp:
    def entrypoint(self, function):
        return function

    def ping(self, function):
        return function

    def run(self):
        return None


def load_runtime_module(monkeypatch):
    runtime_module = ModuleType("bedrock_agentcore.runtime")
    runtime_module.BedrockAgentCoreApp = FakeBedrockAgentCoreApp
    monkeypatch.setitem(sys.modules, "bedrock_agentcore.runtime", runtime_module)
    sys.modules.pop("agent.code_interpreter_agent.runtime_app", None)
    return importlib.import_module("agent.code_interpreter_agent.runtime_app")


def test_runtime_returns_response_and_correlated_evidence(monkeypatch) -> None:
    runtime_app = load_runtime_module(monkeypatch)
    fake_result = SimpleNamespace(
        message={"content": [{"text": "answer"}]},
        metrics=None,
    )

    class FakeAgent:
        def __call__(self, prompt):
            assert prompt == "calculate"
            return fake_result

    class FakeCollector:
        def __init__(self, request_id):
            self.request_id = request_id

        def callback(self, **kwargs):
            return None

        def finalize(self, result):
            assert result is fake_result
            return {
                "used": True,
                "successful": True,
                "invocationCount": 1,
                "durationMs": 250,
            }

    monkeypatch.setattr(runtime_app, "create_agent", lambda callback_handler: FakeAgent())
    monkeypatch.setattr(runtime_app, "CodeInterpreterEvidenceCollector", FakeCollector)
    monkeypatch.setattr(
        runtime_app.uuid,
        "uuid4",
        lambda: "fixed-request-id",
    )

    response = runtime_app.invoke_agent({"prompt": " calculate "})

    assert response == {
        "response": "answer",
        "evidence": {
            "requestId": "fixed-request-id",
            "codeInterpreter": {
                "used": True,
                "successful": True,
                "invocationCount": 1,
                "durationMs": 250,
            },
        },
    }


def test_runtime_rejects_empty_prompt(monkeypatch) -> None:
    runtime_app = load_runtime_module(monkeypatch)

    try:
        runtime_app.invoke_agent({"prompt": " "})
    except ValueError as exc:
        assert str(exc) == "payload.prompt must be a non-empty string"
    else:
        raise AssertionError("ValueError was not raised")


def test_ping_is_healthy(monkeypatch) -> None:
    runtime_app = load_runtime_module(monkeypatch)

    assert runtime_app.ping() == {"status": "Healthy"}

