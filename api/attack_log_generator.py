"""
Embedded Sysmon attack-log generator — produces realistic JSON logs without
requiring the external ``oci-log-analytics-detections`` project.

Each ``generate_*`` function returns a list of dicts that match the Sysmon
JSON schema expected by the ``ingest_test_data.py`` OCI Log Analytics loader.
The module can also persist logs to ``/tmp/oci-demo-attack-data/`` for
filesystem-based ingestion workflows.

Supported campaigns
-------------------
- ``lateral_movement`` — SMB / WinRM / RDP (Event ID 3)
- ``c2_beacon``        — HTTPS beacon from LOLBins (Event IDs 3, 22)
- ``credential_dump``  — LSASS access + Kerberoasting (Event IDs 10, 3)
- ``dns_exfil``        — High-entropy DNS queries (Event ID 22)
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import string
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Optional

OUTPUT_DIR = Path("/tmp/oci-demo-attack-data")

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

_HOSTNAMES = [
    "WS-FIN-01", "WS-HR-02", "WS-DEV-03", "SRV-DC-01", "SRV-FILE-01",
    "SRV-SQL-02", "WS-EXEC-04", "WS-IT-05", "SRV-WEB-01", "SRV-APP-03",
]

_USERS = [
    "jsmith", "admin", "svc_backup", "svc_sql", "adm_jones",
    "helpdesk", "deploy_svc", "kthompson", "mwilliams", "root",
]

_INTERNAL_IPS = [
    "10.0.1.{}".format(i) for i in range(10, 30)
] + [
    "172.16.5.{}".format(i) for i in range(100, 115)
]

_EXTERNAL_C2_IPS = [
    "185.220.101.42", "91.215.85.17", "45.33.32.156",
    "198.51.100.23", "203.0.113.77", "162.247.74.27",
]

_GUID_POOL = [str(uuid.uuid4()) for _ in range(20)]


def _ts(offset_minutes: int = 0) -> str:
    """Return an ISO-8601 UTC timestamp shifted by *offset_minutes*."""
    dt = datetime.now(timezone.utc) - timedelta(minutes=offset_minutes)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _base_event(event_id: int, hostname: str | None = None) -> Dict:
    """Scaffold a Sysmon-style JSON event."""
    host = hostname or random.choice(_HOSTNAMES)
    return {
        "EventID": str(event_id),
        "SourceHostname": host,
        "Computer": host,
        "User": random.choice(_USERS),
        "ProcessId": str(random.randint(1000, 65000)),
        "ProcessGuid": random.choice(_GUID_POOL),
        "UtcTime": _ts(random.randint(0, 30)),
    }


def _guid() -> str:
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Campaign: Lateral Movement (Event ID 3 — NetworkConnect)
# ---------------------------------------------------------------------------

_LATERAL_IMAGES = [
    r"C:\Windows\System32\net.exe",
    r"C:\Windows\System32\cmd.exe",
    r"C:\Windows\System32\mstsc.exe",
    r"C:\Windows\System32\wmic.exe",
    r"C:\Windows\System32\wsmprovhost.exe",
    r"C:\Windows\System32\svchost.exe",
    r"C:\ProgramData\update.exe",
]

_LATERAL_PORTS = {
    "smb": 445,
    "winrm": 5985,
    "rdp": 3389,
    "wmi": 135,
}


def generate_lateral_movement(count: int = 25) -> List[Dict]:
    """SMB / WinRM / RDP connection events from suspicious processes."""
    events: List[Dict] = []
    for _ in range(count):
        proto = random.choice(list(_LATERAL_PORTS.keys()))
        ev = _base_event(3)
        ev.update({
            "Image": random.choice(_LATERAL_IMAGES),
            "Protocol": "tcp",
            "Initiated": "true",
            "SourceIp": random.choice(_INTERNAL_IPS),
            "SourcePort": str(random.randint(49152, 65535)),
            "DestinationIp": random.choice(_INTERNAL_IPS),
            "DestinationPort": str(_LATERAL_PORTS[proto]),
            "DestinationHostname": random.choice(_HOSTNAMES),
            "RuleName": f"technique_id=T1021,technique_name=Remote Services ({proto.upper()})",
        })
        events.append(ev)
    return events


# ---------------------------------------------------------------------------
# Campaign: C2 Beacon (Event IDs 3 + 22)
# ---------------------------------------------------------------------------

_LOLBIN_IMAGES = [
    r"C:\Windows\System32\rundll32.exe",
    r"C:\Windows\System32\regsvr32.exe",
    r"C:\Windows\System32\mshta.exe",
    r"C:\Windows\System32\certutil.exe",
    r"C:\Windows\Microsoft.NET\Framework\v4.0.30319\InstallUtil.exe",
    r"C:\Windows\System32\powershell.exe",
]

_C2_DOMAINS = [
    "cdn-static.evil.com", "update-service.c2.io",
    "api.legit-analytics.net", "check.beacon-sync.org",
    "telemetry.office-cdn.co", "dl.cloudfront-assets.xyz",
]


def generate_c2_beacon(count: int = 30) -> List[Dict]:
    """HTTPS beacon traffic from LOLBins to C2 endpoints."""
    events: List[Dict] = []
    for i in range(count):
        host = random.choice(_HOSTNAMES)
        image = random.choice(_LOLBIN_IMAGES)

        if i % 3 == 0:
            # DNS query event (Event ID 22)
            domain = random.choice(_C2_DOMAINS)
            ev = _base_event(22, hostname=host)
            ev.update({
                "Image": image,
                "QueryName": domain,
                "QueryType": "A",
                "QueryResults": random.choice(_EXTERNAL_C2_IPS),
                "RuleName": "technique_id=T1071.001,technique_name=Web Protocols",
            })
        else:
            # Network connection (Event ID 3)
            ev = _base_event(3, hostname=host)
            ev.update({
                "Image": image,
                "Protocol": "tcp",
                "Initiated": "true",
                "SourceIp": random.choice(_INTERNAL_IPS),
                "SourcePort": str(random.randint(49152, 65535)),
                "DestinationIp": random.choice(_EXTERNAL_C2_IPS),
                "DestinationPort": "443",
                "DestinationHostname": random.choice(_C2_DOMAINS),
                "RuleName": "technique_id=T1573,technique_name=Encrypted Channel",
            })
        events.append(ev)
    return events


# ---------------------------------------------------------------------------
# Campaign: Credential Dump (Event IDs 10 + 3)
# ---------------------------------------------------------------------------

_CREDENTIAL_TOOLS = [
    r"C:\Windows\Temp\mimikatz.exe",
    r"C:\Users\admin\Desktop\procdump64.exe",
    r"C:\Windows\System32\rundll32.exe",
    r"C:\Tools\rubeus.exe",
    r"C:\Windows\System32\taskmgr.exe",
]


def generate_credential_dump(count: int = 20) -> List[Dict]:
    """LSASS access events + Kerberoasting traffic."""
    events: List[Dict] = []
    for i in range(count):
        if i % 3 != 2:
            # ProcessAccess targeting lsass (Event ID 10)
            ev = _base_event(10)
            ev.update({
                "SourceImage": random.choice(_CREDENTIAL_TOOLS),
                "TargetImage": r"C:\Windows\System32\lsass.exe",
                "GrantedAccess": random.choice(["0x1010", "0x1FFFFF", "0x1438"]),
                "CallTrace": "C:\\Windows\\SYSTEM32\\ntdll.dll+9d4c4|"
                             "C:\\Windows\\System32\\KERNELBASE.dll+2c13e",
                "SourceProcessGUID": _guid(),
                "TargetProcessGUID": _guid(),
                "RuleName": "technique_id=T1003.001,technique_name=LSASS Memory",
            })
        else:
            # Kerberoast — TGS request over network (Event ID 3)
            ev = _base_event(3)
            ev.update({
                "Image": random.choice(_CREDENTIAL_TOOLS[:3]),
                "Protocol": "tcp",
                "Initiated": "true",
                "SourceIp": random.choice(_INTERNAL_IPS),
                "SourcePort": str(random.randint(49152, 65535)),
                "DestinationIp": random.choice(_INTERNAL_IPS[:3]),
                "DestinationPort": "88",
                "DestinationHostname": "SRV-DC-01",
                "RuleName": "technique_id=T1558.003,technique_name=Kerberoasting",
            })
        events.append(ev)
    return events


# ---------------------------------------------------------------------------
# Campaign: DNS Exfiltration (Event ID 22)
# ---------------------------------------------------------------------------

_EXFIL_DOMAINS = [
    "data.{entropy}.evil-dns.com",
    "{entropy}.exfil.dnscat2.io",
    "c.{entropy}.tunnel.dynamic-dns.net",
]


def _random_entropy(length: int = 32) -> str:
    """Generate a high-entropy hex-like subdomain label."""
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=length))


def generate_dns_exfil(count: int = 35) -> List[Dict]:
    """High-entropy DNS queries mimicking DNS tunneling."""
    events: List[Dict] = []
    for _ in range(count):
        template = random.choice(_EXFIL_DOMAINS)
        domain = template.format(entropy=_random_entropy(random.randint(20, 48)))
        ev = _base_event(22)
        ev.update({
            "Image": random.choice([
                r"C:\Windows\System32\nslookup.exe",
                r"C:\Windows\System32\powershell.exe",
                r"C:\Tools\dnscat2.exe",
                r"C:\Windows\System32\cmd.exe",
            ]),
            "QueryName": domain,
            "QueryType": random.choice(["A", "TXT", "CNAME", "MX"]),
            "QueryResults": "NXDOMAIN" if random.random() < 0.3 else random.choice(_EXTERNAL_C2_IPS),
            "RuleName": "technique_id=T1048.003,technique_name=Exfiltration Over Alternative Protocol",
        })
        events.append(ev)
    return events


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

GENERATORS = {
    "lateral_movement": generate_lateral_movement,
    "c2_beacon": generate_c2_beacon,
    "credential_dump": generate_credential_dump,
    "dns_exfil": generate_dns_exfil,
}


def generate_campaign(campaign_key: str, count: Optional[int] = None) -> List[Dict]:
    """Generate logs for one campaign.  Returns list of Sysmon JSON dicts."""
    gen = GENERATORS.get(campaign_key)
    if not gen:
        raise ValueError(f"Unknown campaign key: {campaign_key}")
    if count is not None:
        return gen(count)
    return gen()


def generate_all(persist: bool = True) -> Dict[str, int]:
    """Run all generators, optionally writing files.  Returns counts."""
    results: Dict[str, int] = {}
    all_events: List[Dict] = []
    for key, gen in GENERATORS.items():
        events = gen()
        results[key] = len(events)
        all_events.extend(events)

    if persist:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        for key, gen in GENERATORS.items():
            events = gen()
            path = OUTPUT_DIR / f"sysmon_{key}_{ts}.json"
            path.write_text(json.dumps(events, indent=2))

        # Combined file for bulk ingestion
        combined = OUTPUT_DIR / f"sysmon_all_{ts}.json"
        combined.write_text(json.dumps(all_events, indent=2))

    results["total"] = len(all_events)
    results["output_dir"] = str(OUTPUT_DIR) if persist else None
    return results
