FROM python:3.11-slim

WORKDIR /app

# Install minimal system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    jq \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for Docker layer caching
COPY control_plane/requirements.txt /app/control_plane/requirements.txt
RUN pip install --no-cache-dir -r /app/control_plane/requirements.txt

# Install OCI CLI via pip (more reliable than the bash installer on constrained VMs)
RUN pip install --no-cache-dir oci-cli

# Copy the entire repository
COPY . /app

# Expose port
EXPOSE 8000

# Set environment variables
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

# Run the API
CMD ["uvicorn", "control_plane.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
