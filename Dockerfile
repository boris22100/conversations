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

FROM python:3.12-slim

WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY --from=css-builder /build/app/static/styles.css ./app/static/styles.css
RUN mkdir -p /data

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
