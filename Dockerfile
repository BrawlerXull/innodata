FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY vtf ./vtf
RUN pip install --no-cache-dir ".[claude,dev]"

COPY tests ./tests
COPY scripts ./scripts

# Default: the offline end-to-end demo (generate, validate, baselines, report) into /app/data/demo.
# Mount a volume on /app/data to keep the output, e.g.  docker run -v "$PWD/data:/app/data" vtf
# Run the test suite inside the image:  docker run --rm --entrypoint pytest vtf -q
# CI builds this image and runs both on every push (.github/workflows/tests.yml, job "docker").
ENTRYPOINT ["vtf"]
CMD ["demo", "--out", "data/demo", "--n", "980"]
