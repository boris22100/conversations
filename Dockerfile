FROM debian:bookworm-slim AS css-builder
ARG TARGETARCH
WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && ARCH=$([ "$TARGETARCH" = "arm64" ] && echo "arm64" || echo "x64") \
    && curl -sLo /usr/local/bin/tailwindcss "https://github.com/tailwindlabs/tailwindcss/releases/download/v3.4.17/tailwindcss-linux-${ARCH}" \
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
    && mkdir -p /data

COPY --from=py-builder /opt/venv /opt/venv
COPY app ./app
COPY --from=css-builder /build/app/static/styles.css ./app/static/styles.css

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
