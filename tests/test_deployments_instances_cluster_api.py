"""Unit tests for deployments, instances lifecycle, cluster visibility, and platform metrics."""

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_deployments_status_contract():
    response = client.get("/api/v1/deployments/status")
    assert response.status_code == 200
    data = response.json()

    assert data["platform"] == "octodemo.cloud"
    assert "summary" in data
    assert data["summary"]["global_platform_status"] == "OPERATIONAL"
    assert len(data["applications"]) >= 5
    app_ids = {a["id"] for a in data["applications"]}
    assert {"cp", "obs", "ops", "guardian", "observeai"} <= app_ids

    assert len(data["components"]) >= 18
    comp_ids = {c["id"] for c in data["components"]}
    assert {"c0", "c1", "c2", "c7", "c8", "c11", "c17"} <= comp_ids


def test_platform_metrics_contract():
    response = client.get("/api/v1/metrics/platform")
    assert response.status_code == 200
    data = response.json()

    assert data["platform_status"] == "OPTIMAL"
    assert data["active_demo_users"] > 0
    assert data["ingest_rate_events_per_sec"] > 0
    assert "cluster_health" in data
    assert "cpu_utilization_pct" in data["cluster_health"]


def test_instances_list_contract():
    response = client.get("/api/v1/instances")
    assert response.status_code == 200
    data = response.json()

    assert data["total_instances"] >= 6
    inst_ids = {i["id"] for i in data["instances"]}
    assert {"inst-cp-01", "inst-bastion-01", "inst-goad-dc01"} <= inst_ids


def test_instance_start_stop_restart_lifecycle():
    # Target un-protected instance
    target_id = "inst-multicloud-01"

    # Start
    start_resp = client.post(f"/api/v1/instances/{target_id}/start")
    assert start_resp.status_code == 200
    assert start_resp.json()["instance"]["state"] == "RUNNING"

    # Restart
    restart_resp = client.post(f"/api/v1/instances/{target_id}/restart")
    assert restart_resp.status_code == 200
    assert restart_resp.json()["instance"]["state"] == "RUNNING"
    assert restart_resp.json()["instance"]["last_action"] == "restart"

    # Stop
    stop_resp = client.post(f"/api/v1/instances/{target_id}/stop")
    assert stop_resp.status_code == 200
    assert stop_resp.json()["instance"]["state"] == "STOPPED"


def test_protected_instance_cannot_be_stopped():
    protected_id = "inst-cp-01"
    stop_resp = client.post(f"/api/v1/instances/{protected_id}/stop")
    assert stop_resp.status_code == 403
    assert "protected" in stop_resp.json()["detail"].lower()


def test_instance_not_found():
    resp = client.get("/api/v1/instances/non-existent-instance-id")
    assert resp.status_code == 404

    resp = client.post("/api/v1/instances/non-existent-instance-id/start")
    assert resp.status_code == 404


def test_cluster_visibility_status_contract():
    response = client.get("/api/v1/cluster/status")
    assert response.status_code == 200
    data = response.json()

    assert data["kubernetes_version"] == "v1.30.2"
    assert data["cluster_health"] == "HEALTHY"
    assert len(data["node_pools"]) >= 3
    assert len(data["namespaces"]) >= 5

    # Check nodes
    nodes_resp = client.get("/api/v1/cluster/nodes")
    assert nodes_resp.status_code == 200
    assert nodes_resp.json()["count"] >= 10

    # Check workloads
    workloads_resp = client.get("/api/v1/cluster/workloads")
    assert workloads_resp.status_code == 200
    ns_names = {ns["name"] for ns in workloads_resp.json()["namespaces"]}
    assert {"observeai", "guardian", "aetherops", "istio-system"} <= ns_names
