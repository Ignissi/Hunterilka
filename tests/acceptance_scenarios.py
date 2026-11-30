"""Дополнительные сценарии для ТЗ. Используют изолированную схему тестовой PostgreSQL."""

import json
import os
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from uuid import uuid4

from psycopg import sql
from psycopg.conninfo import make_conninfo
from streamlit.testing.v1 import AppTest

from src import db
from src.cases import build_case
from src.graph import RollingGraph
from src.patterns import make_candidate
from src.storage import ROOT, load_config, read_json
from tests.helpers import event
from tests.test_incoming import batch


def equal(actual, expected):
    if actual != expected:
        raise AssertionError(f"Получено {actual!r}, ожидалось {expected!r}")
    return actual


@contextmanager
def isolated_database():
    url = os.environ["HUNTERILKA_TEST_DB"]
    name = "acceptance_" + uuid4().hex
    identifier = sql.Identifier(name)
    with db.connect(url) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(identifier))
        scoped = make_conninfo(url, options=f"-c search_path={name}")
        try:
            with db.connect(scoped) as conn:
                db.init_schema(conn)
                yield conn, scoped
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(identifier))


def graph_window():
    state = RollingGraph(load_config())
    equal(state.config["window_days"], 30)
    times = ["2026-01-01T11:59:00", "2026-01-01T12:00:00", "2026-01-01T12:01:00"]
    for identifier, timestamp in enumerate(times, 1):
        state.advance(timestamp)
        state.add_group([event(identifier, timestamp=timestamp)])
    state.advance("2026-01-31T12:00:00")
    return {
        "observed_time": "2026-01-31T12:00:00",
        "input_times": times,
        "expected_ids": [3],
        "actual_ids": equal(sorted(state.events), [3]),
    }


def inbox_log():
    with isolated_database() as (conn, scoped), tempfile.TemporaryDirectory() as folder:
        base = Path(folder)
        reports = []

        def submit(name, when, number, amount, success):
            inbox = base / name
            inbox.mkdir()
            path = batch(inbox, number=number, timestamp=when)
            raw = json.loads(path.read_text(encoding="utf-8"))
            raw["events"][0]["amount_paid"] = amount
            path.write_text(json.dumps(raw), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scripts.run_inbox",
                    "--once",
                    "--input-dir",
                    str(inbox),
                    "--source",
                    "acceptance",
                    "--score-from",
                    "2026-01-01T00:00:00",
                ],
                cwd=ROOT,
                env={**os.environ, "HUNTERILKA_DB": scoped},
                capture_output=True,
                text=True,
                timeout=120,
            )
            equal(result.returncode == 0, success)
            last = (result.stdout if success else result.stderr).strip().splitlines()[-1]
            if not success and "Опоздавшая или изменённая группа" not in last:
                raise AssertionError(last)
            equal((inbox / "processed" / path.name).is_file(), success)
            state = db.stream_state(conn)
            rows = conn.execute(
                "SELECT transaction_id, amount_paid FROM transactions ORDER BY 1"
            ).fetchall()
            equal([(r["transaction_id"], float(r["amount_paid"])) for r in rows], [(71, 10.0)])
            equal(state["last_time"], "2026-01-01T12:00:00")
            reports.append(
                {
                    "case": name,
                    "exit": result.returncode,
                    "message": last,
                    "count": len(rows),
                    "saved_id": rows[0]["transaction_id"],
                    "saved_amount": str(rows[0]["amount_paid"]),
                    "cursor": state["last_time"],
                }
            )

        submit("first", "2026-01-01T12:00:00", 71, "10.00", True)
        submit("identical", "2026-01-01T12:00:00", 71, "10.00", True)
        submit("modified", "2026-01-01T12:00:00", 71, "11.00", False)
        submit("late", "2026-01-01T11:59:00", 72, "10.00", False)
        return reports


def add_pair(conn, day, offset, model_id):
    ts = f"2026-01-0{day}T12:00:00"
    a, b = f"A{day}", f"B{day}"
    events = [event(offset, a, b, timestamp=ts), event(offset + 1, b, a, timestamp=ts)]
    db.insert_transactions(conn, events)
    candidate = make_candidate("reciprocal", events, [a, b], ts)
    candidate["anomaly_score"] = 1.1
    case = build_case(
        candidate,
        {},
        {},
        {"model_id": model_id, "transaction_threshold": 0.5, "structure_threshold": 1.0},
    )
    db.save_case(conn, case)
    return case["case_id"]


def operator_task():
    with isolated_database() as (conn, scoped):
        current = read_json(ROOT / "artifacts" / "model_meta.json")["model_id"]
        target = add_pair(conn, 1, 101, current)
        distractor = add_pair(conn, 2, 201, "previous-control-model")
        old_url = os.environ.get("HUNTERILKA_DB")
        os.environ["HUNTERILKA_DB"] = scoped
        try:

            def launch():
                app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=45).run()
                equal(len(app.exception), 0)
                return app

            def cell(app, label):
                return next(b for b in app.button if b.label == label)

            def visible_ids(app):
                return list(app.selectbox(key="structures_case").options)

            app = launch()
            equal(len(visible_ids(app)), 2)
            app.date_input(key="period_to").set_value(date(2026, 1, 1)).run()
            equal(app.selectbox(key="structures_case").value, target)
            equal(len(visible_ids(app)), 1)
            equal(any("нет сохранённых векторов" in m.value for m in app.info), True)
            equal(any("Рассчитать вклады" in b.label for b in app.button), False)
            equal(any("сигнал Isolation Forest" in m.value for m in app.markdown), True)
            operations = next(f.value for f in app.dataframe if "ID" in f.value.columns)
            selected_ids = sorted(int(i) for i in operations["ID"])
            equal(selected_ids, [101, 102])
            memo = "Встречные переводы между A1 и B1 направлены на проверку."
            app.selectbox(key="review_status_" + target).select("Требует проверки")
            app.text_area(key="review_comment_" + target).set_value(memo)
            app.text_input(key="review_analyst_" + target).set_value("Контроль")
            cell(app, "Сохранить решение").click().run()
            equal(len(app.exception), 0)
            second = launch()
            second.selectbox(key="status_structures").select("Требует проверки").run()
            equal(len(visible_ids(second)), 1)
            equal(second.selectbox(key="structures_case").value, target)
            equal(
                any(
                    "Комментарий" in f.value.columns and memo in list(f.value["Комментарий"])
                    for f in second.dataframe
                ),
                True,
            )
            equal(
                [(r["status"], r["comment"]) for r in db.case_reviews(conn, target)],
                [("Требует проверки", memo)],
            )
            second.selectbox(key="status_structures").select("Новый").run()
            equal(second.selectbox(key="structures_case").value, distractor)
            equal(any("другой версией модели" in m.value for m in second.warning), True)
            equal(any("Рассчитать вклады" in b.label for b in second.button), False)
            second.date_input(key="period_from").set_value(date(2026, 1, 2))
            second.date_input(key="period_to").set_value(date(2026, 1, 1)).run()
            equal(any("Начало периода" in m.value for m in second.info), True)
            equal(len(second.exception), 0)
            equal(len(db.case_reviews(conn, target)), 1)
            return {
                "input": "Две разные карточки за два дня, по два встречных перевода.",
                "selected_ids": selected_ids,
                "target_case": target,
                "other_case": distractor,
                "ground": "сигнал Isolation Forest",
                "review_status": "Требует проверки",
                "note": memo,
                "note_visible_in_new_session": True,
                "target_only_after_filter": True,
                "incompatible_model_message": True,
                "missing_features_message": True,
                "calculation_unavailable_in_both": True,
                "invalid_period_blocked": True,
                "mode": "Streamlit AppTest, учебная роль, без внешнего пользователя",
            }
        finally:
            if old_url is None:
                os.environ.pop("HUNTERILKA_DB", None)
            else:
                os.environ["HUNTERILKA_DB"] = old_url


if __name__ == "__main__":
    print(
        json.dumps(
            {"graph_window": graph_window(), "inbox": inbox_log(), "operator_scenario": operator_task()},
            ensure_ascii=False,
            indent=2,
        )
    )
