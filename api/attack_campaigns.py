"""
Attack Campaign Registry — defines available attack simulation scenarios.

Each campaign specifies:
  - MITRE ATT&CK tactics and techniques
  - The script to execute for log generation
  - Expected detection alarms that should fire
  - Description for the UI
  - Execution mode: ``hexstrike``, ``embedded``, or ``script``

Used by the Control Plane API (/api/attacks/*) and the Attack Lab UI.
"""

ATTACK_CAMPAIGNS = [
    {
        "id": "sysmon_lateral_movement",
        "name": "Lateral Movement Simulation",
        "mode": "embedded",
        "embedded_key": "lateral_movement",
        "mitre_tactics": ["lateral_movement", "credential_access"],
        "mitre_techniques": ["T1021.002", "T1021.006", "T1021.001", "T1570"],
        "description": "Generates SMB/WinRM/RDP connection events from suspicious processes, simulating an attacker moving laterally through the network.",
        "script": "c7_generate_attack_logs.sh",
        "args": ["--campaign", "lateral_movement"],
        "expected_detections": [
            "sysmon-lateral-smb",
            "sysmon-lateral-winrm",
            "sysmon-rdp-lateral",
        ],
        "severity": "high",
    },
    {
        "id": "sysmon_c2_beacon",
        "name": "C2 Beacon Simulation",
        "mode": "embedded",
        "embedded_key": "c2_beacon",
        "mitre_tactics": ["command_and_control"],
        "mitre_techniques": ["T1071.001", "T1573", "T1095"],
        "description": "Generates periodic HTTPS beacon traffic from LOLBins to simulated C2 endpoints, mimicking Cobalt Strike or similar frameworks.",
        "script": "c7_generate_attack_logs.sh",
        "args": ["--campaign", "c2_beacon"],
        "expected_detections": [
            "sysmon-c2-beacon",
            "sysmon-cobalt-c2",
        ],
        "severity": "critical",
    },
    {
        "id": "sysmon_credential_dump",
        "name": "Credential Dumping Attack",
        "mode": "embedded",
        "embedded_key": "credential_dump",
        "mitre_tactics": ["credential_access"],
        "mitre_techniques": ["T1003.001", "T1558.003", "T1134"],
        "description": "Simulates LSASS memory access and Kerberoasting via process + network events. Mimikatz patterns included.",
        "script": "c7_generate_attack_logs.sh",
        "args": ["--campaign", "credential_dump"],
        "expected_detections": [
            "sysmon-kerberoast",
            "sysmon-credential-access",
        ],
        "severity": "critical",
    },
    {
        "id": "sysmon_dns_exfil",
        "name": "DNS Exfiltration",
        "mode": "embedded",
        "embedded_key": "dns_exfil",
        "mitre_tactics": ["exfiltration", "command_and_control"],
        "mitre_techniques": ["T1048.003", "T1071.004"],
        "description": "Generates high-entropy DNS queries and connections to known C2 dynamic DNS services, mimicking data exfiltration via DNS tunneling.",
        "script": "c7_generate_attack_logs.sh",
        "args": ["--campaign", "dns_exfil"],
        "expected_detections": [
            "sysmon-dns-exfil",
        ],
        "severity": "high",
    },
    {
        "id": "hexstrike_full",
        "name": "HexStrike Full Campaign",
        "mode": "hexstrike",
        "mitre_tactics": ["initial_access", "execution", "lateral_movement", "credential_access"],
        "mitre_techniques": ["T1190", "T1059", "T1021", "T1003"],
        "description": "Triggers all 3 HexStrike campaigns (Web + AD + Cloud) via the HexStrike MCP. Requires HexStrike to be deployed (C7).",
        "script": "c7_run_attack_campaigns.sh",
        "args": [],
        "expected_detections": [
            "goad-kerberoasting",
            "goad-mimikatz",
            "goad-lateral-movement",
        ],
        "severity": "critical",
    },
    {
        "id": "stress_test",
        "name": "Resource Exhaustion (Stress)",
        "mode": "script",
        "mitre_tactics": ["impact"],
        "mitre_techniques": ["T1499"],
        "description": "CPU/memory stress on Control Plane VM — triggers OCI Monitoring compute agent alarms. Uses the built-in stress worker.",
        "script": "__builtin_stress__",
        "args": [],
        "expected_detections": [],
        "severity": "medium",
    },
    # ── Caldera campaigns (agent-based adversary emulation on GOAD VMs) ──
    {
        "id": "caldera_discovery",
        "name": "Caldera: System Discovery",
        "mode": "caldera",
        "mitre_tactics": ["discovery"],
        "mitre_techniques": ["T1082", "T1016", "T1049", "T1033"],
        "description": "System and network discovery against GOAD VMs via Caldera sandcat agents. Enumerates OS info, network config, connections, and logged-on users.",
        "script": "c7_run_caldera_operations.sh",
        "args": ["--operation", "discovery"],
        "expected_detections": [
            "sysmon-discovery-systeminfo",
            "sysmon-network-enumeration",
        ],
        "severity": "medium",
    },
    {
        "id": "caldera_credential_access",
        "name": "Caldera: Credential Access",
        "mode": "caldera",
        "mitre_tactics": ["credential_access"],
        "mitre_techniques": ["T1003.001", "T1558.003", "T1552"],
        "description": "LSASS memory dump and Kerberoasting via Caldera agents on GOAD Domain Controllers. Targets cached credentials and service tickets.",
        "script": "c7_run_caldera_operations.sh",
        "args": ["--operation", "credential-access"],
        "expected_detections": [
            "sysmon-lsass-access",
            "sysmon-kerberoast",
        ],
        "severity": "critical",
    },
    {
        "id": "caldera_lateral_movement",
        "name": "Caldera: Lateral Movement",
        "mode": "caldera",
        "mitre_tactics": ["lateral_movement"],
        "mitre_techniques": ["T1021.002", "T1021.006", "T1570"],
        "description": "SMB and WinRM lateral movement across GOAD VMs via Caldera. Moves between domain-joined hosts using harvested credentials.",
        "script": "c7_run_caldera_operations.sh",
        "args": ["--operation", "lateral-movement"],
        "expected_detections": [
            "sysmon-lateral-smb",
            "sysmon-lateral-winrm",
        ],
        "severity": "high",
    },
    {
        "id": "caldera_collection",
        "name": "Caldera: File Collection",
        "mode": "caldera",
        "mitre_tactics": ["collection"],
        "mitre_techniques": ["T1005", "T1039", "T1074"],
        "description": "Collect files from GOAD shares and local drives via Caldera agents. Stages sensitive documents for exfiltration.",
        "script": "c7_run_caldera_operations.sh",
        "args": ["--operation", "collection"],
        "expected_detections": [
            "sysmon-file-collection",
        ],
        "severity": "medium",
    },
    {
        "id": "caldera_exfiltration",
        "name": "Caldera: Data Exfiltration",
        "mode": "caldera",
        "mitre_tactics": ["exfiltration"],
        "mitre_techniques": ["T1041", "T1048", "T1567"],
        "description": "Exfiltrate collected data via Caldera C2 channel. Uses agent-to-server communication to extract staged files from GOAD.",
        "script": "c7_run_caldera_operations.sh",
        "args": ["--operation", "exfiltration"],
        "expected_detections": [
            "sysmon-data-exfil",
        ],
        "severity": "critical",
    },
]


def get_campaign(campaign_id: str) -> dict | None:
    """Look up a campaign by its ID."""
    for c in ATTACK_CAMPAIGNS:
        if c["id"] == campaign_id:
            return c
    return None


def list_campaigns() -> list[dict]:
    """Return all available campaigns."""
    return ATTACK_CAMPAIGNS
