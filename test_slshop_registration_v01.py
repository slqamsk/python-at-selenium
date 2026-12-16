"""
Автотесты раздела 2 «Регистрация и одноразовый код (Посетитель)» — учебное приложение SLShop.

Стек:  Python 3 + pytest + Selenium WebDriver 4 (Chrome) + Allure (allure-pytest)
Стенд: https://slqa.ru/demo/slshop/v02/

Покрытие чек-листа раздела 2:
  FR-04  регистрация по email / имени / паролю, переход на страницу подтверждения
  FR-05  одноразовый код создаётся и виден на служебной странице test-codes.php
  FR-06  корректный код подтверждает email, после этого работает вход; неверный код — отказ
  FR-07  использованный код нельзя применить повторно
  P2/P3  чужой код, пустой код, занятый email, короткий пароль, невалидный email,
         клиентская и серверная валидация, срок жизни кода 15 минут, ссылки между формами

Особенности стенда, учтённые в тестах:
  * код подтверждения берётся со служебной страницы test-codes.php (открывается в новой вкладке,
    чтобы не уходить со страницы verify.php в основной вкладке);
  * регистрация НЕ выполняет вход: после подтверждения система ведёт на login.php;
  * вход до подтверждения -> «Подтвердите email перед входом»;
  * повторная регистрация того же email (даже неподтверждённого) -> «Этот email уже зарегистрирован».

Тестовые данные: email генерируется уникальным с префиксом at_reg_ (удаление учёток через UI
не предусмотрено, поэтому каждый прогон добавляет свои записи на стенд).

Запуск:
    pytest test_02_registration.py --alluredir=allure-results
    allure serve allure-results
Только смоук (P1):
    pytest test_02_registration.py --allure-severities=critical --alluredir=allure-results
"""

import re
import time
import uuid
from datetime import datetime

import allure
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

# --------------------------------------------------------------------------- #
# Конфигурация стенда, эталонные тексты и локаторы
# --------------------------------------------------------------------------- #
BASE_URL = "https://slqa.ru/demo/slshop/v02/"
TIMEOUT = 10
PASSWORD = "password"
CODE_TTL_MINUTES = 15                   # срок жизни одноразового кода
EMPLOYEE_EMAIL = "employee@test.local"  # заведомо занятый email (тестовый сотрудник)

MSG_CONFIRMED = "Email подтверждён. Войдите."
MSG_BAD_CODE = "Неверный или просроченный код"
MSG_EMAIL_TAKEN = "Этот email уже зарегистрирован"
MSG_SHORT_PASSWORD = "Пароль должен быть не короче 6 символов"
MSG_BAD_EMAIL = "Некорректный email"
MSG_NAME_REQUIRED = "Имя обязательно"
MSG_UNCONFIRMED = "Подтвердите email перед входом"


class Loc:
    """CSS-локаторы форм регистрации, подтверждения, входа и таблицы кодов."""

    MAIN = "main.container"
    H1 = "main h1"
    SUBMIT = "form button[type='submit']"
    ERRORS = "ul.errors li"
    ALERT_SUCCESS = "div.alert-success"
    ALERT_ERROR = "div.alert-error"

    EMAIL = "input[name='email']"
    NAME = "input[name='name']"
    PASSWORD = "input[name='password']"
    CODE = "input[name='code']"

    AUTH_FORM = "div.auth-form"
    VERIFY_EMAIL = "div.auth-form strong"
    CODES_LINK = "a[href$='test-codes.php']"
    FOOTER_LINK = "p.auth-footer-link a"

    CODES_ROW = "div.table-wrap table tbody tr"
    NAV_LINKS = "header nav.nav a"
    GREETING = "header .user-greeting"


# --------------------------------------------------------------------------- #
# Фикстуры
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


@pytest.fixture
def user_data():
    """Уникальные данные нового пользователя для каждого теста."""
    return {
        "email": unique_email(),
        "name": "AT Пользователь",
        "password": PASSWORD,
    }


# --------------------------------------------------------------------------- #
# Вспомогательные функции
# --------------------------------------------------------------------------- #
def unique_email():
    """Генерирует уникальный email, чтобы прогоны не конфликтовали между собой."""
    return f"at_reg_{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}@test.local"


def open_page(driver, path=""):
    """Открывает страницу стенда и дожидается готовности основного блока."""
    driver.get(BASE_URL + path)
    WebDriverWait(driver, TIMEOUT).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, Loc.MAIN))
    )


def wait_url(driver, part):
    """Ждёт перехода на страницу, в URL которой есть part."""
    WebDriverWait(driver, TIMEOUT).until(EC.url_contains(part))
    WebDriverWait(driver, TIMEOUT).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, Loc.MAIN))
    )


def wait_errors(driver):
    """Ждёт появления списка ошибок валидации."""
    WebDriverWait(driver, TIMEOUT).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, Loc.ERRORS))
    )


def fill(driver, css, value):
    """Очищает поле и вводит значение (пустое значение — просто очищает)."""
    el = driver.find_element(By.CSS_SELECTOR, css)
    el.clear()
    if value:
        el.send_keys(value)
    return el


def submit(driver):
    driver.find_element(By.CSS_SELECTOR, Loc.SUBMIT).click()


def errors(driver):
    return [li.text.strip() for li in driver.find_elements(By.CSS_SELECTOR, Loc.ERRORS)]


def alert_text(driver, kind="success"):
    css = Loc.ALERT_SUCCESS if kind == "success" else Loc.ALERT_ERROR
    els = driver.find_elements(By.CSS_SELECTOR, css)
    return els[0].text.strip() if els else ""


def attach_text(body, name):
    allure.attach(str(body), name=name, attachment_type=allure.attachment_type.TEXT)


def register(driver, user):
    """Заполняет форму регистрации и отправляет её, ожидая страницу подтверждения."""
    open_page(driver, "register.php")
    fill(driver, Loc.EMAIL, user["email"])
    fill(driver, Loc.NAME, user["name"])
    fill(driver, Loc.PASSWORD, user["password"])
    submit(driver)
    wait_url(driver, "verify.php")


def send_code(driver, code):
    """Вводит код на странице подтверждения и отправляет форму (без ожидания перехода)."""
    fill(driver, Loc.CODE, code)
    submit(driver)


def login(driver, email, password):
    """Выполняет вход через форму (без ожидания успешного результата)."""
    open_page(driver, "login.php")
    fill(driver, Loc.EMAIL, email)
    fill(driver, Loc.PASSWORD, password)
    submit(driver)
    WebDriverWait(driver, TIMEOUT).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, Loc.MAIN))
    )


def read_code_rows(driver):
    """Читает таблицу test-codes.php в новой вкладке и возвращает список строк-словарей.

    Новая вкладка нужна, чтобы не уходить со страницы verify.php в основной вкладке.
    """
    origin = driver.current_window_handle
    driver.switch_to.new_window("tab")
    try:
        driver.get(BASE_URL + "test-codes.php")
        WebDriverWait(driver, TIMEOUT).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, Loc.CODES_ROW))
        )
        rows = []
        for tr in driver.find_elements(By.CSS_SELECTOR, Loc.CODES_ROW):
            cells = [td.text.strip() for td in tr.find_elements(By.TAG_NAME, "td")]
            if len(cells) == 6:
                rows.append(dict(zip(("email", "code", "purpose", "created", "expires", "used"), cells)))
        return rows
    finally:
        driver.close()
        driver.switch_to.window(origin)


def rows_for(driver, email):
    return [r for r in read_code_rows(driver) if r["email"] == email]


def code_row(driver, email):
    """Возвращает самую свежую строку кодов для email (иначе — падение с понятным текстом)."""
    rows = rows_for(driver, email)
    assert rows, f"На test-codes.php нет кода для {email}"
    row = max(rows, key=lambda r: parse_ts(r["created"]))
    attach_text("\n".join(f"{k}: {v}" for k, v in row.items()), name=f"Код для {email}")
    return row


def parse_ts(text):
    """'2026-12-16 17:00:19.825441+03' -> datetime (микросекунды и часовой пояс отбрасываем)."""
    cleaned = re.sub(r"\.\d+", "", text.strip())
    cleaned = re.sub(r"[+-]\d{2}$", "", cleaned).strip()
    return datetime.strptime(cleaned, "%Y-%m-%d %H:%M:%S")


def wrong_code_for(real_code):
    """Возвращает заведомо другой 6-значный код."""
    return str((int(real_code) + 1) % 1000000).zfill(6)


def field_validity(driver, css):
    """Возвращает (checkValidity, validationMessage) для поля — клиентская валидация HTML5."""
    el = driver.find_element(By.CSS_SELECTOR, css)
    valid = driver.execute_script("return arguments[0].checkValidity();", el)
    message = driver.execute_script("return arguments[0].validationMessage;", el)
    return valid, message


def disable_client_validation(driver):
    """Снимает required/minlength и подменяет type=email — чтобы проверить серверную валидацию."""
    driver.execute_script(
        "document.querySelectorAll('input').forEach(function(i){"
        "  i.removeAttribute('required');"
        "  i.removeAttribute('minlength');"
        "  if (i.getAttribute('type') === 'email') { i.setAttribute('type','text'); }"
        "});"
    )


def nav_texts(driver):
    return [a.text.strip() for a in driver.find_elements(By.CSS_SELECTOR, Loc.NAV_LINKS)]


# --------------------------------------------------------------------------- #
# FR-04, FR-05. Регистрация и создание одноразового кода
# --------------------------------------------------------------------------- #
@allure.feature("SLShop")
@allure.story("Регистрация")
@allure.title("Регистрация с валидными данными открывает страницу подтверждения email")
@allure.severity(allure.severity_level.CRITICAL)
def test_register_opens_verify_page(driver, user_data):
    """P1 (FR-04, FR-05): после регистрации — verify.php с тем же email и полем для кода."""
    with allure.step(f"Открыть форму регистрации и заполнить данные: {user_data['email']}"):
        register(driver, user_data)

    with allure.step("Проверить, что открылась страница подтверждения email"):
        attach_text(driver.current_url, "Текущий URL")
        assert "verify.php" in driver.current_url, f"URL: {driver.current_url}"
        h1 = driver.find_element(By.CSS_SELECTOR, Loc.H1).text.strip()
        assert h1 == "Подтверждение email", f"Заголовок: {h1!r}"

    with allure.step("Проверить, что на странице показан email, на который создан код"):
        shown = driver.find_element(By.CSS_SELECTOR, Loc.VERIFY_EMAIL).text.strip()
        attach_text(shown, "Email на странице подтверждения")
        assert shown == user_data["email"], f"Ожидался {user_data['email']}, показано {shown!r}"

    with allure.step("Проверить наличие поля кода и кнопки «Подтвердить»"):
        code_input = driver.find_element(By.CSS_SELECTOR, Loc.CODE)
        assert code_input.get_attribute("required"), "Поле кода не помечено как обязательное"
        assert driver.find_element(By.CSS_SELECTOR, Loc.SUBMIT).text.strip() == "Подтвердить"

    with allure.step("Проверить ссылку на служебную страницу кодов"):
        assert driver.find_elements(By.CSS_SELECTOR, Loc.CODES_LINK), "Нет ссылки на test-codes.php"


@allure.feature("SLShop")
@allure.story("Регистрация")
@allure.title("После регистрации на test-codes.php создан неиспользованный код назначения registration")
@allure.severity(allure.severity_level.CRITICAL)
def test_registration_code_created(driver, user_data):
    """P1 (FR-05): код появляется в служебной таблице, ещё не использован, формат — 6 цифр."""
    with allure.step("Убедиться, что для нового email кодов ещё нет"):
        open_page(driver, "register.php")
        assert not rows_for(driver, user_data["email"]), "Для нового email уже есть код"

    with allure.step("Зарегистрировать пользователя"):
        register(driver, user_data)

    with allure.step("Найти код на служебной странице и проверить его атрибуты"):
        row = code_row(driver, user_data["email"])
        assert re.fullmatch(r"\d{6}", row["code"]), f"Код не из 6 цифр: {row['code']!r}"
        assert row["purpose"] == "registration", f"Назначение кода: {row['purpose']!r}"
        assert row["used"] == "—", f"Новый код уже отмечен использованным: {row['used']!r}"


@allure.feature("SLShop")
@allure.story("Регистрация")
@allure.title("Срок жизни одноразового кода — 15 минут")
@allure.severity(allure.severity_level.MINOR)
def test_code_ttl_is_15_minutes(driver, user_data):
    """P3 (FR-05): «Истекает» = «Создан» + 15 минут."""
    with allure.step("Зарегистрировать пользователя и получить строку кодов"):
        register(driver, user_data)
        row = code_row(driver, user_data["email"])

    with allure.step("Сравнить время создания и время истечения"):
        created, expires = parse_ts(row["created"]), parse_ts(row["expires"])
        delta = (expires - created).total_seconds()
        attach_text(f"Создан: {created}\nИстекает: {expires}\nРазница, сек: {delta}", "Срок жизни кода")
        assert abs(delta - CODE_TTL_MINUTES * 60) <= 1, (
            f"Ожидалось {CODE_TTL_MINUTES} минут, получено {delta} сек"
        )


@allure.feature("SLShop")
@allure.story("Регистрация")
@allure.title("Форма регистрации: обязательные поля, типы полей и ссылки на вход")
@allure.severity(allure.severity_level.NORMAL)
def test_register_form_fields_and_links(driver):
    """P2 (FR-04): состав формы и переходы «Войти» / «Зарегистрироваться»."""
    with allure.step("Открыть форму регистрации"):
        open_page(driver, "register.php")

    with allure.step("Проверить поле Email: type=email, обязательное"):
        email = driver.find_element(By.CSS_SELECTOR, Loc.EMAIL)
        assert email.get_attribute("type") == "email", "Поле email не типа email"
        assert email.get_attribute("required"), "Поле email не обязательное"

    with allure.step("Проверить поле Имя: обязательное"):
        assert driver.find_element(By.CSS_SELECTOR, Loc.NAME).get_attribute("required")

    with allure.step("Проверить поле Пароль: type=password, обязательное, minlength=6"):
        pwd = driver.find_element(By.CSS_SELECTOR, Loc.PASSWORD)
        assert pwd.get_attribute("type") == "password", "Пароль вводится открытым текстом"
        assert pwd.get_attribute("required"), "Поле пароля не обязательное"
        assert pwd.get_attribute("minlength") == "6", f"minlength: {pwd.get_attribute('minlength')}"

    with allure.step("Перейти по ссылке «Уже есть аккаунт? Войти»"):
        link = driver.find_element(By.CSS_SELECTOR, Loc.FOOTER_LINK)
        assert link.text.strip() == "Войти", f"Текст ссылки: {link.text!r}"
        link.click()
        wait_url(driver, "login.php")
        assert driver.find_element(By.CSS_SELECTOR, Loc.H1).text.strip() == "Вход"

    with allure.step("Вернуться по ссылке «Нет аккаунта? Зарегистрироваться»"):
        link = driver.find_element(By.CSS_SELECTOR, Loc.FOOTER_LINK)
        assert link.text.strip() == "Зарегистрироваться", f"Текст ссылки: {link.text!r}"
        link.click()
        wait_url(driver, "register.php")
        assert driver.find_element(By.CSS_SELECTOR, Loc.H1).text.strip() == "Регистрация"


# --------------------------------------------------------------------------- #
# FR-06. Подтверждение кода и вход
# --------------------------------------------------------------------------- #
@allure.feature("SLShop")
@allure.story("Подтверждение email")
@allure.title("Сквозной сценарий: регистрация -> код -> подтверждение -> вход -> выход")
@allure.severity(allure.severity_level.CRITICAL)
def test_confirm_code_then_login(driver, user_data):
    """P1 (FR-06, FR-08): корректный код подтверждает email и открывает возможность входа."""
    with allure.step("Зарегистрировать пользователя"):
        register(driver, user_data)

    with allure.step("Получить код со служебной страницы"):
        row = code_row(driver, user_data["email"])

    with allure.step("Ввести корректный код и подтвердить"):
        send_code(driver, row["code"])
        wait_url(driver, "login.php")

    with allure.step(f"Проверить сообщение «{MSG_CONFIRMED}» на странице входа"):
        message = alert_text(driver, "success")
        attach_text(message, "Сообщение после подтверждения")
        assert message == MSG_CONFIRMED, f"Сообщение: {message!r}"

    with allure.step("Войти с подтверждёнными email и паролем"):
        login(driver, user_data["email"], user_data["password"])
        wait_url(driver, "index.php")

    with allure.step("Проверить, что вход выполнен: приветствие по имени, есть «Выйти», нет «Товары»"):
        greeting = driver.find_element(By.CSS_SELECTOR, Loc.GREETING).text.strip()
        attach_text("\n".join(nav_texts(driver)), "Меню после входа")
        assert greeting == user_data["name"], f"Приветствие: {greeting!r}"
        assert "Выйти" in nav_texts(driver), "Нет кнопки «Выйти»"
        assert "Товары" not in nav_texts(driver), "Обычному пользователю виден пункт «Товары»"

    with allure.step("Выйти и проверить, что меню снова гостевое"):
        next(a for a in driver.find_elements(By.CSS_SELECTOR, Loc.NAV_LINKS)
             if a.text.strip() == "Выйти").click()
        wait_url(driver, "index.php")
        assert not driver.find_elements(By.CSS_SELECTOR, Loc.GREETING), "Приветствие осталось после выхода"
        assert "Войти" in nav_texts(driver) and "Регистрация" in nav_texts(driver), nav_texts(driver)


@allure.feature("SLShop")
@allure.story("Подтверждение email")
@allure.title("После подтверждения код отмечен как использованный на test-codes.php")
@allure.severity(allure.severity_level.CRITICAL)
def test_code_marked_used_after_confirmation(driver, user_data):
    """P1 (FR-07): колонка «Использован» заполняется временем подтверждения."""
    with allure.step("Зарегистрировать пользователя и запомнить строку кодов"):
        register(driver, user_data)
        before = code_row(driver, user_data["email"])
        assert before["used"] == "—", f"Код уже использован: {before['used']!r}"

    with allure.step("Подтвердить email корректным кодом"):
        send_code(driver, before["code"])
        wait_url(driver, "login.php")

    with allure.step("Проверить, что появилась отметка об использовании"):
        after = code_row(driver, user_data["email"])
        assert after["used"] != "—", "Код не отмечен использованным"
        used, created = parse_ts(after["used"]), parse_ts(after["created"])
        assert used >= created, f"Время использования {used} раньше создания {created}"
        assert (used - created).total_seconds() <= CODE_TTL_MINUTES * 60, "Код использован позже истечения"


@allure.feature("SLShop")
@allure.story("Подтверждение email")
@allure.severity(allure.severity_level.NORMAL)
@pytest.mark.parametrize("kind", ["other-digits", "too-short", "letters"])
def test_wrong_code_rejected(driver, user_data, kind):
    """P2 (FR-06): неверный код не подтверждает email и не даёт войти."""
    with allure.step("Зарегистрировать пользователя и получить настоящий код"):
        register(driver, user_data)
        row = code_row(driver, user_data["email"])

    bad_code = {
        "other-digits": wrong_code_for(row["code"]),
        "too-short": row["code"][:3],
        "letters": "abcdef",
    }[kind]

    with allure.step(f"Ввести неверный код {bad_code!r}"):
        send_code(driver, bad_code)
        wait_errors(driver)

    with allure.step(f"Проверить ошибку «{MSG_BAD_CODE}» и что остались на странице подтверждения"):
        attach_text("\n".join(errors(driver)), "Ошибки")
        assert MSG_BAD_CODE in errors(driver), f"Ошибки: {errors(driver)}"
        assert "verify.php" in driver.current_url, f"URL: {driver.current_url}"

    with allure.step("Проверить, что учётная запись не активирована: вход невозможен"):
        login(driver, user_data["email"], user_data["password"])
        message = alert_text(driver, "error")
        attach_text(message, "Сообщение при входе")
        assert message == MSG_UNCONFIRMED, f"Сообщение: {message!r}"
        assert not driver.find_elements(By.CSS_SELECTOR, Loc.GREETING), "Вход выполнен без подтверждения"


@allure.feature("SLShop")
@allure.story("Подтверждение email")
@allure.title("Чужой действующий код не подтверждает регистрацию")
@allure.severity(allure.severity_level.NORMAL)
def test_foreign_code_rejected(driver, user_data):
    """P2 (FR-06): код другого email не принимается, даже если он ещё не использован."""
    with allure.step("Зарегистрировать пользователя"):
        register(driver, user_data)

    with allure.step("Найти на служебной странице неиспользованный код другого email"):
        foreign = next(
            (r for r in read_code_rows(driver)
             if r["email"] != user_data["email"] and r["used"] == "—" and r["purpose"] == "registration"),
            None,
        )
        assert foreign, "На стенде нет ни одного чужого неиспользованного кода"
        attach_text(f"{foreign['email']} -> {foreign['code']}", "Чужой код")

    with allure.step("Ввести чужой код"):
        send_code(driver, foreign["code"])
        wait_errors(driver)

    with allure.step(f"Проверить отказ «{MSG_BAD_CODE}»"):
        assert MSG_BAD_CODE in errors(driver), f"Ошибки: {errors(driver)}"
        assert "verify.php" in driver.current_url, f"URL: {driver.current_url}"

    with allure.step("Проверить, что регистрация не подтверждена"):
        login(driver, user_data["email"], user_data["password"])
        assert alert_text(driver, "error") == MSG_UNCONFIRMED, "Учётная запись активирована чужим кодом"


@allure.feature("SLShop")
@allure.story("Подтверждение email")
@allure.title("Пустой код не отправляется: срабатывает обязательное поле")
@allure.severity(allure.severity_level.MINOR)
def test_empty_code_blocks_submit(driver, user_data):
    """P3 (FR-06): клиентская валидация не даёт отправить пустой код."""
    with allure.step("Зарегистрировать пользователя и остаться на странице подтверждения"):
        register(driver, user_data)

    with allure.step("Нажать «Подтвердить», не заполняя код"):
        submit(driver)

    with allure.step("Проверить, что отправки не было и поле подсвечено как обязательное"):
        attach_text(driver.current_url, "Текущий URL")
        assert "verify.php" in driver.current_url, f"Форма отправилась: {driver.current_url}"
        valid, message = field_validity(driver, Loc.CODE)
        attach_text(f"checkValidity={valid}\nvalidationMessage={message}", "Валидация поля кода")
        assert valid is False, "Пустое поле кода считается валидным"
        assert message, "Браузер не показал сообщение о незаполненном поле"
        assert not errors(driver), "Появились серверные ошибки при незаполненном поле"


# --------------------------------------------------------------------------- #
# FR-07. Одноразовость кода
# --------------------------------------------------------------------------- #
@allure.feature("SLShop")
@allure.story("Одноразовость кода")
@allure.title("Использованный код нельзя применить повторно для другой регистрации")
@allure.severity(allure.severity_level.NORMAL)
def test_used_code_cannot_confirm_another_registration(driver, user_data):
    """P2 (FR-07): код одноразовый — повторно он не подтверждает даже новую регистрацию."""
    with allure.step("Зарегистрировать первого пользователя и подтвердить его код"):
        register(driver, user_data)
        first = code_row(driver, user_data["email"])
        send_code(driver, first["code"])
        wait_url(driver, "login.php")
        used_before = code_row(driver, user_data["email"])["used"]
        assert used_before != "—", "Код не отмечен использованным"

    with allure.step("Зарегистрировать второго пользователя в той же сессии браузера"):
        second = {"email": unique_email(), "name": "AT Второй", "password": PASSWORD}
        register(driver, second)

    with allure.step("Применить уже использованный код первого пользователя"):
        send_code(driver, first["code"])
        wait_errors(driver)

    with allure.step(f"Проверить отказ «{MSG_BAD_CODE}»"):
        attach_text("\n".join(errors(driver)), "Ошибки")
        assert MSG_BAD_CODE in errors(driver), f"Ошибки: {errors(driver)}"
        assert "verify.php" in driver.current_url, f"URL: {driver.current_url}"

    with allure.step("Проверить, что вторая регистрация не подтверждена"):
        login(driver, second["email"], second["password"])
        assert alert_text(driver, "error") == MSG_UNCONFIRMED, "Повторное использование кода сработало"

    with allure.step("Проверить, что отметка использования кода не изменилась"):
        used_after = code_row(driver, user_data["email"])["used"]
        assert used_after == used_before, f"Отметка изменилась: {used_before} -> {used_after}"


@allure.feature("SLShop")
@allure.story("Одноразовость кода")
@allure.title("После подтверждения страница verify.php недоступна — ведёт на регистрацию")
@allure.severity(allure.severity_level.MINOR)
def test_verify_unavailable_after_confirmation(driver, user_data):
    """P3 (FR-07): ожидающая регистрация закрыта, повторное подтверждение невозможно."""
    with allure.step("Зарегистрировать пользователя и подтвердить код"):
        register(driver, user_data)
        row = code_row(driver, user_data["email"])
        send_code(driver, row["code"])
        wait_url(driver, "login.php")

    with allure.step("Открыть verify.php напрямую"):
        open_page(driver, "verify.php")

    with allure.step("Проверить редирект на форму регистрации"):
        attach_text(driver.current_url, "Текущий URL")
        assert "register.php" in driver.current_url, f"URL: {driver.current_url}"
        assert driver.find_element(By.CSS_SELECTOR, Loc.H1).text.strip() == "Регистрация"
        assert not driver.find_elements(By.CSS_SELECTOR, Loc.CODE), "Поле кода всё ещё доступно"


@allure.feature("SLShop")
@allure.story("Одноразовость кода")
@allure.title("Без начатой регистрации verify.php ведёт на форму регистрации")
@allure.severity(allure.severity_level.MINOR)
def test_verify_without_registration_redirects(driver):
    """P3 (FR-05): прямое открытие страницы подтверждения без начатой регистрации."""
    with allure.step("Открыть verify.php в чистой сессии браузера"):
        open_page(driver, "verify.php")

    with allure.step("Проверить редирект на регистрацию"):
        attach_text(driver.current_url, "Текущий URL")
        assert "register.php" in driver.current_url, f"URL: {driver.current_url}"
        assert driver.find_element(By.CSS_SELECTOR, Loc.H1).text.strip() == "Регистрация"


# --------------------------------------------------------------------------- #
# Негативные проверки регистрации
# --------------------------------------------------------------------------- #
@allure.feature("SLShop")
@allure.story("Негативные проверки регистрации")
@allure.title("Регистрация с занятым email отклоняется, новый код не создаётся")
@allure.severity(allure.severity_level.NORMAL)
def test_duplicate_email_rejected(driver):
    """P2 (FR-04): email тестового сотрудника уже занят."""
    with allure.step("Посчитать существующие коды для занятого email"):
        open_page(driver, "register.php")
        before = rows_for(driver, EMPLOYEE_EMAIL)

    with allure.step(f"Зарегистрироваться с email {EMPLOYEE_EMAIL}"):
        fill(driver, Loc.EMAIL, EMPLOYEE_EMAIL)
        fill(driver, Loc.NAME, "AT Дубль")
        fill(driver, Loc.PASSWORD, PASSWORD)
        submit(driver)
        wait_errors(driver)

    with allure.step(f"Проверить ошибку «{MSG_EMAIL_TAKEN}» и что остались на регистрации"):
        attach_text("\n".join(errors(driver)), "Ошибки")
        assert MSG_EMAIL_TAKEN in errors(driver), f"Ошибки: {errors(driver)}"
        assert "register.php" in driver.current_url, f"URL: {driver.current_url}"

    with allure.step("Проверить, что количество кодов для этого email не изменилось"):
        after = rows_for(driver, EMPLOYEE_EMAIL)
        assert len(after) == len(before), f"Создан новый код: было {len(before)}, стало {len(after)}"


@allure.feature("SLShop")
@allure.story("Негативные проверки регистрации")
@allure.title("Повторная регистрация того же email до подтверждения тоже отклоняется")
@allure.severity(allure.severity_level.NORMAL)
def test_duplicate_unconfirmed_email_rejected(driver, user_data):
    """P2 (FR-04, FR-05): повторная регистрация не создаёт второй код для того же email."""
    with allure.step("Зарегистрировать пользователя, не подтверждая email"):
        register(driver, user_data)
        first = code_row(driver, user_data["email"])

    with allure.step("Отправить форму регистрации с тем же email ещё раз"):
        open_page(driver, "register.php")
        fill(driver, Loc.EMAIL, user_data["email"])
        fill(driver, Loc.NAME, "AT Повтор")
        fill(driver, Loc.PASSWORD, PASSWORD)
        submit(driver)
        wait_errors(driver)

    with allure.step(f"Проверить ошибку «{MSG_EMAIL_TAKEN}»"):
        assert MSG_EMAIL_TAKEN in errors(driver), f"Ошибки: {errors(driver)}"
        assert "register.php" in driver.current_url, f"URL: {driver.current_url}"

    with allure.step("Проверить, что код остался один и тот же"):
        rows = rows_for(driver, user_data["email"])
        assert len(rows) == 1, f"Количество кодов для email: {len(rows)}"
        assert rows[0]["code"] == first["code"], "Код был перевыпущен"


@allure.feature("SLShop")
@allure.story("Негативные проверки регистрации")
@allure.title("Неподтверждённый пользователь не может войти")
@allure.severity(allure.severity_level.NORMAL)
def test_unconfirmed_user_cannot_login(driver, user_data):
    """P2 (FR-06, FR-08): до подтверждения вход запрещён."""
    with allure.step("Зарегистрировать пользователя и не подтверждать email"):
        register(driver, user_data)

    with allure.step("Попробовать войти с корректными email и паролем"):
        login(driver, user_data["email"], user_data["password"])

    with allure.step(f"Проверить сообщение «{MSG_UNCONFIRMED}» и отсутствие входа"):
        message = alert_text(driver, "error")
        attach_text(message, "Сообщение при входе")
        assert message == MSG_UNCONFIRMED, f"Сообщение: {message!r}"
        assert "login.php" in driver.current_url, f"URL: {driver.current_url}"
        assert not driver.find_elements(By.CSS_SELECTOR, Loc.GREETING), "Вход выполнен без подтверждения"


@allure.feature("SLShop")
@allure.story("Негативные проверки регистрации")
@allure.severity(allure.severity_level.MINOR)
@pytest.mark.parametrize(
    "field, override, css",
    [
        ("email", "not-an-email", Loc.EMAIL),
        ("email", "", Loc.EMAIL),
        ("name", "", Loc.NAME),
        ("password", "", Loc.PASSWORD),
        ("password", "123", Loc.PASSWORD),
    ],
    ids=["invalid-email", "empty-email", "empty-name", "empty-password", "short-password"],
)
def test_register_client_validation(driver, user_data, field, override, css):
    """P3 (FR-04): браузер не даёт отправить форму с невалидными данными."""
    user = {**user_data, field: override}

    with allure.step(f"Заполнить форму с невалидным полем {field}={override!r}"):
        open_page(driver, "register.php")
        fill(driver, Loc.EMAIL, user["email"])
        fill(driver, Loc.NAME, user["name"])
        fill(driver, Loc.PASSWORD, user["password"])

    with allure.step("Нажать «Зарегистрироваться»"):
        submit(driver)

    with allure.step("Проверить, что перехода на подтверждение не было"):
        attach_text(driver.current_url, "Текущий URL")
        assert "register.php" in driver.current_url, f"Форма отправилась: {driver.current_url}"
        assert not driver.find_elements(By.CSS_SELECTOR, Loc.CODE), "Открылась страница подтверждения"

    with allure.step(f"Проверить клиентскую валидацию поля {field}"):
        valid, message = field_validity(driver, css)
        attach_text(f"checkValidity={valid}\nvalidationMessage={message}", f"Валидация поля {field}")
        assert valid is False, f"Поле {field} со значением {override!r} считается валидным"
        assert message, "Браузер не показал подсказку об ошибке"


@allure.feature("SLShop")
@allure.story("Негативные проверки регистрации")
@allure.severity(allure.severity_level.MINOR)
@pytest.mark.parametrize(
    "field, override, expected",
    [
        ("email", "not-an-email", MSG_BAD_EMAIL),
        ("name", "", MSG_NAME_REQUIRED),
        ("password", "123", MSG_SHORT_PASSWORD),
    ],
    ids=["invalid-email", "empty-name", "short-password"],
)
def test_register_server_validation(driver, user_data, field, override, expected):
    """P3 (FR-04): серверная валидация работает и без клиентских ограничений."""
    user = {**user_data, field: override}

    with allure.step(f"Заполнить форму с невалидным полем {field}={override!r}"):
        open_page(driver, "register.php")
        fill(driver, Loc.EMAIL, user["email"])
        fill(driver, Loc.NAME, user["name"])
        fill(driver, Loc.PASSWORD, user["password"])

    with allure.step("Снять клиентские ограничения (required, minlength, type=email) и отправить"):
        disable_client_validation(driver)
        submit(driver)
        wait_errors(driver)

    with allure.step(f"Проверить серверную ошибку «{expected}»"):
        attach_text("\n".join(errors(driver)), "Ошибки")
        assert expected in errors(driver), f"Ошибки: {errors(driver)}"
        assert "register.php" in driver.current_url, f"URL: {driver.current_url}"

    with allure.step("Проверить, что код подтверждения не создан"):
        assert not rows_for(driver, user["email"]), "Для невалидной регистрации создан код"


@allure.feature("SLShop")
@allure.story("Одноразовость кода")
@allure.title("Просроченный код не принимается")
@allure.severity(allure.severity_level.MINOR)
@pytest.mark.skip(
    reason="Долгий тест: требуется ждать 15 минут после регистрации. "
           "Запускать отдельно: снять skip и выполнить pytest -k expired_code."
)
def test_expired_code_rejected(driver, user_data):
    """P3 (FR-05, FR-06): по истечении 15 минут код перестаёт действовать."""
    with allure.step("Зарегистрировать пользователя и получить код"):
        register(driver, user_data)
        row = code_row(driver, user_data["email"])

    with allure.step(f"Подождать истечения срока жизни кода ({CODE_TTL_MINUTES} минут)"):
        time.sleep(CODE_TTL_MINUTES * 60 + 5)

    with allure.step("Ввести просроченный код"):
        send_code(driver, row["code"])
        wait_errors(driver)

    with allure.step(f"Проверить отказ «{MSG_BAD_CODE}»"):
        assert MSG_BAD_CODE in errors(driver), f"Ошибки: {errors(driver)}"
        assert "verify.php" in driver.current_url, f"URL: {driver.current_url}"

    with allure.step("Проверить, что учётная запись не активирована"):
        login(driver, user_data["email"], user_data["password"])
        assert alert_text(driver, "error") == MSG_UNCONFIRMED, "Просроченный код подтвердил регистрацию"