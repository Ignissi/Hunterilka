"""Смена темы через русское окно в Chromium не должна сбрасывать карточку."""

import sys

from playwright.sync_api import expect, sync_playwright

from tests.browser_export import CARD_MARKER


def check_page(page):
    marker = page.get_by_text(CARD_MARKER)
    marker.wait_for(timeout=90000)
    case = marker.inner_text()
    page.get_by_role("tab", name="Рассмотрение и экспорт", exact=True).click()
    comment = page.get_by_role("textbox", name="Комментарий", exact=True)
    draft = "Черновик проверки темы"
    comment.fill(draft)

    frame = page.locator('iframe[srcdoc*="Открыть настройки темы экрана"]').content_frame
    frame.get_by_role("button", name="Открыть настройки темы экрана").click()
    dialog = page.locator('[data-testid="stDialog"]').filter(has=page.locator('input[name="wideMode"]'))
    dialog.wait_for()
    print("Окно:", dialog.inner_text(), flush=True)
    for label in ("Настройки", "Внешний вид", "Широкий режим", "Тема оформления"):
        expect(dialog).to_contain_text(label)
    if dialog.locator('input[name="runOnSave"]').count():
        expect(dialog).to_contain_text("Для разработчика")
        expect(dialog).to_contain_text("Обновлять при сохранении")

    app = page.locator('[data-testid="stApp"]')
    select = dialog.locator('[data-testid="stSelectbox"]')
    options = page.locator('[data-testid="stSelectboxVirtualDropdown"]')
    colors = []
    for theme in ("Светлая", "Тёмная", "Тема Хантерилки"):
        select.locator('[data-baseweb="select"]').click()
        options.wait_for()
        if not colors:
            print("Темы:", options.inner_text(), flush=True)
            expect(options).to_contain_text("Как в системе")
        options.get_by_text(theme, exact=True).click()
        expect(select).to_contain_text(theme)
        if colors:
            expect(app).not_to_have_css("background-color", colors[-1])
        colors.append(app.evaluate("el => getComputedStyle(el).backgroundColor"))
    assert len(set(colors)) == 3, colors
    edit = dialog.get_by_text("Изменить текущую тему", exact=True)
    if edit.count():
        edit.click()
        editor = page.locator('[data-testid="stThemeCreatorDialog"]')
        editor.wait_for()
        print("Редактор темы:", editor.inner_text(), flush=True)
        for text in ("Цвет акцента", "Основной фон", "Цвет текста", "Дополнительный фон",
                     "Изменения действуют до конца сеанса", "Скопировать настройки темы"):
            expect(editor).to_contain_text(text)
        expect(editor).not_to_contain_text("To save your changes")
        page.locator('[data-testid="stThemeCreatorBack"]').click()
        expect(dialog).to_contain_text("Настройки")
    page.keyboard.press("Escape")
    expect(dialog).not_to_be_visible()
    expect(marker).to_have_text(case)
    expect(comment).to_have_value(draft)
    print("Цвета фона:", colors, "Карточка и черновик сохранены.", flush=True)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.goto(sys.argv[1])
        check_page(page)
        browser.close()
