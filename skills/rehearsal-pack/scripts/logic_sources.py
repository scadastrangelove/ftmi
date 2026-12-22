"""Read saved Logic metadata and optionally copy AIFF takes to analysis WAVs."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

# Reuse the MCP's saved-project reader without starting the bridge or Logic.
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'integrations' / 'logic-mcp'))
from project import metadata


def inventory(package, alternative, output):
    saved = metadata(str(package), alternative, assets=True)
    media = package / 'Media' / 'Audio Files'
    if not media.resolve().is_relative_to(package):
        raise ValueError('Media directory leaves the project.')
    paths = sorted(p for p in media.iterdir() if not p.is_symlink() and p.is_file() and not p.name.startswith('.'))
    report = {
        'saved': saved,
        'scope': 'Saved asset names can be incomplete. Verify region placement, selected takes and processing separately.',
        'media': [p.name for p in paths],
        'aiff': [],
    }
    takes = [p for p in paths if p.suffix.lower() in ('.aif', '.aiff', '.aifc')]
    if output:
        if output.is_relative_to(package):
            raise ValueError('Choose an output directory outside the project.')
        if takes and not shutil.which('ffmpeg'):
            raise ValueError('Install FFmpeg or omit --aiff-out to read metadata only.')
        output.mkdir(parents=True, exist_ok=False)
    for i, take in enumerate(takes, 1):
        entry = {'name': take.name}
        report['aiff'].append(entry)
        if output:
            target = output / f'take-{i:03}.wav'
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-n', '-f', 'aiff', '-i', str(take),
                            '-map', '0:a:0', '-map_metadata', '-1', '-ac', '1', '-ar', '16000',
                            '-c:a', 'pcm_s16le', str(target)], check=True)
            entry['preview'] = target.name
    if output:
        (output / 'sources.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    parser.add_argument('--alternative', type=int)
    parser.add_argument('--aiff-out', type=Path, help='Unused directory for mono previews and sources.json')
    args = parser.parse_args()
    try:
        result = inventory(args.package.resolve(), args.alternative, args.aiff_out and args.aiff_out.resolve())
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
