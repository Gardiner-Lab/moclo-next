FROM python:3.12-slim

WORKDIR /app
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
COPY requirements.txt requirements-shared.txt ./
# The two shared packages, pinned by tag: dnakit (the sequence code — GenBank and SnapGene
# in and out, restriction sites, digests) and trellis-common (who is signed in, their labs
# and chair groups, showing a file). Nothing in this repository duplicates what is in them.
# Installing them in their own pip call keeps a change to either a change to one line.
# git is needed to fetch them, and is removed again so it is not in the running image.
RUN apt-get update && apt-get install -y --no-install-recommends git && \
    pip install --no-cache-dir -r requirements-shared.txt && \
    pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir gunicorn==23.0.0 && \
    apt-get purge -y git && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*
COPY app/ ./app/
COPY tests/ ./tests/
COPY pytest.ini .

ENV PYTHONUNBUFFERED=1 \
    MOCLO_DATABASE_PATH=/moclo/moclo.db \
    PARTS_DATABASE_PATH=/moclo/parts.db \
    SUITE_DATABASE_PATH=/suite/suite.db \
    URL_PREFIX=/moclo2 \
    PORT=5011
USER appuser
EXPOSE 5011
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5011/moclo2/health')" || exit 1
CMD ["gunicorn", "--bind", "0.0.0.0:5011", "--workers", "1", "--threads", "4", "--timeout", "120", "app.main:app"]
