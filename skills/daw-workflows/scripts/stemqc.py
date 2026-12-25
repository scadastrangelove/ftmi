"""Optional pre-mix checks on the same decoded sources as the FTMI audit."""
from itertools import combinations
from math import gcd

import numpy as np
from scipy import fft, signal

from audit import EPS, clock, db, level
from review import SR, features, form

# The first band has six bins at 10 Hz resolution.
EDGES = (30, 90, 300, 2000, 6000, 11000)


def alignment(report):
    """Use audit checkpoints. Never slide a part into place to improve a score."""
    ref = report.get('reference')
    if not ref:
        return 'no-reference'
    c = ref['comparison']
    if 'error' in c:
        return 'silent'
    if any(t['rate'] != report['sampleRate'] for t in [ref, *report['tracks']]):
        return 'resampled'
    if any(t['frames'] != ref['frames'] for t in report['tracks']):
        return 'length-mismatch'
    if c['exactPCM']:
        return 'identical'
    offsets = [p['samples'] for p in c['lags']]
    if None in offsets:
        return 'uncertain'
    if any(p['similarity'] < 0 for p in c['lags']):
        return 'check-polarity'
    if len(set(offsets)) > 1:
        return 'varying-offset'
    return 'constant-offset' if offsets[0] else 'aligned'


def correlation(a, b):
    a, b = a - a.mean(), b - b.mean()
    scale = np.linalg.norm(a) * np.linalg.norm(b)
    return None if scale < EPS else round(float(a @ b / scale), 4)


def screen(rows, audio, rate, add, aligned=False):
    """Stereo inner products over cross spectra, followed by separate envelope checks."""
    ids = [r['id'] for r in rows]
    pairs = list(combinations(range(len(ids)), 2))
    names = [f'{a}–{b}' for a, b in zip(EDGES, EDGES[1:])]
    matrix = [dict(ids=[ids[i], ids[j]], bands=[dict(active=0, shared=0, opposed=0)
                  for _ in names]) for i, j in pairs]
    size = rate // 10
    taper = np.hanning(size).astype('f')
    scale = 1 / (size * (taper @ taper))  # two-sided factor cancels the stereo mean
    floor = np.array([max(-60, r['rmsDBFS'] - 28) for r in rows])
    # Decode once. Pad unequal ends only for storage and reject incomplete pairs below.
    for start in range(0, len(audio['SUM']), 2 * rate):
        count = min(20, (len(audio['SUM']) - start) // size)
        if count < 10:
            break
        end = start + count * size
        buf = np.zeros((len(ids), count * size, 2), 'f')
        for k, key in enumerate(ids):
            src = audio[key][start:end]
            buf[k, :len(src)] = src
        z = fft.rfft(buf.reshape(len(ids), count, size, 2).transpose(0, 1, 3, 2) * taper)
        for band, (lo, hi) in enumerate(zip(EDGES, EDGES[1:])):
            # Treat real and imaginary parts as separate coordinates. Retain L/R polarity.
            w = np.ascontiguousarray(z[..., lo//10:hi//10]).view('f').reshape(len(ids), count, -1)
            energy = np.einsum('itk,itk->it', w, w, dtype='d') * scale
            power = energy.mean(axis=1)
            valid = db(power) > floor
            cross = np.einsum('itk,jtk->ij', w, w, dtype='d') * (scale/count)
            for cell, (i, j) in zip(matrix, pairs):
                if not (valid[i] and valid[j]) or min(rows[i]['frames'], rows[j]['frames']) < end:
                    continue
                q = cell['bands'][band]
                r = float(np.clip(cross[i, j] / np.sqrt(power[i]*power[j]), -1, 1))
                delta = level(max(0, 1 + 2 * cross[i, j] / (power[i] + power[j])))
                q['active'] += 1
                q['shared'] += int(r >= .8)
                q['opposed'] += int(delta <= -4)
                if r > q.get('peak', {}).get('r', -2):
                    q['peak'] = dict(at=start/rate, r=round(r, 4), envelope=correlation(
                        np.sqrt(energy[i]), np.sqrt(energy[j])), levels=[level(power[i]), level(power[j])])
                if delta < q.get('worst', {}).get('sumDB', 10):
                    q['worst'] = dict(at=start/rate, r=round(r, 4), sumDB=delta)
    # Keep one cue per pair and check type, bounded for large sessions.
    for kind in ['shared', 'opposed']:
        choices = []
        for cell in matrix:
            idx, q = max(enumerate(cell['bands']), key=lambda pair: pair[1][kind])
            if q[kind] >= 2:
                choices.append((q[kind], cell, idx, q))
        for hits, cell, idx, q in sorted(choices, key=lambda x: -x[0])[:5]:
            p = q['peak' if kind == 'shared' else 'worst']
            evidence = f"{names[idx]} Hz · {hits}/{q['active']} active windows · r {p['r']:+.3f}"
            if kind == 'shared':
                label = 'Shared band'
                advice = 'Compare each solo, the pair and each mute. Check for the same attack or tail. Keep intentional doubles.'
            else:
                label = 'Pair cancellation'
                evidence += f" · {p['sumDB']:.1f} dB vs combined band powers"
                advice = 'Check whether muting one layer restores missing weight on several hits. Check routing before moving a track.'
            end = min(len(audio['SUM'])/rate, p['at']+2)
            cue = add(label, cell['ids'], p['at'], end, 84, evidence, advice)
            if aligned:
                mute_test(cue, audio, rate, EDGES[idx:idx+2])
    return dict(bandsHz=names, pairs=matrix)


def downsample(x, rate):
    g = gcd(rate, SR)
    return signal.resample_poly(x.astype('f'), SR//g, rate//g, axis=0)


def descriptor(x, rate):
    x = downsample(x, rate)
    energy = np.mean(x*x, dtype='d')
    if energy < 1e-7:
        return None
    n = SR // 10
    frames = x[:len(x)//n*n].reshape(-1, n, x.shape[1])
    spec = np.mean(abs(fft.rfft(frames * np.hanning(n)[:, None], axis=1))**2, axis=(0, 2))
    spec[:3] = 0
    mass = spec.sum()
    if mass < EPS:
        return None
    active = np.mean(frames**2, axis=(1, 2))
    return dict(activeFraction=round(float(np.mean(active > max(1e-7, active.max()/1000))), 3),
                rmsDB=level(energy), crestDB=level(float(abs(x).max())**2/energy),
                centroidHz=round(float(np.arange(len(spec)) @ spec * 10 / mass)),
                rolloffHz=int(np.searchsorted(np.cumsum(spec), .85*mass))*10,
                highShareDB=level(spec[600:].sum()/mass),
                monoDB=level(np.mean(x.mean(axis=1)**2)/energy))


def returns(rows, audio, rate, add):
    # Reuse the print review's best eight-second match on the sum. Require support
    # on each stem separately before drawing a within-instrument comparison.
    found = []
    mix = audio['SUM']
    if len(mix) >= 16*rate:
        form(downsample(mix, rate), lambda kind,t,u,m,tip: found.append((t,m)) if kind == 'return' else None)
    if not found:
        return dict(state='no-matched-return')
    later, evidence = found[0]
    first = evidence['first_s']
    result = dict(state='candidate', first=first, later=later, seconds=8,
                  similarity=evidence['envelope_r'], tracks=[])
    for row in rows:
        key = row['id']
        a, b = [audio[key][i:i+8*rate] for i in [round(t*rate) for t in [first, later]]]
        item = dict(id=key, state='incomplete')
        result['tracks'].append(item)
        if min(len(a), len(b)) < 8 * rate:
            continue
        item.update(first=descriptor(a, rate), later=descriptor(b, rate))
        if not (item['first'] and item['later']):
            item.update(state='quiet')
            continue
        if min(item[k]['activeFraction'] for k in ('first','later')) < .25:
            item.update(state='sparse')
            continue
        def contour(x):
            p = db(features(downsample(x, rate)))
            v = np.maximum(p, p.max()-45)
            return (v-v.mean(axis=0)).ravel()
        similarity = correlation(contour(a), contour(b))
        item.update(similarity=similarity, state='different')
        if similarity is None or similarity < .65:
            continue
        item.update(state='compare', delta={k:round(item['later'][k]-v, 2) for k,v in item['first'].items()})
    matched = [r for r in result['tracks'] if r['state']=='compare']
    if matched:
        def rank(r):
            high = max(r[k]['highShareDB'] for k in ('first', 'later'))
            return abs(r['delta']['crestDB']) + (abs(r['delta']['highShareDB']) if high > -30 else 0)
        top = max(matched, key=rank)
        delta = top['delta']
        for at, other in [(first, later), (later, first)]:
            add('Matched return', [top['id']], at, at+8, 80,
                f"Compare with {clock(other)} · later minus earlier · crest {delta['crestDB']:+.1f} dB"
                f" · 6–12 kHz share {delta['highShareDB']:+.1f} dB · RMS {delta['rmsDB']:+.1f} dB",
                "Switch between the two eight-second passages. Check accents, instrumentation and level before calling this deterioration.")
    else:
        result['state'] = 'no-matched-stem'
    return result


def mute_test(event, audio, rate, band):
    """Stay on the original gain scale. A closer sum still needs a listening check."""
    i, j = [round(event[k]*rate) for k in ('start', 'end')]
    residual = audio['REF'][i:j] - audio['SUM'][i:j]
    before = np.mean(residual**2)
    if before < EPS:
        return
    change = {}
    sos = signal.butter(4, band, btype='bandpass', fs=rate, output='sos')
    start, stop = max(0, i-rate), j+rate
    def filtered(key):
        x = signal.sosfiltfilt(sos, audio[key][start:stop], axis=0)
        return x[i-start:j-start]
    original, mix = filtered('REF'), filtered('SUM')
    residual_band = original - mix
    power = np.mean(residual_band**2)
    test = dict(bandHz=band, originalDBFS=level(np.mean(original**2)),
                sumDBFS=level(np.mean(mix**2)), muted={})
    for key in event['ids']:
        change[key] = level(np.mean((residual + audio[key][i:j])**2)/before)
        part = filtered(key)
        test['muted'][key] = dict(sumDBFS=level(np.mean((mix-part)**2)),
            errorChangeDB=level(np.mean((residual_band+part)**2)/power) if power > EPS else None)
    event['bandTest'] = test
    event['muteDeltaDB'] = change
    event['evidence'] += f" · band RMS in dBFS, original {test['originalDBFS']:.1f}, sum {test['sumDBFS']:.1f}, muting each in order " + ' / '.join(
        f"{v['sumDBFS']:.1f}" for v in test['muted'].values())
    event['evidence'] += ' · full-band residual change on mute ' + ' / '.join(
        f'{v:+.1f} dB' for v in change.values())


def inspect(report, audio, add):
    rows, rate = report['tracks'], report['sampleRate']
    for row in rows:
        row['dc'] = np.mean(audio[row['id']], axis=0, dtype='d').round(8).tolist()
    state = alignment(report)
    qc = dict(alignment=state, **screen(rows, audio, rate, add, state=='aligned'))
    qc['return'] = returns(rows, audio, rate, add)
    return qc
