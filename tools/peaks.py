"""Compute small waveform previews directly from the actual listening copies."""
from array import array
import json
from pathlib import Path
import subprocess
import sys

demo = Path(__file__).resolve().parents[1] / 'examples' / 'gulyayu'
data = {}
for path in sorted((demo / 'audio').glob('*.mp3')):
    mono = array('h', subprocess.check_output(['ffmpeg', '-loglevel', 'error', '-i', path,
                 '-ar', '4000', '-ac', '1', '-f', 's16le', '-']))
    if sys.byteorder != 'little':
        mono.byteswap()
    if len(mono) != 720000:
        raise ValueError(f'Unexpected rehearsal length for {path.name}')
    peaks = [max(map(abs, mono[i:i+1000])) for i in range(0, len(mono), 1000)]
    top = sorted(peaks)[-8] or 1
    data[path.stem] = [min(100, round(100*(v/top)**0.78)) for v in peaks]
(demo/'peaks.json').write_text(json.dumps(data, separators=(',',':')) + '\n')

# Offline files cannot reliably feed a Web Audio analyser across file:// origins.
# Store 24 measured bands at 10 fps as pairs of four-bit LED heights.
import base64
import numpy as np

def spectrum(path):
    raw = subprocess.check_output(['ffmpeg', '-loglevel', 'error', '-i', path,
                                   '-ar', '24000', '-ac', '1', '-f', 'f32le', '-'])
    frames = np.frombuffer(raw, '<f4').reshape(-1, 2400)
    window = np.hanning(2400)
    bins = np.abs(np.fft.rfft(frames * window, axis=1)) / (window.sum() / 2)
    edges = np.rint(np.geomspace(4, 1150, 25)).astype(int)
    bands = np.stack([np.max(bins[:, a:b], axis=1) for a,b in zip(edges, edges[1:])], axis=1)
    levels = np.clip(np.round((20*np.log10(bands+1e-8)+66)/4),0,15).astype('uint8')
    packed = (levels[:,0::2] << 4) | levels[:,1::2]
    return base64.b64encode(packed.tobytes()).decode()

spectra = {p.stem:spectrum(p) for p in sorted((demo / 'audio').glob('*.mp3'))}
(demo/'spectra.json').write_text(json.dumps(spectra, separators=(',',':')) + '\n')
