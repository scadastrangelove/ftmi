"""Rebuild the local, 180-second Gulyayu listening edits. Requires FluidSynth and FFmpeg."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / 'examples' / 'gulyayu'
BANK = ROOT / 'node_modules/@coderline/alphatab/dist/soundfont/sonivox.sf2'


def run(*args):
    return subprocess.run([str(x) for x in args], capture_output=True, check=True).stderr.decode()


def encode(src, out, bitrate):
    stats = run('ffmpeg', '-hide_banner', '-i', src, '-t', '180', '-af',
                'ebur128=peak=true', '-f', 'null', '-')
    value = float(re.findall(r'I:\s*(-?[\d.]+) LUFS', stats)[-1])
    adjustment = -17 - value
    fx = (f'volume={adjustment:.3f}dB,alimiter=limit=0.93:level=false:latency=true,'
          'apad=whole_dur=180,atrim=end=180,afade=t=out:st=179.85:d=0.15')
    run('ffmpeg', '-loglevel', 'error', '-i', src, '-af', fx, '-ar', 44100,
        '-map_metadata', '-1', '-map_chapters', '-1', '-b:a', bitrate, '-y', out)
    print(out.name, round(value, 1), 'LUFS before matching', flush=True)


def edit_stem(src, part, tmp):
    # The original Logic edit removes two 12-second spans at different bass cuts.
    split = 144 if part == 'bass' else 138
    cuts = [(0, 21, 0), (21, split, 12), (split, 180, 24)]
    filters = ['[0:a]asplit=3[a][b][c]']
    for label, (start, stop, delta) in zip('abc', cuts):
        i, j = [(v + delta) * 48000 + 7773 for v in (start, stop)]
        filters.append(f'[{label}]atrim=start_sample={i}:end_sample={j},asetpts=PTS-STARTPTS[{label}1]')
    filters.append('[a1][b1][c1]concat=n=3:v=0:a=1')
    if part == 'drums':
        filters[-1] += r",volume=0:enable='between(t,35.625,35.8125)'"
    path = tmp / f'{part}.wav'
    run('ffmpeg', '-loglevel', 'error', '-i', src, '-filter_complex', ';'.join(filters),
        '-c:a', 'pcm_f32le', path)
    return path


def render(folder, tmp, originals):
    folder.mkdir(parents=True, exist_ok=True)
    jobs = []
    for edition in ('original', 'heavy', 'haze', 'progressive'):
        for midi in sorted((DEMO / 'midi' / edition).glob('*.mid')):
            jobs.append((edition + '-' + midi.stem, midi))

    def synth(job):
        name, midi = job
        wave = tmp / (name + '.wav')
        run('fluidsynth', '-ni', '-q', '-r', 44100, '-g', .475, '-R', 1, '-F', wave, BANK, midi)
        encode(wave, folder / (name + '.mp3'), '144k' if name.endswith('-band') else '96k')

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(synth, jobs))
    if originals:
        stems = []
        for part, file in [('drums', '2 Drums.wav'), ('bass', '3 Bass.wav'), ('guitar', '4 Guitar.wav')]:
            cut = edit_stem(originals / 'suno' / file, part, tmp)
            stems.extend(['-i', cut])
            encode(cut, folder / f'suno-{part}.mp3', '112k')
        mix = tmp / 'suno.wav'
        run('ffmpeg', '-loglevel', 'error', *stems, '-filter_complex',
            "amix=inputs=3:weights='0.97 0.57 1'", '-c:a', 'pcm_f32le', mix)
        encode(mix, folder / 'suno-band.mp3', '160k')
        encode(originals / 'artist-mix.wav', folder / 'artist-band.mp3', '224k')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--originals', type=Path, help='Private source folder with artist-mix.wav and suno/')
    parser.add_argument('--out', type=Path, required=True, help='New destination for listening copies')
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose an unused output folder')
    with TemporaryDirectory() as working:
        render(args.out, Path(working), args.originals)
