FROM python:3.12-slim
ARG DEPENDENCY
RUN pip install --no-cache-dir pytest==9.2.0 "${DEPENDENCY}"
COPY runner/harness/run.py /harness/run.py
USER 65534:65534
WORKDIR /work
CMD ["python", "-W", "ignore", "/harness/run.py"]
