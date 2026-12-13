from pathlib import Path
from playwright.sync_api import sync_playwright
import base64, json, os
import mock_data as mock

ROOT = Path(__file__).resolve().parents[1]
mock.DEMO = True
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        headless=True,
        executable_path=os.environ.get("CHROMIUM_PATH"),
        args=["--no-sandbox"],
    )
    page = browser.new_page(
        viewport={
            "width": int(os.environ.get("TEST_WIDTH", "1440")),
            "height": int(os.environ.get("TEST_HEIGHT", "1000")),
        }
    )
    page.set_default_timeout(5000)
    errors = []
    requests = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def mock_request(path, payload):
        requests.append(path)
        if path == "/listings/raw2k/import":
            data = mock.REPORT
        elif path == "/repair/recommend":
            data = {"rows": mock.ROWS}
        elif path == "/repair/tariffs/auto":
            data = {
                "chosen": (
                    -1
                    if payload["part_code"] == "hood" and payload["code"] == "body"
                    else 0
                ),
                "tariffs": mock.TARIFFS,
            }
        elif path == "/repair/parts/search":
            data = (
                {"status": "no_results", "median_byn": None}
                if payload["part_code"] == "hood"
                else {
                    "status": "ok",
                    "median_byn": 30,
                    "checked_at": "2026-12-09",
                    "search_url": "https://bamper.by/zchbu/test/",
                    "offers": [
                        {
                            "title": "Тестовая деталь (демо)",
                            "url": "https://bamper.by/zapchast_test/demo/",
                            "price_byn": 30,
                        },
                        {
                            "title": "Небезопасная ссылка",
                            "url": "https://bamper.by.evil.example/test",
                            "price_byn": 30,
                        },
                    ],
                }
            )
        else:
            return {"ok": False, "status": 404, "data": {}}
        return {"ok": True, "status": 200, "data": data}

    page.expose_function("mockRequest", mock_request)
    html = (
        (ROOT / "frontend/index.html")
        .read_text(encoding="utf-8")
        .replace(
            '<link rel="stylesheet" href="/inspection-style.css?v=20261213d">',
            "<style>"
            + (ROOT / "frontend/style.css").read_text(encoding="utf-8")
            + "</style>",
        )
        .replace('<script src="/inspection-app.js?v=20261213d"></script>', "")
        .replace('<script src="/inspection-estimate.js?v=20261213d"></script>', "")
    )
    page.set_content(html)
    page.evaluate(
        "()=>{window.DEMO=true;const store=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)}});window.fetch=async (url,opt)=>{const r=await window.mockRequest(url,JSON.parse(opt?.body||'{}'));return {ok:r.ok,status:r.status,json:async()=>r.data}}}"
    )
    page.add_script_tag(path=str(ROOT / "frontend/app.js"))
    page.add_script_tag(path=str(ROOT / "frontend/estimate.js"))
    assert page.get_by_text("Демо-данные", exact=True).is_visible()
    assert page.locator('[data-tab="1"]').is_disabled()
    assert page.locator("#current-title").inner_text() == "Новый осмотр"
    assert page.locator("#home-steps").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#theme-toggle").click()
    assert page.locator("html").get_attribute("data-theme") == "light"
    page.locator("#theme-toggle").click()
    page.locator("#url").fill("https://raw2k.co.uk.evil.example/test")
    page.locator("#run").click()
    assert page.locator("#unsupported-manual").is_visible()
    assert not requests
    page.locator("#url").fill("https://www.raw2k.co.uk/vehicle-auctions/test")
    page.locator("#run").click()
    page.locator(".stage svg").wait_for()
    assert (
        page.locator("#import-compact").is_visible()
        and not page.locator("#import-card").is_visible()
    )
    assert page.locator("#current-title").inner_text() == mock.REPORT["title"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator(".stage-backdrop").count() == 1
    assert page.locator(".stage .photo-counter").inner_text() == "Фото 1 из 2"
    page.locator(".damage-item").first.click()
    assert page.locator(".stage polygon.selected").count() == 1
    page.locator(".photo-next").click()
    assert page.locator(".photo-counter").inner_text() == "Фото 2 из 2"
    assert page.get_by_text(
        "Модель не обнаружила повреждений известных ей типов"
    ).is_visible()
    page.locator('[data-tab="1"]').click()
    assert page.get_by_text("Ориентировочно · медианная цена").is_visible()
    page.locator('[data-tab="2"]').click()
    page.locator("[data-line]").first.wait_for()
    assert (
        page.locator("[data-line]").count() == 1
        and page.locator(".review-row").count() == 4
    )
    assert page.locator("#estimate-total").inner_text() == "100 BYN"
    assert (
        page.get_by_text("«Front bumper missing»", exact=True).is_visible()
        and "invented" not in page.locator("#body").inner_text()
    )
    # Quick price cancel, commit, revert.
    page.locator('[data-price-row="0"][data-price-kind="labor"]').click()
    page.locator(".quick-price").fill("120")
    page.locator(".quick-price").press("Escape")
    assert page.locator("#estimate-total").inner_text() == "100 BYN"
    page.locator('[data-price-row="0"][data-price-kind="labor"]').click()
    page.locator(".quick-price").fill("120")
    page.locator(".quick-price").press("Enter")
    assert page.locator("#estimate-total").inner_text() == "120 BYN"
    page.locator('[data-revert-row="0"]').click()
    assert page.locator("#estimate-total").inner_text() == "100 BYN"
    # Full edit replaces row, no mode, preserves draft when operation changes.
    page.locator('[data-edit="0"]').click()
    assert (
        page.locator("tr.editing-row").count() == 1
        and page.locator('[data-line="0"]').count() == 0
    )
    assert page.locator("#edit-labor").input_value() == "100"
    assert "СТО А (демо)" in page.locator("#price-status-labor").inner_text()
    # Ambiguous backend choice: do not invent a selected tariff or sum.
    page.locator('[data-find-price="labor"]').click()
    page.locator("#labor-choice-1").wait_for()
    assert page.locator("#labor-choice-0").input_value() == ""
    assert page.locator("#edit-labor").input_value() == ""
    page.locator("#labor-choice-0").select_option("1")
    assert page.locator("#edit-labor").input_value() == "85"
    assert (
        "СТО Б (демо)" in page.locator("#price-status-labor").inner_text()
        and "СТО А (демо)" in page.locator("#price-status-labor").inner_text()
    )
    assert "минимальная цена" in page.locator("#price-status-labor").inner_text()
    page.locator("#cancel-editor").click()
    assert page.locator("#estimate-total").inner_text() == "100 BYN"
    page.locator('[data-edit="0"]').click()
    page.locator("#edit-labor").fill("88")
    page.locator('[data-action="replace"]').click()
    assert (
        page.locator("#edit-labor").input_value() == "88"
        and page.locator("#edit-part-cost").is_visible()
    )
    assert page.locator("#save-editor").is_disabled()
    page.locator('[data-find-price="part"]').click()
    page.get_by_text("Цена не найдена, введите вручную", exact=True).wait_for()
    page.locator("#edit-part-cost").fill("44")
    assert page.locator("#editor-line-total").inner_text() == "132 BYN"
    page.locator("#cancel-editor").click()
    assert page.locator("#estimate-total").inner_text() == "100 BYN"
    # Autocomplete and separate price fields. Missing stubs do not make real requests.
    page.locator("#extra-work").click()
    page.locator("#edit-part").fill("бам")
    assert page.locator("#part-results button").count() >= 2
    page.get_by_role("button", name="Задний бампер", exact=True).click()
    page.locator('[data-damage="scratch"]').click()
    page.locator('[data-action="replace"]').click()
    page.locator("#edit-labor").fill("20")
    page.locator("#edit-part-cost").fill("30")
    assert page.locator("#editor-line-total").inner_text() == "50 BYN"
    # Test future adapter success, user declines replacement, reverts to genuine adapter result (fixture).
    page.once("dialog", lambda d: d.dismiss())
    page.locator('[data-find-price="labor"]').click()
    page.locator('[data-editor-revert="labor"]').wait_for()
    assert page.locator("#edit-labor").input_value() == "20"
    page.locator('[data-editor-revert="labor"]').click()
    assert page.locator("#edit-labor").input_value() == "70"
    assert page.locator("#edit-part-cost").input_value() == "30"
    # Select another service, ensure manual price isn't silently overwritten.
    page.locator("#edit-labor").fill("75")
    page.once("dialog", lambda d: d.dismiss())
    page.locator("#labor-choice-0").select_option("1")
    assert page.locator("#edit-labor").input_value() == "75"
    page.locator('[data-editor-revert="labor"]').click()
    assert page.locator("#edit-labor").input_value() == "85"
    assert "СТО Б (демо)" in page.locator("#price-status-labor").inner_text()
    page.locator("#labor-choice-0").select_option("0")
    assert page.locator("#edit-labor").input_value() == "70"
    assert page.locator("#edit-part-cost").input_value() == "30"
    page.locator("#edit-part-cost").fill("31")
    page.once("dialog", lambda d: d.accept())
    page.locator('[data-find-price="part"]').click()
    page.wait_for_function("document.querySelector('#edit-part-cost').value==='30'")
    assert page.locator("#position-editor .part-offer a").count() == 1
    assert (
        page.locator("#position-editor .part-offer a").get_attribute("href")
        == "https://bamper.by/zapchast_test/demo/"
    )
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if os.environ.get("SCREENSHOT_DIR"):
        page.screenshot(path=str(Path(os.environ["SCREENSHOT_DIR"]) / "editor.png"))
    page.locator("#save-editor").click()
    assert page.locator("[data-line]").count() == 2
    assert "СТО А (демо)" in page.locator("[data-line]").last.inner_text()
    assert (
        page.locator("[data-line]").last.locator(".part-offer a").get_attribute("href")
        == "https://bamper.by/zapchast_test/demo/"
    )
    page.locator("[data-line]").last.locator("[data-edit]").click()
    assert page.locator("#labor-choice-0").input_value() == "0"
    page.locator("#cancel-editor").click()
    # Existing paired part without side: explicit side selector unlocks both searches.
    page.evaluate(
        "estimateRows.push(normalizeRow({part_code:'quarter-panel',name:'Заднее крыло',damage_types:['dent'],action:'replace',sources:['NLP'],confirmed:false}));render()"
    )
    page.locator(".review-row").filter(has_text="Заднее крыло").get_by_role(
        "button", name="Добавить в смету"
    ).click()
    assert page.locator('[data-find-price="part"]').is_disabled()
    page.locator('[data-side="right"]').click()
    assert page.locator("#edit-part").input_value() == "Заднее правое крыло"
    assert (
        page.locator('[data-find-price="part"]').is_enabled()
        and page.locator('[data-find-price="labor"]').is_enabled()
    )
    page.locator('[data-find-price="part"]').click()
    page.locator("#position-editor .part-offer a").wait_for()
    assert page.evaluate("edit.row.partSide") == "right"
    page.locator('[data-side="left"]').click()
    assert page.locator("#edit-part").input_value() == "Заднее левое крыло"
    assert page.locator("#position-editor .part-offer a").count() == 0
    assert page.locator("#edit-part-cost").input_value() == ""
    page.locator("#cancel-editor").click()
    # Text confirmation quote only once, then discard unconfirmed review fixtures.
    page.locator(".review-row").filter(has_text="Front bumper missing").get_by_role(
        "button", name="Добавить в смету"
    ).click()
    assert page.locator("#position-editor .description-quote").count() == 1
    page.locator("#cancel-editor").click()
    while page.locator(".review-row [data-delete]").count():
        page.locator(".review-row [data-delete]").first.click()
    assert page.locator(".review-row").count() == 0
    page.locator('[data-tab="3"]').click()
    page.get_by_role("heading", name="Итоговый расчёт").wait_for()
    assert page.locator(".calc-main-photo").is_visible()
    assert page.locator(".calc-data").inner_text().find("Год выпуска") == -1
    page.locator('[data-calc-photo="1"]').click()
    assert page.locator(".calc-main-photo").get_attribute("src").endswith("test2.jpg")
    page.wait_for_function("!expenses.pending")
    assert (
        page.locator('[data-expense="market"]').inner_text().replace("\xa0", " ")
        == "10 000 BYN"
    )
    assert page.locator(".calc-results article").count() == 4
    assert (
        page.locator(".calc-results .amount").first.evaluate(
            "(el)=>getComputedStyle(el).fontSize"
        )
        == "44px"
    )
    assert (
        page.locator(".calc-final .amount").evaluate(
            "(el)=>getComputedStyle(el).fontSize"
        )
        == "56px"
    )
    assert page.evaluate("calculateCosts().value") is None
    assert "Мало объявлений" in page.locator(".calc-results").inner_text()
    for k, n in [("delivery", 100), ("customs", 0), ("util", 0), ("other", 0)]:
        page.locator(f'[data-expense="{k}"]').click()
        page.locator(".quick-expense").fill(str(n))
        page.locator(".quick-expense").press("Enter")
    assert page.evaluate("calculateCosts().value") == 9700
    assert page.evaluate("calculateCosts().other") == 100
    page.locator('[data-expense="market"]').click()
    page.locator(".quick-expense").fill("9000")
    page.locator(".quick-expense").press("Enter")
    assert page.evaluate("calculateCosts().value") == 8700
    page.locator('[data-expense-revert="market"]').click()
    assert page.evaluate("calculateCosts().value") == 9700
    page.locator('[data-tab="1"]').click()
    page.locator('[data-tab="3"]').click()
    assert page.evaluate("calculateCosts().value") == 9700
    page.locator('[data-expense="delivery"]').click()
    page.locator(".quick-expense").fill("25")
    page.locator(".expense-currency").select_option("GBP")
    page.locator(".quick-expense").press("Enter")
    assert (
        page.evaluate("calculateCosts().value") is None
        and "Нет курса валют" in page.locator(".calc-results").inner_text()
    )
    page.evaluate("expenses.rates.GBP={rate:4,date:'2026-12-09'};render()")
    assert page.evaluate("calculateCosts().value") == 9700
    page.evaluate("expenses=null;estimateReport=null;render()")
    page.wait_for_function('!expenses.pending && estimateState==="ready"')
    assert page.evaluate("calculateCosts().value") is None
    page.evaluate("expenses.rates.GBP={rate:4,date:'2026-12-09'};render()")
    assert page.evaluate("calculateCosts().value") == 9700
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if os.environ.get("SCREENSHOT_DIR"):
        page.screenshot(
            path=str(Path(os.environ["SCREENSHOT_DIR"]) / "calculation.png"),
            full_page=True,
        )
    page.evaluate("report.market.median_byn=null;expenses.auto.market=null;render()")
    assert page.evaluate("calculateCosts().value") is None
    assert "Нет данных об аналогах" in page.locator(".calc-results").inner_text()
    assert not errors, errors
    assert (
        "/repair/tariffs/auto" in requests and "/repair/parts/search" in requests
    ), requests
    print("Desktop browser smoke: PASS (mock HTTP responses)")
    browser.close()
