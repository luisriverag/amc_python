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
RUN python -m pip install --no-cache-dir 'Pillow>=10' 'qrcode>=7.4' 'regex>=2024.5' 'defusedxml>=0.7' certifi 'mcp>=1.28,<2' && mkdir /data
ARG AMC_WITH_POSTGRES=0
RUN if [ "$AMC_WITH_POSTGRES" = "1" ]; then python -m pip install --no-cache-dir 'psycopg[binary]>=3.2.4,<4'; fi
ARG AMC_UID=10001
RUN apt-get update && apt-get install -y --no-install-recommends openssh-client && rm -rf /var/lib/apt/lists/*
# OpenSSH looks up the runtime UID even when an explicit identity is given.
RUN getent passwd "$AMC_UID" >/dev/null || useradd --no-create-home --uid "$AMC_UID" --shell /usr/sbin/nologin amc
COPY LICENSE THIRD_PARTY_NOTICES.md ./
COPY --from=extras /extras/ /app/extras/
COPY src/amc/ src/amc/
COPY --chmod=755 tools/docker-start.sh /app/start.sh
RUN chmod -R a+rX /app/src

USER 10001:10001
EXPOSE 6910 6911
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["bash", "/app/start.sh", "--health"]
CMD ["bash", "/app/start.sh"]
