# OCI-DEMO Control Plane

This directory contains the source code and infrastructure definitions for the OCI-DEMO Control Plane.
It provides a web-based UI and API to orchestrate the deployment of the OCI Demo environment.

## Directory Structure

- `api/`: FastAPI backend application.
- `ui/`: Vue.js frontend (single file).
- `infra/`: Terraform configuration for OCI deployment (Stack compatible).
- `Dockerfile`: Container build definition.

## Local Development

1.  **Install Dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

2.  **Run API:**
    ```bash
    # From the repo root
    uvicorn control_plane.api.main:app --reload
    ```
    Access the UI at `http://localhost:8000`.

## Building the Image

1.  **Login to OCIR:**
    ```bash
    docker login <region>.ocir.io
    ```

2.  **Build:**
    ```bash
    # Run from the repository root (important context)
    docker build -f control_plane/Dockerfile -t <region>.ocir.io/<tenancy>/oci-demo-control-plane:latest .
    ```

3.  **Push:**
    ```bash
    docker push <region>.ocir.io/<tenancy>/oci-demo-control-plane:latest
    ```

## Deployment

### Option 1: OCI Resource Manager (Recommended)

1.  Zip the `infra/` directory (ensure `schema.yaml` is included).
2.  Create a Stack in OCI Resource Manager.
3.  Upload the Zip file.
4.  Configure variables (Image URL, etc.).
5.  Apply.

### Option 2: Terraform CLI

1.  Navigate to `control_plane/infra`.
2.  Initialize:
    ```bash
    terraform init
    ```
3.  Apply:
    ```bash
    terraform apply 
      -var="tenancy_ocid=..." 
      -var="compartment_id=..." 
      -var="region=..." 
      -var="image_url=..."
    ```

## Features

- **Dashboard:** View status of all components.
- **Dependency Graph:** Visualize deployment order.
- **Actions:** Deploy, Verify, and Destroy components (or all at once).
- **Logs:** Real-time log streaming of deployment tasks.
- **Security:** Deployed behind OCI API Gateway with WAF enabled.

## C7 authorized security jobs

The Control Plane publishes a separate private-TLS machine API at
`/v1/security-jobs`. Every endpoint requires the dedicated C7 bearer token.
The API accepts only canonical operations, an independently verifiable
authorization reference, a hostname-only C5/GOAD target, a trace reference,
and a 1–120 second timeout.

Deploy `deploy/c7-security-jobs.yaml` only after replacing its Vault, image,
certificate, and retained-volume placeholders. The API and non-root Kali
worker share the retained atomic queue, but tool execution occurs only in the
worker container. Run `scripts/verify_c7_security_jobs.sh` as the release gate.

C7 resources live in the `oci-demo-c7` namespace and have no consumer-project
owner references. Destroying or redeploying a consumer cannot remove C7 state.

The OCI SDK still requires `cryptography <47`. The production image pins
46.0.7 but forces a source build linked to Debian's patched OpenSSL; its build
fails unless the runtime `libssl3` package contains the June 2026 fix and the
extension is dynamically linked. A pre-48.0.1 binary cryptography wheel is not
an approved C7 artifact.
