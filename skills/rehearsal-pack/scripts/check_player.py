"""Check an FTMI kit in a detached, muted, offline browser. No DAW required."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

from playwright.sync_api import sync_playwright


def verify(browser, page_path, folder, draft, width):
    context = browser.new_context(offline=True, viewport={'width': width, 'height': 850})
    errors = []
    try:
        page = context.new_page()
        page.set_default_timeout(30000)
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('request', lambda r: errors.append('network request') if r.url.startswith(('http:', 'https:')) else None)
        page.goto(page_path.as_uri(), timeout=60000)
        wait = page.wait_for_function
        wait('ready && !!document.querySelector("#score svg")')
        parts, sources, sections = draft['tracks'], draft['sources'], draft['sections']
        assert page.evaluate('score().bars.length') == draft['bars']
        assert page.evaluate('score().tracks.map(t=>t.name)') == [t['name'] for t in parts]
        assert page.evaluate('song.versions.map(v=>v.name)') == [s['name'] for s in sources]
        assert page.locator('#sections button').count() == len(sections)

        # Pick an audible written part, even in a drum-only kit.
        lead = next((i for i, t in enumerate(parts) if t['role'] == 'lead'), 0)
        page.locator('#parts button').nth(lead + 1).click()
        page.click('#solo')
        page.select_option('#speed', '0.75')
        page.click('#loop')
        page.click('#play')
        wait('playing && solo && looping && position>0 && api.playbackSpeed===.75')
        page.select_option('#backing', 'take1')
        wait('backing && playing && !audio.paused && audio.readyState>1')
        for skin in ('noir', 'paper', 'tracker', 'steel'):
            page.select_option('#skin', skin)
            wait('s=>document.documentElement.dataset.skin===s && playing && looping', arg=skin)
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), skin
        page.click('#play')
        wait('!playing')
        page.click('#loop')

        num, den = map(int, draft['meter'].split('/'))
        for i in sorted({0, len(sections)//2, len(sections)-1}):
            bar = sections[i]['bar'] - 1
            seconds = (draft['barSeconds'][bar] if 'barSeconds' in draft
                       else bar * num * 240 / den / draft['bpm'])
            page.locator('#sections button').nth(i).click()
            wait('''([index,t]) => current===index && !audio.seeking &&
                  Math.abs(audio.currentTime-t)<.04 && Math.abs(secondsAt(api.tickPosition)-t)<.04''',
                 arg=[i, seconds])

        page.keyboard.press('z')
        wait('!document.querySelector("#stage").hidden')
        page.keyboard.press('Escape')
        page.click('#practice')
        wait('audioMode')
        if len(sources) > 1:
            page.keyboard.press('2')
            wait('take===1 && audio.readyState>1')
        page.click('#notation')
        wait('!audioMode && backing && ready')
        page.keyboard.press('0')
        wait('!backing && solo')
        page.click('#files')
        expected = {'band.gp', 'band.mid'} | {f'part-{i+1}.mid' for i in range(len(parts))}
        links = page.locator('#modal a[download$=".gp"], #modal a[download$=".mid"]')
        assert page.locator('#modal a[download$=".wav"]').count() == len(sources)
        for link in links.all():
            name = link.get_attribute('download')
            assert name in expected, name
            expected.remove(name)
            with page.expect_download() as download:
                link.click()
            assert download.value.path().read_bytes() == (folder / name).read_bytes(), name
        assert not expected, expected
        assert page.is_hidden('#error') and not errors, errors
        print(f'{width}px OK · {len(parts)} parts · {len(sources)} recordings · {len(sections)} sections')
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kit', type=Path, help='Local folder produced by practice kit')
    parser.add_argument('--browser', choices=('chrome', 'chromium'), default='chrome')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run Python without -O to enable verification')
    draft = json.loads((args.kit / 'draft.json').read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory() as work, sync_playwright() as pw:
        page = Path(work) / 'moved.html'
        shutil.copyfile(args.kit / 'practice.html', page)
        browser = pw.chromium.launch(channel='chrome' if args.browser == 'chrome' else None,
                                     headless=True, args=['--mute-audio', '--disable-background-networking'])
        try:
            for width in (1280, 390):
                verify(browser, page, args.kit, draft, width)
        finally:
            browser.close()


if __name__ == '__main__':
    main()
