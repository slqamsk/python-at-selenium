"""
Автотесты раздела 1 «Главная и каталог (Посетитель)» — учебное приложение SLShop.

Стек:  Python 3 + pytest + Selenium WebDriver 4 (Chrome) + Allure (allure-pytest)
Стенд: https://slqa.ru/demo/slshop/v02/

Покрытие чек-листа раздела 1:
  FR-01  главная: title, заголовок, блок «Рекомендуемые товары», 5 карточек, состав карточки
  FR-01  переход по кнопке «Подробнее» из карточки главной на страницу нужного товара
  FR-02  кнопка «Весь каталог →», меню «Каталог», 10 карточек на странице, пагинация
  FR-03  страница товара: название, описание, цена, совпадение с карточкой, «← В каталог»
  P3     404 для несуществующего товара, пустая страница каталога, некорректный ?page=

Приоритеты выражены через allure.severity:  P1 = CRITICAL, P2 = NORMAL, P3 = MINOR.

Запуск:
    pytest test_01_home_catalog.py --alluredir=allure-results
    allure serve allure-results
Только смоук (P1):
    pytest test_01_home_catalog.py --allure-severities=critical --alluredir=allure-results
"""

import re
from urllib.parse import parse_qs, urlparse

import allure
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

# --------------------------------------------------------------------------- #
# Конфигурация стенда и эталонные данные
# --------------------------------------------------------------------------- #
BASE_URL = "https://slqa.ru/demo/slshop/v02/"
TIMEOUT = 10                 # сек, явное ожидание
RECOMMENDED_CARDS = 5        # FR-01: карточек в блоке «Рекомендуемые товары»
CATALOG_PAGE_SIZE = 10       # FR-02: карточек на странице каталога
HOME_TITLE = "Главная"
HOME_H1 = "Добро пожаловать в учебный магазин"
CATALOG_H1 = "Каталог"


class Loc:
    """CSS-локаторы страниц (id в разметке почти нет — опираемся на классы и name)."""

    MAIN = "main.container"
    H1 = "main h1"
    LOGO = "header a.logo"
    NAV_LINKS = "header nav.nav a"
    GREETING = "header .user-greeting"

    CARD = "div.product-card"
    CARD_NAME_LINK = "h3 a"
    CARD_PRICE = "div.price"
    CARD_DETAILS_BTN = "div.actions a"

    FULL_CATALOG_BTN = "main p.mt-24 a"
    PAGINATION = "div.pagination"
    PAGINATION_CURRENT = "div.pagination span.current"
    PAGINATION_LINKS = "div.pagination a"
    EMPTY_STATE = "div.empty-state"

    PRODUCT_H1 = "div.product-info h1"
    PRODUCT_DESCRIPTION = "div.product-description"
    PRODUCT_PRICE = "div.product-price-block span.price"
    BACK_TO_CATALOG = "a.back-link"


# --------------------------------------------------------------------------- #
# Фикстура драйвера
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="function")
def driver():
    """Создаёт драйвер Chrome, отдаёт тесту и закрывает после (в т.ч. при падении)."""
    options = Options()
    # options.add_argument("--headless=new")  # запуск без окна браузера (CI)
    options.add_argument("--start-maximized")
    options.add_argument("--window-size=1920,1080")
    driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(60)
    yield driver
    driver.quit()


# --------------------------------------------------------------------------- #
# Вспомогательные функции (общие для тестов раздела)
# --------------------------------------------------------------------------- #
def open_page(driver, path=""):
    """Открывает страницу стенда и дожидается готовности основного блока."""
    url = BASE_URL + path
    driver.get(url)
    WebDriverWait(driver, TIMEOUT).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, Loc.MAIN))
    )
    return url


def wait_navigation(driver, url_part=None, h1_text=None):
    """Ждёт смены URL и/или появления заголовка после клика/перехода."""
    if url_part:
        WebDriverWait(driver, TIMEOUT).until(EC.url_contains(url_part))
    WebDriverWait(driver, TIMEOUT).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, Loc.MAIN))
    )
    if h1_text:
        WebDriverWait(driver, TIMEOUT).until(
            EC.text_to_be_present_in_element((By.CSS_SELECTOR, Loc.H1), h1_text)
        )


def parse_price(text):
    """'1 200.00 ₽' -> 1200.0 (разделители разрядов и символ рубля отбрасываем)."""
    cleaned = re.sub(r"[^\d.]", "", text.replace(",", "."))
    assert cleaned, f"Не удалось разобрать цену из строки: {text!r}"
    return float(cleaned)


def product_id(href):
    """Достаёт id товара из ссылки вида /demo/slshop/v02/product.php?id=7."""
    return parse_qs(urlparse(href).query).get("id", [None])[0]


def read_cards(driver):
    """Считывает карточки товаров текущей страницы в список словарей."""
    cards = []
    for el in driver.find_elements(By.CSS_SELECTOR, Loc.CARD):
        name_link = el.find_element(By.CSS_SELECTOR, Loc.CARD_NAME_LINK)
        price_text = el.find_element(By.CSS_SELECTOR, Loc.CARD_PRICE).text.strip()
        buttons = el.find_elements(By.CSS_SELECTOR, Loc.CARD_DETAILS_BTN)
        btn = buttons[0] if buttons else None
        cards.append(
            {
                "name": name_link.text.strip(),
                "href": name_link.get_attribute("href"),
                "id": product_id(name_link.get_attribute("href")),
                "price_text": price_text,
                "price": parse_price(price_text),
                "btn_text": btn.text.strip() if btn else None,
                "btn_href": btn.get_attribute("href") if btn else None,
            }
        )
    return cards


def attach_cards(cards, name="Карточки товаров"):
    """Прикладывает таблицу карточек в отчёт Allure."""
    rows = [f"id={c['id']:>3} | {c['name']:<32} | {c['price_text']:>12} | {c['btn_text']}" for c in cards]
    allure.attach("\n".join(rows) or "(карточек нет)", name=name,
                  attachment_type=allure.attachment_type.TEXT)


def pagination_state(driver):
    """Возвращает (номер активной страницы или None, {текст ссылки: href}).

    На странице за пределами диапазона активная страница не подсвечена — это None.
    """
    active = driver.find_elements(By.CSS_SELECTOR, Loc.PAGINATION_CURRENT)
    current = active[0].text.strip() if active else None
    links = {
        a.text.strip(): a.get_attribute("href")
        for a in driver.find_elements(By.CSS_SELECTOR, Loc.PAGINATION_LINKS)
    }
    return current, links


def click_pagination(driver, page_text):
    """Кликает по номеру страницы в пагинации."""
    for a in driver.find_elements(By.CSS_SELECTOR, Loc.PAGINATION_LINKS):
        if a.text.strip() == page_text:
            a.click()
            return
    pytest.fail(f"В пагинации нет ссылки на страницу {page_text!r}")


# --------------------------------------------------------------------------- #
# FR-01. Главная страница
# --------------------------------------------------------------------------- #
@allure.feature("SLShop")
@allure.story("Главная страница")
@allure.title("Главная страница открывается: title, заголовок и блок рекомендованных товаров")
@allure.severity(allure.severity_level.CRITICAL)
def test_home_page_opens(driver):
    """P1 (FR-01): главная открывается, title «Главная», есть блок «Рекомендуемые товары»."""
    with allure.step(f"Открыть главную страницу {BASE_URL}"):
        open_page(driver)

    with allure.step(f"Проверить title вкладки: '{HOME_TITLE}'"):
        title = driver.title
        allure.attach(title, name="Заголовок вкладки", attachment_type=allure.attachment_type.TEXT)
        assert title == HOME_TITLE, f"Ожидался title '{HOME_TITLE}', получено: '{title}'"

    with allure.step(f"Проверить заголовок страницы: '{HOME_H1}'"):
        h1 = driver.find_element(By.CSS_SELECTOR, Loc.H1).text.strip()
        assert h1 == HOME_H1, f"Ожидался h1 '{HOME_H1}', получено: '{h1}'"

    with allure.step("Проверить наличие блока «Рекомендуемые товары»"):
        headings = [h.text.strip() for h in driver.find_elements(By.CSS_SELECTOR, "main h2")]
        assert "Рекомендуемые товары" in headings, f"Блок не найден, заголовки h2: {headings}"

    with allure.step(f"Проверить, что рекомендованных карточек {RECOMMENDED_CARDS}"):
        cards = read_cards(driver)
        attach_cards(cards, "Рекомендованные товары")
        assert len(cards) == RECOMMENDED_CARDS, (
            f"Ожидалось {RECOMMENDED_CARDS} карточек, получено {len(cards)}"
        )


@allure.feature("SLShop")
@allure.story("Главная страница")
@allure.title("Карточки рекомендованных товаров содержат название, цену и кнопку «Подробнее»")
@allure.severity(allure.severity_level.CRITICAL)
def test_home_recommended_cards_content(driver):
    """P1 (FR-01): состав каждой карточки главной + уникальность товаров."""
    with allure.step("Открыть главную страницу"):
        open_page(driver)

    cards = read_cards(driver)
    attach_cards(cards, "Рекомендованные товары")

    with allure.step(f"Проверить количество карточек: {RECOMMENDED_CARDS}"):
        assert len(cards) == RECOMMENDED_CARDS, f"Получено {len(cards)} карточек"

    for i, card in enumerate(cards, start=1):
        with allure.step(f"Карточка {i}: {card['name']}"):
            assert card["name"], f"Карточка {i}: название пустое"
            assert card["price"] > 0, f"Карточка {i}: некорректная цена {card['price_text']!r}"
            assert "₽" in card["price_text"], f"Карточка {i}: цена без символа ₽"
            assert card["btn_text"] == "Подробнее", (
                f"Карточка {i}: ожидалась кнопка «Подробнее», получено {card['btn_text']!r}"
            )
            assert card["id"] and "product.php" in card["btn_href"], (
                f"Карточка {i}: кнопка ведёт не на страницу товара: {card['btn_href']}"
            )
            assert card["btn_href"] == card["href"], (
                f"Карточка {i}: ссылка кнопки и названия ведут на разные товары"
            )

    with allure.step("Проверить, что товары в блоке не дублируются"):
        ids = [c["id"] for c in cards]
        assert len(ids) == len(set(ids)), f"Есть дубли товаров: {ids}"


@allure.feature("SLShop")
@allure.story("Главная страница")
@allure.severity(allure.severity_level.CRITICAL)
@pytest.mark.parametrize(
    "card_index",
    range(RECOMMENDED_CARDS),
    ids=[f"card-{i + 1}" for i in range(RECOMMENDED_CARDS)],
)
def test_home_details_button_opens_product(driver, card_index):
    """P1 (FR-01, FR-03): «Подробнее» открывает страницу именно того товара."""
    with allure.step("Открыть главную страницу и считать данные карточки"):
        open_page(driver)
        cards = read_cards(driver)
        assert len(cards) > card_index, f"Карточка #{card_index + 1} не найдена"
        card = cards[card_index]
        allure.attach(
            f"{card['name']}\n{card['price_text']}\n{card['btn_href']}",
            name="Данные карточки",
            attachment_type=allure.attachment_type.TEXT,
        )

    with allure.step(f"Кликнуть «Подробнее» в карточке «{card['name']}»"):
        driver.find_elements(By.CSS_SELECTOR, Loc.CARD_DETAILS_BTN)[card_index].click()
        wait_navigation(driver, url_part=f"product.php?id={card['id']}", h1_text=card["name"])

    with allure.step(f"Проверить URL: страница товара id={card['id']}"):
        current = driver.current_url
        allure.attach(current, name="Текущий URL", attachment_type=allure.attachment_type.TEXT)
        assert product_id(current) == card["id"], f"Открыт другой товар: {current}"

    with allure.step("Проверить название и цену на странице товара"):
        h1 = driver.find_element(By.CSS_SELECTOR, Loc.PRODUCT_H1).text.strip()
        price = parse_price(driver.find_element(By.CSS_SELECTOR, Loc.PRODUCT_PRICE).text)
        assert h1 == card["name"], f"Название: ожидалось '{card['name']}', получено '{h1}'"
        assert price == card["price"], f"Цена: ожидалось {card['price']}, получено {price}"


@allure.feature("SLShop")
@allure.story("Навигация посетителя")
@allure.title("Меню посетителя: Каталог, Корзина, Войти, Регистрация; логотип ведёт на главную")
@allure.severity(allure.severity_level.NORMAL)
def test_guest_navigation_menu(driver):
    """P2 (FR-01, FR-02): состав гостевого меню и работа логотипа."""
    with allure.step("Открыть главную страницу"):
        open_page(driver)

    with allure.step("Проверить пункты меню и их ссылки"):
        links = driver.find_elements(By.CSS_SELECTOR, Loc.NAV_LINKS)
        menu = [(a.text.strip(), a.get_attribute("href")) for a in links]
        allure.attach(
            "\n".join(f"{t} -> {h}" for t, h in menu),
            name="Меню посетителя",
            attachment_type=allure.attachment_type.TEXT,
        )
        texts = [t for t, _ in menu]
        assert texts == ["QQQКаталог", "Корзина", "Войти", "Регистрация"], f"Меню: {texts}"
        for text, href in menu:
            expected = {
                "ZZZКаталог": "catalog.php",
                "Корзина": "cart.php",
                "Войти": "login.php",
                "Регистрация": "register.php",
            }[text]
            assert href.endswith(expected), f"Пункт «{text}» ведёт на {href}"

    with allure.step("Проверить, что нет пунктов авторизованного пользователя"):
        assert "Товары" not in [t for t, _ in menu], "Посетителю виден пункт «Товары»"
        assert "Выйти" not in [t for t, _ in menu], "Посетителю виден пункт «Выйти»"
        assert not driver.find_elements(By.CSS_SELECTOR, Loc.GREETING), "Виден приветствие пользователя"

    with allure.step("Перейти в каталог и вернуться на главную по логотипу «Магазин»"):
        open_page(driver, "catalog.php")
        logo = driver.find_element(By.CSS_SELECTOR, Loc.LOGO)
        assert logo.text.strip() == "Магазин", f"Логотип: {logo.text!r}"
        logo.click()
        wait_navigation(driver, url_part="index.php", h1_text=HOME_H1)
        assert driver.title == HOME_TITLE, f"После клика по логотипу title: {driver.title}"


@allure.feature("SLShop")
@allure.story("Главная страница")
@allure.title("Кнопка «Весь каталог →» открывает каталог")
@allure.severity(allure.severity_level.NORMAL)
def test_home_full_catalog_button(driver):
    """P2 (FR-02): переход из главной в каталог по кнопке «Весь каталог →»."""
    with allure.step("Открыть главную страницу"):
        open_page(driver)

    with allure.step("Нажать «Весь каталог →»"):
        btn = driver.find_element(By.CSS_SELECTOR, Loc.FULL_CATALOG_BTN)
        assert "Весь каталог" in btn.text, f"Текст кнопки: {btn.text!r}"
        btn.click()
        wait_navigation(driver, url_part="catalog.php", h1_text=CATALOG_H1)

    with allure.step("Проверить, что открылся каталог со списком товаров"):
        allure.attach(driver.current_url, name="Текущий URL", attachment_type=allure.attachment_type.TEXT)
        cards = read_cards(driver)
        attach_cards(cards, "Каталог, страница 1")
        assert driver.find_element(By.CSS_SELECTOR, Loc.H1).text.strip() == CATALOG_H1
        assert len(cards) == CATALOG_PAGE_SIZE, f"Карточек в каталоге: {len(cards)}"


# --------------------------------------------------------------------------- #
# FR-02. Каталог и пагинация
# --------------------------------------------------------------------------- #
@allure.feature("SLShop")
@allure.story("Каталог")
@allure.title("Меню «Каталог» открывает первую страницу с 10 карточками товаров")
@allure.severity(allure.severity_level.CRITICAL)
def test_catalog_first_page_from_menu(driver):
    """P1 (FR-02): вход в каталог через меню, состав карточек, активная страница 1."""
    with allure.step("Открыть главную страницу"):
        open_page(driver)

    with allure.step("Кликнуть пункт меню «Каталог»"):
        link = next(
            a for a in driver.find_elements(By.CSS_SELECTOR, Loc.NAV_LINKS)
            if a.text.strip() == "Каталог"
        )
        link.click()
        wait_navigation(driver, url_part="catalog.php", h1_text=CATALOG_H1)

    with allure.step(f"Проверить, что на странице {CATALOG_PAGE_SIZE} карточек"):
        cards = read_cards(driver)
        attach_cards(cards, "Каталог, страница 1")
        assert len(cards) == CATALOG_PAGE_SIZE, (
            f"Ожидалось {CATALOG_PAGE_SIZE} карточек, получено {len(cards)}"
        )

    with allure.step("Проверить состав каждой карточки: название, цена, «Подробнее»"):
        for i, card in enumerate(cards, start=1):
            assert card["name"], f"Карточка {i}: пустое название"
            assert card["price"] > 0, f"Карточка {i}: некорректная цена {card['price_text']!r}"
            assert card["btn_text"] == "Подробнее", f"Карточка {i}: кнопка {card['btn_text']!r}"
            assert card["id"], f"Карточка {i}: нет id товара в ссылке {card['href']}"

    with allure.step("Проверить пагинацию: активна страница 1, есть ссылка на 2"):
        assert driver.find_elements(By.CSS_SELECTOR, Loc.PAGINATION), "Блок пагинации отсутствует"
        current, links = pagination_state(driver)
        assert current == "1", f"Активная страница: {current}"
        assert "2" in links, f"Нет ссылки на вторую страницу: {links}"


@allure.feature("SLShop")
@allure.story("Каталог")
@allure.title("Пагинация каталога: переход на 2-ю страницу и возврат на 1-ю")
@allure.severity(allure.severity_level.NORMAL)
def test_catalog_pagination(driver):
    """P2 (FR-02): активная страница подсвечена, наборы товаров не пересекаются."""
    with allure.step("Открыть первую страницу каталога и запомнить товары"):
        open_page(driver, "catalog.php")
        page1 = read_cards(driver)
        attach_cards(page1, "Страница 1")
        current, _ = pagination_state(driver)
        assert current == "1", f"Активная страница: {current}"
        ids1 = [c["id"] for c in page1]

    with allure.step("Перейти на страницу 2"):
        click_pagination(driver, "2")
        wait_navigation(driver, url_part="page=2", h1_text=CATALOG_H1)

    with allure.step("Проверить страницу 2: URL, активный номер, другой набор товаров"):
        page2 = read_cards(driver)
        attach_cards(page2, "Страница 2")
        current, links = pagination_state(driver)
        assert current == "2", f"Активная страница: {current}"
        assert 1 <= len(page2) <= CATALOG_PAGE_SIZE, f"Карточек на странице 2: {len(page2)}"
        ids2 = [c["id"] for c in page2]
        assert not set(ids1) & set(ids2), f"Товары страниц пересекаются: {set(ids1) & set(ids2)}"
        assert "1" in links, f"Нет ссылки обратно на первую страницу: {links}"

    with allure.step("Вернуться на страницу 1 и сравнить набор товаров с исходным"):
        click_pagination(driver, "1")
        wait_navigation(driver, url_part="page=1", h1_text=CATALOG_H1)
        back = read_cards(driver)
        attach_cards(back, "Страница 1 (после возврата)")
        current, _ = pagination_state(driver)
        assert current == "1", f"Активная страница: {current}"
        assert [c["id"] for c in back] == ids1, "После возврата набор товаров первой страницы изменился"


@allure.feature("SLShop")
@allure.story("Каталог")
@allure.title("Кнопка «Подробнее» в каталоге открывает страницу выбранного товара")
@allure.severity(allure.severity_level.NORMAL)
def test_catalog_details_button_opens_product(driver):
    """P2 (FR-02, FR-03): переход из каталога в карточку товара."""
    with allure.step("Открыть каталог и запомнить данные первой карточки"):
        open_page(driver, "catalog.php")
        card = read_cards(driver)[0]
        allure.attach(
            f"{card['name']}\n{card['price_text']}\n{card['btn_href']}",
            name="Данные карточки",
            attachment_type=allure.attachment_type.TEXT,
        )

    with allure.step(f"Кликнуть «Подробнее» у товара «{card['name']}»"):
        driver.find_elements(By.CSS_SELECTOR, Loc.CARD_DETAILS_BTN)[0].click()
        wait_navigation(driver, url_part=f"product.php?id={card['id']}", h1_text=card["name"])

    with allure.step("Проверить, что открылась страница этого товара с той же ценой"):
        assert product_id(driver.current_url) == card["id"], f"URL: {driver.current_url}"
        h1 = driver.find_element(By.CSS_SELECTOR, Loc.PRODUCT_H1).text.strip()
        price = parse_price(driver.find_element(By.CSS_SELECTOR, Loc.PRODUCT_PRICE).text)
        assert h1 == card["name"], f"Название: ожидалось '{card['name']}', получено '{h1}'"
        assert price == card["price"], f"Цена: ожидалось {card['price']}, получено {price}"


@allure.feature("SLShop")
@allure.story("Каталог")
@allure.title("Каталог: страница за пределами диапазона показывает «Товаров пока нет»")
@allure.severity(allure.severity_level.MINOR)
def test_catalog_page_out_of_range(driver):
    """P3 (FR-02): ?page=99 — пустой список, пагинация сохранена, возврат работает."""
    with allure.step("Открыть catalog.php?page=99"):
        open_page(driver, "catalog.php?page=99")

    with allure.step("Проверить сообщение «Товаров пока нет» и отсутствие карточек"):
        cards = read_cards(driver)
        empty = driver.find_elements(By.CSS_SELECTOR, Loc.EMPTY_STATE)
        assert len(cards) == 0, f"На несуществующей странице есть товары: {len(cards)}"
        assert empty, "Блок с сообщением об отсутствии товаров не найден"
        text = empty[0].text.strip()
        allure.attach(text, name="Сообщение", attachment_type=allure.attachment_type.TEXT)
        assert "Товаров пока нет" in text, f"Сообщение: {text!r}"

    with allure.step("Проверить, что пагинация осталась и ведёт на рабочие страницы"):
        current, links = pagination_state(driver)
        allure.attach(
            f"Активная страница: {current}\nСсылки: {links}",
            name="Состояние пагинации",
            attachment_type=allure.attachment_type.TEXT,
        )
        assert driver.find_elements(By.CSS_SELECTOR, Loc.PAGINATION), "Пагинация исчезла"
        assert "1" in links and "2" in links, f"Ссылки пагинации: {links}"

    with allure.step("Вернуться на страницу 1 по ссылке пагинации"):
        click_pagination(driver, "1")
        wait_navigation(driver, url_part="page=1", h1_text=CATALOG_H1)
        assert len(read_cards(driver)) == CATALOG_PAGE_SIZE, "Первая страница не восстановилась"


@allure.feature("SLShop")
@allure.story("Каталог")
@allure.severity(allure.severity_level.MINOR)
@pytest.mark.parametrize("page", ["0", "-1", "abc", ""], ids=["page-0", "page-minus-1", "page-abc", "page-empty"])
def test_catalog_invalid_page_param(driver, page):
    """P3 (FR-02): некорректный ?page= не ломает каталог — отдаётся первая страница."""
    with allure.step(f"Открыть catalog.php?page={page}"):
        open_page(driver, f"catalog.php?page={page}")

    with allure.step("Проверить, что каталог отработал без ошибок и показал первую страницу"):
        h1 = driver.find_element(By.CSS_SELECTOR, Loc.H1).text.strip()
        cards = read_cards(driver)
        attach_cards(cards, f"Каталог при page={page!r}")
        assert h1 == CATALOG_H1, f"Заголовок: {h1!r}"
        assert not driver.find_elements(By.CSS_SELECTOR, Loc.EMPTY_STATE), "Показано «Товаров пока нет»"
        assert len(cards) == CATALOG_PAGE_SIZE, f"Карточек: {len(cards)}"
        current, _ = pagination_state(driver)
        assert current == "1", f"Активная страница: {current}"


# --------------------------------------------------------------------------- #
# FR-03. Страница товара
# --------------------------------------------------------------------------- #
@allure.feature("SLShop")
@allure.story("Страница товара")
@allure.title("Страница товара: название, описание и цена совпадают с карточкой каталога")
@allure.severity(allure.severity_level.NORMAL)
def test_product_page_content(driver):
    """P2 (FR-03): содержимое страницы товара и его соответствие карточке каталога."""
    with allure.step("Открыть каталог и взять первую карточку как эталон"):
        open_page(driver, "catalog.php")
        card = read_cards(driver)[0]

    with allure.step(f"Открыть страницу товара id={card['id']}"):
        open_page(driver, f"product.php?id={card['id']}")

    with allure.step("Проверить название страницы товара и title вкладки"):
        h1 = driver.find_element(By.CSS_SELECTOR, Loc.PRODUCT_H1).text.strip()
        allure.attach(h1, name="Название товара", attachment_type=allure.attachment_type.TEXT)
        assert h1 == card["name"], f"Название: ожидалось '{card['name']}', получено '{h1}'"
        assert driver.title == card["name"], f"Title: {driver.title!r}"

    with allure.step("Проверить, что описание отображается и не пустое"):
        description = driver.find_element(By.CSS_SELECTOR, Loc.PRODUCT_DESCRIPTION).text.strip()
        allure.attach(description, name="Описание товара", attachment_type=allure.attachment_type.TEXT)
        assert description, "Описание товара пустое"

    with allure.step("Проверить, что цена совпадает с ценой в каталоге"):
        price_text = driver.find_element(By.CSS_SELECTOR, Loc.PRODUCT_PRICE).text.strip()
        assert "₽" in price_text, f"Цена без символа рубля: {price_text!r}"
        assert parse_price(price_text) == card["price"], (
            f"Цена: в каталоге {card['price_text']}, на странице товара {price_text}"
        )

    with allure.step("Проверить наличие ссылки «← В каталог»"):
        back = driver.find_element(By.CSS_SELECTOR, Loc.BACK_TO_CATALOG)
        assert "В каталог" in back.text, f"Текст ссылки: {back.text!r}"


@allure.feature("SLShop")
@allure.story("Страница товара")
@allure.title("Цена товара одинакова на главной, в каталоге и на странице товара")
@allure.severity(allure.severity_level.NORMAL)
def test_product_price_consistent_across_pages(driver):
    """P2 (FR-01, FR-02, FR-03): сквозная сверка цен рекомендованных товаров."""
    with allure.step("Считать цены рекомендованных товаров на главной"):
        open_page(driver)
        home_cards = {c["id"]: c for c in read_cards(driver)}

    with allure.step("Считать цены товаров в каталоге"):
        open_page(driver, "catalog.php")
        catalog_cards = {c["id"]: c for c in read_cards(driver)}

    report = []
    for pid, home_card in home_cards.items():
        with allure.step(f"Товар id={pid} «{home_card['name']}»: главная / каталог / страница товара"):
            assert pid in catalog_cards, f"Товар id={pid} с главной отсутствует в каталоге"
            catalog_card = catalog_cards[pid]
            open_page(driver, f"product.php?id={pid}")
            product_price = parse_price(driver.find_element(By.CSS_SELECTOR, Loc.PRODUCT_PRICE).text)
            report.append(
                f"id={pid} | главная: {home_card['price_text']} | каталог: {catalog_card['price_text']} "
                f"| товар: {product_price}"
            )
            assert home_card["price"] == catalog_card["price"] == product_price, (
                f"Цены расходятся: {report[-1]}"
            )

    allure.attach("\n".join(report), name="Сверка цен", attachment_type=allure.attachment_type.TEXT)


@allure.feature("SLShop")
@allure.story("Страница товара")
@allure.title("Ссылка «← В каталог» возвращает со страницы товара в каталог")
@allure.severity(allure.severity_level.NORMAL)
def test_product_back_to_catalog_link(driver):
    """P2 (FR-03): навигация со страницы товара обратно в каталог."""
    with allure.step("Открыть каталог и запомнить первый товар"):
        open_page(driver, "catalog.php")
        card = read_cards(driver)[0]

    with allure.step(f"Открыть страницу товара id={card['id']}"):
        open_page(driver, f"product.php?id={card['id']}")

    with allure.step("Кликнуть «← В каталог»"):
        driver.find_element(By.CSS_SELECTOR, Loc.BACK_TO_CATALOG).click()
        wait_navigation(driver, url_part="catalog.php", h1_text=CATALOG_H1)

    with allure.step("Проверить, что открылся каталог со списком товаров"):
        allure.attach(driver.current_url, name="Текущий URL", attachment_type=allure.attachment_type.TEXT)
        assert "product.php" not in driver.current_url, f"Остались на странице товара: {driver.current_url}"
        assert len(read_cards(driver)) == CATALOG_PAGE_SIZE, "Каталог не показал список товаров"


@allure.feature("SLShop")
@allure.story("Страница товара")
@allure.severity(allure.severity_level.MINOR)
@pytest.mark.parametrize(
    "path",
    ["product.php?id=9999", "product.php", "product.php?id=abc"],
    ids=["nonexistent-id", "no-id", "non-numeric-id"],
)
def test_product_not_found(driver, path):
    """P3: несуществующий товар — страница 404 с кнопкой «На главную»."""
    with allure.step(f"Открыть {path}"):
        open_page(driver, path)

    with allure.step("Проверить страницу 404: заголовок и текст «Страница не найдена»"):
        block = driver.find_element(By.CSS_SELECTOR, Loc.EMPTY_STATE)
        text = block.text.strip()
        allure.attach(text, name="Содержимое страницы 404", attachment_type=allure.attachment_type.TEXT)
        assert block.find_element(By.CSS_SELECTOR, "h1").text.strip() == "404", f"Заголовок: {text!r}"
        assert "Страница не найдена" in text, f"Текст страницы: {text!r}"
        assert not driver.find_elements(By.CSS_SELECTOR, Loc.PRODUCT_PRICE), "Показана цена несуществующего товара"

    with allure.step("Кликнуть «На главную» и проверить переход"):
        button = block.find_element(By.CSS_SELECTOR, "a")
        assert button.text.strip() == "На главную", f"Текст кнопки: {button.text!r}"
        button.click()
        wait_navigation(driver, url_part="index.php", h1_text=HOME_H1)
        assert driver.title == HOME_TITLE, f"Title после перехода: {driver.title!r}"