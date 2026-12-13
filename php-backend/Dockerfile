# Dockerfile untuk backend PHP/Laravel AksaraNetra (Phase 6).
#
# PENTING: build context harus REPO ROOT, bukan folder php-backend/.
# Alasan: bridge/audit-cli.mjs mengimpor langsung dari ../../engine/src/...
#
# Build lokal (dari repo root):
#   docker build -f php-backend/Dockerfile -t aksaranetra-php-backend .
#
# Menjalankan dengan docker compose:
#   docker compose -f php-backend/docker-compose.yml up --build

FROM php:8.3-fpm-bookworm AS php-builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    libpq-dev \
    unzip \
    && docker-php-ext-install pcntl opcache pdo_pgsql \
    && rm -rf /var/lib/apt/lists/*

COPY --from=composer:2 /usr/bin/composer /usr/local/bin/composer

WORKDIR /app/php-backend
COPY php-backend/composer.json php-backend/composer.lock ./
RUN --mount=type=cache,target=/tmp/composer-cache \
    COMPOSER_CACHE_DIR=/tmp/composer-cache composer install --no-dev --no-interaction --no-scripts --optimize-autoloader

COPY php-backend/app ./app
COPY php-backend/bootstrap ./bootstrap
COPY php-backend/config ./config
COPY php-backend/database ./database
COPY php-backend/routes ./routes
RUN composer dump-autoload --optimize --no-dev


FROM php:8.3-fpm-bookworm

# 1. Install runtime system tools, libraries, nginx, supervisor, and Node.js 22
# (pdo_sqlite, mbstring, openssl, json, curl are already built-in on php:8.3-fpm-bookworm)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    libpq5 \
    nginx \
    supervisor \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/* /tmp/*

# 2. Copy compiled PHP extensions (pcntl, opcache, pdo_pgsql) from builder
COPY --from=php-builder /usr/local/lib/php/extensions/ /usr/local/lib/php/extensions/
COPY --from=php-builder /usr/local/etc/php/conf.d/ /usr/local/etc/php/conf.d/

WORKDIR /app

# 3. Install engine dependencies + Playwright Chromium headless shell + clean apt/npm caches
COPY engine/package.json engine/package-lock.json ./engine/
ENV PLAYWRIGHT_BROWSERS_PATH=/app/.playwright
RUN --mount=type=cache,target=/root/.npm cd engine \
    && npm ci --omit=dev \
    && npx playwright install --with-deps --only-shell chromium \
    && npm cache clean --force \
    && rm -rf /var/lib/apt/lists/* /tmp/* /root/.npm

# 4. Copy optimized PHP vendor + source files (only what is needed)
COPY --from=php-builder /app/php-backend/vendor ./php-backend/vendor
COPY php-backend/composer.json ./php-backend/composer.json
COPY engine/src ./engine/src
COPY php-backend/app ./php-backend/app
COPY php-backend/bootstrap ./php-backend/bootstrap
COPY php-backend/bridge ./php-backend/bridge
COPY php-backend/config ./php-backend/config
COPY php-backend/database ./php-backend/database
COPY php-backend/docker ./php-backend/docker
COPY php-backend/public ./php-backend/public
COPY php-backend/routes ./php-backend/routes
COPY php-backend/artisan ./php-backend/artisan

# 5. Create non-root user (matching UID 1000 standard)
RUN groupadd -g 1000 aksara && useradd -u 1000 -g aksara -m -s /bin/bash aksara

# 6. Prepare /data volume, PHP prod INI, and app directories with proper non-root permissions
ENV BACKEND_DATA_DIR=/data
RUN printf "memory_limit=128M\nopcache.enable=1\nopcache.memory_consumption=64\nopcache.validate_timestamps=0\n" \
    > /usr/local/etc/php/conf.d/aksaranetra.ini \
    && mkdir -p /data \
    /app/php-backend/storage/framework/cache/data \
    /app/php-backend/storage/framework/sessions \
    /app/php-backend/storage/framework/views \
    /app/php-backend/storage/logs \
    /app/php-backend/bootstrap/cache \
    && chown -R aksara:aksara /data /app \
    && chmod +x /app/php-backend/docker/entrypoint.sh

# 7. Production environment variables
ENV NODE_ENV=production
ENV APP_ENV=production
ENV APP_DEBUG=false
ENV HOST=0.0.0.0
ENV PORT=8787
ENV NODE_OPTIONS=--max-old-space-size=384
ENV CHROMIUM_LOW_RESOURCE_MODE=1

EXPOSE 8787

USER aksara

ENTRYPOINT ["/app/php-backend/docker/entrypoint.sh"]

CMD ["api"]
