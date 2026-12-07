from __future__ import annotations

from pathlib import Path

from aws_cdk import CfnOutput, RemovalPolicy, Stack
from aws_cdk import aws_bedrockagentcore as bedrockagentcore
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_ecr_assets as ecr_assets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_logs as logs
from config import PlatformConfig
from constructs import Construct

REPO_ROOT = Path(__file__).resolve().parents[2]
AGENT_DOCKER_DIR = REPO_ROOT / "backend" / "agent"


class AgentCoreStack(Stack):
    """Amazon Bedrock AgentCore Runtime, Memory (optional), Gateway (optional), and IAM."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        config: PlatformConfig,
        vpc: ec2.IVpc,
        agentcore_sg: ec2.ISecurityGroup,
        sessions_table: dynamodb.ITable,
        oidc_discovery_url: str,
        allowed_client_ids: list[str],
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Container image artifact (ARM64 required by Bedrock AgentCore Runtime)
        if config.agent_image_uri:
            container_uri = config.agent_image_uri
        elif config.skip_docker_build:
            container_uri = (
                f"{self.account}.dkr.ecr.{self.region}.amazonaws.com/{config.prefix}-agent:latest"
            )
        else:
            self.agent_image = ecr_assets.DockerImageAsset(
                self,
                "AgentContainerImage",
                directory=str(AGENT_DOCKER_DIR),
                platform=ecr_assets.Platform.LINUX_ARM64,
            )
            container_uri = self.agent_image.image_uri

        # Least-privilege execution role for AgentCore Runtime with confused-deputy guard
        self.execution_role = iam.Role(
            self,
            "AgentCoreExecutionRole",
            role_name=f"{config.prefix}-agentcore-exec-role",
            assumed_by=iam.ServicePrincipal(
                "bedrock-agentcore.amazonaws.com",
                conditions={
                    "StringEquals": {"aws:SourceAccount": self.account},
                },
            ),
            description="Execution role for Amazon Bedrock AgentCore Runtime",
        )

        # Allow invoking configured Amazon Bedrock foundation models & inference profiles
        self.execution_role.add_to_policy(
            iam.PolicyStatement(
                sid="BedrockModelInvocation",
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                ],
                resources=[
                    f"arn:{self.partition}:bedrock:*::foundation-model/*",
                    f"arn:{self.partition}:bedrock:*:{self.account}:inference-profile/*",
                ],
            )
        )

        # Allow ECR image pulls and CloudWatch/X-Ray observability
        self.execution_role.add_to_policy(
            iam.PolicyStatement(
                sid="EcrAndObservability",
                actions=[
                    "ecr:GetAuthorizationToken",
                    "ecr:BatchGetImage",
                    "ecr:GetDownloadUrlForLayer",
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                    "xray:PutTraceSegments",
                    "xray:PutTelemetryRecords",
                    "cloudwatch:PutMetricData",
                ],
                resources=["*"],
            )
        )

        sessions_table.grant_read_write_data(self.execution_role)

        # Dedicated CloudWatch Log Group for application/runtime telemetry
        self.log_group = logs.LogGroup(
            self,
            "AgentCoreLogGroup",
            log_group_name=f"/aws/bedrock-agentcore/{config.prefix}",
            retention=logs.RetentionDays.THREE_MONTHS
            if config.is_prod
            else logs.RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.RETAIN if config.is_prod else RemovalPolicy.DESTROY,
        )

        # Network configuration: VPC (private subnets) or PUBLIC
        if config.agentcore_network_mode == "VPC":
            private_subnet_ids = [subnet.subnet_id for subnet in vpc.private_subnets]
            network_config = bedrockagentcore.CfnRuntime.NetworkConfigurationProperty(
                network_mode="VPC",
                network_mode_config=bedrockagentcore.CfnRuntime.VpcConfigProperty(
                    security_groups=[agentcore_sg.security_group_id],
                    subnets=private_subnet_ids,
                ),
            )
        else:
            network_config = bedrockagentcore.CfnRuntime.NetworkConfigurationProperty(
                network_mode="PUBLIC",
            )

        # Inbound Cognito JWT authorization
        authorizer_config = bedrockagentcore.CfnRuntime.AuthorizerConfigurationProperty(
            custom_jwt_authorizer=bedrockagentcore.CfnRuntime.CustomJWTAuthorizerConfigurationProperty(
                discovery_url=oidc_discovery_url,
                allowed_clients=allowed_client_ids,
            )
        )

        self.runtime = bedrockagentcore.CfnRuntime(
            self,
            "AgentCoreRuntime",
            agent_runtime_name=f"{config.safe_underscore_prefix}_runtime",
            description=f"Bedrock AgentCore Runtime for {config.prefix}",
            role_arn=self.execution_role.role_arn,
            protocol_configuration="HTTP",
            agent_runtime_artifact=bedrockagentcore.CfnRuntime.AgentRuntimeArtifactProperty(
                container_configuration=bedrockagentcore.CfnRuntime.ContainerConfigurationProperty(
                    container_uri=container_uri,
                )
            ),
            authorizer_configuration=authorizer_config,
            network_configuration=network_config,
            environment_variables={
                "AWS_REGION": self.region,
                "BEDROCK_MODEL_ID": config.bedrock_model_id,
                "DYNAMODB_TABLE_NAME": sessions_table.table_name,
                "ENVIRONMENT": config.environment,
                "LOCAL_MOCK_MODE": "false",
            },
        )

        CfnOutput(self, "AgentRuntimeArn", value=self.runtime.attr_agent_runtime_arn)
        CfnOutput(self, "AgentRuntimeId", value=self.runtime.attr_agent_runtime_id)

        # Optional: Managed Bedrock AgentCore Memory
        self.memory: bedrockagentcore.CfnMemory | None = None
        if config.enable_agentcore_memory:
            self.memory = bedrockagentcore.CfnMemory(
                self,
                "AgentCoreMemory",
                name=f"{config.safe_underscore_prefix}_memory",
                description=f"Managed conversation memory for {config.prefix}",
                event_expiry_duration=30,
                memory_execution_role_arn=self.execution_role.role_arn,
            )
            CfnOutput(self, "AgentMemoryArn", value=self.memory.attr_memory_arn)

        # Optional: Managed Bedrock AgentCore Gateway (MCP tool gateway + JWT auth)
        self.gateway: bedrockagentcore.CfnGateway | None = None
        if config.enable_agentcore_gateway:
            self.gateway = bedrockagentcore.CfnGateway(
                self,
                "AgentCoreGateway",
                name=f"{config.prefix}-gateway",
                description=f"MCP Tool Gateway for {config.prefix}",
                role_arn=self.execution_role.role_arn,
                authorizer_type="CUSTOM_JWT",
                protocol_type="MCP",
                authorizer_configuration=bedrockagentcore.CfnGateway.AuthorizerConfigurationProperty(
                    custom_jwt_authorizer=bedrockagentcore.CfnGateway.CustomJWTAuthorizerConfigurationProperty(
                        discovery_url=oidc_discovery_url,
                        allowed_clients=allowed_client_ids,
                    )
                ),
            )
            CfnOutput(self, "AgentGatewayArn", value=self.gateway.attr_gateway_arn)
