#!/usr/bin/env python3
import os

import aws_cdk as cdk

from infra.agentcore_code_interpreter_stack import AgentCoreCodeInterpreterDemoStack


app = cdk.App()

AgentCoreCodeInterpreterDemoStack(
    app,
    "AgentCoreCodeInterpreterDemoStack",
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=os.environ.get("CDK_DEFAULT_REGION", "ap-northeast-1"),
    ),
)

app.synth()

