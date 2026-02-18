from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import logging
import json
import subprocess
from datetime import datetime, timedelta
from shared.oci_cli import oci_command

router = APIRouter(prefix="/api/finops", tags=["finops"])
logger = logging.getLogger("finops")

import os

@router.get("/summary")
async def get_finops_summary():
    """Get aggregated cost and budget status from OCI API."""
    tenancy_id = os.environ.get("OCI_TENANCY_OCID")
    if not tenancy_id:
        return {"error": "Tenancy OCID not configured"}

    try:
        # 1. Fetch budget details
        cmd = oci_command([
            "budgets", "budget", "list",
            "--compartment-id", tenancy_id,
            "--all",
            "--query", "data[?\"display-name\"=='oci-demo-monthly-budget' && \"lifecycle-state\"=='ACTIVE'] | [0]",
            "--output", "json"
        ])
        result = subprocess.run(cmd, capture_output=True, text=True)
        budget = json.loads(result.stdout) if result.returncode == 0 and result.stdout.strip() else None

        if not budget:
            return {
                "monthly_budget": 0, "actual_spend": 0, "forecast_spend": 0,
                "status": "not_configured", "message": "Budget 'oci-demo-monthly-budget' not found."
            }

        # 2. Return live data
        return {
            "monthly_budget": budget.get("amount", 0),
            "actual_spend": budget.get("actual-spend", 0),
            "forecast_spend": budget.get("forecasted-spend", 0),
            "currency": "USD",
            "status": "on_track" if budget.get("actual-spend", 0) < budget.get("amount", 0) else "over_budget",
            "budget_id": budget.get("id")
        }
    except Exception as e:
        logger.error(f"FinOps API Error: {e}")
        return {"error": str(e)}

@router.get("/forecast")
async def get_forecast():
    """Predict future costs based on current trend using Usage API."""
    tenancy_id = os.environ.get("OCI_TENANCY_OCID")
    if not tenancy_id:
        return []

    try:
        # Fetch last 7 days of actual spend to show trend
        end_date = datetime.now()
        start_date = end_date - timedelta(days=7)
        
        cmd = oci_command([
            "usage-api", "usage-summary", "request-summarized-usages",
            "--tenant-id", tenancy_id,
            "--time-usage-started", start_date.strftime("%Y-%m-%dT00:00:00Z"),
            "--time-usage-ended", end_date.strftime("%Y-%m-%dT00:00:00Z"),
            "--granularity", "DAILY",
            "--query", "data.items[*].{date:\"time-usage-started\", cost:computedAmount}",
            "--output", "json"
        ])
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            history = json.loads(result.stdout)
            # Normalize dates for UI
            for h in history:
                h["date"] = h["date"].split("T")[0]
            return sorted(history, key=lambda x: x["date"])
        return []
    except Exception as e:
        logger.error(f"Forecast API Error: {e}")
        return []
