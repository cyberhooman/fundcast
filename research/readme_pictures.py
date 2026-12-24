"""The README's pictures, taken from the public page:  python research/readme_pictures.py [address]"""
import sys
from playwright.sync_api import sync_playwright
URL = sys.argv[1] if len(sys.argv) > 1 else "https://fundcast-667.vercel.app/"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome"); pg = b.new_page(viewport={"width": 1180, "height": 900}, device_scale_factor=1.6)

    def cut(name, box, top=None, bottom=None):
        """The part of the page from the top of one element to the bottom of another"""
        edge = lambda q, side: pg.evaluate("([q,s])=>document.querySelector(q).getBoundingClientRect()[s]+scrollY", [q, side])
        y0, y1 = edge(top or box, "top"), edge(bottom or box, "bottom")
        pg.screenshot(path=f"assets/{name}.png", full_page=True, clip={"x": 0, "y": max(0, y0 - 16), "width": 1180, "height": y1 - y0 + 32}); print(name, round(y1 - y0))

    plain = lambda: pg.add_style_tag(content="header{position:static!important}section{border:0!important}")
    pg.goto(URL); pg.wait_for_function("document.querySelector('#first').getAttribute('aria-busy')=='false'&&!document.querySelector('#run').disabled", timeout=60000)
    plain(); pg.wait_for_timeout(5000)  # the line draws itself first
    cut("forecast", "h1", bottom="#why")
    pg.click("#run"); pg.wait_for_function("document.querySelector('#verdict').textContent.length > 5", timeout=90000); pg.wait_for_timeout(2500)
    cut("check", "#check .w"); cut("record", "#record .w"); cut("paid", "#paid .w")
    pg.goto(URL + "rules.html"); pg.wait_for_function("document.querySelectorAll('#tbl tbody tr').length>9", timeout=60000); plain(); pg.wait_for_timeout(3000)
    cut("coins", "#all .w"); b.close()
