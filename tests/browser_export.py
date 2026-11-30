"""Проверка двух выгрузок открытой карточки в Chromium и сверка с PostgreSQL."""

import argparse
import csv
import io
import json
import re
from collections import Counter
from decimal import Decimal

from playwright.sync_api import sync_playwright

from src import db


CARD_MARKER = re.compile(r"случай ([0-9a-f]{12}) · версия (\d+)")


def transfer_values(record):
    return (
        int(str(record["transaction_id"])),
        Decimal(str(record["amount_paid"])),
        record["payment_currency"],
        Decimal(str(record["amount_received"])),
        record["receiving_currency"],
    )


def reference_transfers(prefix, version):
    with db.connect() as conn, conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        cases = conn.execute(
            "SELECT case_id, version, details->'transaction_ids' AS ids FROM cases WHERE case_id LIKE %s",
            (prefix + "%",),
        ).fetchall()
        if len(cases) != 1 or cases[0]["version"] != version:
            raise AssertionError("Не удалось однозначно сопоставить экран с версией карточки в БД")
        case = cases[0]
        rows = conn.execute(
            "SELECT transaction_id, amount_paid, payment_currency, amount_received, receiving_currency "
            "FROM transactions WHERE transaction_id = ANY(%s)",
            (case["ids"],),
        ).fetchall()
        if not rows or Counter(row["transaction_id"] for row in rows) != Counter(case["ids"]):
            raise AssertionError("В проверочной БД нет полного набора исходных переводов этой карточки")
        return case["case_id"], Counter(map(transfer_values, rows))


def download_text(page, label, filename):
    with page.expect_download() as pending:
        page.get_by_text(label, exact=True).click()
    download = pending.value
    if download.suggested_filename != filename:
        raise AssertionError(f"Ожидался файл {filename}, предложен {download.suggested_filename}")
    return download.path().read_text(encoding="utf-8-sig")


def check(url, chromium=None):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chromium)
        page = browser.new_page(accept_downloads=True)
        page.set_default_timeout(45_000)
        downloads = []
        page.on("download", lambda download: downloads.append(download.suggested_filename))
        page.goto(url)
        marker = page.get_by_text(CARD_MARKER)
        marker.wait_for()
        prefix, version = CARD_MARKER.search(marker.inner_text()).groups()
        case_id, expected = reference_transfers(prefix, int(version))
        page.get_by_role("tab", name="Рассмотрение и экспорт", exact=True).click()
        page.get_by_text("Скачать случай JSON", exact=True).wait_for()
        if downloads:
            raise AssertionError("Карточка начала скачивание до команды пользователя")
        json_name = f"case_{prefix}.json"
        case = json.loads(download_text(page, "Скачать случай JSON", json_name), parse_float=Decimal)
        csv_text = download_text(page, "Скачать операции CSV", "operations.csv")
        if downloads != [json_name, "operations.csv"]:
            raise AssertionError(f"Получен неожиданный список файлов: {downloads}")
        if case["case_id"] != case_id or case["version"] != int(version):
            raise AssertionError("JSON относится к другой карточке или версии")
        for name, rows in (("JSON", case["events"]), ("CSV", csv.DictReader(io.StringIO(csv_text)))):
            if Counter(map(transfer_values, rows)) != expected:
                raise AssertionError(f"{name}: состав, ID, суммы или валюты отличаются от PostgreSQL")
        return {"case_id": case_id, "version": int(version), "transfers": expected.total(),
                "downloads_before_click": 0, "files": downloads, "browser": browser.version,
                "json_matches_db": True, "csv_matches_db": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Локальный адрес работающего интерфейса с демонстрационной карточкой")
    parser.add_argument("--chromium", help="Путь к установленному Chromium (по умолчанию браузер Playwright)")
    args = parser.parse_args()
    print(json.dumps(check(args.url, args.chromium), ensure_ascii=False, indent=2))
