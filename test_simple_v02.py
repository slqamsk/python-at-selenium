import allure
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options


@pytest.fixture(scope="function")
def driver():
    """Фикстура: создаёт драйвер Chrome, отдаёт тесту и закрывает после."""
    options = Options()
    # options.add_argument("--headless")  # Раскомментируйте для запуска без окна браузера
    options.add_argument("--start-maximized")
    driver = webdriver.Chrome(options=options)
    yield driver
    driver.quit()


@allure.feature("SLShop")
@allure.story("Главная страница")
@allure.title("Открытие главной страницы и проверка заголовка")
@allure.severity(allure.severity_level.NORMAL)
def test_open_slshop_page(driver):
    """Тест: открывает страницу и проверяет заголовок вкладки."""
    url = "https://slqa.ru/demo/slshop/v02/"

    with allure.step(f"Открыть страницу {url}"):
        driver.get(url)

    with allure.step("Проверить, что заголовок вкладки содержит 'главная'"):
        title = driver.title
        allure.attach(
            title,
            name="Заголовок вкладки",
            attachment_type=allure.attachment_type.TEXT,
        )
        assert "главнаяQQQ" in title.lower(), (
            f"Ожидался заголовок с 'главная', получено: '{title}'"
        )