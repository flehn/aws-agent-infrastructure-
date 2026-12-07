from __future__ import annotations

import sys
from pathlib import Path

from aws_cdk.assertions import Match, Template

INFRA_DIR = Path(__file__).resolve().parents[1]
if str(INFRA_DIR) not in sys.path:
    sys.path.insert(0, str(INFRA_DIR))

from platform_app import build_app  # noqa: E402


def test_full_stack_synthesis_with_all_features_enabled() -> None:
    app = build_app(
        context={
            "project_name": "demo",
            "environment": "prod",
            "enable_frontend": True,
            "enable_alb": True,
            "enable_waf": True,
            "enable_agentcore_memory": True,
            "enable_agentcore_gateway": True,
            "enable_vpc_endpoints": True,
            "skip_docker_build": True,
        }
    )

    stacks = {stack.stack_name: stack for stack in app.node.children}
    assert "demo-prod-network" in stacks
    assert "demo-prod-auth" in stacks
    assert "demo-prod-data" in stacks
    assert "demo-prod-agentcore" in stacks
    assert "demo-prod-edge" in stacks

    # NetworkStack: VPC + Gateway & Interface endpoints
    net_tpl = Template.from_stack(stacks["demo-prod-network"])
    net_tpl.resource_count_is("AWS::EC2::VPC", 1)
    net_tpl.resource_count_is("AWS::EC2::VPCEndpoint", 6)

    # AuthStack: Cognito UserPool + Client + Domain
    auth_tpl = Template.from_stack(stacks["demo-prod-auth"])
    auth_tpl.resource_count_is("AWS::Cognito::UserPool", 1)
    auth_tpl.resource_count_is("AWS::Cognito::UserPoolClient", 1)
    auth_tpl.resource_count_is("AWS::Cognito::UserPoolDomain", 1)

    # DataStack: DynamoDB PAY_PER_REQUEST + PITR + TTL + GSI1
    data_tpl = Template.from_stack(stacks["demo-prod-data"])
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
    ac_tpl = Template.from_stack(stacks["demo-prod-agentcore"])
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

    # EdgeStack: ALB + Fargate + WAFv2 + Private S3 + CloudFront OAC
    edge_tpl = Template.from_stack(stacks["demo-prod-edge"])
    edge_tpl.resource_count_is("AWS::ElasticLoadBalancingV2::LoadBalancer", 1)
    edge_tpl.resource_count_is("AWS::ECS::Service", 1)
    edge_tpl.resource_count_is("AWS::WAFv2::WebACL", 1)
    edge_tpl.resource_count_is("AWS::WAFv2::WebACLAssociation", 1)
    edge_tpl.resource_count_is("AWS::CloudFront::Distribution", 1)
    edge_tpl.resource_count_is("AWS::CloudFront::OriginAccessControl", 1)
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
            "skip_docker_build": True,
        }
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
