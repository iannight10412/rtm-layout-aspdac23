# x86-64 Linux environment for Intel Pin + MiBench trace collection
# Build on Apple Silicon Mac with:
#   docker build --platform linux/amd64 -t rtm-asdac23-env -f docker/Dockerfile .
FROM --platform=linux/amd64 ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y \
    build-essential \
    gcc \
    g++ \
    make \
    git \
    python3 \
    wget \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt

# Download MiBench open-source repository
RUN git clone https://github.com/embecosm/mibench.git /opt/mibench

# Place Intel Pin Linux tar.gz in repro/docker/pin-linux.tar.gz before building
COPY docker/pin-linux.tar.gz /tmp/pin-linux.tar.gz
RUN mkdir -p /opt/pin && \
    tar -xzf /tmp/pin-linux.tar.gz -C /opt/pin --strip-components=1 && \
    rm -f /tmp/pin-linux.tar.gz

ENV PIN_ROOT=/opt/pin
ENV PATH="/opt/pin:${PATH}"

WORKDIR /workspace
CMD ["/bin/bash"]
