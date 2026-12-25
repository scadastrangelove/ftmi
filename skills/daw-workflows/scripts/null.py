"""Compare two untrimmed integer PCM prints at the original sample positions."""

import argparse
import json
import math
import wave

import numpy as np


def samples(raw, width):
    if width == 3:
        octets = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
        values = octets[:, 0] | (octets[:, 1] << 8) | (octets[:, 2] << 16)
        values = (values ^ 0x800000) - 0x800000
    else:
        values = np.frombuffer(raw, '<i' + str(width))
    return values.astype(np.float64) / (1 << (width * 8 - 1))


def compare(a, b):
    channels, width, rate, frames = a.getparams()[:4]
    if a.getparams()[:4] != b.getparams()[:4]:
        raise ValueError('Channel count, sample width, rate and frame count must match.')
    if not frames or width not in (2, 3, 4) or channels not in (1, 2):
        raise ValueError('Use nonempty mono or stereo 16/24/32-bit integer PCM WAVs.')
    first = None
    different = 0
    peak = power = 0.0
    signal = [False, False]
    for pos in range(0, frames, 65536):
        count = min(65536, frames - pos)
        pair = [source.readframes(count) for source in (a, b)]
        if any(len(part) != count * channels * width for part in pair):
            raise ValueError('Truncated WAV data.')
        for index, part in enumerate(pair):
            signal[index] |= part.count(0) != len(part)
        if pair[0] == pair[1]:
            continue
        delta = samples(pair[0], width) - samples(pair[1], width)
        if first is None:
            first = pos + int(np.argmax(delta != 0)) // channels
        different += int(np.count_nonzero(delta))
        peak = max(peak, float(np.max(np.abs(delta))))
        power += float(np.sum(delta * delta))
    if not all(signal):
        raise ValueError('A silent print cannot establish a working signal path.')
    return dict(identical=different == 0, rateHz=rate, channels=channels, frames=frames,
                bits=width * 8, differentSamples=different, firstDifferentFrame=first,
                residualPeakDBFS=20 * math.log10(peak) if peak else None,
                residualRmsDBFS=10 * math.log10(power / (frames * channels)) if power else None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('a')
    parser.add_argument('b')
    args = parser.parse_args()
    try:
        with wave.open(args.a, 'rb') as left, wave.open(args.b, 'rb') as right:
            print(json.dumps(compare(left, right), indent=2))
    except (OSError, EOFError, ValueError, wave.Error) as exc:
        parser.error(str(exc) or 'Invalid WAV.')
