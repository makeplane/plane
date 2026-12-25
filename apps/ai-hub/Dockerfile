FROM rust:1.100-slim-bookworm AS build
WORKDIR /app
# dependencies first, so a source change does not build them again
COPY Cargo.toml Cargo.lock build.rs ./
COPY proto ./proto
RUN mkdir -p src/bin && echo 'fn main() {}' | tee src/main.rs src/bin/ai-worker.rs && touch src/lib.rs && cargo build --release --locked && rm -rf src
COPY src ./src
COPY sql ./sql
RUN touch src/lib.rs src/main.rs src/bin/ai-worker.rs && cargo build --release --locked

FROM debian:bookworm-slim
# the worker checks the AI service's certificate against these
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates && rm -rf /var/lib/apt/lists/*
COPY --from=build /app/target/release/ai-hub /app/target/release/ai-worker /usr/local/bin/
# where a worker keeps its credential; a volume mounted here takes this owner
RUN mkdir /data && chown 65534:65534 /data
USER 65534:65534
EXPOSE 3030 3031
HEALTHCHECK --interval=15s --timeout=3s CMD ["ai-hub", "healthcheck"]
CMD ["ai-hub"]
