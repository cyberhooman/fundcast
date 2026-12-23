"""The README's pictures, taken from the public page:  python research/readme_pictures.py [address]"""
import sys
from playwright.sync_api import sync_playwright
URL = sys.argv[1] if len(sys.argv) > 1 else "https://fundcast-667.vercel.app/"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome"); pg = b.new_page(viewport={"width": 1180, "height": 900}, device_scale_factor=1.6)
    pg.goto(URL); pg.wait_for_function("document.querySelector('#panel').getAttribute('aria-busy') !== 'true' && !document.querySelector('#run').disabled", timeout=60000); pg.wait_for_timeout(1500)
    pg.click("#run"); pg.wait_for_function("document.querySelector('#verdict').textContent.length > 5", timeout=90000)
    pg.add_style_tag(content="header{position:static!important}section{border:0!important}")
    def cut(name, top, bottom, pad=24):
        y0 = pg.evaluate("s => document.querySelector(s).getBoundingClientRect().top + scrollY", top); y1 = pg.evaluate("s => document.querySelector(s).getBoundingClientRect().bottom + scrollY", bottom)
        x = pg.evaluate("document.querySelector('#panel').getBoundingClientRect().left"); w = pg.evaluate("document.querySelector('#panel').getBoundingClientRect().width")
        pg.screenshot(path=f"assets/{name}.png", full_page=True, clip={"x": x - pad, "y": y0 - pad, "width": w + 2 * pad, "height": y1 - y0 + pad + 8}); print(name, round(y1 - y0))
    cut("forecast", ".hero h1", "#panel"); cut("coins", "#all h2", "#tbl"); cut("record", "#record h2", "#daily"); cut("paid", "#paid h2", "#miners"); cut("check", "#check h2", "#runtbl"); b.close()
