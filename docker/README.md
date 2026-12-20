# Sailfish build-engine image for Forgejo Actions

The job container **is** the Sailfish SDK build engine. `Dockerfile` bakes in
the engine rootfs, the build targets (at `/srv/mer`, the layout the engine
expects) and the harbour RPM validator, so a workflow runs `mb2` and
`rpmvalidation.sh` directly. A job never runs `docker` commands — the runner's
dind sidecar only starts job containers, so
`/home/malcolm/forgejo/runners/docker-compose.yaml` stays unchanged and jobs
remain isolated from the host daemon.

## Build and load into dind (once per image update)

```bash
docker build -t sailfish-build-engine:latest docker/
docker save sailfish-build-engine:latest -o /tmp/sailfish-build-engine.tar
docker compose -f /home/malcolm/forgejo/runners/docker-compose.yaml \
  cp /tmp/sailfish-build-engine.tar docker-in-docker:/tmp/
docker compose -f /home/malcolm/forgejo/runners/docker-compose.yaml \
  exec docker-in-docker docker load -i /tmp/sailfish-build-engine.tar
```

(dind's 2375 port is not published to the host, hence the `compose cp` into the
sidecar; the `dind-data` volume keeps the image across restarts. Alternatively
push the image to an OCI registry the dind container can pull and use that
reference in the label.)

## Runner config

In the runner's `runner-config.yml`, replace the old `sailfish-build-env` label:

```yaml
runner:
  labels:
    - sailfish:docker://sailfish-build-engine:latest
```

`container.docker_host` can stay at its default: no socket needs to be shared
with job containers, because jobs don't talk to any daemon.

## Pipeline

`.forgejo/workflows/sailfish.yml` — checkout, `mb2 -t SailfishOS-5.1.0.11-i486
build` (what `sfdk build` runs inside the engine), harbour validation with the
baked-in `rpmvalidation.sh` (what `sfdk check -s harbour` runs), artifact upload.

## Notes

- The engine expects to run as user `mersdk` (uid 1000); the workflow chowns the
  checkout and uses `su -s /bin/sh mersdk -c '...'` (if `su` is ever missing in
  the rootfs, `runuser -u mersdk --` is the equivalent).
- sb2 sessions (the build sandbox) only map `/home/mersdk`, not the runner's
  workspace dir, and the engine's systemd-based workspace mount units can't run
  in a job container — so the workflow builds from a copy at
  `/home/mersdk/build` instead of the workspace directly.
- File modes are preserved into the RPM, so the workflow keeps
  `chmod -R a+rX sailfish` before building.
- For local development and emulator deploy, keep using the natively installed
  SDK (`sfdk`) as described in `sailfish/README.md` — this image is CI-only.
