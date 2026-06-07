from types import SimpleNamespace

from agent.code_interpreter_agent.agent import extract_text


def test_extract_text_combines_text_blocks() -> None:
    response = SimpleNamespace(
        message={
            "content": [
                {"text": "first"},
                {"toolUse": {"name": "code_interpreter"}},
                {"text": "second"},
            ]
        }
    )

    assert extract_text(response) == "first\nsecond"

