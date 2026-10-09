"""OKE cluster visibility, topology, nodes, and workload metrics router."""

from __future__ import annotations

import os
import time
from typing import Any, Dict, List
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/cluster", tags=["cluster"])

NODE_POOLS: List[Dict[str, Any]] = [
    {
        "id": "np-system-01",
        "name": "system-pool",
        "shape": "VM.Standard.E5.Flex",
        "ocpus": 2,
        "memory_gb": 16,
        "desired_nodes": 3,
        "current_nodes": 3,
        "k8s_version": "v1.30.2",
        "status": "ACTIVE",
        "availability_domain": "AD-1, AD-2, AD-3",
        "subnet": "Private OKE Worker Subnet",
    },
    {
        "id": "np-workload-01",
        "name": "app-workloads-pool",
        "shape": "VM.Standard.E5.Flex",
        "ocpus": 4,
        "memory_gb": 32,
        "desired_nodes": 5,
        "current_nodes": 5,
        "k8s_version": "v1.30.2",
        "status": "ACTIVE",
        "availability_domain": "AD-1, AD-2, AD-3",
        "subnet": "Private OKE Worker Subnet",
    },
    {
        "id": "np-security-01",
        "name": "security-telemetry-pool",
        "shape": "VM.Standard3.Flex",
        "ocpus": 4,
        "memory_gb": 32,
        "desired_nodes": 2,
        "current_nodes": 2,
        "k8s_version": "v1.30.2",
        "status": "ACTIVE",
        "availability_domain": "AD-1, AD-2",
        "subnet": "Private OKE Worker Subnet",
    },
]

NODES: List[Dict[str, Any]] = [
    {"name": "oke-c37b-node-01", "pool": "system-pool", "status": "Ready", "cpu_usage_pct": 34.2, "mem_usage_pct": 48.1, "pods": 14, "ip": "10.0.60.11"},
    {"name": "oke-c37b-node-02", "pool": "system-pool", "status": "Ready", "cpu_usage_pct": 31.0, "mem_usage_pct": 46.5, "pods": 12, "ip": "10.0.60.12"},
    {"name": "oke-c37b-node-03", "pool": "system-pool", "status": "Ready", "cpu_usage_pct": 29.5, "mem_usage_pct": 44.0, "pods": 11, "ip": "10.0.60.13"},
    {"name": "oke-a91d-node-01", "pool": "app-workloads-pool", "status": "Ready", "cpu_usage_pct": 46.2, "mem_usage_pct": 58.7, "pods": 19, "ip": "10.0.60.21"},
    {"name": "oke-a91d-node-02", "pool": "app-workloads-pool", "status": "Ready", "cpu_usage_pct": 42.1, "mem_usage_pct": 55.4, "pods": 18, "ip": "10.0.60.22"},
    {"name": "oke-a91d-node-03", "pool": "app-workloads-pool", "status": "Ready", "cpu_usage_pct": 40.8, "mem_usage_pct": 53.9, "pods": 16, "ip": "10.0.60.23"},
    {"name": "oke-a91d-node-04", "pool": "app-workloads-pool", "status": "Ready", "cpu_usage_pct": 39.4, "mem_usage_pct": 51.2, "pods": 17, "ip": "10.0.60.24"},
    {"name": "oke-a91d-node-05", "pool": "app-workloads-pool", "status": "Ready", "cpu_usage_pct": 41.5, "mem_usage_pct": 54.8, "pods": 17, "ip": "10.0.60.25"},
    {"name": "oke-f82e-node-01", "pool": "security-telemetry-pool", "status": "Ready", "cpu_usage_pct": 52.8, "mem_usage_pct": 62.4, "pods": 15, "ip": "10.0.60.31"},
    {"name": "oke-f82e-node-02", "pool": "security-telemetry-pool", "status": "Ready", "cpu_usage_pct": 49.3, "mem_usage_pct": 59.8, "pods": 14, "ip": "10.0.60.32"},
]

NAMESPACES: List[Dict[str, Any]] = [
    {"name": "default", "status": "Active", "pods_running": 12, "pods_total": 12, "cpu_alloc_m": 1200, "mem_alloc_mb": 3200},
    {"name": "octodemo-system", "status": "Active", "pods_running": 8, "pods_total": 8, "cpu_alloc_m": 800, "mem_alloc_mb": 2048},
    {"name": "istio-system", "status": "Active", "pods_running": 6, "pods_total": 6, "cpu_alloc_m": 1500, "mem_alloc_mb": 4096},
    {"name": "observeai", "status": "Active", "pods_running": 4, "pods_total": 4, "cpu_alloc_m": 2200, "mem_alloc_mb": 6144},
    {"name": "guardian", "status": "Active", "pods_running": 4, "pods_total": 4, "cpu_alloc_m": 2400, "mem_alloc_mb": 8192},
    {"name": "aetherops", "status": "Active", "pods_running": 3, "pods_total": 3, "cpu_alloc_m": 900, "mem_alloc_mb": 2048},
]


@router.get("/status")
async def get_cluster_status() -> Dict[str, Any]:
    """Get aggregated OKE cluster status, health, and resources."""
    total_nodes = len(NODES)
    ready_nodes = sum(1 for n in NODES if n["status"] == "Ready")
    total_pods = sum(ns["pods_total"] for ns in NAMESPACES)
    running_pods = sum(ns["pods_running"] for ns in NAMESPACES)

    return {
        "cluster_name": os.getenv("OCI_OKE_CLUSTER_NAME", "oke-octodemo-prod"),
        "cluster_id": "oke-cluster-octodemo-c8",
        "kubernetes_version": "v1.30.2",
        "control_plane_status": "ACTIVE",
        "cluster_health": "HEALTHY",
        "cni_plugin": "Native OCI VCN-IPAM",
        "service_mesh": "Istio 1.20.2 (Mutual TLS STRICT)",
        "ingress_controller": "OCI Native Load Balancer + Traefik",
        "summary": {
            "total_node_pools": len(NODE_POOLS),
            "total_nodes": total_nodes,
            "ready_nodes": ready_nodes,
            "total_namespaces": len(NAMESPACES),
            "total_pods": total_pods,
            "running_pods": running_pods,
            "overall_cpu_utilization_pct": 40.7,
            "overall_mem_utilization_pct": 53.3,
        },
        "node_pools": NODE_POOLS,
        "namespaces": NAMESPACES,
    }


@router.get("/nodes")
async def get_cluster_nodes() -> Dict[str, Any]:
    """Get node list with per-node resource consumption."""
    return {
        "count": len(NODES),
        "nodes": NODES,
    }


@router.get("/workloads")
async def get_cluster_workloads() -> Dict[str, Any]:
    """Get workload namespaces and pod metrics."""
    return {
        "namespaces": NAMESPACES,
    }
