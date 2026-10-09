"""Immutable, component-aware navigation for the OKE control-plane UI."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping


@dataclass(frozen=True)
class MenuDefinition:
    id: str
    label: str
    icon: str
    route: str
    group: str
    required_components: tuple[str, ...] = ()
    description: str = ""


MENU_DEFINITIONS: tuple[MenuDefinition, ...] = (
    MenuDefinition("dashboard", "Dashboard", "fas fa-th-large", "/", "core", description="Runtime and component health."),
    MenuDefinition("operations", "Operations", "fas fa-list-check", "/operations", "core", description="Read-only component status and rollout evidence."),
    MenuDefinition("security", "Security Jobs", "fas fa-shield-halved", "/security", "security", ("c7",), "Private C7 machine API status."),
    MenuDefinition("kubernetes", "Kubernetes", "fas fa-dharmachakra", "/kubernetes", "platform", ("c8",), "OKE workload state."),
    MenuDefinition("observability", "Observability", "fas fa-chart-line", "/observability", "platform", ("c2",), "Metrics and logs integration state."),
    MenuDefinition("genai", "GenAI", "fas fa-robot", "/genai", "platform", ("c12",), "GenAI runtime status."),
)


DEFAULT_COMPONENTS: tuple[Mapping[str, str], ...] = (
    {"id": "c2", "label": "Observability", "status": "not_deployed"},
    {"id": "c7", "label": "Security Lab", "status": "not_deployed"},
    {"id": "c8", "label": "OKE", "status": "deployed"},
    {"id": "c12", "label": "GenAI", "status": "not_deployed"},
)


def deployed_component_ids(components: Iterable[Mapping[str, str]]) -> frozenset[str]:
    return frozenset(
        component["id"]
        for component in components
        if component.get("status") in {"deployed", "deploying"}
    )


def build_menu(components: Iterable[Mapping[str, str]]) -> list[dict[str, object]]:
    deployed = deployed_component_ids(components)
    return [
        {
            "id": definition.id,
            "label": definition.label,
            "icon": definition.icon,
            "route": definition.route,
            "group": definition.group,
            "description": definition.description,
            "required_components": list(definition.required_components),
            "enabled": all(component in deployed for component in definition.required_components),
        }
        for definition in MENU_DEFINITIONS
    ]
