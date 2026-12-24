# Python 3.11 on Debian 13 (trixie). The suite is named so that the floating
# 3.11-slim tag moving to the next Debian release is a deliberate change here,
# not something a rebuild picks up on its own.
FROM python:3.11-slim-trixie

# Set working directory
WORKDIR /app

# System dependencies, plus every pending Debian security update for packages
# the base image already ships (zlib1g, apt, ...): the base tag lags the
# security archive, so without the upgrade a fresh build re-ships fixed CVEs.
# Bump APT_SECURITY_PATCH to bust buildx's cached layer (keyed on this command
# string); otherwise a rebuild silently re-ships the old packages.
ARG APT_SECURITY_PATCH=2026-12-08
RUN echo "apt-security-patch ${APT_SECURITY_PATCH}" \
    && apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency files, application code and license notices. Parts of this
# code were first published under MIT, so UPSTREAM-LICENSE ships in the image.
COPY pyproject.toml uv.lock README.md UPSTREAM-LICENSE ./
COPY plane_mcp/ ./plane_mcp/

# Install exactly the locked dependency set, then the project itself, then
# remove the packaging toolchain the base image ships.
#
# `uv pip install .` would re-resolve pyproject.toml at build time and ignore
# uv.lock, so two builds of one commit could ship different versions. `--locked`
# fails the build if uv.lock is out of date with pyproject.toml; the exported
# hashes are verified on install.
#
# Nothing imports pip, setuptools or wheel at runtime, and each carries
# vendored copies of other packages (pip: urllib3, msgpack, certifi,
# setuptools' pkg_resources; setuptools: wheel, jaraco.context) that lag behind
# the real ones and that image scanners flag on their own. Removing pip also
# retires its vendored certifi, which still trusted the emSign ECC Root CA - G3.
# `uv pip check` fails the build if an installed package still needs them.
#
# uv is bind-mounted for this step only, so it is not shipped in the image.
# Keep its version in step with mise.toml.
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.5,source=/uv,target=/usr/local/bin/uv \
    uv export --locked --no-dev --no-emit-project --output-file /tmp/requirements.txt \
    && uv pip install --system --no-cache -r /tmp/requirements.txt \
    && uv pip install --system --no-cache --no-deps . \
    && rm /tmp/requirements.txt \
    && uv pip uninstall --system pip setuptools wheel \
    && rm -f /usr/local/bin/pip \
    && uv pip check --system

# The streamable-HTTP transport listens here.
EXPOSE 8211

# Streamable HTTP by default; pass `stdio` as the command for the stdio transport.
ENTRYPOINT ["python", "-m", "plane_mcp"]
CMD ["http"]
