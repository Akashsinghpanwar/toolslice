"""Optional actual Chromium smoke of offline fixture budgets and share state."""
import json
import os
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = (ROOT / "docs/index.html").as_uri()


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.environ.get("TOOLSLICE_CHROMIUM_EXECUTABLE"),
            args=["--no-sandbox", "--disable-dev-shm-usage"])
        errors, external = [], []
        try:
            for width, height in ((1440, 900), (390, 844), (320, 700), (280, 700)):
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("request", lambda req: external.append(req.url)
                        if req.url.startswith(("http://","https://")) else None)
                page.goto(URL)
                data = json.loads(page.locator("#playground-data").text_content())["datasets"]
                for d in data:
                    page.select_option("#dataset", d["key"])
                    for unit in ("bytes", "tokens"):
                        page.select_option("#unit", unit)
                        exact = d["metrics"]["output_" + unit]
                        for action, value, passed in (("exact", exact, True), ("tight", exact-1, False),
                                                       ("manual", exact+1, True), ("invalid", 0, False)):
                            if action in ("exact", "tight"):
                                page.locator("#" + action).click()
                            else:
                                page.locator("#budget").fill(str(value))
                            status = page.locator("#status").inner_text()
                            assert ("PASS" in status) == passed, status
                            output = page.locator("#output").inner_text()
                            assert json.loads(output) == d["output"] if passed else output == "No JSON returned."
                            assert page.locator("#rows").inner_text() == f'{d["output_rows"]} / {d["source_rows"]}'
                            fragment = urlencode(dict(dataset=d["key"], unit=unit,
                                                      budget=value if value else "invalid"))
                            assert page.url.endswith("#" + fragment), page.url
                            layout = page.evaluate("""() => ({
                                client:document.documentElement.clientWidth,
                                scroll:document.documentElement.scrollWidth,
                                overflowing:[...document.querySelectorAll("main *")]
                                  .filter(e => e.getBoundingClientRect().right >
                                               document.documentElement.clientWidth+1)
                                  .slice(0,8).map(e=>[e.tagName,e.id,e.className])
                            })""")
                            assert layout["scroll"] <= layout["client"], (width,d["key"],unit,action,layout)
                # Reload invalid and valid saved states independently.
                page.reload()
                assert page.locator("#budget").input_value() == ""
                assert page.locator("#output").inner_text() == "No JSON returned."
                page.locator("#tight").click()
                saved = page.url
                page.reload()
                assert page.url == saved
                assert page.locator("#dataset").input_value() == "usgs"
                assert page.locator("#unit").input_value() == "tokens"
                assert page.locator("#budget").input_value() == "1988"
                assert "REFUSED" in page.locator("#status").inner_text()
                page.evaluate("location.hash='dataset=bad&unit=bad&budget=untrusted'")
                page.wait_for_function("document.querySelector('#dataset').value === 'issues'")
                assert page.locator("#output").inner_text() == "No JSON returned."
                assert page.locator("#unit").input_value() == "bytes"
                page.locator("#exact").click()
                if os.environ.get("TOOLSLICE_SCREENSHOT_DIR"):
                    page.screenshot(path=str(Path(os.environ["TOOLSLICE_SCREENSHOT_DIR"])/f"toolslice-{width}.png"),
                                    full_page=True)
                page.close()
            assert not errors, errors
            assert not external, external
        finally:
            browser.close()
    print("Chromium: 64 budget states, 4 viewport widths, exact/refused/invalid limits, reload and zero network requests.")


if __name__ == "__main__":
    main()
