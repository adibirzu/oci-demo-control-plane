from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app


client = TestClient(app)


def test_control_plane_starts_without_parent_project_imports():
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["runtime"] == "oke"


def test_menu_contract_is_dynamic_and_component_scoped():
    response = client.get("/api/menus")

    assert response.status_code == 200
    menu_ids = {menu["id"] for menu in response.json()["menus"]}
    assert {"dashboard", "operations", "security"} <= menu_ids
    assert all("required_components" in menu for menu in response.json()["menus"])


def test_oke_base_is_hardened_and_internal_only():
    manifest = (Path(__file__).parents[1] / "deploy" / "oke" / "deployment.yaml").read_text()
    service = (Path(__file__).parents[1] / "deploy" / "oke" / "service.yaml").read_text()

    assert "readOnlyRootFilesystem: true" in manifest
    assert "allowPrivilegeEscalation: false" in manifest
    assert 'drop: ["ALL"]' in manifest
    assert "type: ClusterIP" in service
