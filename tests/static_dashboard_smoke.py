"""Test actual exported Shinylive site at a repository-style non-root path."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from functools import partial
import shutil
import sys
import threading
import time
from playwright.sync_api import sync_playwright, expect

site=Path(sys.argv[1]).resolve()
output=Path("site-test-output")
output.mkdir(exist_ok=True)
server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(site.parent)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f"http://127.0.0.1:{server.server_port}/{site.name}/"
try:
    with sync_playwright() as pw:
        chrome=shutil.which("google-chrome") or shutil.which("chromium")
        browser=pw.chromium.launch(headless=True,args=["--no-sandbox"],**({"executable_path":chrome} if chrome else {}))
        page=browser.new_page(viewport={"width":1440,"height":940}, accept_downloads=True)
        console=[]
        page.on("console",lambda msg:console.append({"type":msg.type,"text":msg.text}))
        page.on("pageerror",lambda e:console.append({"type":"pageerror","text":str(e)}))
        try:
            page.goto(url,wait_until="domcontentloaded",timeout=60000)
            # Shinylive versions vary in whether the running app uses an iframe.
            deadline=time.monotonic()+240
            frame=None
            while time.monotonic()<deadline:
                for f in page.frames:
                    try:
                        if f.locator("#overview_metrics .metric-value").count()>=4 and f.locator("#overview_metrics").is_visible():
                            frame=f
                            break
                    except Exception:
                        pass
                if frame: break
                page.wait_for_timeout(1000)
            assert frame is not None, "Exported webR Shiny app never rendered market metrics"
            expect(frame.locator("#overview_metrics")).to_contain_text("€")
            frame.get_by_role("tab",name="Risk lab",exact=True).click()
            frame.locator("#adverse").click()
            expect(frame.locator("#risk_change")).to_contain_text("-18.2%",timeout=30000)
            frame.get_by_role("tab",name="Weather outlook",exact=True).click()
            expect(frame.locator("#weather_status")).to_contain_text("Retrieved",timeout=30000)
            frame.locator("#weather_location").select_option("ghent")
            expect(frame.locator("#weather_summary")).to_contain_text("12.0°C",timeout=30000)
            page.screenshot(path=str(output/"shinylive-SYNTHETIC-test.png"),full_page=True)
            print("Exported Shinylive market and weather interaction test PASS")
        finally:
            (output/"console.json").write_text(json.dumps(console[-100:],indent=2))
            if not (output/"shinylive-SYNTHETIC-test.png").exists():
                page.screenshot(path=str(output/"failure.png"),full_page=True)
            browser.close()
finally:
    server.shutdown()
