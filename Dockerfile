FROM python:3.12-slim AS extras
WORKDIR /build
COPY LICENSE ./
COPY tools/packaging/build_extras.py tools/packaging/
COPY tools/packaging/extras/ tools/packaging/extras/
COPY tests/fixtures/script-runtime/omdb.ifs tests/fixtures/script-runtime/
COPY tests/fixtures/scripts/PROVENANCE.md tests/fixtures/scripts/
RUN python tools/packaging/build_extras.py --output /pack.zip \
    && python -m zipfile -e /pack.zip /extras

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    AMC_CATALOG=/data/catalog.json \
    AMC_HOST=0.0.0.0 \
    AMC_PORT=6910

WORKDIR /app
RUN python -m pip install --no-cache-dir 'Pillow>=10' 'qrcode>=7.4' 'regex>=2024.5' 'defusedxml>=0.7' certifi && mkdir /data
ARG AMC_WITH_POSTGRES=0
RUN if [ "$AMC_WITH_POSTGRES" = "1" ]; then python -m pip install --no-cache-dir 'psycopg[binary]>=3.2.4,<4'; fi
COPY LICENSE THIRD_PARTY_NOTICES.md ./
COPY --from=extras /extras/ /app/extras/
COPY src/amc/ src/amc/
RUN chmod -R a+rX /app/src

USER 10001:10001
EXPOSE 6910
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import os; from urllib.request import urlopen; urlopen('http://127.0.0.1:' + os.environ['AMC_PORT'] + '/api/v1/catalog', timeout=3).close()"]
CMD ["sh", "-c", "exec python -m amc.web \"$AMC_CATALOG\" --host \"$AMC_HOST\" --port \"$AMC_PORT\""]
