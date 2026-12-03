# One image per dependency version and project environment. Wheels only: installing never runs third-party code.
ARG PYTHON=3.12
FROM python:${PYTHON}-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ARG DEPENDENCY
ARG REQUIREMENTS=""
ARG AS_OF="2100-01-01"
RUN uv pip install --system --no-cache --only-binary :all: --exclude-newer "$AS_OF" pytest $REQUIREMENTS
RUN uv pip install --system --no-cache --only-binary :all: "$DEPENDENCY"
COPY harness/run.py /harness/run.py
USER 65534:65534
WORKDIR /work
CMD ["python", "-W", "ignore", "/harness/run.py"]
