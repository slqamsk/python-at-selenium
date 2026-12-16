import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from time import sleep


@pytest.fixture(scope="function")
def driver():
    """Фикстура: создаёт драйвер Chrome, отдаёт тесту и закрывает после."""
    options = Options()
    # options.add_argument("--headless")  # Раскомментируйте для запуска без окна браузера
    options.add_argument("--start-maximized")
    driver = webdriver.Chrome(options=options)
    yield driver
    sleep(10)
    driver.quit()

def test_open_slshop_page(driver):
    """Тест: открывает страницу и проверяет заголовок вкладки."""
    url = "https://slqa.ru/demo/slshop/v02/"
    driver.get(url)
    sleep(5)

    # Проверяем, что заголовок страницы содержит ожидаемый текст
    assert "главная" in driver.title.lower(), (
        f"Ожидался заголовок с 'главная', получено: '{driver.title}'"
    )
