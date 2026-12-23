"""Экран запуска только для Codespaces. После подготовки исполняется исходный app.py."""
import os
from pathlib import Path
import runpy
import sys
import time

import streamlit as st

root = Path(__file__).resolve().parents[1]
state = Path(os.environ["HUNTER_BOOT_DIR"])

if (state / "ready").exists():
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    runpy.run_path(str(root / "app.py"), run_name="__main__")
else:
    st.set_page_config(page_title="Хантерилка", page_icon="◈")
    st.title("Хантерилка")
    if (state / "failed").exists() and not (state / "retry").exists():
        st.error("Не удалось подготовить базу. Повторите запуск в этой вкладке.")
        if st.button("Повторить запуск", type="primary"):
            (state / "retry").touch()
            st.rerun()
    else:
        log = Path("/tmp/hunterilka-start.log")
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines() if log.is_file() else []
        stages = {
            "Запускаю PostgreSQL": "Запускаем PostgreSQL",
            "Получаю демонстрационную": "Загружаем учебную базу",
            "База Docker пуста": "Восстанавливаем операции и карточки",
            "Подготавливаю статистику": "Готовим статистику переводов",
            "Открываю существующую": "Подключаем сохраненную базу",
        }
        status = next((name for line in reversed(lines) for key, name in stages.items()
                       if line.startswith(key)), "Проверяем подключение к Docker")
        st.info(status + "…")
        st.caption("При первом запуске это занимает несколько минут. Рабочее место откроется автоматически.")
        time.sleep(2)
        st.rerun()
