FROM python:3.12-slim
COPY --from=docker:29-cli /usr/local/bin/docker /usr/local/bin/docker
RUN pip install --no-cache-dir fastapi uvicorn
WORKDIR /srv
COPY runner ./runner
CMD ["uvicorn", "runner.server:app", "--host", "0.0.0.0", "--port", "9000"]
