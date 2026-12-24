# maestro-fleet: the conductor in a container. Build from the package folder:
#   docker build -f deploy/Dockerfile -t maestro-fleet .
# The image holds no project and no key. Mount the project folders, a state volume, a clone of the
# project and an SSH folder at run time (see deploy/compose.yaml).
FROM python:3.12-slim

# git and ssh reach the hosts and the project; gh opens pull requests when a project does not publish by tag
RUN apt-get update \
    && apt-get install -y --no-install-recommends git openssh-client ca-certificates gh \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 1000 fleet \
    && mkdir -p /state /repo /config/projects \
    && chown fleet:fleet /state /repo
COPY scripts/fleet /app/fleet

ENV FLEET_PROJECTS=/config/projects \
    FLEET_STATE=/state \
    FLEET_REPO=/repo \
    PYTHONUNBUFFERED=1

USER fleet
WORKDIR /repo
ENTRYPOINT ["python3", "-B", "-u", "/app/fleet/fleet.py"]
CMD ["--help"]
