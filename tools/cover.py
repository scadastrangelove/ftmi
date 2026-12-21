"""Render the README loop and its still poster with the film compositor."""
import argparse
import base64
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright
from walkthrough import ROOT, FPS, logo_data, soundtrack


def render(folder):
    folder.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory() as work, sync_playwright() as pw:
        _, bands = soundtrack(Path(work))
        browser = pw.chromium.launch(channel='chrome', headless=True)
        page = browser.new_page(offline=True)
        page.add_script_tag(path=str(ROOT/'tools/film.js'))
        page.evaluate('data=>film.init(data)', dict(shots=[], logo=logo_data(), fps=FPS,
                                                   bands=bands[36*FPS:42*FPS]))
        for i in range(6*FPS):
            url = page.evaluate('i=>film.cover(i)', i)
            frame = base64.b64decode(url.split(',', 1)[1])
            (Path(work)/f'{i:03}.png').write_bytes(frame)
            if not i:
                (folder/'cover.png').write_bytes(frame)
        browser.close()
        subprocess.run(['ffmpeg', '-v', 'error', '-framerate', str(FPS),
                        '-i', str(Path(work)/'%03d.png'), '-filter_complex',
                        'split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=none:diff_mode=rectangle',
                        '-loop', '0', str(folder/'cover.gif')], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    render(parser.parse_args().destination)
