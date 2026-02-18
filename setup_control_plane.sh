#!/bin/bash
# OCI-DEMO Control Plane — Automated Setup (Compute VM Mode)
#
# Provisions an x86 Compute VM that builds the Docker image natively,
# pushes to OCIR via instance principal, and runs the control plane.
# No local Docker/colima/crane required.

set -euo pipefail

# Configuration
PROFILE="aditest"
APP_NAME="oci-demo-control-plane"
REPO_ROOT=$(cd "$(dirname "$0")/.." && pwd)
INFRA_DIR="$REPO_ROOT/control_plane/infra"

echo "===================================================="
echo "  OCI-DEMO Control Plane — Compute VM Setup"
echo "===================================================="

# ---------------------------------------------------------------
# 1. Get OCI Context
# ---------------------------------------------------------------
echo "[1/6] Gathering OCI information..."
REGION=$(grep -A 10 "\[$PROFILE\]" ~/.oci/config | grep "region" | head -1 | cut -d'=' -f2 | tr -d ' ')
TENANCY_OCID=$(grep -A 10 "\[$PROFILE\]" ~/.oci/config | grep "tenancy" | head -1 | cut -d'=' -f2 | tr -d ' ')
NAMESPACE=$(oci os ns get --profile $PROFILE --query "data" --raw-output)

# Dynamic discovery of C1 resources
echo "  Searching for existing OCI-DEMO infrastructure..."

COMP_APP=$(oci iam compartment list --profile $PROFILE --name "demo-applications" \
    --compartment-id-in-subtree true --query "data[0].id" --raw-output 2>/dev/null)
COMP_NET=$(oci iam compartment list --profile $PROFILE --name "demo-network" \
    --compartment-id-in-subtree true --query "data[0].id" --raw-output 2>/dev/null)

COMPARTMENT_ID=${COMP_APP:-$TENANCY_OCID}
NET_COMPARTMENT_ID=${COMP_NET:-$COMPARTMENT_ID}

# Discover VCN (demo-hub)
VCN_ID=$(oci network vcn list --profile $PROFILE --compartment-id "$NET_COMPARTMENT_ID" \
    --display-name "demo-hub" --query "data[0].id" --raw-output 2>/dev/null)

# Discover Subnet (demo-hub-public)
SUBNET_ID=""
if [[ -n "$VCN_ID" && "$VCN_ID" != "null" ]]; then
    SUBNET_ID=$(oci network subnet list --profile $PROFILE --compartment-id "$NET_COMPARTMENT_ID" \
        --vcn-id "$VCN_ID" --display-name "demo-hub-public" --query "data[0].id" --raw-output 2>/dev/null)
fi

# Discover Log Group
LOG_GROUP_ID=$(oci logging log-group list --profile $PROFILE --compartment-id "$COMPARTMENT_ID" \
    --query "data[?\"display-name\"=='oci-demo-vuln-app-logs'].id | [0]" --raw-output 2>/dev/null)

echo "  Region:      $REGION"
echo "  Namespace:   $NAMESPACE"
echo "  Apps Comp:   $COMPARTMENT_ID"
echo "  Net Comp:    $NET_COMPARTMENT_ID"
echo "  VCN:         ${VCN_ID:-None (will create)}"
echo "  Subnet:      ${SUBNET_ID:-None (will create)}"
echo "  Log Group:   ${LOG_GROUP_ID:-None (will create)}"

# Sanitize null values
if [[ "$VCN_ID" == "null" ]]; then VCN_ID=""; fi
if [[ "$SUBNET_ID" == "null" ]]; then SUBNET_ID=""; fi
if [[ "$LOG_GROUP_ID" == "null" ]]; then LOG_GROUP_ID=""; fi

# ---------------------------------------------------------------
# 2. Ensure OCIR Repository
# ---------------------------------------------------------------
echo "[2/6] Ensuring OCIR Repository exists..."
EXISTING_REPO=$(oci artifacts container repository list --profile $PROFILE \
    --compartment-id $COMPARTMENT_ID \
    --query "data.items[?\"display-name\"=='$APP_NAME'].id | [0]" --raw-output 2>/dev/null)

if [[ -n "$EXISTING_REPO" && "$EXISTING_REPO" != "null" ]]; then
    echo "  Repository $APP_NAME found."
else
    echo "  Attempting to create repository $APP_NAME..."
    oci artifacts container repository create --profile $PROFILE \
        --compartment-id $COMPARTMENT_ID --display-name $APP_NAME --is-public false > /dev/null 2>&1 || \
        echo "  WARNING: Repository auto-creation failed. VM will build locally but may not push to OCIR."
fi

REPO_URL="$REGION.ocir.io/$NAMESPACE/$APP_NAME"
FULL_IMAGE_URL="$REPO_URL:latest"
echo "  Image URL: $FULL_IMAGE_URL"

# ---------------------------------------------------------------
# 3. Verify SSH Key
# ---------------------------------------------------------------
echo "[3/6] Verifying SSH key..."
SSH_KEY_PATH="${SSH_PUBLIC_KEY_PATH:-$HOME/.ssh/id_rsa.pub}"
if [[ ! -f "$SSH_KEY_PATH" ]]; then
    echo "  ERROR: SSH public key not found at $SSH_KEY_PATH"
    echo "  Generate one with: ssh-keygen -t rsa -b 4096"
    exit 1
fi
echo "  SSH key: $SSH_KEY_PATH"

# ---------------------------------------------------------------
# 4. Deploy Compute VM via Terraform
# ---------------------------------------------------------------
echo "[4/6] Deploying Control Plane Compute VM..."
cd "$INFRA_DIR"
terraform init -reconfigure > /dev/null

if ! terraform apply -auto-approve \
  -var="tenancy_ocid=$TENANCY_OCID" \
  -var="compartment_id=$COMPARTMENT_ID" \
  -var="region=$REGION" \
  -var="image_url=$FULL_IMAGE_URL" \
  -var="vcn_id=${VCN_ID}" \
  -var="subnet_id=${SUBNET_ID}" \
  -var="network_compartment_id=$NET_COMPARTMENT_ID" \
  -var="log_group_id=${LOG_GROUP_ID}" \
  -var="ssh_public_key_path=$SSH_KEY_PATH" \
  -var="git_repo_url=https://github.com/adibirzu/OCI-DEMO" \
  -var="create_apigw=false" \
  -var="create_waf=false"; then
    echo ""
    echo "  TERRAFORM APPLY FAILED."
    echo "  Check the error above. Common issues:"
    echo "    - Shape quota exceeded: try VM.Standard.E4.Flex or VM.Standard.A1.Flex"
    echo "    - Permission denied: ensure user has manage instance-family"
    exit 1
fi

VM_IP=$(terraform output -raw vm_public_ip)
echo "  VM Public IP: $VM_IP"

# ---------------------------------------------------------------
# 5. Wait for Cloud-Init
# ---------------------------------------------------------------
echo "[5/6] Waiting for VM cloud-init to complete..."
echo "  This will take 5-10 minutes (Docker install + image build)."
echo "  Monitor: ssh opc@$VM_IP 'sudo tail -f /var/log/cloud-init-output.log'"

MAX_WAIT=600  # 10 minutes
ELAPSED=0
INTERVAL=30

# Wait for SSH to become available
echo "  Waiting for SSH..."
while ! ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=no -o BatchMode=yes \
    opc@$VM_IP "echo ok" > /dev/null 2>&1; do
    sleep $INTERVAL
    ELAPSED=$((ELAPSED + INTERVAL))
    if [ $ELAPSED -ge $MAX_WAIT ]; then
        echo "  TIMEOUT: SSH not available after ${MAX_WAIT}s."
        echo "  The VM may still be booting. Try manually: ssh opc@$VM_IP"
        break
    fi
    echo "  ... waiting ($ELAPSED/${MAX_WAIT}s)"
done

# Wait for cloud-init completion marker
echo "  Waiting for cloud-init to finish..."
while ! ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=no -o BatchMode=yes \
    opc@$VM_IP "test -f /tmp/cloud-init-complete" > /dev/null 2>&1; do
    sleep $INTERVAL
    ELAPSED=$((ELAPSED + INTERVAL))
    if [ $ELAPSED -ge $MAX_WAIT ]; then
        echo "  TIMEOUT: Cloud-init not complete after ${MAX_WAIT}s."
        echo "  Check logs: ssh opc@$VM_IP 'sudo tail -50 /var/log/cloud-init-output.log'"
        break
    fi
    echo "  ... cloud-init running ($ELAPSED/${MAX_WAIT}s)"
done

# ---------------------------------------------------------------
# 6. OCI DevOps Pipeline (optional)
# ---------------------------------------------------------------
echo "[6/6] OCI DevOps Pipeline Setup..."
if [[ -n "${OCI_DEVOPS_GITHUB_PAT_SECRET_OCID:-}" ]]; then
    echo "  GitHub PAT secret found — running DevOps setup..."
    bash "$REPO_ROOT/scripts/devops/setup_devops_project.sh"
else
    echo "  SKIPPED: OCI_DEVOPS_GITHUB_PAT_SECRET_OCID is not set."
fi

# ---------------------------------------------------------------
# Summary
# ---------------------------------------------------------------
echo ""
echo "===================================================="
echo "  SETUP COMPLETE"
echo "===================================================="
echo ""
terraform output
echo ""
echo "  Quick access:"
echo "    API:  curl http://$VM_IP:8000/api/components"
echo "    SSH:  ssh opc@$VM_IP"
echo "    Logs: ssh opc@$VM_IP 'sudo tail -50 /var/log/cloud-init-output.log'"
echo "    Docker: ssh opc@$VM_IP 'docker ps'"
echo ""
