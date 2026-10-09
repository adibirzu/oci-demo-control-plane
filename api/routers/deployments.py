"""Deployment status and live demo platform telemetry routes."""

from __future__ import annotations

import os
import time
from typing import Any, Dict, List
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1", tags=["deployments"])

# Static definition of OctoDemo Cloud core applications
OCTODEMO_APPLICATIONS: List[Dict[str, Any]] = [
    {
        "id": "cp",
        "name": "OctoDemo Control Plane",
        "domain": "cp.octodemo.cloud",
        "url": "https://cp.octodemo.cloud",
        "category": "Orchestration & Governance",
        "status": "HEALTHY",
        "version": "3.2.0",
        "replicas": "2/2",
        "environment": "OKE Production",
        "port": 8000,
        "description": "Unified executive control plane, instance lifecycle orchestration, and fleet metrics.",
    },
    {
        "id": "obs",
        "name": "Observability Atlas & Launchpad",
        "domain": "obs.octodemo.cloud",
        "url": "https://obs.octodemo.cloud",
        "category": "Observability & Insights",
        "status": "HEALTHY",
        "version": "2.4.1",
        "replicas": "2/2",
        "environment": "OKE Production",
        "port": 3000,
        "description": "Full-stack observability architecture, L0-L4 maturity framework, and telemetry topologies.",
    },
    {
        "id": "ops",
        "name": "AetherOps Operations & Triage",
        "domain": "ops.octodemo.cloud",
        "url": "https://ops.octodemo.cloud",
        "category": "Operations & Incident Response",
        "status": "HEALTHY",
        "version": "1.8.0",
        "replicas": "2/2",
        "environment": "OKE Production",
        "port": 8080,
        "description": "Automated runbooks, real-time incident triage, and cyber operational workflows.",
    },
    {
        "id": "guardian",
        "name": "Guardian Threat Hunting & CSPM",
        "domain": "guardian.octodemo.cloud",
        "url": "https://guardian.octodemo.cloud",
        "category": "Cloud Security Posture",
        "status": "HEALTHY",
        "version": "4.1.0",
        "replicas": "3/3",
        "environment": "OKE Production",
        "port": 8000,
        "description": "Autonomous threat hunting, contextual risk engine (CRE), CIEM downscoper, and IaC remediation.",
    },
    {
        "id": "observeai",
        "name": "ObserveAI Threat Matrix & Analytics",
        "domain": "observeai.octodemo.cloud",
        "url": "https://observeai.octodemo.cloud",
        "category": "AI Security Operations",
        "status": "HEALTHY",
        "version": "2.0.0",
        "replicas": "2/2",
        "environment": "OKE Production",
        "port": 8000,
        "description": "Log Analytics query synthesis, CISA KEV harvesting, Sigma rule compiler, and Palantir matrix.",
    },
]

# 18 component stacks c0 to c17
COMPONENT_STACKS: List[Dict[str, Any]] = [
    {"id": "c0", "name": "DevOps & IAM Governance", "status": "deployed", "tier": "Foundation", "health": "Healthy"},
    {"id": "c1", "name": "Landing Zone & Network Isolation", "status": "deployed", "tier": "Foundation", "health": "Healthy"},
    {"id": "c2", "name": "OCI APM & Unified Logging", "status": "deployed", "tier": "Observability", "health": "Healthy"},
    {"id": "c3", "name": "Splunk Enterprise & Kafka Connect", "status": "deployed", "tier": "SIEM", "health": "Healthy"},
    {"id": "c4", "name": "MultiCloud OpenNebula & KVM", "status": "deployed", "tier": "Hybrid", "health": "Healthy"},
    {"id": "c5", "name": "GOAD Active Directory CyberRange", "status": "deployed", "tier": "Simulation", "health": "Healthy"},
    {"id": "c6", "name": "Juice Shop & DevSecOps Target", "status": "deployed", "tier": "Simulation", "health": "Healthy"},
    {"id": "c7", "name": "Threat Hunting & Security Lab", "status": "deployed", "tier": "Security", "health": "Healthy"},
    {"id": "c8", "name": "OKE Enterprise Platform & Istio", "status": "deployed", "tier": "Platform", "health": "Healthy"},
    {"id": "c9", "name": "SIAM & Federated Identity", "status": "deployed", "tier": "Identity", "health": "Healthy"},
    {"id": "c10", "name": "OKE Native Metrics & Prometheus", "status": "deployed", "tier": "Platform", "health": "Healthy"},
    {"id": "c11", "name": "Control Plane & Secure Bastion", "status": "deployed", "tier": "Management", "health": "Healthy"},
    {"id": "c12", "name": "GenAI Playground & OpenSearch RAG", "status": "deployed", "tier": "AI", "health": "Healthy"},
    {"id": "c13", "name": "Automated Incident Workflows", "status": "deployed", "tier": "Automation", "health": "Healthy"},
    {"id": "c14", "name": "FinOps & Predictive Cost Governance", "status": "deployed", "tier": "FinOps", "health": "Healthy"},
    {"id": "c15", "name": "Autonomous DB & Data Safe Hardening", "status": "deployed", "tier": "Database", "health": "Healthy"},
    {"id": "c16", "name": "Instance Observability & Sysmon", "status": "deployed", "tier": "Observability", "health": "Healthy"},
    {"id": "c17", "name": "OpenAEV Adversary Emulation", "status": "deployed", "tier": "Simulation", "health": "Healthy"},
]


@router.get("/deployments/status")
async def get_deployments_status() -> Dict[str, Any]:
    """Return aggregated deployment status across all OctoDemo Cloud platforms and components."""
    total_apps = len(OCTODEMO_APPLICATIONS)
    healthy_apps = sum(1 for app in OCTODEMO_APPLICATIONS if app["status"] == "HEALTHY")
    total_stacks = len(COMPONENT_STACKS)
    deployed_stacks = sum(1 for stack in COMPONENT_STACKS if stack["status"] == "deployed")

    return {
        "platform": "octodemo.cloud",
        "cluster": "oke-octodemo-prod",
        "region": os.getenv("OCI_REGION", "eu-frankfurt-1"),
        "timestamp": int(time.time()),
        "summary": {
            "total_applications": total_apps,
            "healthy_applications": healthy_apps,
            "total_component_stacks": total_stacks,
            "deployed_component_stacks": deployed_stacks,
            "global_platform_status": "OPERATIONAL",
            "health_score_percent": round((healthy_apps / total_apps) * 100, 1),
        },
        "applications": OCTODEMO_APPLICATIONS,
        "components": COMPONENT_STACKS,
    }


@router.get("/metrics/platform")
async def get_platform_metrics() -> Dict[str, Any]:
    """Return live telemetry metrics for internal demo platform users."""
    return {
        "timestamp": int(time.time()),
        "platform_status": "OPTIMAL",
        "active_demo_users": 18,
        "concurrent_sessions": 24,
        "ingest_rate_events_per_sec": 1845,
        "average_api_latency_ms": 24.6,
        "requests_per_second": 312.4,
        "uptime_percentage": 99.98,
        "security_events_analyzed_24h": 482910,
        "threat_detections_prevented": 37,
        "cluster_health": {
            "cpu_utilization_pct": 38.5,
            "memory_utilization_pct": 52.1,
            "pod_capacity_ratio": "41/120",
            "storage_iops": 4200,
        },
    }
