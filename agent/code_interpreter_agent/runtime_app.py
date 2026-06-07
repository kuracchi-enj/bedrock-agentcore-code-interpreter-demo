from __future__ import annotations

import logging
import uuid

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from .agent import create_agent, extract_text
from .evidence import CodeInterpreterEvidenceCollector


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = BedrockAgentCoreApp()


def invoke_agent(payload: dict) -> dict:
    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("payload.prompt must be a non-empty string")

    request_id = str(uuid.uuid4())
    collector = CodeInterpreterEvidenceCollector(request_id=request_id)
    logger.info(
        "agent_invocation_started requestId=%s",
        request_id,
    )

    result = create_agent(callback_handler=collector.callback)(prompt.strip())
    evidence = collector.finalize(result)

    logger.info(
        "agent_invocation_completed requestId=%s codeInterpreterUsed=%s "
        "codeInterpreterSuccessful=%s invocationCount=%s durationMs=%s",
        request_id,
        evidence["used"],
        evidence["successful"],
        evidence["invocationCount"],
        evidence["durationMs"],
    )
    return {
        "response": extract_text(result),
        "evidence": {
            "requestId": request_id,
            "codeInterpreter": evidence,
        },
    }


@app.entrypoint
def invoke(payload: dict) -> dict:
    return invoke_agent(payload)


@app.ping
def ping() -> dict:
    return {"status": "Healthy"}


if __name__ == "__main__":
    app.run()
