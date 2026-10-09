FROM rust:1.85-slim-bookworm AS rust-toolchain

FROM python:3.11-slim-bookworm AS builder

WORKDIR /build

COPY --from=rust-toolchain /usr/local/cargo /usr/local/cargo
COPY --from=rust-toolchain /usr/local/rustup /usr/local/rustup
ENV CARGO_HOME=/usr/local/cargo
ENV RUSTUP_HOME=/usr/local/rustup
ENV PATH=/usr/local/cargo/bin:$PATH

# Build cryptography from source so it dynamically links patched system OpenSSL.
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libc6-dev libffi-dev libssl-dev pkg-config \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for Docker layer caching
COPY requirements.txt /build/requirements.txt
RUN PIP_NO_BINARY=cryptography \
    pip install --no-cache-dir --prefix=/install -r /build/requirements.txt oci-cli

FROM python:3.11-slim-bookworm AS runner

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl jq libssl3 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /install /usr/local

# GHSA-537c-gmf6-5ccf affects pyca's bundled OpenSSL wheels. The source build
# above must dynamically use Debian's fixed OpenSSL package instead.
RUN dpkg --compare-versions "$(dpkg-query -W -f='${Version}' libssl3)" ge '3.0.20-1~deb12u2' \
    && CRYPTO_SO="$(python -c 'import cryptography.hazmat.bindings._rust as module; print(module.__file__)')" \
    && ldd "$CRYPTO_SO" | grep -q 'libssl.so.3'

# Copy the entire repository
COPY . /app

# Expose port
EXPOSE 8000

# Set environment variables
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

# Run the standalone API
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
