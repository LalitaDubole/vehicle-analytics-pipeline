FROM ghcr.io/nvidia/deepstream:9.2-samples-multiarch

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpython3.12t64 \
    python3-yaml \
    python3-numpy \
    python3-psycopg2 \
    python3-zmq \
    && rm -rf /var/lib/apt/lists/*