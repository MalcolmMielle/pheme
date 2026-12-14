# Sailfish OS SDK build environment for Forgejo Actions
#
# Build: docker build -t sailfish-build-env .
#
# This image contains the Sailfish SDK with Docker build-engine.
# Use it as a label in your runner config: sailfish:docker://sailfish-build-env:latest

FROM ubuntu:22.04

RUN apt-get update && \
    apt-get install -y wget docker.io \
        libatomic1 \
        libgl1 libegl1 libxkbcommon0 libxkbcommon-x11-0 libdbus-1-3 libfontconfig1 \
        libxcb1 libxcb-glx0 libxcb-shape0 libxcb-xfixes0 libxcb-sync1 \
        libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
        libxcb-render-util0 libxcb-render0 libxcb-xinerama0 libxcb-xkb1 \
        libxcb-cursor0 libxcb-util1 libx11-6 libx11-xcb1 libxext6 \
        libxrender1 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 \
        libxtst6 libxi6 libxcursor1 libxss1 libglib2.0-0 libsm6 libice6 \
        libwayland-egl1 libwayland-client0 libwayland-server0 libwayland-cursor0 \
        libharfbuzz0b libfreetype6 libpng16-16

# Node.js, installed system-wide so it is on PATH for every user and every
# pipeline step (nvm in a workflow step does not survive to the next step,
# because each `run:` is a fresh shell). Installed from the official binary
# tarball, verified against nodejs.org's published SHA256 sums — no remote
# script is piped into a shell at build time.
ARG NODE_VERSION=v26.15.0
RUN cd /tmp && \
    node_arch="$(dpkg --print-architecture | sed 's/^amd64$/x64/')" && \
    pkg="node-${NODE_VERSION}-linux-${node_arch}.tar.gz" && \
    wget -q "https://nodejs.org/dist/${NODE_VERSION}/SHASUMS256.txt" && \
    wget -q "https://nodejs.org/dist/${NODE_VERSION}/${pkg}" && \
    grep "${pkg}" SHASUMS256.txt | sha256sum -c - && \
    tar -xzf "${pkg}" -C /usr/local --strip-components=1 && \
    rm -f "${pkg}" SHASUMS256.txt && \
    node --version && npm --version

# The Sailfish SDK installer refuses to run as root; install as a normal user.
RUN useradd -m -s /bin/bash builder

# The installer validates the Docker setup, but no daemon runs during
# `docker build`. Shadow the docker CLI with a stub just for the install;
# it is removed afterwards (the runner mounts the real Docker socket).
RUN printf '#!/bin/sh\ncase "$1" in\n  info|version) echo '"'"'{"Client":{"Version":"24.0.7"},"Server":{"Version":"24.0.7"}}'"'"' ;;\n  *) : ;;\nesac\nexit 0\n' > /usr/local/bin/docker && \
    chmod +x /usr/local/bin/docker

USER builder
WORKDIR /home/builder

RUN wget -q https://releases.sailfishos.org/sdk/installers/3.13.5/SailfishSDK-3.13.5-linux64-online.run -O sdk.run && \
    chmod +x sdk.run && \
    QT_QPA_PLATFORM=minimal ./sdk.run non-interactive=1 accept-licenses=1 build-engine-type=docker && \
    rm sdk.run

USER root
RUN rm /usr/local/bin/docker

ENV PATH="/home/builder/SailfishOS/bin:${PATH}"

USER builder
RUN sfdk config --global target=SailfishOS-5.1.0.11-i486

USER root
WORKDIR /workspace
