# Native cross-platform Ubuntu 22.04 container for MiBench memory trace collection & RTM simulation.
# Runs natively on:
#   - macOS Apple Silicon (linux/arm64)
#   - macOS Intel / Windows / Linux (linux/amd64)
# Uses Valgrind Lackey (--tool=lackey --trace-mem=yes) by default so it works
# reliably on all architectures without Rosetta 2 / Intel Pin incompatibility.
FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y \
    build-essential \
    gcc \
    g++ \
    make \
    git \
    python3 \
    valgrind \
    file \
    dos2unix \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt

# Clone MiBench open-source repository
RUN git clone https://github.com/embecosm/mibench.git /opt/mibench

# Install Matplotlib, librsvg, and fonts for publication-grade vector SVG chart rendering inside Docker
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-matplotlib \
    librsvg2-bin \
    fonts-dejavu-core \
    fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
CMD ["/bin/bash"]
