COMPONENT_METADATA = {
    "c0": {
        "capabilities": [
            "OCI Identity Domain Setup",
            "Service User & Auth Token Provisioning",
            "OCI DevOps Project & Pipelines",
            "GitHub Repository Mirroring",
        ],
        "tools": ["OCI CLI", "IAM", "DevOps"],
        "pages": ["OCI DevOps Console", "Identity Domains"],
        "documentation": "docs/architecture.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c0_devops.py",
        "console_resources": {
            "devops_project_ocid": ("DevOps Project", "DevOps"),
        },
    },
    "c1": {
        "capabilities": [
            "Foundational Networking (3 VCNs, Local Peering)",
            "Identity Management (9 IAM Policies)",
            "Security Posture (Cloud Guard + Targets)",
            "Security Zones (CIS L1 on database compartment)",
            "Network Security Groups (ATP, App, Splunk)",
            "Dynamic Groups (Mgmt Agents, OKE Nodes)",
            "Compartment Isolation (6 Compartments)",
        ],
        "tools": ["Terraform", "OCI CLI", "Bash"],
        "pages": ["OCI Networking Console", "Cloud Guard Dashboard", "Security Zones Console"],
        "documentation": "docs/architecture.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c1_landing_zone.py",
        "console_resources": {
            "comp_security": ("demo-security", "Compartments"),
            "comp_network": ("demo-network", "Compartments"),
            "comp_observability": ("demo-observability", "Compartments"),
            "comp_applications": ("demo-applications", "Compartments"),
            "comp_database": ("demo-database", "Compartments"),
            "comp_cyberrange": ("demo-cyberrange", "Compartments"),
            "vcn_hub_ocid": ("Hub VCN", "Networking"),
            "vcn_splunk_ocid": ("Splunk VCN", "Networking"),
            "vcn_cyberrange_ocid": ("CyberRange VCN", "Networking"),
            "subnet_public_ocid": ("Public Subnet", "Networking"),
            "subnet_private_apps_ocid": ("Private Apps Subnet", "Networking"),
            "subnet_private_db_ocid": ("Private DB Subnet", "Networking"),
            "nsg_atp_db_ocid": ("NSG: ATP Database", "Networking"),
            "nsg_app_vms_ocid": ("NSG: App VMs", "Networking"),
            "nsg_splunk_ocid": ("NSG: Splunk", "Networking"),
            "security_zone_ocid": ("Security Zone", "Security"),
        },
    },
    "c2": {
        "capabilities": ["Application Performance Monitoring", "Unified Logging", "Infrastructure Monitoring", "Stack Monitoring"],
        "tools": ["OCI APM", "Log Analytics", "Management Agents"],
        "pages": ["APM Domain Dashboard", "Log Explorer"],
        "documentation": "docs/architecture.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c2_observability.py",
        "console_resources": {
            "oci_apm_domain_id": ("APM Domain", "Observability"),
            "log_analytics_log_group_id": ("Log Analytics Group", "Observability"),
            "stream_ocid_oci_unified": ("oci-unified-stream", "Streaming"),
            "stream_ocid_apm_traces": ("apm-traces-stream", "Streaming"),
            "stream_ocid_vuln_app": ("vuln-app-stream", "Streaming"),
            "stream_ocid_focus_cost": ("focus-cost-stream", "Streaming"),
            "stream_ocid_multicloud": ("multicloud-stream", "Streaming"),
            "stream_ocid_detection_alerts": ("detection-alerts-stream", "Streaming"),
            "stream_ocid_audit_events": ("audit-events-stream", "Streaming"),
        },
    },
    "c3": {
        "capabilities": ["Security Information & Event Management (SIEM)", "Data Lake Integration", "Cross-Cloud Monitoring"],
        "tools": ["Splunk Enterprise", "OCI Streaming (Kafka)", "OCI Service Connector Hub"],
        "pages": ["Splunk Web Interface", "Kafka Connect Dashboard"],
        "documentation": "docs/SPLUNK_KAFKA_CONNECT_OCI_STREAMING.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c3_splunk.py",
        "console_resources": {
            "subnet_splunk_ocid": ("Splunk Subnet", "Networking"),
        },
    },
    "c4": {
        "capabilities": ["Virtualization Management", "Multi-Cloud Resource Integration", "Legacy Workload Modernization"],
        "tools": ["OpenNebula", "Ansible", "Terraform"],
        "pages": ["OpenNebula Sunstone", "Multi-Cloud Ops Console"],
        "documentation": "docs/architecture.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c4_multicloud.py",
        "console_resources": {},
    },
    "c5": {
        "capabilities": ["Active Directory Security", "Attack Path Analysis", "EDR Integration"],
        "tools": ["GOAD", "Sysmon", "Management Agents"],
        "pages": ["AD Event Dashboard"],
        "documentation": "docs/architecture.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c5_goad_detections.py",
        "console_resources": {
            "subnet_goad_ocid": ("GOAD Subnet", "Networking"),
            "subnet_attack_ocid": ("Attack Subnet", "Networking"),
        },
    },
    "c6": {
        "capabilities": ["DevSecOps Testing", "Application Vulnerability Scanning", "Dynamic Analysis"],
        "tools": ["Java (Spring Boot)", "OWASP Juice Shop (Variant)"],
        "pages": ["Vulnerable App UI"],
        "documentation": "docs/architecture.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c6_vulnerable_app.py",
        "console_resources": {},
    },
    "c7": {
        "capabilities": ["Advanced Persistent Threat (APT) Detection", "Automated Threat Hunting", "Forensics Analysis"],
        "tools": ["Guardian", "HexStrike"],
        "pages": ["Threat Hunting Console"],
        "documentation": "docs/architecture.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c7_threat_hunting.py",
        "console_resources": {
            "atp_ocid": ("ATP Database", "Database"),
        },
    },
    "c8": {
        "capabilities": ["Kubernetes Service Mesh", "Container Orchestration", "Cloud Native Foundation"],
        "tools": ["OCI OKE", "Istio", "Helm"],
        "pages": ["Kubernetes Dashboard", "OCI Container Registry"],
        "documentation": "docs/architecture.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c8_oke_service_platform.py",
        "console_resources": {
            "oci_oke_cluster_ocid": ("OKE Cluster", "Kubernetes"),
            "oci_oke_stack_ocid": ("OKE Resource Stack", "Kubernetes"),
        },
    },
    "c9": {
        "capabilities": ["External IDP Integration", "Federated Identity", "SAML/OIDC Support"],
        "tools": ["IAM Identity Domains", "External SIAM"],
        "pages": ["IAM Console"],
        "documentation": "docs/architecture.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c9_siam_integration.py",
        "console_resources": {},
    },
    "c10": {
        "capabilities": ["K8s Native Metrics", "Container Insights", "Prometheus/Grafana Integration"],
        "tools": ["OCI Native Monitoring", "Prometheus"],
        "pages": ["Metrics Explorer"],
        "documentation": "docs/architecture.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c10_oke_native_monitoring.py",
        "console_resources": {
            "oci_oke_monitoring_stack_ocid": ("OKE Monitoring Stack", "Kubernetes"),
        },
    },
    "c11": {
        "capabilities": [
            "Control Plane API & Dashboard",
            "Management Bastion (SSH Jump Host)",
            "Windows Management VM (RDP)",
            "Multi-VCN Network Visibility",
        ],
        "tools": ["FastAPI", "Docker", "Terraform"],
        "pages": ["Control Plane Dashboard"],
        "documentation": "control_plane/README.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/control_plane",
        "console_resources": {
            "control_plane_instance_ocid": ("Control Plane VM", "Compute"),
            "c0_bastion_instance_ocid": ("Management Bastion", "Compute"),
            "c0_winmgmt_instance_ocid": ("Windows Management VM", "Compute"),
            "c0_mgmt_nsg_ocid": ("Management NSG", "Networking"),
        },
    },
    # ─── Roadmap Components (C12+) ───
    "c12": {
        "capabilities": ["Generative AI Chatbot", "RAG Pipeline Visualization", "Vector DB Indexing"],
        "tools": ["OCI GenAI", "OpenSearch", "LangChain"],
        "pages": ["GenAI Playground"],
        "documentation": "docs/CAPABILITY_REVIEW_AND_ROADMAP.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c12_genai.py",
        "description": "Planned: Private ChatGPT for OCI documentation and logs (Baseline: oci-coordinator).",
        "console_resources": {
            "c12_opensearch_ocid": ("OpenSearch Cluster", "Search"),
        },
    },
    "c13": {
        "capabilities": ["Incident Management Showcase", "Log/Trace Triggered Events", "Splunk Integration"],
        "tools": ["OCI Functions", "OCI Events", "C3 Splunk"],
        "pages": ["Incident Workflow"],
        "documentation": "docs/CAPABILITY_REVIEW_AND_ROADMAP.md",
        "description": "Planned: Automated incident management flow from OCI Observability to Splunk.",
    },
    "c14": {
        "capabilities": ["Advanced FinOps", "Cost Forecasting", "Budgets & Governance"],
        "tools": ["Cost Analysis", "OCI Budgets", "Usage API"],
        "pages": ["FinOps Center"],
        "documentation": "docs/CAPABILITY_REVIEW_AND_ROADMAP.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c14_finops.py",
        "description": "Planned: Comprehensive financial governance and predictive cost analysis.",
        "console_resources": {
            "c14_budget_ocid": ("Monthly Budget", "FinOps"),
        },
    },
    "c15": {
        "capabilities": ["Autonomous DB Hardening", "OCI Data Safe", "DB Observability"],
        "tools": ["ATP", "Data Safe", "Database Management"],
        "pages": ["Database Security"],
        "documentation": "docs/CAPABILITY_REVIEW_AND_ROADMAP.md",
        "description": "Planned: Advanced database capabilities with Data Safe and observability integration.",
    },
    "c17": {
        "capabilities": [
            "Adversary Simulation Planning",
            "Caldera-Based Attack Execution",
            "Exposure Validation",
            "MITRE ATT&CK Coverage Mapping",
        ],
        "tools": ["OpenAEV", "Caldera (Injector/Executor)", "Nmap", "Nuclei"],
        "pages": ["OpenAEV Console", "Simulation Dashboard"],
        "documentation": "KB.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c17_openaev.py",
        "console_resources": {
            "c17_openaev_instance_ocid": ("OpenAEV VM", "Compute"),
        },
    },
    "c16": {
        "capabilities": [
            "Cloud Agent Hardening Across GOAD Hosts",
            "Management Agent + Sysmon Rollout",
            "Cloud Guard Instance Security Enablement",
            "Log Analytics Source Association at Scale",
        ],
        "tools": ["Cloud Agent", "Management Agent", "Cloud Guard", "Log Analytics"],
        "pages": ["Instance Observability Console"],
        "documentation": "KB.md",
        "github_install_url": "https://github.com/adibirzu/OCI-DEMO/tree/main/components/c16_instance_observability.py",
        "console_resources": {
            "c16_log_group_ocid": ("C16 Log Group", "Observability"),
            "c16_agent_config_ocid": ("Linux Agent Config", "Observability"),
            "c16_win_agent_config_ocid": ("Windows Agent Config", "Observability"),
            "c16_cg_is_policy_ocid": ("Cloud Guard IS Policy", "Security"),
            "c16_cg_is_dg_adhoc_ocid": ("IS Dynamic Group (Adhoc)", "Security"),
            "c16_cg_is_dg_scheduled_ocid": ("IS Dynamic Group (Scheduled)", "Security"),
        },
    },
}

DEMO_MENUS = [
    {
        "id": "intro",
        "title": "Introduction & Governance",
        "icon": "fas fa-shield-alt",
        "explanation": "Establish tenancy structure, governance boundaries, and deployment readiness before running technical scenarios.",
        "steps": [
            "Open Dashboard and verify C0 + C1 are in deployed state",
            "Review compartment boundaries (Security, Network, Observability, Applications, Database, CyberRange)",
            "Validate IAM policy baseline and dynamic groups for management agents",
            "Confirm Cloud Guard/Security Zone controls are active where applicable",
            "Open Config Status and verify core OCIDs are set (no placeholder values)"
        ],
        "actions": [
            {"id": "view_dashboard", "label": "Open Dashboard", "type": "view", "target": "dashboard"},
            {"id": "view_config", "label": "Check Config Status", "type": "view", "target": "config"},
            {"id": "verify_core", "label": "Verify C0/C1", "type": "verify", "components": ["c0", "c1"]},
        ],
    },
    {
        "id": "observability",
        "title": "Full-Stack Observability",
        "icon": "fas fa-eye",
        "explanation": "Demonstrate unified telemetry flow from infrastructure and applications into Log Analytics/APM, then downstream to SOC tooling.",
        "steps": [
            "Verify C2 is deployed and the Log Analytics namespace is configured",
            "Show live ingestion path: OCI services -> Log Analytics -> detection/alerts",
            "Highlight APM traces and service latencies for C6 vulnerable application",
            "Use Console event simulator to produce alarm and incident events",
            "Track resulting task logs in Console view for operator evidence"
        ],
        "actions": [
            {"id": "open_console", "label": "Open Console", "type": "view", "target": "logs"},
            {"id": "simulate_alarm", "label": "Simulate Alarm", "type": "simulate", "target": "alarm"},
            {"id": "simulate_incident", "label": "Simulate Incident", "type": "simulate", "target": "incident"},
        ],
    },
    {
        "id": "hybrid_multicloud",
        "title": "Hybrid & Multi-Cloud Ops",
        "icon": "fas fa-cloud",
        "explanation": "Show SOC pipeline integration and cross-platform operations using deployed OCI-DEMO components.",
        "steps": [
            "Verify C3 is deployed and receiving stream data",
            "Walk through OCI Streaming topics used for security/observability telemetry",
            "Show Splunk ingestion consistency with detection and incident payloads",
            "Use dependency graph to explain upstream/downstream blast radius"
        ],
        "actions": [
            {"id": "open_console_links", "label": "Open OCI Console Links", "type": "view", "target": "console-links"},
            {"id": "open_graph", "label": "Open Dependency Graph", "type": "view", "target": "graph"},
            {"id": "verify_data_path", "label": "Verify C2/C3", "type": "verify", "components": ["c2", "c3"]},
        ],
    },
    {
        "id": "cyber_range",
        "title": "Security & Incident Response",
        "icon": "fas fa-user-secret",
        "explanation": "Run controlled attack simulations and validate detection-to-response flow end-to-end from the Control Plane.",
        "steps": [
            "Open Attack Lab and confirm campaigns are loaded from backend",
            "Run one campaign and monitor real task status transitions",
            "Observe Detection Feed updates from Log Analytics or task-backed fallback",
            "Open Console view and inspect execution logs and generated task IDs",
            "Validate downstream visibility in SIEM/observability tools"
        ],
        "actions": [
            {"id": "open_attack_lab", "label": "Open Attack Lab", "type": "view", "target": "attack-lab"},
            {"id": "generate_attack_logs", "label": "Generate Attack Logs", "type": "simulate", "target": "attackLogs"},
            {"id": "start_stress", "label": "Toggle Stress", "type": "simulate", "target": "stress"},
        ],
    },
    {
        "id": "cloud_native",
        "title": "Platform Runtime",
        "icon": "fas fa-cubes",
        "explanation": "Cover container platform readiness with observability routed through Log Analytics and architecture mapping.",
        "steps": [
            "Verify C8 state and cluster provisioning dependencies in the graph",
            "Use Log Analytics dashboards for cluster/runtime signals",
            "Explain how architecture view updates as components move from planned to deployed",
            "Use task history for deployment audit trail"
        ],
        "actions": [
            {"id": "open_architecture", "label": "Open Architecture", "type": "view", "target": "architecture"},
            {"id": "verify_platform", "label": "Verify C8", "type": "verify", "components": ["c8"]},
            {"id": "open_tasks", "label": "Open Task History", "type": "view", "target": "tasks"},
        ],
    }
]

OCI_CLI_COMMANDS = {
    "Compute": ["instance", "image", "vnic-attachment", "capacity-reservation"],
    "Networking": ["vcn", "subnet", "load-balancer", "network-security-group", "drg"],
    "Identity & Security": ["iam", "kms", "vault", "certificates", "cloud-guard", "vulnerability-scanning", "waf"],
    "Observability & Management": ["monitoring", "logging", "log-analytics", "apm-control-plane", "stack-monitoring"],
    "Databases": ["db", "nosql", "mysql", "goldengate"],
    "Storage": ["os", "bv", "file-storage"],
    "Developer Services": ["artifacts", "container-engine", "functions", "devops", "resource-manager"],
    "Governance & Administration": ["billing", "budget", "limits", "usage-api", "organizations"]
}
