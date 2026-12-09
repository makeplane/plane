# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# opencode para el botón "pedir solución" de los tickets. lo usa solo el tickets-bridge, por la red interna.
# lee una copia del código y no puede cambiar nada: los permisos los pone el bridge en cada pedido.
FROM debian:bookworm-slim

# al cambiar la versión hay que cambiar también las sumas, de SHA256SUMS en la página de la versión
ARG OPENCODE_VERSION=2.4.1
ARG TARGETARCH
RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates curl git ripgrep \
  && rm -rf /var/lib/apt/lists/*
RUN set -eu; \
  case "${TARGETARCH:-amd64}" in \
    amd64) arch=x64; sum=9ddd18e3faf64eaeccf6a0fcbc96a5c7a14520ae5fd5b61e5be51d894f478b47 ;; \
    arm64) arch=arm64; sum=cb28cf94541aeb62a4b2ea5997a99b5dd6bae595a772f36fbe279299f2032a4f ;; \
    *) echo "arquitectura no soportada: $TARGETARCH" >&2; exit 1 ;; \
  esac; \
  curl -fsSL -o /tmp/opencode.tar.gz \
    "https://github.com/anomalyco/opencode/releases/download/v${OPENCODE_VERSION}/opencode-linux-${arch}.tar.gz"; \
  echo "${sum}  /tmp/opencode.tar.gz" | sha256sum -c -; \
  tar -xzf /tmp/opencode.tar.gz -C /usr/local/bin opencode; \
  rm /tmp/opencode.tar.gz

RUN useradd --create-home opencode && mkdir /codigo && chown opencode /codigo
COPY --chmod=755 entrada.sh /usr/local/bin/entrada.sh
USER opencode
WORKDIR /codigo
EXPOSE 4096
ENTRYPOINT ["/usr/local/bin/entrada.sh"]
