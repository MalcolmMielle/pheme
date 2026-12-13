# Sailfish OS SDK build environment for Forgejo Actions
#
# Build: docker build -t sailfish-build-env .
#
# This image contains the Sailfish SDK with Docker build-engine.
# Use it as a label in your runner config: sailfish:docker://sailfish-build-env:latest

FROM ubuntu:22.04

RUN apt-get update && \
    apt-get install -y wget docker.io && \
    wget -q https://sdk-assetsMer.gz/assets/sdk/installers/SailfishOSSDK-2.3.0-Linux-x86_64.run -O sdk.run && \
    chmod +x sdk.run && \
    ./sdk.run non-interactive=1 accept-licenses=1 build-engine-type=docker && \
    rm sdk.run

RUN sfdk config --global target=SailfishOS-5.1.0.11-i486

WORKDIR /workspace

