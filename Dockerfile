# Note durcissement : images de base pinnées par tag (et non par digest) — choix
# assumé pour continuer à recevoir les correctifs de sécurité des images Debian/Alpine
# à chaque rebuild ; `apk upgrade` applique les correctifs ponctuels du runtime.
FROM debian:bookworm-slim AS css-builder
ARG TARGETARCH
WORKDIR /build

# Checksums SHA256 officiels de tailwindcss v3.4.17 (reproductibilité + intégrité du binaire).
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && ARCH=$([ "$TARGETARCH" = "arm64" ] && echo "arm64" || echo "x64") \
    && EXPECTED_SHA=$([ "$TARGETARCH" = "arm64" ] \
        && echo "69b1378b8133192d7d2feb12a116fa12d035594f58db3eff215879e4ad8cf39b" \
        || echo "7d24f7fa191d2193b78cd5f5a42a6093e14409521908529f42d80b11fde1f1d4") \
    && curl -sLo /usr/local/bin/tailwindcss "https://github.com/tailwindlabs/tailwindcss/releases/download/v3.4.17/tailwindcss-linux-${ARCH}" \
    && echo "${EXPECTED_SHA}  /usr/local/bin/tailwindcss" | sha256sum -c - \
    && chmod +x /usr/local/bin/tailwindcss \
    && rm -rf /var/lib/apt/lists/*

COPY tailwind.config.js ./
COPY app/static ./app/static
RUN tailwindcss -i ./app/static/input.css -o ./app/static/styles.css --minify

FROM python:3.12-alpine AS py-builder
WORKDIR /build

RUN apk add --no-cache build-base libffi-dev openssl-dev zlib-dev jpeg-dev \
    && python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --upgrade "pip>=26.2.0"

COPY requirements.txt .
RUN /opt/venv/bin/pip install --no-cache-dir -r requirements.txt \
    && rm -rf /opt/venv/lib/python3.12/site-packages/pip* /opt/venv/bin/pip*

FROM python:3.12-alpine

WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data \
    PATH="/opt/venv/bin:$PATH"

RUN apk upgrade --no-cache \
    && apk add --no-cache zlib libjpeg-turbo \
    && rm -rf /usr/local/lib/python3.12/site-packages/pip* /usr/local/bin/pip* \
    && adduser -D -u 1000 conv \
    && mkdir -p /data

COPY --from=py-builder /opt/venv /opt/venv
COPY app ./app
COPY --from=css-builder /build/app/static/styles.css ./app/static/styles.css
RUN chown -R conv:conv /data /srv/app/static

USER conv
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/setup-status', timeout=2)" || exit 1

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --forwarded-allow-ips '${FORWARDED_ALLOW_IPS:-127.0.0.1}'"]
