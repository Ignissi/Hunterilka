"""Дополнительные сценарии для ТЗ. Используют изолированную схему тестовой PostgreSQL."""

import json
import math
import os
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import numpy as np
import pandas as pd
from psycopg import sql
from psycopg.conninfo import make_conninfo
from streamlit.testing.v1 import AppTest

from src import db
from src.cases import build_case
from src.graph import RollingGraph
from src.models import explain_transaction, load_models
from src.patterns import make_candidate
from src.pipeline import process_group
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


def learned_scores():
    """Найденные формы и оценки настоящих моделей на малых известных графах."""
    config = load_config()
    models = load_models(config=config)
    later = "2026-01-01T01:00:00"
    last = "2026-01-01T02:00:00"
    samples = {
        "reciprocal": [event(1, "A", "B"), event(2, "B", "A", later)],
        "cycle": [event(1, "A", "B"), event(2, "B", "C", later), event(3, "C", "A", last)],
        "chain": [event(1, "A", "B"), event(2, "B", "C", later), event(3, "C", "D", last)],
        "fan_in": [event(i + 1, "S" + str(i), "M") for i in range(3)],
        "fan_out": [event(i + 1, "M", "T" + str(i)) for i in range(3)],
        "gather_scatter": [event(i + 1, "S" + str(i), "M") for i in range(3)]
        + [event(i + 4, "M", "T" + str(i), later) for i in range(3)],
        "scatter_gather": [
            event(1, "A", "B"),
            event(2, "A", "C"),
            event(3, "B", "D", later),
            event(4, "C", "D", later),
        ],
    }
    report = []
    for expected_family, events in samples.items():
        state = RollingGraph(config)
        candidate_count = 0
        observed = set()
        for moment in sorted({item["timestamp"] for item in events}):
            group = [item for item in events if item["timestamp"] == moment]
            features, scores, candidates, _ = process_group(state, group, config, models)
            equal(len(scores), len(group))
            expected_scores = models["transaction"].predict_proba(
                pd.DataFrame(features)[models["meta"]["features"]]
            )[:, 1]
            np.testing.assert_allclose(scores, expected_scores, rtol=0, atol=1e-12)
            equal(bool(np.all(np.isfinite(scores))), True)
            if candidates:
                expected = -models["structure"].score_samples(
                    pd.DataFrame([item["features"] for item in candidates])[
                        models["meta"]["structure_features"]
                    ]
                )
                actual = [item["anomaly_score"] for item in candidates]
                np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-12)
                equal(bool(np.all(np.isfinite(actual))), True)
                candidate_count += len(candidates)
                observed.update(item["family"] for item in candidates)
        equal(expected_family in observed, True)
        report.append(
            {
                "expected_family": expected_family,
                "found_families": sorted(observed),
                "input_ids": [item["transaction_id"] for item in events],
                "scored_candidates": candidate_count,
                "transaction_scores_match_model": True,
                "all_candidate_scores_match_model": True,
            }
        )
    return {"model_id": models["meta"]["model_id"], "examples": report}


def explanation_task():
    """Штатная форма вызывает настоящую модель только по отдельной команде."""
    with isolated_database() as (conn, scoped):
        config = load_config()
        models = load_models(config=config)
        meta = models["meta"]
        events = [event(901, "A", "B"), event(902, "B", "A")]
        features, scores, _, _ = process_group(RollingGraph(config), events, config, models)
        candidate = make_candidate("reciprocal", events, ["A", "B"], events[0]["timestamp"])
        # Контрольная сохранённая карточка с групповым сигналом на пороге.
        # Её векторы и оценки операций вычислены настоящей моделью.
        candidate["anomaly_score"] = meta["structure_threshold"]
        vectors = {item["transaction_id"]: vector for item, vector in zip(events, features)}
        values = {item["transaction_id"]: score for item, score in zip(events, scores)}
        case = build_case(candidate, values, vectors, meta)
        db.insert_transactions(conn, events)
        db.save_case(conn, case)
        with patch.dict(os.environ, {"HUNTERILKA_DB": scoped}):
            with patch("src.models.explain_transaction", wraps=explain_transaction) as compute:
                app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=45).run()
                equal(len(app.exception), 0)
                calls_before = equal(compute.call_count, 0)
                app.button(key="explain_" + case["case_id"]).click().run()
                equal(len(app.exception), 0)
                calls_after = equal(compute.call_count, 1)
                table = next(
                    frame.value for frame in app.dataframe if "Вклад" in frame.value.columns
                )
                chosen = int(app.selectbox(key="shap_" + case["case_id"]).value)
                expected = explain_transaction(
                    models["transaction"], vectors[chosen], meta["features"]
                )
                equal(list(table["Признак"]), list(expected["table"]["Признак"]))
                np.testing.assert_allclose(
                    table["Вклад"], expected["table"]["Вклад"], rtol=0, atol=1e-12
                )
                residual = abs(expected["base"] + float(table["Вклад"].sum()) - expected["raw"])
                equal(math.isclose(residual, 0, abs_tol=1e-8), True)
                equal(math.isclose(expected["score"], values[chosen], abs_tol=1e-12), True)
                help_visible = any(
                    "## Как рассмотреть случай" in item.value for item in app.markdown
                )
                equal(help_visible, True)
                app.text_input(key="network_search").set_value("missing-account").run()
                equal(any("Счёт не найден" in item.value for item in app.info), True)
                equal(len(app.exception), 0)
                app.text_input(key="network_search").set_value("A").run()
                app.button(key="network_build").click().run()
                equal(len(app.exception), 0)
                equal(any("2 счетов и 2 переводов" in item.value for item in app.caption), True)
                equal(compute.call_count, 1)
                return {
                    "case_fixture": "Сохранённая пара, групповой сигнал задан на пороге, настоящие векторы операций.",
                    "model_id": meta["model_id"],
                    "operation_id": chosen,
                    "calls_before_click": calls_before,
                    "calls_after_click": calls_after,
                    "calls_after_other_actions": compute.call_count,
                    "feature_count": len(table),
                    "shap_sum_residual": residual,
                    "probability_matches_saved_score": True,
                    "help_available": help_visible,
                    "unknown_account_message": True,
                    "known_account_network": {"accounts": 2, "transfers": 2},
                }


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "graph_window": graph_window(),
                "inbox": inbox_log(),
                "operator_scenario": operator_task(),
                "learned_scores": learned_scores(),
                "explanation_task": explanation_task(),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
