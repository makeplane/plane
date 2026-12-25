FROM rust:1.100-slim-bookworm AS build
WORKDIR /app
# dependencies first, so a source change does not build them again
COPY Cargo.toml Cargo.lock ./
RUN mkdir src && echo 'fn main() {}' > src/main.rs && touch src/lib.rs && cargo build --release --locked && rm -rf src
COPY src ./src
COPY sql ./sql
RUN touch src/lib.rs src/main.rs && cargo build --release --locked

FROM debian:bookworm-slim
COPY --from=build /app/target/release/ai-hub /usr/local/bin/ai-hub
USER 65534:65534
EXPOSE 3030
HEALTHCHECK --interval=15s --timeout=3s CMD ["ai-hub", "healthcheck"]
CMD ["ai-hub"]
