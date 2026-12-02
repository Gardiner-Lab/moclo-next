FROM python:3.12-slim

WORKDIR /app
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
COPY requirements.txt .
# The two shared packages — dnakit (the sequence code) and trellis-common (who is signed
# in, showing a file). While their repositories are not on GitHub yet they are built from
# vendor/, which holds a copy of each; once they are published, vendor/ goes and the
# git+https lines in requirements.txt install them by tag.
COPY vendor/ ./vendor/
RUN pip install --no-cache-dir ./vendor/dnakit ./vendor/trellis-common && \
    pip install --no-cache-dir $(grep -v 'git+https' requirements.txt | grep -v '^#' | grep -v '^$' | tr '\n' ' ') && \
    pip install --no-cache-dir gunicorn==23.0.0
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
