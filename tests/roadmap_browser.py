"""Offline roadmap acceptance checks. Use Python Playwright and installed Chrome."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
catalog = json.loads((root / 'roadmap.json').read_text())
errors = []


def check(browser, width):
    context = browser.new_context(offline=True, viewport={'width': width, 'height': 820})
    page = context.new_page()
    page.set_default_timeout(4000)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: errors.append(r.url) if r.url.startswith(('http:', 'https:')) else None)
    # Avoid writing to the system clipboard during a test.
    page.add_init_script('Object.defineProperty(navigator,"clipboard",{value:{writeText:async t=>window.copied=t}})')
    url = (root / 'roadmap.html').as_uri()
    page.goto(url)
    assert page.locator('.result').count() == len(catalog['workflows'])
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.click('#about')
    assert page.locator('#guide').is_visible()
    page.keyboard.press('Escape')
    page.fill('#query','mix prep')
    page.click('.result[data-id="prepare"]')
    page.click('#copy')
    assert 'prepare' in page.evaluate('window.copied')
    assert page.locator('#detail h2').inner_text() == 'Prepare a multitrack for mixing'
    page.click('.connection[data-id="route"]')
    assert page.url.endswith('#route')
    assert page.locator('.related [data-id="prepare"]').count() == 1
    page.click('.back')
    assert page.url.endswith('#prepare')
    if width < 881:
        page.click('.back')
    assert page.input_value('#query') == 'mix prep'
    page.click('#reset')
    page.click('#priority')
    page.select_option('#category','Logic Pro')
    page.select_option('#status','tested')
    assert page.locator('.result[data-id="remote-fx"]').count()
    page.click('[data-kind="skills"]')
    assert page.locator('.result[data-id="remote-write"]').count()
    page.click('#reset')
    page.click('#example')
    assert page.locator('.result[data-id="score-player"]').count()
    page.fill('#query','ZZZZ-no-such-task')
    assert page.locator('#clear').is_visible()
    page.click('#clear')
    page.select_option('#sort','name')
    assert page.locator('.result').count() == len(catalog['skills'])
    page.goto(url+'#bus-processing')
    page.wait_for_selector('#detail .connection[data-id="null"]')
    assert page.locator('#detail h2').inner_text() == 'Process channels and buses'
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.reload()
    assert page.locator('#detail h2').inner_text() == 'Process channels and buses'
    page.click('.connection[data-id="compare"]')
    page.go_back()
    assert page.locator('#detail h2').inner_text() == 'Process channels and buses'
    context.close()
    print('Roadmap OK',width)


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome',headless=True,args=['--mute-audio'])
        try:
            for w in [1280,390,320]:
                check(browser,w)
            assert not errors,errors
        finally:
            browser.close()
