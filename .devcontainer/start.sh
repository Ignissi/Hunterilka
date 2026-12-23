#!/usr/bin/env bash
# Этот запуск относится только к Codespaces. Не останавливаем уже запущенную БД.
set -euo pipefail
cd "$(dirname "$0")/.."
log=/tmp/hunterilka-start.log
url=http://127.0.0.1:8501
if [[ -n "${CODESPACE_NAME:-}" ]]; then
    export STREAMLIT_BROWSER_SERVER_ADDRESS="${CODESPACE_NAME}-8501.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
    url="https://$STREAMLIT_BROWSER_SERVER_ADDRESS"
fi
healthy() {
    curl -fsS --max-time 2 http://127.0.0.1:8501/_stcore/health 2>/dev/null | grep -qx ok
}

if [[ "${1:-}" == "--serve" ]]; then
    # Для каждого старта отдельный каталог: старый флаг готовности не используется.
    export HUNTER_BOOT_DIR
    HUNTER_BOOT_DIR=$(mktemp -d /tmp/hunterilka.XXXXXXXX)
    before_exit() {
        if [[ -n "${server:-}" ]]; then kill "$server" 2>/dev/null || true; fi
    }
    trap before_exit EXIT
    python -m streamlit run .devcontainer/workspace.py --server.address=0.0.0.0 \
        --server.port=8501 --server.headless=true --server.fileWatcherType=none \
        --browser.gatherUsageStats=false &
    server=$!
    for attempt in {1..60}; do
        kill -0 "$server" || exit 1
        if healthy; then break; fi
        sleep 1
    done
    healthy || exit 1
    while kill -0 "$server" 2>/dev/null; do
        rm -f "$HUNTER_BOOT_DIR/failed" "$HUNTER_BOOT_DIR/retry"
        for attempt in {1..60}; do
            if docker info >/dev/null 2>&1; then break; fi
            sleep 1
        done
        # Штатный --check готовит базу, не запуская второй веб-сервер.
        if timeout 20m python -u scripts/start_docker.py --check; then
            touch "$HUNTER_BOOT_DIR/ready"
            echo "Хантерилка готова: $url/"
            wait "$server"
            exit 0
        fi
        touch "$HUNTER_BOOT_DIR/failed"
        while [[ ! -e "$HUNTER_BOOT_DIR/retry" ]]; do
            kill -0 "$server" || exit 1
            sleep 1
        done
    done
    exit 1
fi

if healthy; then
    echo "Хантерилка уже отвечает: $url/"
    exit 0
fi
exec 9>/tmp/hunterilka-start.lock
if ! flock -n 9; then
    echo "Запуск уже идет: $url/"
    exit 0
fi
if ! python -c "import streamlit, psycopg, catboost, pyvis, sklearn" >/dev/null 2>&1; then
    python -m pip install --disable-pip-version-check -r requirements.txt
fi
nohup setsid bash .devcontainer/start.sh --serve 9>&- </dev/null >"$log" 2>&1 &
pid=$!
for attempt in {1..60}; do
    if healthy; then
        echo "Откройте $url/ — состояние подготовки базы видно в самом приложении."
        exit 0
    fi
    if ! kill -0 "$pid" 2>/dev/null; then break; fi
    sleep 1
done
tail -n 20 "$log"
exit 1
