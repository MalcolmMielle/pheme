# Sailfish OS build-engine image for Forgejo Actions.
#
# The job container IS the Sailfish SDK build engine: workflows run
# `mb2 -t <target> build` and the harbour rpmvalidator directly, so a job
# never runs `docker` commands. The runner's dind sidecar (see
# /home/malcolm/forgejo/runners/docker-compose.yaml) is only used by the
# runner itself to start job containers — the compose file stays as is.
#
# Build once on the host, then load into the runner's dind daemon (its 2375
# port is not published, so go through compose); the dind-data volume keeps
# the image across restarts:
#
#   docker build -t sailfish-build-engine:latest docker/
#   docker save sailfish-build-engine:latest -o /tmp/sailfish-build-engine.tar
#   docker compose -f /home/malcolm/forgejo/runners/docker-compose.yaml \
#     cp /tmp/sailfish-build-engine.tar docker-in-docker:/tmp/
#   docker compose -f /home/malcolm/forgejo/runners/docker-compose.yaml \
#     exec docker-in-docker docker load -i /tmp/sailfish-build-engine.tar
#
# (Alternatively push the image to any OCI registry the dind container can
# pull and reference it in the runner label instead.)
#
# Runner label: sailfish:docker://sailfish-build-engine:latest

# The SDK's own build-engine payload, verified against the sha1 published
# next to it. The archive contains mersdk/sailfish.tar.xz (engine rootfs) and
# mersdk/sailfish-tools.tar.xz (build targets/toolings, extracted to /srv/mer,
# the layout the engine expects).
ARG SDK_REPO=https://releases.sailfishos.org/sdk/repository-3.13.5/common/org.merproject.mersdkdocker
ARG ENGINE_PKG=2026.06.30-1buildengine-docker.7z
# Harbour RPM validator, pinned to an upstream commit (content-addressed by
# GitHub). Installed to /usr/share/sdk-harbour-rpmvalidator, the script's
# default config dir, so `rpmvalidation.sh <rpm>` works without -g.
ARG RPMVALIDATOR_SHA=f4f085718c419cae10a1102f9e6b9894fcc25f29

FROM alpine:3.21 AS rootfs
# Re-declare the global ARGs so they are visible inside this stage's RUN.
ARG SDK_REPO
ARG ENGINE_PKG
ARG RPMVALIDATOR_SHA
RUN apk add --no-cache wget p7zip xz tar ca-certificates
RUN wget -q "$SDK_REPO/$ENGINE_PKG" "$SDK_REPO/$ENGINE_PKG.sha1" \
    && sha1sum "$ENGINE_PKG" | awk '{print $1}' | grep -qxF "$(cat "$ENGINE_PKG.sha1")" \
    && 7z x -y -o/out "$ENGINE_PKG" \
    && rm -f "$ENGINE_PKG" "$ENGINE_PKG.sha1" \
    && wget -q "https://codeload.github.com/sailfishos/sdk-harbour-rpmvalidator/tar.gz/$RPMVALIDATOR_SHA" -O /validator.tgz \
    && mkdir -p /rootfs \
    && tar --numeric-owner -xJpf /out/mersdk/sailfish.tar.xz -C /rootfs \
    && mkdir -p /rootfs/srv/mer \
    && tar --numeric-owner -xJpf /out/mersdk/sailfish-tools.tar.xz -C /rootfs/srv/mer \
    && mkdir -p /rootfs/usr/share/sdk-harbour-rpmvalidator \
    && tar -xzf /validator.tgz -C /rootfs/usr/share/sdk-harbour-rpmvalidator --strip-components=1 \
    && rm -f /validator.tgz
# Node.js for the runner's JS actions (actions/checkout, upload-artifact).
# The mersdk engine rootfs is i686 and official Node builds no longer ship
# 32-bit x86 binaries, so use Alpine's musl-linked x86_64 build: the host
# kernel is x86_64, so 64-bit binaries run fine once the musl loader is
# present. The loader goes to /lib/ld-musl-x86_64.so.1 (no clash with the
# i686 /lib/ld-linux.so.2); Node's shared libs go under /opt/node-x64/lib —
# NOT /usr/lib, which already holds the engine's 32-bit libs — and
# /usr/local/bin/node is a wrapper that sets LD_LIBRARY_PATH.
RUN apk add --no-cache nodejs \
    && mkdir -p /rootfs/lib /rootfs/opt/node-x64/bin /rootfs/opt/node-x64/lib /rootfs/usr/local/bin \
    && cp -L /lib/ld-musl-x86_64.so.1 /rootfs/lib/ \
    && cp -L /usr/bin/node /rootfs/opt/node-x64/bin/node \
    && for lib in $(ldd /usr/bin/node | awk '/=>/ {print $3}'); do cp -L "$lib" "/rootfs/opt/node-x64/lib/$(basename "$lib")"; done \
    && printf '#!/bin/sh\nexport LD_LIBRARY_PATH=/opt/node-x64/lib\nexec /opt/node-x64/bin/node "$@"\n' > /rootfs/usr/local/bin/node \
    && chmod 0755 /rootfs/usr/local/bin/node

# Same fixups as the installer-generated mersdk/Dockerfile: the engine runs
# as user mersdk (uid 1000); the rootfs ships /etc/shadow mode 000 which
# breaks login helpers, and the tools must belong to mersdk.
FROM scratch
COPY --from=rootfs /rootfs/ /
RUN chown -R --from=mersdk 1000 /etc/mersdk /home/mersdk \
    && usermod -u 1000 mersdk \
    && chmod 0640 /etc/shadow \
    && chown -R 1000:1000 /srv/mer /usr/share/sdk-harbour-rpmvalidator
ENV PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
WORKDIR /workspace
CMD ["/bin/bash"]
