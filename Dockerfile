FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY vtf ./vtf
RUN pip install --no-cache-dir ".[claude]"

COPY tests ./tests

# Default: the offline end-to-end demo (generate, validate, baselines, report) into /app/data/demo.
# Mount a volume on /app/data to keep the output, e.g.  docker run -v "$PWD/data:/app/data" vtf
ENTRYPOINT ["vtf"]
CMD ["demo", "--out", "data/demo", "--n", "980"]
