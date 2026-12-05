# VisuForge — reproducible, offline-capable image.
#   docker build -t visuforge .
#   docker run --rm -v "$PWD/outputs:/app/outputs" visuforge demo        # offline end-to-end (no keys)
#   docker run --rm visuforge test                                        # full test suite
#   Linux hosts: add --user "$(id -u):$(id -g)" so files written to the bind mount are not root-owned.
# Optional Rust cross-language verifier:  docker build --target with-rust -t visuforge:rust .
# NOTE: the default target is the LAST stage (`runtime`, below). Keep it last so a plain `docker build`
# produces the Python-only image and does not pull/compile the Rust toolchain.

FROM python:3.12.8-slim-bookworm AS base
COPY --from=ghcr.io/astral-sh/uv:0.5.26 /uv /usr/local/bin/uv
ENV UV_FROZEN=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/matplotlib
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --no-install-project --extra report
COPY . .
RUN uv sync --extra report
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh
ENTRYPOINT ["entrypoint.sh"]
CMD ["demo"]

FROM rust:1.82-slim-bookworm AS rust-build
WORKDIR /src
COPY rust/verifier ./
RUN cargo build --release --locked

FROM base AS with-rust
#   docker run --rm visuforge:rust visuforge-verify <dataset_dir>   (entrypoint passes it through)
COPY --from=rust-build /src/target/release/visuforge-verify /usr/local/bin/visuforge-verify

# Default target (must stay last): Python-only image.
FROM base AS runtime
