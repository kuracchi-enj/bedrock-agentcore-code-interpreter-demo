from pathlib import Path

import cdk_ecr_deployment as ecr_deployment
from aws_cdk import Aws, CfnOutput, RemovalPolicy, Stack
from aws_cdk import aws_bedrockagentcore as bedrock_agentcore
from aws_cdk import aws_ecr as ecr
from aws_cdk import aws_ecr_assets as ecr_assets
from aws_cdk import aws_iam as iam
from constructs import Construct


DEFAULT_MODEL_ID = "jp.anthropic.claude-sonnet-4-6"
MANAGED_CODE_INTERPRETER_ID = "aws.codeinterpreter.v1"


class AgentCoreCodeInterpreterDemoStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        model_id = self.node.try_get_context("modelId") or DEFAULT_MODEL_ID

        image_repository = ecr.Repository(
            self,
            "AgentImageRepository",
            repository_name="agentcore-code-interpreter-demo",
            image_scan_on_push=True,
            image_tag_mutability=ecr.TagMutability.IMMUTABLE,
            lifecycle_rules=[
                ecr.LifecycleRule(
                    description="Keep the ten most recent agent images",
                    max_image_count=10,
                )
            ],
            removal_policy=RemovalPolicy.DESTROY,
            empty_on_delete=True,
        )

        image_asset = ecr_assets.DockerImageAsset(
            self,
            "AgentImageAsset",
            directory=str(Path(__file__).resolve().parents[1] / "agent"),
            platform=ecr_assets.Platform.LINUX_ARM64,
        )
        image_tag = image_asset.asset_hash
        runtime_image_uri = image_repository.repository_uri_for_tag(image_tag)

        image_deployment = ecr_deployment.ECRDeployment(
            self,
            "DeployAgentImage",
            src=ecr_deployment.DockerImageName(image_asset.image_uri),
            dest=ecr_deployment.DockerImageName(runtime_image_uri),
        )

        runtime_role = self._create_runtime_role(
            image_repository=image_repository,
            model_id=model_id,
        )

        runtime = bedrock_agentcore.CfnRuntime(
            self,
            "AgentRuntime",
            agent_runtime_name="AgentCoreCodeInterpreterDemoRuntime",
            description="Strands agent using managed AgentCore Code Interpreter.",
            agent_runtime_artifact=bedrock_agentcore.CfnRuntime.AgentRuntimeArtifactProperty(
                container_configuration=bedrock_agentcore.CfnRuntime.ContainerConfigurationProperty(
                    container_uri=runtime_image_uri,
                )
            ),
            network_configuration=bedrock_agentcore.CfnRuntime.NetworkConfigurationProperty(
                network_mode="PUBLIC",
            ),
            protocol_configuration="HTTP",
            role_arn=runtime_role.role_arn,
            environment_variables={
                "AWS_REGION": self.region,
                "BEDROCK_MODEL_ID": model_id,
                "AGENTCORE_CODE_INTERPRETER_ID": MANAGED_CODE_INTERPRETER_ID,
                "EVIDENCE_LOG_MAX_CHARS": "4000",
            },
            lifecycle_configuration=bedrock_agentcore.CfnRuntime.LifecycleConfigurationProperty(
                idle_runtime_session_timeout=900,
                max_lifetime=3600,
            ),
        )
        runtime.node.add_dependency(image_deployment)
        runtime.node.add_dependency(runtime_role)

        CfnOutput(self, "AgentRuntimeArn", value=runtime.attr_agent_runtime_arn)
        CfnOutput(self, "AgentRuntimeId", value=runtime.attr_agent_runtime_id)
        CfnOutput(self, "AgentImageRepositoryUri", value=image_repository.repository_uri)
        CfnOutput(self, "AgentImageUri", value=runtime_image_uri)

    def _create_runtime_role(
        self,
        *,
        image_repository: ecr.Repository,
        model_id: str,
    ) -> iam.Role:
        runtime_role = iam.Role(
            self,
            "AgentRuntimeRole",
            assumed_by=iam.ServicePrincipal(
                "bedrock-agentcore.amazonaws.com",
                conditions={
                    "StringEquals": {"aws:SourceAccount": Aws.ACCOUNT_ID},
                    "ArnLike": {
                        "aws:SourceArn": (
                            f"arn:{Aws.PARTITION}:bedrock-agentcore:"
                            f"{Aws.REGION}:{Aws.ACCOUNT_ID}:*"
                        )
                    },
                },
            ),
            description="Execution role for the Code Interpreter demo runtime.",
        )

        image_repository.grant_pull(runtime_role)
        runtime_role.add_to_policy(
            iam.PolicyStatement(
                actions=["ecr:GetAuthorizationToken"],
                resources=["*"],
            )
        )
        runtime_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:DescribeLogGroups",
                    "logs:DescribeLogStreams",
                    "logs:PutLogEvents",
                ],
                resources=["*"],
            )
        )
        runtime_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                ],
                resources=self._model_resource_arns(model_id),
            )
        )
        runtime_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "bedrock-agentcore:StartCodeInterpreterSession",
                    "bedrock-agentcore:InvokeCodeInterpreter",
                    "bedrock-agentcore:StopCodeInterpreterSession",
                ],
                resources=[
                    (
                        f"arn:{Aws.PARTITION}:bedrock-agentcore:{Aws.REGION}:"
                        "aws:code-interpreter/aws.codeinterpreter.v1"
                    )
                ],
            )
        )
        return runtime_role

    def _model_resource_arns(self, model_id: str) -> list[str]:
        if model_id.startswith("arn:"):
            return [model_id]
        return [
            f"arn:{Aws.PARTITION}:bedrock:*::foundation-model/*",
            (
                f"arn:{Aws.PARTITION}:bedrock:{Aws.REGION}:{Aws.ACCOUNT_ID}:"
                "inference-profile/*"
            ),
        ]

