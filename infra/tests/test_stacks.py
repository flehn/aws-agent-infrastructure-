from __future__ import annotations

import sys
from pathlib import Path

import aws_cdk as cdk
from aws_cdk.assertions import Match, Template

INFRA_DIR = Path(__file__).resolve().parents[1]
if str(INFRA_DIR) not in sys.path:
    sys.path.insert(0, str(INFRA_DIR))

from platform_app import build_app  # noqa: E402

TEST_ENV = cdk.Environment(account="123456789012", region="us-east-1")
TEST_AGENT_IMAGE = "123456789012.dkr.ecr.us-east-1.amazonaws.com/agent:v1"
TEST_BFF_IMAGE = "123456789012.dkr.ecr.us-east-1.amazonaws.com/bff:v1"


def test_full_stack_synthesis_with_all_features_enabled() -> None:
    app = build_app(
        context={
            "project_name": "platform",
            "environment": "prod",
            "enable_frontend": True,
            "enable_alb": True,
            "enable_waf": True,
            "enable_agentcore_memory": True,
            "enable_agentcore_gateway": True,
            "enable_vpc_endpoints": True,
            "agent_image_uri": TEST_AGENT_IMAGE,
            "bff_image_uri": TEST_BFF_IMAGE,
            "auth_callback_urls": ["https://app.example.com"],
            "auth_logout_urls": ["https://app.example.com"],
        },
        env=TEST_ENV,
    )

    stacks = {stack.stack_name: stack for stack in app.node.children}
    assert "platform-prod-network" in stacks
    assert "platform-prod-auth" in stacks
    assert "platform-prod-data" in stacks
    assert "platform-prod-agentcore" in stacks
    assert "platform-prod-edge" in stacks

    # NetworkStack: VPC + 2 Gateway + 4 Interface endpoints
    net_tpl = Template.from_stack(stacks["platform-prod-network"])
    net_tpl.resource_count_is("AWS::EC2::VPC", 1)
    net_tpl.resource_count_is("AWS::EC2::VPCEndpoint", 6)

    # AuthStack: Cognito UserPool (self-signup + optional MFA) + Client + Domain
    auth_tpl = Template.from_stack(stacks["platform-prod-auth"])
    auth_tpl.resource_count_is("AWS::Cognito::UserPool", 1)
    auth_tpl.has_resource_properties(
        "AWS::Cognito::UserPool",
        {
            "AdminCreateUserConfig": {"AllowAdminCreateUserOnly": False},
            "MfaConfiguration": "OPTIONAL",
            "UserAttributeUpdateSettings": {
                "AttributesRequireVerificationBeforeUpdate": ["email"],
            },
        },
    )
    auth_tpl.has_resource_properties(
        "AWS::Cognito::UserPoolClient",
        {
            "CallbackURLs": ["https://app.example.com"],
            "LogoutURLs": ["https://app.example.com"],
            "AllowedOAuthScopes": Match.array_with(["aws.cognito.signin.user.admin"]),
        },
    )
    auth_tpl.resource_count_is("AWS::Cognito::UserPoolDomain", 1)

    # DataStack: DynamoDB PAY_PER_REQUEST + PITR + TTL + GSI1
    data_tpl = Template.from_stack(stacks["platform-prod-data"])
    data_tpl.has_resource_properties(
        "AWS::DynamoDB::Table",
        {
            "BillingMode": "PAY_PER_REQUEST",
            "PointInTimeRecoverySpecification": {"PointInTimeRecoveryEnabled": True},
            "TimeToLiveSpecification": {"AttributeName": "expires_at", "Enabled": True},
            "GlobalSecondaryIndexes": Match.array_with([Match.object_like({"IndexName": "GSI1"})]),
        },
    )

    # AgentCoreStack: Runtime (HTTP + VPC + Cognito JWT) + Memory + Gateway
    ac_tpl = Template.from_stack(stacks["platform-prod-agentcore"])
    ac_tpl.has_resource_properties(
        "AWS::BedrockAgentCore::Runtime",
        {
            "ProtocolConfiguration": "HTTP",
            "NetworkConfiguration": Match.object_like({"NetworkMode": "VPC"}),
            "AuthorizerConfiguration": Match.object_like(
                {"CustomJWTAuthorizer": Match.object_like({})}
            ),
        },
    )
    ac_tpl.resource_count_is("AWS::BedrockAgentCore::Memory", 1)
    ac_tpl.resource_count_is("AWS::BedrockAgentCore::Gateway", 1)

    # EdgeStack: ALB + Fargate BFF (InvokeAgentRuntime + Cognito env) + WAFv2 + S3 + CloudFront
    edge_tpl = Template.from_stack(stacks["platform-prod-edge"])
    edge_tpl.resource_count_is("AWS::ElasticLoadBalancingV2::LoadBalancer", 1)
    edge_tpl.resource_count_is("AWS::ECS::Service", 1)
    edge_tpl.resource_count_is("AWS::WAFv2::WebACL", 1)
    edge_tpl.resource_count_is("AWS::WAFv2::WebACLAssociation", 1)
    edge_tpl.resource_count_is("AWS::CloudFront::Distribution", 1)
    edge_tpl.resource_count_is("AWS::CloudFront::OriginAccessControl", 1)
    edge_tpl.has_output("FrontendDistributionId", {})
    edge_tpl.has_resource_properties(
        "AWS::ECS::TaskDefinition",
        {
            "ContainerDefinitions": Match.array_with(
                [
                    Match.object_like(
                        {
                            "Environment": Match.array_with(
                                [
                                    Match.object_like({"Name": "COGNITO_USER_POOL_ID"}),
                                    Match.object_like({"Name": "COGNITO_CLIENT_ID"}),
                                ]
                            )
                        }
                    )
                ]
            )
        },
    )
    edge_tpl.has_resource_properties(
        "AWS::IAM::Policy",
        {
            "PolicyDocument": {
                "Statement": Match.array_with(
                    [
                        Match.object_like(
                            {
                                "Sid": "InvokeAgentCoreRuntime",
                                "Action": "bedrock-agentcore:InvokeAgentRuntime",
                            }
                        )
                    ]
                )
            }
        },
    )
    edge_tpl.has_resource_properties(
        "AWS::S3::Bucket",
        {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True,
                "BlockPublicPolicy": True,
                "IgnorePublicAcls": True,
                "RestrictPublicBuckets": True,
            }
        },
    )


def test_backend_only_mode_omits_edge_stack() -> None:
    app = build_app(
        context={
            "project_name": "headless",
            "environment": "dev",
            "enable_frontend": False,
            "enable_alb": False,
            "enable_waf": False,
            "enable_agentcore_memory": False,
            "enable_agentcore_gateway": False,
            "agentcore_network_mode": "PUBLIC",
            "agent_image_uri": TEST_AGENT_IMAGE,
        },
        env=TEST_ENV,
    )

    stack_names = {stack.stack_name for stack in app.node.children}
    assert "headless-dev-edge" not in stack_names
    assert "headless-dev-agentcore" in stack_names

    stacks = {stack.stack_name: stack for stack in app.node.children}
    ac_tpl = Template.from_stack(stacks["headless-dev-agentcore"])
    ac_tpl.has_resource_properties(
        "AWS::BedrockAgentCore::Runtime",
        {
            "NetworkConfiguration": {"NetworkMode": "PUBLIC"},
        },
    )
    ac_tpl.resource_count_is("AWS::BedrockAgentCore::Memory", 0)
    ac_tpl.resource_count_is("AWS::BedrockAgentCore::Gateway", 0)
