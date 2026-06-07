from __future__ import annotations

import os
from typing import Any, Callable

import boto3
from strands import Agent
from strands.models import BedrockModel
from strands_tools.code_interpreter import AgentCoreCodeInterpreter


DEFAULT_REGION = "ap-northeast-1"
DEFAULT_MODEL_ID = "jp.anthropic.claude-sonnet-4-6"
DEFAULT_CODE_INTERPRETER_ID = "aws.codeinterpreter.v1"
SYSTEM_PROMPT = """あなたは計算、データ分析、コード検証を行う日本語アシスタントです。

計算、統計、データ処理、アルゴリズム、またはコードの検証を求められた場合は、
推測だけで回答せず、必ず code_interpreter ツールで実際にコードを実行してください。
ツールが失敗した場合は成功したように装わず、失敗したことを明示してください。
最終回答は実行結果に基づいて簡潔に説明してください。
"""


def get_region() -> str:
    return (
        os.environ.get("AWS_REGION")
        or os.environ.get("AWS_DEFAULT_REGION")
        or DEFAULT_REGION
    )


def get_model_id() -> str:
    return os.environ.get("BEDROCK_MODEL_ID", DEFAULT_MODEL_ID)


def get_code_interpreter_id() -> str:
    return os.environ.get(
        "AGENTCORE_CODE_INTERPRETER_ID",
        DEFAULT_CODE_INTERPRETER_ID,
    )


def create_agent(callback_handler: Callable[..., None] | None = None) -> Agent:
    region = get_region()
    model = BedrockModel(
        model_id=get_model_id(),
        boto_session=boto3.Session(region_name=region),
    )
    code_interpreter = AgentCoreCodeInterpreter(
        region=region,
        identifier=get_code_interpreter_id(),
        session_timeout_seconds=900,
    )
    return Agent(
        model=model,
        tools=[code_interpreter.code_interpreter],
        system_prompt=SYSTEM_PROMPT,
        callback_handler=callback_handler,
    )


def extract_text(response: Any) -> str:
    message = getattr(response, "message", None)
    if not isinstance(message, dict):
        return str(response)

    content = message.get("content") or []
    texts = [
        item["text"].strip()
        for item in content
        if isinstance(item, dict) and isinstance(item.get("text"), str)
    ]
    return "\n".join(text for text in texts if text) or str(response)

