"""Integration test against a real Shiny server in headless Chromium.

Run only in the dashboard CI job; Python unit tests intentionally do not
require Playwright or R.
"""
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect

OUT = Path(os.environ.get("DASHBOARD_SCREENSHOTS", "dashboard-test-output"))
OUT.mkdir(parents=True, exist_ok=True)
clean = Path("data/clean")
port = 8765
url = f"http://127.0.0.1:{port}"


def read(name):
    with (clean / name).open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def main():
    pig = max((r for r in read("pig_prices.csv") if r["pigClass"] == "E"),
              key=lambda r: r["week_start"])
    expected = read("market_risk_scenarios.csv")
    base, adverse = expected[0], expected[3]
    log = (OUT / "shiny-server.log").open("w")
    server = subprocess.Popen(
        ["Rscript", "-e", f"shiny::runApp('.', host='127.0.0.1', port={port}, launch.browser=FALSE)"],
        stdout=log, stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(90):
            if server.poll() is not None:
                log.flush()
                detail = (OUT / "shiny-server.log").read_text(errors="replace")
                raise RuntimeError(f"Shiny server exited:\n{detail}")
            try:
                with urlopen(url, timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(1)
        else:
            raise TimeoutError("Shiny app did not start")
        with sync_playwright() as pw:
            chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
            kwargs = {"executable_path":chrome} if chrome else {}
            browser = pw.chromium.launch(headless=True,args=["--no-sandbox"],**kwargs)
            page = browser.new_page(viewport={"width":1440,"height":940},device_scale_factor=1,accept_downloads=True)
            errors = []
            console = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda msg: console.append({"type":msg.type,"text":msg.text}))
            def chart(selector, timeout=30000):
                try:
                    page.locator(selector).wait_for(state="visible",timeout=timeout)
                    page.wait_for_function(
                        """selector => {
                            const el = document.querySelector(selector);
                            return el && el._fullLayout && el._fullLayout.width > 0 &&
                                el._fullLayout.height > 0 && el._fullData?.length > 0 &&
                                el.querySelector('.main-svg')?.getBoundingClientRect().height > 0;
                        }""",arg=selector,timeout=timeout)
                except Exception:
                    page.screenshot(path=str(OUT/"failure.png"),full_page=True)
                    detail = page.evaluate("""() => [...document.querySelectorAll('.plotly')].map(e => ({
                        id:e.id, className:e.className, height:e.getBoundingClientRect().height,
                        width:e.getBoundingClientRect().width, display:getComputedStyle(e).display,
                        layout:e._fullLayout ? {width:e._fullLayout.width,height:e._fullLayout.height}:null,
                        traces:e._fullData?.length, markup:e.outerHTML.slice(0,600)
                    }))""")
                    (OUT/"browser-diagnostics.json").write_text(json.dumps({
                        "charts":detail,"errors":errors,"console":console
                    },indent=2))
                    print(json.dumps({"charts":detail,"errors":errors,"console":console[-20:]},indent=2))
                    raise
            page.goto(url, wait_until="domcontentloaded")
            expect(page.locator("#overview_metrics")).to_contain_text(f"€{float(pig['price_eur']):.2f}",timeout=45000)
            chart("#overview_signal",45000)
            chart("#overview_pig",45000)
            expect(page.locator("#overview_forecasts")).to_contain_text("Published range")
            page.screenshot(path=str(OUT/"01-overview-desktop.png"),full_page=True)

            def tab(label):
                page.get_by_role("tab",name=label,exact=True).click()

            tab("Price explorer")
            page.locator("#series").select_option("wheat")
            expect(page.locator("#explorer_summary")).to_contain_text("Feed wheat",timeout=20000)
            page.locator("#price_latest_year").click()
            chart("#explorer_plot")
            with page.expect_download() as dl:
                page.locator("#download_prices").click()
            with open(dl.value.path(),encoding="utf-8") as data_file:
                prices = list(csv.DictReader(data_file))
            assert prices and {r["unit"] for r in prices} == {"EUR/tonne"}, "Incorrect filtered CSV"
            page.screenshot(path=str(OUT/"02-price-explorer.png"),full_page=True)

            tab("Forecast & reliability")
            page.locator("#horizon").select_option("8")
            expect(page.locator("#forecast_details")).to_contain_text("8 week forecast",timeout=20000)
            expect(page.locator("#accuracy_table")).to_contain_text("AR(1) price changes",timeout=20000)
            expect(page.locator("#interval_table")).to_contain_text("Exploratory 90%",timeout=20000)
            page.locator("#period").select_option("last_156_weeks")
            expect(page.locator("#forecast_details")).to_contain_text("Latest 156 weeks")
            chart("#coverage_plot")
            chart("#forecast_plot")
            chart("#accuracy_plot")
            page.screenshot(path=str(OUT/"03-forecast-reliability.png"),full_page=True)

            tab("Risk lab")
            page.locator("#adverse").click()
            expect(page.locator("#risk_ratio")).to_contain_text(f"{float(adverse['signal_kg_grain_per_kg_pig']):.2f}",timeout=20000)
            expect(page.locator("#risk_change")).to_contain_text("-18.2%")
            chart("#risk_plot")
            page.screenshot(path=str(OUT/"04-risk-lab.png"),full_page=True)
            with page.expect_download() as dl:
                page.locator("#download_scenario").click()
            with open(dl.value.path(),encoding="utf-8") as data_file:
                scenario = next(csv.DictReader(data_file))
            assert float(scenario["pig_change_pct"]) == -10 and float(scenario["grain_change_pct"]) == 10
            page.locator("#reset_risk").click()
            expect(page.locator("#risk_ratio")).to_contain_text(f"{float(base['signal_kg_grain_per_kg_pig']):.2f}",timeout=20000)
            expect(page.locator("#risk_change")).to_contain_text("+0.0%")

            tab("Weather outlook")
            expect(page.locator("#weather_status")).to_contain_text("Retrieved",timeout=20000)
            expect(page.locator("#weather_table")).to_contain_text("Frost")
            page.locator("#weather_location").select_option("ghent")
            expect(page.locator("#weather_summary")).to_contain_text("12.0°C")
            chart("#weather_temperature")
            chart("#weather_rain")
            with page.expect_download() as dl:
                page.locator("#download_weather").click()
            with open(dl.value.path(),encoding="utf-8") as data_file:
                rows=list(csv.DictReader(data_file))
            assert rows and {r["location"] for r in rows}=={"ghent"}
            page.screenshot(path=str(OUT/"07-weather-SYNTHETIC-test.png"),full_page=True)

            tab("Data & downloads")
            expect(page.locator("#data_diag_status")).to_contain_text("Matched to Class E week",timeout=20000)
            page.locator("#reload_data").click()
            expect(page.locator("#reload_status")).to_contain_text("Reloaded local snapshot",timeout=20000)
            with page.expect_download() as dl:
                page.locator("#download_accuracy").click()
            with open(dl.value.path(),encoding="utf-8") as data_file:
                assert len(list(csv.DictReader(data_file))) == 48
            page.screenshot(path=str(OUT/"05-data-downloads.png"),full_page=True)

            tab("Overview")
            page.set_viewport_size({"width":390,"height":844})
            expect(page.locator("#overview_metrics")).to_be_visible(timeout=15000)
            page.wait_for_timeout(650)  # allow responsive Plotly layout to settle
            dimensions = page.evaluate("({viewport: innerWidth, actual: document.documentElement.scrollWidth})")
            assert dimensions["actual"] <= dimensions["viewport"] + 2, f"Mobile overflow: {dimensions}"
            page.screenshot(path=str(OUT/"06-overview-mobile.png"),full_page=True)
            assert not page.locator(".shiny-output-error:visible").count(), "Visible Shiny error"
            assert not errors, f"Browser JavaScript errors: {errors}"
            browser.close()
        (OUT/"browser-test.json").write_text(json.dumps({
            "status":"PASS","tested":["snapshot KPIs","price selection","date control and CSV",
              "horizon and evaluation window","accuracy and interval charts/tables",
              "scenario presets and CSV","reset","reload","diagnostic download","weather selection, charts and CSV (synthetic fixture)","mobile layout"],
            "latest_pig_week":pig["week_start"],"adverse_ratio":float(adverse["signal_kg_grain_per_kg_pig"])
        },indent=2))
        print("Shiny browser smoke test PASS: desktop, six navigation views, interactive controls, downloads, mobile.")
    except Exception:
        log.flush()
        print((OUT / "shiny-server.log").read_text(errors="replace"))
        raise
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()


if __name__ == "__main__":
    main()
