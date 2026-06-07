import json
import logging
from types import SimpleNamespace

from agent.code_interpreter_agent.evidence import CodeInterpreterEvidenceCollector


class FakeClock:
    def __init__(self, *values: float) -> None:
        self.values = iter(values)

    def __call__(self) -> float:
        return next(self.values)


def log_events(caplog) -> list[dict]:
    return [
        json.loads(record.message)
        for record in caplog.records
        if record.message.startswith('{"event": "code_interpreter_evidence"')
    ]


def test_collects_successful_code_interpreter_evidence(caplog) -> None:
    caplog.set_level(logging.INFO)
    collector = CodeInterpreterEvidenceCollector(
        request_id="request-1",
        clock=FakeClock(10.0, 11.25),
        max_log_chars=100,
    )

    collector.callback(
        current_tool_use={
            "name": "code_interpreter",
            "toolUseId": "tool-1",
            "input": {
                "action": {
                    "type": "executeCode",
                    "language": "python",
                    "code": "print(2 + 2)",
                }
            },
        }
    )
    collector.callback(
        message={
            "role": "user",
            "content": [
                {
                    "toolResult": {
                        "toolUseId": "tool-1",
                        "status": "success",
                        "content": [{"text": "4"}],
                    }
                }
            ],
        }
    )
    result = SimpleNamespace(
        metrics=SimpleNamespace(
            tool_metrics={
                "code_interpreter": SimpleNamespace(
                    call_count=1,
                    success_count=1,
                    failure_count=0,
                    total_time=1.25,
                )
            }
        )
    )

    evidence = collector.finalize(result)

    assert evidence == {
        "used": True,
        "successful": True,
        "invocationCount": 1,
        "durationMs": 1250,
    }
    events = log_events(caplog)
    assert [event["phase"] for event in events] == ["started", "completed"]
    assert events[1]["requestId"] == "request-1"
    assert events[1]["action"] == "executeCode"
    assert events[1]["language"] == "python"
    assert events[1]["code"]["value"] == "print(2 + 2)"
    assert events[1]["result"]["value"] == '[{"text": "4"}]'


def test_reports_unused_when_no_tool_event_exists() -> None:
    collector = CodeInterpreterEvidenceCollector(request_id="request-2")

    evidence = collector.finalize(SimpleNamespace(metrics=None))

    assert evidence == {
        "used": False,
        "successful": False,
        "invocationCount": 0,
        "durationMs": 0,
    }


def test_counts_multiple_invocations_and_failed_result() -> None:
    collector = CodeInterpreterEvidenceCollector(
        request_id="request-3",
        clock=FakeClock(1.0, 1.5, 2.0, 2.75),
    )
    for tool_id in ("tool-1", "tool-2"):
        collector.callback(
            current_tool_use={
                "name": "code_interpreter",
                "toolUseId": tool_id,
                "input": {"action": {"type": "executeCode", "language": "python"}},
            }
        )
        collector.callback(
            message={
                "content": [
                    {
                        "toolResult": {
                            "toolUseId": tool_id,
                            "status": "error" if tool_id == "tool-2" else "success",
                            "content": [{"text": tool_id}],
                        }
                    }
                ]
            }
        )

    evidence = collector.finalize(SimpleNamespace(metrics=None))

    assert evidence["used"] is True
    assert evidence["successful"] is False
    assert evidence["invocationCount"] == 2
    assert evidence["durationMs"] == 1250


def test_truncates_code_and_result_in_logs(caplog) -> None:
    caplog.set_level(logging.INFO)
    collector = CodeInterpreterEvidenceCollector(
        request_id="request-4",
        clock=FakeClock(1.0, 2.0),
        max_log_chars=5,
    )
    collector.callback(
        current_tool_use={
            "name": "code_interpreter",
            "toolUseId": "tool-1",
            "input": {
                "action": {
                    "type": "executeCode",
                    "language": "python",
                    "code": "123456789",
                }
            },
        }
    )
    collector.callback(
        message={
            "content": [
                {
                    "toolResult": {
                        "toolUseId": "tool-1",
                        "content": [{"text": "abcdefghij"}],
                    }
                }
            ]
        }
    )

    completed = log_events(caplog)[1]
    assert completed["code"] == {
        "value": "12345",
        "truncated": True,
        "originalChars": 9,
    }
    assert completed["result"]["truncated"] is True


def test_accepts_streamed_json_tool_input(caplog) -> None:
    caplog.set_level(logging.INFO)
    collector = CodeInterpreterEvidenceCollector(
        request_id="request-5",
        clock=FakeClock(1.0, 2.0),
    )
    collector.callback(
        current_tool_use={
            "name": "code_interpreter",
            "toolUseId": "tool-1",
            "input": '{"action":{"type":"execute',
        }
    )
    collector.callback(
        current_tool_use={
            "name": "code_interpreter",
            "toolUseId": "tool-1",
            "input": (
                '{"action":{"type":"executeCode","language":"python",'
                '"code":"print(42)"}}'
            ),
        }
    )
    collector.callback(
        message={
            "content": [
                {
                    "toolResult": {
                        "toolUseId": "tool-1",
                        "status": "success",
                        "content": [{"text": "42"}],
                    }
                }
            ]
        }
    )

    events = log_events(caplog)
    assert [event["phase"] for event in events] == ["started", "completed"]
    assert events[0]["action"] == "executeCode"
    assert events[0]["code"]["value"] == "print(42)"
