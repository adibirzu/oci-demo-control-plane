import io
import json
import logging
import os
import requests
from fdk import response

def handler(ctx, data: io.BytesIO = None):
    """
    OCI Function handler for C13 Incident Management.
    Receives OCI Events (Log Analytics/APM), enriches them, and ships to Splunk.
    """
    logger = logging.getLogger()
    logger.info("C13 Incident Handler triggered")

    # Configuration from Function config variables
    splunk_url = os.environ.get("SPLUNK_HEC_URL")
    splunk_token = os.environ.get("SPLUNK_HEC_TOKEN")

    if not splunk_url or not splunk_token:
        logger.error("Missing Splunk configuration in environment variables")
        return response.Response(ctx, response_data="Configuration Error", status_code=500)

    try:
        event = json.loads(data.getvalue())
        logger.info(f"Received event type: {event.get('eventType')}")

        # Enrichment logic (placeholder for more advanced context)
        event["oci_demo_context"] = {
            "source": "C13_Incident_Manager",
            "environment": "OCI-DEMO-Unified",
            "handler_version": "1.0.0"
        }

        # Ship to Splunk HEC
        headers = {'Authorization': f'Splunk {splunk_token}'}
        payload = {
            "host": "oci-functions",
            "source": "oci-event-handler",
            "sourcetype": "oci:event:enriched",
            "event": event
        }

        res = requests.post(splunk_url, headers=headers, json=payload, verify=False, timeout=10)
        
        if res.status_code in (200, 201, 202):
            logger.info("Successfully forwarded to Splunk")
            return response.Response(ctx, response_data=json.dumps({"status": "success", "splunk_response": res.json()}), status_code=200)
        else:
            logger.error(f"Splunk HEC error: {res.status_code} - {res.text}")
            return response.Response(ctx, response_data="Splunk Delivery Failed", status_code=500)

    except Exception as e:
        logger.error(f"Error in handler: {str(e)}")
        return response.Response(ctx, response_data=str(e), status_code=500)
