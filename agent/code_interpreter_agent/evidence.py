from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any


LOGGER = logging.getLogger(__name__)
TOOL_NAME = "code_interpreter"
DEFAULT_LOG_MAX_CHARS = 4000


def _json_safe(value: Any) -> Any:
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        return str(value)


def _normalize_tool_input(value: Any) -> Any:
    if not isinstance(value, str):
        return _json_safe(value)
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return value
    return _json_safe(parsed)


def _truncate(value: Any, max_chars: int) -> dict[str, Any]:
    if isinstance(value, str):
        rendered = value
    else:
        try:
            rendered = json.dumps(value, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            rendered = str(value)
    original_chars = len(rendered)
    truncated = original_chars > max_chars
    return {
        "value": rendered[:max_chars] if truncated else rendered,
        "truncated": truncated,
        "originalChars": original_chars,
    }


def _find_action(tool_input: Any) -> tuple[str | None, str | None, Any]:
    if not isinstance(tool_input, dict):
        return None, None, None
    action = tool_input.get("action")
    if not isinstance(action, dict):
        return None, None, None
    return action.get("type"), action.get("language"), action.get("code")


def _result_status(tool_result: dict[str, Any]) -> bool:
    status = str(tool_result.get("status", "success")).lower()
    return status not in {"error", "failed", "failure"}


def _metric_summary(result: Any) -> dict[str, Any] | None:
    metrics = getattr(result, "metrics", None)
    tool_metrics = getattr(metrics, "tool_metrics", None)
    if not isinstance(tool_metrics, dict) or TOOL_NAME not in tool_metrics:
        return None

    metric = tool_metrics[TOOL_NAME]
    successful: bool | None = None
    for failure_name in ("failure_count", "failed_count", "error_count"):
        value = getattr(metric, failure_name, None)
        if isinstance(value, int) and value > 0:
            successful = False
            break
    if successful is None:
        for success_name in ("success_count", "successful_count"):
            value = getattr(metric, success_name, None)
            if isinstance(value, int):
                successful = value > 0
                break

    total_time = getattr(metric, "total_time", None)
    return {
        "successful": True if successful is None else successful,
        "callCount": getattr(metric, "call_count", None),
        "durationMs": (
            max(0, round(total_time * 1000))
            if isinstance(total_time, (int, float))
            else None
        ),
    }


@dataclass
class InvocationEvidence:
    tool_use_id: str
    started_at: float
    tool_input: Any = None
    completed_at: float | None = None
    successful: bool | None = None
    result: Any = None
    started_logged: bool = False

    @property
    def duration_ms(self) -> int:
        end = self.completed_at if self.completed_at is not None else time.monotonic()
        return max(0, round((end - self.started_at) * 1000))


@dataclass
class CodeInterpreterEvidenceCollector:
    request_id: str
    logger: logging.Logger = LOGGER
    clock: Any = time.monotonic
    max_log_chars: int = field(default_factory=lambda: _log_max_chars())
    invocations: dict[str, InvocationEvidence] = field(default_factory=dict)

    def callback(self, **kwargs: Any) -> None:
        try:
            current_tool_use = kwargs.get("current_tool_use")
            if isinstance(current_tool_use, dict):
                self._capture_tool_use(current_tool_use)

            message = kwargs.get("message")
            if isinstance(message, dict):
                self._capture_message(message)
        except Exception:
            self.logger.exception(
                "Code Interpreter evidence callback failed requestId=%s",
                self.request_id,
            )

    def _capture_tool_use(self, tool_use: dict[str, Any]) -> None:
        if tool_use.get("name") != TOOL_NAME:
            return
        tool_use_id = str(tool_use.get("toolUseId") or "").strip()
        if not tool_use_id:
            return

        invocation = self.invocations.get(tool_use_id)
        if invocation is None:
            invocation = InvocationEvidence(
                tool_use_id=tool_use_id,
                started_at=self.clock(),
            )
            self.invocations[tool_use_id] = invocation

        if "input" in tool_use:
            invocation.tool_input = _normalize_tool_input(tool_use["input"])

        if not invocation.started_logged and isinstance(invocation.tool_input, dict):
            self._log_invocation(invocation, "started")
            invocation.started_logged = True

    def _capture_message(self, message: dict[str, Any]) -> None:
        for content in message.get("content") or []:
            if not isinstance(content, dict):
                continue
            tool_result = content.get("toolResult")
            if not isinstance(tool_result, dict):
                continue
            tool_use_id = str(tool_result.get("toolUseId") or "").strip()
            invocation = self.invocations.get(tool_use_id)
            if invocation is None:
                continue
            if invocation.completed_at is not None:
                continue
            if not invocation.started_logged:
                self._log_invocation(invocation, "started")
                invocation.started_logged = True
            invocation.completed_at = self.clock()
            invocation.successful = _result_status(tool_result)
            invocation.result = _json_safe(tool_result.get("content"))
            self._log_invocation(
                invocation,
                "completed" if invocation.successful else "failed",
            )

    def finalize(self, agent_result: Any) -> dict[str, Any]:
        metric_summary = _metric_summary(agent_result)
        for invocation in self.invocations.values():
            if invocation.completed_at is None:
                invocation.completed_at = self.clock()
                invocation.successful = False
                self._log_invocation(invocation, "failed", reason="missingToolResult")

        successful = bool(self.invocations) and all(
            invocation.successful is True for invocation in self.invocations.values()
        )
        if metric_summary is not None:
            if metric_summary["successful"] is False:
                successful = False
            metric_call_count = metric_summary["callCount"]
            if isinstance(metric_call_count, int) and metric_call_count != len(
                self.invocations
            ):
                successful = False

        callback_duration_ms = sum(
            item.duration_ms for item in self.invocations.values()
        )
        metric_duration_ms = (
            metric_summary["durationMs"] if metric_summary is not None else None
        )

        return {
            "used": bool(self.invocations),
            "successful": successful,
            "invocationCount": len(self.invocations),
            "durationMs": (
                metric_duration_ms
                if isinstance(metric_duration_ms, int)
                else callback_duration_ms
            ),
        }

    def _log_invocation(
        self,
        invocation: InvocationEvidence,
        phase: str,
        **extra: Any,
    ) -> None:
        action, language, code = _find_action(invocation.tool_input)
        event = {
            "event": "code_interpreter_evidence",
            "requestId": self.request_id,
            "toolUseId": invocation.tool_use_id,
            "phase": phase,
            "action": action,
            "language": language,
            "code": _truncate(code, self.max_log_chars) if code is not None else None,
            "result": (
                _truncate(invocation.result, self.max_log_chars)
                if invocation.result is not None
                else None
            ),
            "durationMs": invocation.duration_ms if phase != "started" else None,
            **extra,
        }
        self.logger.info(json.dumps(event, ensure_ascii=False, default=str))


def _log_max_chars() -> int:
    raw_value = os.environ.get("EVIDENCE_LOG_MAX_CHARS", str(DEFAULT_LOG_MAX_CHARS))
    try:
        return max(256, min(int(raw_value), 20000))
    except ValueError:
        return DEFAULT_LOG_MAX_CHARS
