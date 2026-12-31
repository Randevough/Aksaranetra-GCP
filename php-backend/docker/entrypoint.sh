#!/bin/sh
set -eu
mode=${1:-api}
app_dir=${APP_ROOT:-/app/php-backend}
nginx_out=${NGINX_RENDERED_CONF:-/tmp/nginx.conf}
ha=${HA_MODE:-0}
case "$ha" in 0|1) ;; *) echo 'HA_MODE must be 0 or 1' >&2; exit 64 ;; esac
if [ "$ha" = 1 ]; then
    [ "${DB_CONNECTION:-}" = pgsql ] || { echo 'HA requires DB_CONNECTION=pgsql' >&2; exit 64; }
    [ "${RUN_MIGRATIONS:-0}" = 0 ] || { echo 'HA startup migrations forbidden; use migrate command' >&2; exit 64; }
fi
case "${RUN_MIGRATIONS:-1}" in 0|1) ;; *) echo 'RUN_MIGRATIONS must be 0 or 1' >&2; exit 64 ;; esac
cd "$app_dir"
[ -z "${BACKEND_DATA_DIR:-}" ] || mkdir -p "$BACKEND_DATA_DIR" "$BACKEND_DATA_DIR/artifacts"
mkdir -p /tmp/client_temp /tmp/proxy_temp /tmp/fastcgi_temp /tmp/uwsgi_temp /tmp/scgi_temp
mkdir -p storage/framework/cache/data storage/framework/sessions storage/framework/views storage/logs bootstrap/cache
case "$mode" in
    migrate)
        [ "${MIGRATION_APPROVED:-0}" = 1 ] || { echo 'Set MIGRATION_APPROVED=1 for one operator-controlled migration' >&2; exit 64; }
        exec php artisan migrate --force ;;
    api)
        if [ "$ha" = 0 ] && [ "${RUN_MIGRATIONS:-1}" = 1 ]; then php artisan migrate --force; fi
        exec supervisord -c "$app_dir/docker/supervisord.conf" ;;
    all)
        port=${PORT:-8787}
        case "$port" in ''|0*|*[!0-9]*) echo 'PORT must be numeric' >&2; exit 64 ;; esac
        if [ "${#port}" -gt 5 ] || [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
            echo 'PORT must be between 1 and 65535' >&2
            exit 64
        fi
        tr -d '\r' < "$app_dir/docker/nginx.conf" \
            | sed -e "s/listen 8787;/listen ${port};/" -e "s/worker_processes auto;/worker_processes 1;/" \
            > "$nginx_out"
        if ! grep -Eq "^[[:space:]]*listen[[:space:]]+${port};[[:space:]]*$" "$nginx_out"; then
            echo "Failed to configure nginx listen port ${port}" >&2
            exit 64
        fi
        if ! grep -Eq "^[[:space:]]*worker_processes[[:space:]]+1;[[:space:]]*$" "$nginx_out"; then
            echo 'Failed to configure nginx worker_processes 1' >&2
            exit 64
        fi
        if [ "$ha" = 0 ] && [ "${RUN_MIGRATIONS:-1}" = 1 ]; then php artisan migrate --force; fi
        exec supervisord -c "$app_dir/docker/supervisord.all.conf" ;;
    worker) exec php artisan audit:work ;;
    *) exec "$@" ;;
esac
