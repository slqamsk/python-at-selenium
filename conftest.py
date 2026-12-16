import allure
import pytest


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Хук: при падении теста прикрепляет скриншот и HTML-код в Allure."""
    outcome = yield
    report = outcome.get_result()

    # Срабатывает только на этапе выполнения теста (call) и только при падении
    if report.when == "call" and report.failed:
        driver = item.funcargs.get("driver")
        if driver:
            allure.attach(
                driver.get_screenshot_as_png(),
                name="screenshot_on_failure",
                attachment_type=allure.attachment_type.PNG,
            )
            allure.attach(
                driver.page_source,
                name="page_source_on_failure",
                attachment_type=allure.attachment_type.HTML,
            )