#!/usr/bin/env bash
# Рабочее место в Codespaces: тот же запускатор и база из docker-compose.yml.
set -euo pipefail
cd "$(dirname "$0")/.."
for attempt in {1..60}; do
    if docker info >/dev/null 2>&1; then
        break
    fi
    sleep 1
done
docker info >/dev/null
docker compose version
if [[ -n "${CODESPACE_NAME:-}" ]]; then
    export STREAMLIT_BROWSER_SERVER_ADDRESS="${CODESPACE_NAME}-8501.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
fi
log=/tmp/hunterilka-start.log
if curl -fsS --max-time 2 http://127.0.0.1:8501/_stcore/health 2>/dev/null | grep -qx ok; then
    echo "Хантерилка уже работает на порту 8501."
    exit 0
fi
nohup python -u scripts/start_docker.py </dev/null >"$log" 2>&1 &
pid=$!
echo "Подготовка Хантерилки. При первом запуске загружается учебная база."
for attempt in {1..600}; do
    if ! kill -0 "$pid" 2>/dev/null; then
        cat "$log"
        exit 1
    fi
    if curl -fsS --max-time 2 http://127.0.0.1:8501/_stcore/health 2>/dev/null | grep -qx ok; then
        echo "Хантерилка готова. Вкладка Ports → 8501 → Открыть в браузере."
        if [[ -n "${CODESPACE_NAME:-}" ]]; then
            echo "https://${STREAMLIT_BROWSER_SERVER_ADDRESS}/"
        fi
        exit 0
    fi
    sleep 2
done
tail -n 25 "$log"
echo "Интерфейс пока не ответил. Журнал: $log" >&2
exit 1
