# Sailfish Build Environment for Forgejo

## Build

```bash
docker build -t sailfish-build-env .
```

## Configure Runner

Add to your runner's `config.yml`:

```yaml
container:
  docker_host: automount

runner:
  labels:
    - sailfish:docker://sailfish-build-env:latest
```

## Pipeline

Use in `.forgejo/workflows/sailfish.yml`:

```yaml
jobs:
  build:
    runs-on: sailfish
```
