FROM python:3.12-slim

LABEL org.opencontainers.image.source="https://github.com/BrawlerXull/innodata" \
      org.opencontainers.image.description="Visual Task Factory: synthetic visual reasoning tasks with answers verified twice from pixels" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLBACKEND=Agg

WORKDIR /app
COPY pyproject.toml README.md requirements-lock.txt ./
COPY vtf ./vtf
# exact library versions behind the reference run, so regenerated images have the same pixels as samples/
RUN pip install --no-cache-dir -r requirements-lock.txt && pip install --no-cache-dir ".[claude,dev,tui]"

COPY tests ./tests
COPY scripts ./scripts
COPY samples ./samples

# Default: the quick offline end-to-end run (98 tasks: generate, validate, oracle and random baselines, report), ~15 s.
#   docker run --rm -v "$PWD/out:/app/data" ghcr.io/brawlerxull/innodata                 # report in out/demo/report/
# Full reference-size run:      docker run --rm -v "$PWD/out:/app/data" ghcr.io/brawlerxull/innodata demo --out data/demo
# Re-verify the shipped sample: docker run --rm ghcr.io/brawlerxull/innodata validate --data samples --out /tmp/v.json
# Published scores, no key:     docker run --rm ghcr.io/brawlerxull/innodata reproduce
# Terminal dashboard:           docker run --rm -it ghcr.io/brawlerxull/innodata tui --data samples
# Tests / mutation testing:     docker run --rm --entrypoint pytest ghcr.io/brawlerxull/innodata -q
#                               docker run --rm --entrypoint python ghcr.io/brawlerxull/innodata scripts/mutate.py
ENTRYPOINT ["vtf"]
CMD ["demo", "--quick", "--out", "data/demo"]
