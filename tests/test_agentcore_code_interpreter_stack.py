import json

import aws_cdk as cdk
from aws_cdk.assertions import Match, Template

from infra.agentcore_code_interpreter_stack import (
    AgentCoreCodeInterpreterDemoStack,
)


def synth_template() -> Template:
    app = cdk.App(context={"modelId": "test.model-id"})
    stack = AgentCoreCodeInterpreterDemoStack(
        app,
        "TestStack",
        env=cdk.Environment(account="123456789012", region="ap-northeast-1"),
    )
    return Template.from_stack(stack)


def test_creates_runtime_using_dedicated_ecr_image() -> None:
    template = synth_template()

    template.resource_count_is("AWS::ECR::Repository", 1)
    template.has_resource_properties(
        "AWS::ECR::Repository",
        {
            "ImageScanningConfiguration": {"ScanOnPush": True},
            "ImageTagMutability": "IMMUTABLE",
        },
    )
    template.has_resource_properties(
        "AWS::BedrockAgentCore::Runtime",
        {
            "AgentRuntimeName": "AgentCoreCodeInterpreterDemoRuntime",
            "ProtocolConfiguration": "HTTP",
            "NetworkConfiguration": {"NetworkMode": "PUBLIC"},
            "EnvironmentVariables": {
                "AWS_REGION": "ap-northeast-1",
                "BEDROCK_MODEL_ID": "test.model-id",
                "AGENTCORE_CODE_INTERPRETER_ID": "aws.codeinterpreter.v1",
                "EVIDENCE_LOG_MAX_CHARS": "4000",
            },
            "LifecycleConfiguration": {
                "IdleRuntimeSessionTimeout": 900,
                "MaxLifetime": 3600,
            },
        },
    )


def test_runtime_role_can_use_bedrock_and_managed_code_interpreter() -> None:
    template = synth_template()
    policies = template.find_resources("AWS::IAM::Policy")
    rendered_policies = json.dumps(policies)
    for action in (
        "bedrock-agentcore:StartCodeInterpreterSession",
        "bedrock-agentcore:InvokeCodeInterpreter",
        "bedrock-agentcore:StopCodeInterpreterSession",
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream",
    ):
        assert action in rendered_policies
    assert "aws:code-interpreter/aws.codeinterpreter.v1" in rendered_policies
    assert "bedrock-agentcore" in rendered_policies


def test_outputs_runtime_and_image_identifiers() -> None:
    template = synth_template()

    template.has_output("AgentRuntimeArn", {})
    template.has_output("AgentRuntimeId", {})
    template.has_output("AgentImageRepositoryUri", {})
    template.has_output("AgentImageUri", {})
