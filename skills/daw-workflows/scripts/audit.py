"""Read-only, common-origin audio audit. Run via npm run --silent daw -- audit --help."""
import argparse
import csv
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import wave

try:
    import numpy as np
    from scipy import fft, signal
except ImportError:
    raise SystemExit("Install numpy and scipy for this Python interpreter to run the audio audit.")

EXT = {".wav", ".aiff", ".aif", ".mp3", ".flac"}
EPS = 1.e-24


def db(power):
    return 10 * np.log10(np.maximum(power, EPS))


def level(x):
    return round(float(db(x)), 2)


def clock(t):
    m, ms = divmod(round(t * 1000), 60000)
    return f"{m:02}:{ms/1000:06.3f}"


def runs(mask):
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)


def blocks(x, n):
    return x[:len(x)//n*n].reshape(-1, n, *x.shape[1:])


def select(values, eligible, count=2, distance=35):
    """Temporally separated extremes in windows of 100 ms."""
    keep = []
    for i in np.argsort(np.where(eligible, values, -np.inf))[::-1]:
        if not eligible[i]:
            break
        if all(abs(i-j) >= distance for j in keep):
            keep.append(int(i))
            if len(keep) == count:
                break
    return keep


def read_source(path, folder, tag, rate=None):
    info = subprocess.check_output(["ffprobe", "-v", "error", "-protocol_whitelist", "file",
                                    "-select_streams", "a:0", "-show_entries", "stream=channels,sample_rate",
                                    "-of", "json", str(path)])
    stream = json.loads(info)["streams"]
    if not stream or stream[0].get("channels") not in (1, 2):
        raise ValueError(f"{path.name} needs a mono or stereo audio stream")
    ch = stream[0]["channels"]
    original = int(stream[0]["sample_rate"])
    rate = rate or original
    if rate < 22050 or rate % 10:
        raise ValueError("Use a standard session sample rate of 22.05 kHz or higher")
    raw = folder / tag
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-protocol_whitelist", "file",
                    "-i", str(path), "-map", "0:a:0", "-ar", str(rate), "-f", "f32le", "-n", str(raw)], check=True)
    data = np.memmap(raw, mode="r", dtype="<f4").reshape(-1, ch)
    if len(data) < rate//10 or not np.isfinite(data).all():
        raise ValueError(f"{path.name} has less than 100 ms or invalid samples")
    return dict(id=tag, file=path.name, name=path.stem, rate=original, channels=ch,
                frames=len(data), duration=len(data)/rate), data, rate


def spectrum(x, rate):
    """Stereo power preserves hard-panned signals and out-of-phase content."""
    n = rate//10
    windows = blocks(x, n)
    result = []
    win = np.hanning(n).astype('f')
    freq = fft.rfftfreq(n, 1/rate)
    for k in range(0, len(windows), 96):
        z = fft.rfft(windows[k:k+96] * win[:, None], axis=1)
        p = np.mean(np.abs(z)**2, axis=2)
        p *= 2/(n*(win@win))
        total = p.sum(axis=1) + EPS
        high = p[:, (freq >= 5000) & (freq <= 10000)].sum(axis=1)
        strongest = 1 + np.argmax(p[:, 1:-1], axis=1)
        idx = np.arange(len(p))
        tone = sum(p[idx, strongest+j] for j in (-1, 0, 1))
        result.append(np.stack([db(total), db(high), freq[strongest], tone/total], axis=1))
    return np.concatenate(result).T


def transient(x, rate):
    # A two-sided jump through a single sample with unusually quiet neighbors.
    best = None
    for start in range(0, len(x)-2, rate*10):
        y = x[start:start+rate*10+2]
        d = np.diff(y, axis=0)
        edges = np.minimum(abs(d[:-1]), abs(d[1:]))
        hits = np.where((d[:-1]*d[1:] < 0) & (edges > .025))
        if not len(hits[0]):
            continue
        scores = edges[hits]
        for j in np.argsort(scores)[-80:]:
            i, ch = hits[0][j], hits[1][j]
            if i < 50 or i+52 >= len(d):
                continue
            floor = max(.001, float(np.max(np.abs(d[i-50:i, ch]))), float(np.max(np.abs(d[i+2:i+52, ch]))))
            ratio = float(scores[j])/floor
            if ratio > 7 and (best is None or ratio > best[0]):
                best = (ratio, int(start+i+1))
    return best


def analyse(row, x, rate, add):
    key = row["id"]
    n = rate//10
    peak = int(np.argmax(np.abs(x))) // x.shape[1]
    absolute = float(np.max(np.abs(x[peak])))
    power = np.mean(np.square(blocks(x, n)), axis=(1, 2))
    active = np.where(db(power) > max(-65, float(db(power.max()))-42))[0]
    row.update(peakDBFS=level(absolute**2), peakAt=peak/rate, rmsDBFS=level(np.mean(x*x, dtype='d')),
               active=[float(active[0]/10), float((active[-1]+1)/10)] if len(active) else None)
    if absolute < 1.e-6:
        add("Silence", [key], 0, len(x)/rate, 88, "No signal above −120 dBFS", "Check the export and the mute state.")
        return
    rail = np.max(abs(x), axis=1) >= 1-1/32768
    row["railFrames"] = int(rail.sum())
    if rail.any():
        ranges = runs(rail)
        i,j = max(ranges, key=lambda p:p[1]-p[0])
        if absolute > 1:
            i,j = peak,peak+1
        add("Full scale", [key], i/rate, j/rate, 98,
            f"{row['peakDBFS']:+.2f} dBFS sample peak · {row['railFrames']} near-full-scale frames · {j-i} here",
            "Check the original for flat tops or breakup. A full-scale sample alone does not establish clipping.")
    for i,j in runs(np.all(x == 0, axis=1)):
        if rate*.004 <= j-i <= rate*.3 and i > n and j < len(x)-n:
            if min(abs(x[i-1]).max(), abs(x[j]).max()) > .006:
                add("Zero gap", [key], i/rate, j/rate, 96, f"{1000*(j-i)/rate:.1f} ms of digital zero between abrupt edges",
                    "Listen for a dropout. Check the edit on every linked microphone.")
                break
    hit = transient(x, rate)
    if hit:
        ratio, i = hit
        add("Impulse", [key], i/rate, (i+1)/rate, 90, f"Isolated sample jump · {ratio:.1f}× neighboring steps",
            "Check for a click in context. A stick or pick attack can be intentional.")
    if x.shape[1] == 2:
        mid = blocks(x.mean(axis=1), n)
        fold = db(np.mean(mid**2, axis=1))-db(power)
        row["monoDB"] = level(np.sum(mid**2,dtype='d') / max(EPS,np.sum(power,dtype='d')*n))
        guard = (db(power) > max(-54, float(db(power.max()))-25)) & (fold < -6)
        spans = [(a,b) for a,b in runs(guard) if b-a >= 2]
        if spans:
            a,b = max(spans, key=lambda r:np.sum(power[slice(*r)]))
            loss = level(np.mean(mid[a:b]**2)/np.mean(power[a:b]))
            add("Mono loss", [key], a/10,b/10,81, f"{loss:.1f} dB in mono vs channel average · stereo RMS {db(np.mean(power[a:b])):.1f} dBFS",
                "Switch between the stereo track and mono. Check for a disappearing part before changing width.")
    if re.search(r'\b(remainder|difference|residual|null|остаток)\b',row['name'],re.I):
        window = min(4,len(power))
        strength = np.convolve(power,np.ones(window)/window,'valid')
        k = int(strength.argmax())
        add("Residual layer", [key], k/10,(k+window)/10,76,
            f"Loudest {window/10:g} s on this return · {db(strength[k]):.1f} dBFS RMS",
            "Compare the sum with and without this track. A technical layer may bring back a muted instrument.")
    total, high, hz, purity = spectrum(x, rate)
    tone = (purity > .68) & (hz >= 250) & (total > -52)
    stable = np.r_[False, tone[1:] & tone[:-1] & (np.abs(np.diff(hz)) <= 10)]
    spans = [(i-1,j) for i,j in runs(stable) if j-i >= 3]
    # A stable partial can coexist with other notes in a ringing chord.
    mixed = (purity > .43) & (hz >= 250) & (total > -52)
    persistent = np.r_[False, mixed[1:] & mixed[:-1] & (np.abs(np.diff(hz)) <= 10)]
    spans.extend((i-1,j) for i,j in runs(persistent) if j-i >= 7)
    if spans:
        i,j = max(spans, key=lambda pair: np.max(total[slice(*pair)])+10*np.log10(pair[1]-pair[0]))
        f = int(np.median(hz[i:j]))
        add("Sustained tone", [key], i/10, j/10, 78, f"Near {f} Hz · {100*np.median(purity[i:j]):.0f}% in three adjacent FFT bins",
            "Listen for a pitched note, effect or ring. Keep deliberate signals.")
    if re.search(r'voc|voice|lead|backing|vox|singer|голос|вокал',row["name"],re.I):
        valid = total > max(-52, np.max(total)-28)
        if valid.any():
            share = high-total
            median = np.median(share[valid])
            for i in select(high, valid & (share > max(-6,median+8)) & (high > -45)):
                add("Bright burst", [key], i/10,(i+1)/10,65,
                    f"5–10 kHz · {high[i]:.1f} dBFS · {share[i]-median:+.1f} dB vs typical band share",
                    "Compare the syllable against cymbals and breaths. Check for spill before de-essing.")
    if np.max(total) > -50:
        # A sustained narrow low line is only a hum candidate. Instruments can hold the same note.
        is_mains = (purity>.7) & np.isin(hz,[50,60]) & (total > -63)
        hum = [(i,j) for i,j in runs(is_mains) if j-i >= 25]
        if hum:
            i,j = max(hum,key=lambda p:p[1]-p[0])
            add("Low tone", [key],i/10,j/10,61,f"Persistent energy near {np.median(hz[i:j]):.0f} Hz",
                "Check the rests and harmonics. Distinguish mains hum from a sustained bass note.")


def pairs(rows, audio, rate, add):
    # Reduce time resolution only for pair screening. No automatic shifts or polarity flips.
    signals, lows = {}, {}
    labels = {r["id"]:r["name"].lower() for r in rows}
    def drum(s):
        return bool(re.search(r'drum|kick|snare|overhead|бочк|ударн',s))
    def kick(s):
        return drum(s) and not re.search(r'overhead|\boh\b|snare|tom|cymbal|hihat',s)
    def bass(s):
        return bool(re.search('bass|бас',s)) and not re.search('bass.?drum',s)
    step = rate//10
    for r in rows:
        key = r['id']
        mono = audio[key].mean(axis=1)
        if not np.any(mono):
            continue
        dec = max(1,rate//6000)
        short = blocks(mono,dec).mean(axis=1)
        signals[key] = short
        filtered = signal.sosfilt(signal.butter(4, [40,120], 'bandpass', fs=rate/dec, output='sos'), short)
        lows[key] = blocks(filtered.astype('f'),step//dec) if step % dec == 0 else blocks(signal.sosfilt(
            signal.butter(4,[40,120],'bandpass',fs=rate,output='sos'),mono).astype('f'),step)[:,::dec]
    for i, a in enumerate(signals):
        for b in list(signals)[i+1:]:
            n = min(len(signals[a]),len(signals[b]))
            x,y = signals[a][:n],signals[b][:n]
            corr = float(np.sum(x*y,dtype='d') / max(EPS,np.sqrt(np.sum(x*x,dtype='d')*np.sum(y*y,dtype='d'))))
            if abs(corr) > .995:
                add("Shared signal", [a,b], 0, min(len(audio[a]),len(audio[b]))/rate, 93,
                    f"Mono waveform similarity {corr:+.4f} over the common range",
                    "Compare both takes. A dry copy, shared feed or opposite polarity can be intentional.")
                continue
            n = min(len(lows[a]),len(lows[b]))
            u,v = lows[a][:n],lows[b][:n]
            la,lb = np.mean(u*u, axis=1),np.mean(v*v, axis=1)
            combined = np.mean((u+v)**2,axis=1)
            quiet = db(np.minimum(la,lb))
            change = db(combined) - db(la+lb)
            strong = (quiet > -48) & (db(la) > db(la.max())-16) & (db(lb) > db(lb.max())-16)
            first,second = labels[a],labels[b]
            # One coincident note is common. Require persistence for unrelated instruments.
            cancelled = strong & (change < -5.5)
            if not (drum(first) and drum(second)):
                persistent = np.zeros_like(cancelled)
                for left,right in runs(cancelled):
                    if right-left >= 3:
                        persistent[left:right] = True
                cancelled = persistent
            for k in select(quiet-change, cancelled, 1):
                add("Low cancellation", [a,b], k/10,(k+1)/10,82,
                    f"40–120 Hz · {change[k]:.1f} dB vs sum of the two band powers",
                    "Compare each source with the pair. Check several notes or hits before adjusting phase.")
            if (kick(first) and bass(second)) or (kick(second) and bass(first)):
                for k in select(quiet, strong & (np.abs(db(la)-db(lb)) <= 6) & (change >= -3), 2, 100):
                    add("Shared low end", [a,b], k/10,(k+1)/10,62,
                        f"40–120 Hz RMS · {db(la[k]):.1f} / {db(lb[k]):.1f} dBFS",
                        "Check both attacks in context. Overlap alone does not establish masking or a need for sidechain.")


def reference_check(mix, ref, rate, add):
    n = min(len(mix),len(ref))
    ref, mix = np.broadcast_to(ref[:n],(n,2)).astype("d"), mix[:n]
    rp, mp = np.mean(ref**2,dtype='d'), np.mean(mix**2)
    if min(mp,rp) < 1.e-12:
        return {"error":"Reference or sum is silent"}
    diff = mix-ref
    stats = dict(frames=n, peakError=float(abs(diff).max()), errorDB=level(np.mean(diff**2)/rp))
    gain = np.sqrt(rp/mp)
    stats['trimDB'] = level(gain*gain)
    delta = mix*gain-ref
    stats['matchedErrorDB'] = level(np.mean(delta**2)/rp)
    stats['exactPCM'] = bool(stats['peakError']==0)
    if stats['exactPCM']:
        stats['errorDB'] = stats['matchedErrorDB'] = None
    stats['lags'] = []
    m = min(rate*3, n//6)
    window = min(rate//10,m//4)
    for center in [n//6,n//2,n*5//6]:
        start = center-m//2
        x = mix[start-window:start+m+window].mean(axis=1)
        y = ref[start:start+m].mean(axis=1,dtype='d')
        cross = signal.correlate(x,y,mode="valid",method="fft")
        energy = np.r_[0,np.cumsum(x*x)]
        corr = cross/np.sqrt(np.maximum(EPS,(energy[m:]-energy[:-m])*np.sum(y*y)))
        j = int(np.argmax(abs(corr)))
        stats['lags'].append(dict(at=round(center/rate,3),samples=j-window if abs(corr[j])>.5 else None,
                                  similarity=round(float(corr[j]),4)))
    size = int(rate*.4)
    if n >= size:
        p = np.mean(blocks(ref,size)**2, axis=(1,2))
        err = db(np.mean(blocks(delta,size)**2,axis=(1,2))) - db(p)
        mask = (db(p)>max(-52,db(p.max())-30)) & (err>-22)
        for k in select(err,mask,2,12):
            change = level(np.mean(mix[k*size:(k+1)*size]**2)/p[k])
            add("Reference mismatch", ["SUM","REF"], k*.4,(k+1)*.4,87,
                f"Raw level difference {change:+.1f} dB · error {err[k]:.1f} dB relative to reference after global RMS trim",
                "Switch between the sum and reference. Check for missing parts, processing or a timing offset.")
    return stats


def explain_sum(e, rows, audio, rate):
    """Test mute hypotheses against the actual samples at the flagged instant."""
    i, j = round(e['start']*rate), round(e['end']*rate)
    if e['kind'] == 'Sum headroom':
        channel = int(abs(audio['SUM'][i]).argmax())
        peaks = [(float(x[i,channel % x.shape[1]]),r["name"]) for r in rows
                 if len(x := audio[r["id"]]) > i]
        peaks.sort(key=lambda t: -abs(t[0]))
        e['evidence'] += ' · largest contributions on '+('L' if not channel else 'R')+' at this sample: '+', '.join(
            name+' '+f'{amp:+.3f}' for amp,name in peaks[:4])
    if e['kind'] != 'Reference mismatch':
        return
    mix, ref = audio['SUM'][i:j], audio['REF'][i:j]
    error = mix - ref
    baseline = np.mean(error**2)
    if baseline < EPS or np.mean(mix**2) <= np.mean(ref**2):
        return
    changes = []
    for r in rows:
        x = audio[r['id']][i:j]
        if len(x) != len(error):
            continue
        delta = level(np.mean((error-x)**2)/baseline)
        if delta < -1:
            changes.append(dict(id=r['id'],name=r['name'],errorChangeDB=delta))
    if changes:
        e['omit'] = sorted(changes,key=lambda c:c['errorChangeDB'])[:2]
        e['evidence'] += ' · raw error change when muted separately: '+', '.join(
            c['name']+' '+f"{c['errorChangeDB']:+.1f} dB" for c in e['omit'])
        e['check'] = 'Compare each subtraction with the reference. A closer sum can still lose part of the performance.'


def audit(paths, reference, title, credit, folder, out, previews=True, stem_qc=False):
    rows, audio, findings = [], {}, []
    rate = None
    def add(kind, ids, start, end, priority, evidence, check):
        findings.append(dict(kind=kind, ids=ids, start=float(start), end=float(end), time=clock(start),
                             priority=priority, evidence=evidence, check=check))
        return findings[-1]
    for i, path in enumerate(paths):
        row, x, rate = read_source(path, folder, f'T{i+1:02}', rate)
        rows.append(row)
        audio[row['id']] = x
        analyse(row,x,rate,add)
    frames = max(r["frames"] for r in rows)
    mix = np.zeros((frames,2),dtype='d')
    for r in rows:
        x = audio[r['id']]
        mix[:len(x)] += x
        if frames-len(x)>1:
            add("Short source",[r['id']],len(x)/rate,frames/rate,85,
                f"Ends {(frames-len(x))/rate:.3f} s before the longest track",
                "Check the export and tail. A shorter source can be intentional.")
    pairs(rows, audio, rate, add)
    audio['SUM'] = mix
    index = int(np.argmax(abs(mix)))//2
    peak = float(abs(mix[index]).max())
    report = dict(title=title,credit=credit,sampleRate=rate,duration=frames/rate,tracks=rows,
                  sumPeakDBFS=level(peak*peak),sumPeakAt=index/rate,
                  note="Files start at zero. Unity sum, mono copied to both channels. No project faders, pans, plug-ins or bus processing. Sample peaks only.")
    if peak>=1:
        add("Sum headroom",["SUM"],index/rate,(index+1)/rate,99,
            f"Unity sum peaks at {report['sumPeakDBFS']:+.2f} dBFS before mix gain",
            "Leave headroom on the way into a fixed-point bounce. This is a floating-point sum.")
    if reference:
        rr, ref, _ = read_source(reference,folder,'REF',rate)
        audio['REF']=ref
        report['reference']=dict(**rr,**{'comparison':reference_check(mix,ref,rate,add)})
        if abs(len(ref)-frames)>1:
            add("Reference length", ["SUM","REF"],min(len(ref),frames)/rate, max(len(ref),frames)/rate,86,
                f"Reference duration {len(ref)/rate:.3f} s · sum {frames/rate:.3f} s",
                "Check preroll and tail. The comparison covers only the common range.")
    if stem_qc:
        from stemqc import inspect
        report['stemQC'] = inspect(report, audio, add)
        if report['stemQC']['alignment'] not in ('aligned', 'identical', 'no-reference'):
            findings[:] = [e for e in findings if e['kind'] != 'Reference mismatch']
            add("Verify the reference", ["SUM", "REF"], 0, min(frames, len(ref))/rate, 100,
                report['stemQC']['alignment'] + " · residual audition withheld",
                "Check the export, polarity, rate and common origin before interpreting differences.")
    report['wave'] = envelope(mix,880)
    findings.sort(key=lambda e:(-e['priority'],e['start']))
    report['events'] = findings
    if previews:
        (out/'clips').mkdir()
    for i,e in enumerate(findings):
        e['id'] = f'M{i+1:02}'
        explain_sum(e,rows,audio,rate)
        if previews:
            render(e,audio,out,rate,frames,report.get('stemQC'))
    return report


def envelope(x, columns):
    width = max(1,len(x)//columns)
    return [int(round(float(p)*1000)) for p in np.max(abs(blocks(x,width)),axis=(1,2))]


def render(e, audio, out, rate, frames, qc=None):
    # All modes in this loop use one common monitoring trim. No independent normalization.
    when = round(e['start']*rate)
    if e['kind']=='Shared signal':
        when = int(np.argmax(abs(audio[e['ids'][0]])))//audio[e['ids'][0]].shape[1]
    end = max(frames, max(len(audio[k]) for k in e['ids']))
    start = max(0, min(when-2*rate,end-5*rate))
    stop = min(end,max(start+5*rate, min(start+8*rate,round(e['end']*rate)+rate)))
    if e['kind']=='Matched return':
        start, stop = when, when+8*rate
    e.update(clipStart=start/rate,clipEnd=stop/rate,focus=when/rate)
    def take(k):
        x = np.zeros((stop-start,2),dtype='f')
        src = audio[k][start:stop]
        x[:len(src)] = src
        return x
    modes = {k:take(k) for k in e['ids']}
    if len(modes)==2 and "SUM" not in modes:
        modes["Pair"] = sum(modes.values())
    if e['kind']=='Mono loss':
        modes['Mono'] = np.repeat(next(iter(modes.values())).mean(axis=1,keepdims=True),2,axis=1)
    if e['kind']=='Residual layer':
        modes['Without'] = take('SUM')-next(iter(modes.values()))
    for candidate in e.get('omit',[]):
        modes['minus-'+candidate['id']] = modes['SUM']-take(candidate['id'])
    if 'SUM' not in modes:
        modes['SUM'] = take('SUM')
    if 'REF' in audio and 'REF' not in modes and e['kind']=='Sum headroom':
        modes['REF'] = take('REF')
    if qc:
        for key in e['ids']:
            if key not in ('SUM','REF'):
                modes['minus-'+key] = modes['SUM'] - modes[key]
        if qc['alignment'] in ('aligned', 'identical'):
            modes['REF'] = take('REF')
            # Subtract at unity in float64 before applying the common monitor trim.
            modes['Residual'] = audio['REF'][start:stop] - audio['SUM'][start:stop]
    trim = .84 / max(.84, *(float(np.max(abs(x))) for x in modes.values()))
    e['trimDB'] = level(trim*trim)
    e['modes'] = {}
    for key,x in modes.items():
        dest = out/'clips'/f"{e['id']}-{key}.wav"
        with wave.open(str(dest),'wb') as w:
            w.setparams((2,2,rate,0,'NONE',''))
            w.writeframes(np.rint(x*(32767*trim)).astype('<i2').tobytes())
        e['modes'][key]=dict(file='clips/'+dest.name,wave=envelope(x,240))


def write_report(report,out):
    content = json.dumps(report,ensure_ascii=False,allow_nan=False)
    (out/'audit.json').write_text(content+'\n',encoding='utf8')
    names = {r['id']:r['name'] for r in report['tracks']}
    names.update(SUM='Unity sum', REF='Reference')
    lines = [report['title'], report['note'], report['credit'] or '', '']
    with (out/'markers.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['#','Name','Start','End','Length','Color'])
        for i,e in enumerate(sorted(report['events'],key=lambda t:t['start']),1):
            label = e['id']+' '+e['kind']+' / '+' + '.join(names[k] for k in e['ids'])
            lines.extend([e['time']+'  '+label, e['evidence'],e['check'],''])
            writer.writerow(['M'+str(i),label,clock(e['start']),'','',''])
    (out/'notes.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
    html = Path(__file__).with_name('audit.html').read_text(encoding='utf8')
    (out/'audit.html').write_text(html.replace('__AUDIT_JSON__',content.replace('<','\\u003c')),encoding='utf8')


def main():
    parser = argparse.ArgumentParser(description='Scan common-origin stems locally. Times are seconds from file start.')
    parser.add_argument('--input',required=True,type=Path,help='Folder of WAV, AIFF, FLAC or MP3 tracks')
    parser.add_argument('--out',required=True,type=Path,help='New report directory')
    parser.add_argument('--reference',type=Path,help='Optional aligned full mix, excluded from the sum')
    parser.add_argument('--exclude',action='append',default=[],help='Exact filename to leave out. Repeat as needed.')
    parser.add_argument('--title')
    parser.add_argument('--credit',default='')
    parser.add_argument('--no-audio',action='store_true',help='Omit audition WAVs')
    parser.add_argument('--stem-qc',action='store_true',help='Soundcheck pre-mix screen, band pairs, reference gates and matched returns')
    args=parser.parse_args()
    base=args.input.resolve(strict=True)
    ref=args.reference.resolve(strict=True) if args.reference else None
    if ref and (not ref.is_file() or ref.suffix.lower() not in EXT):
        raise ValueError('Choose a local audio file for the reference')
    files = {f.name:f for f in base.iterdir() if f.is_file() and f.suffix.lower() in EXT
             and not f.name.startswith('.') and f.resolve()!=ref}
    for name in args.exclude:
        if name not in files:
            raise ValueError('Unknown exclusion '+name)
        del files[name]
    if len(files)<2:
        raise ValueError("Choose at least two tracks with a shared start")
    paths = sorted(files.values(),key=lambda f: [int(s) if s.isdigit() else s for s in re.split(r'(\d+)', f.name.lower())])
    args.out.parent.mkdir(parents=True,exist_ok=True)
    if args.out.exists():
        raise ValueError('Choose an unused output folder')
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        stage=Path(temp)/'report'
        stage.mkdir(mode=0o700)
        report=audit(paths,ref,args.title or base.name,args.credit,Path(temp),stage,not args.no_audio,args.stem_qc)
        report["excluded"]=args.exclude
        write_report(report,stage)
        stage.rename(args.out)
    print(f"{len(paths)} tracks · {len(report['events'])} review points · {args.out/'audit.html'}")


if __name__ == '__main__':
    try:
        main()
    except (OSError,ValueError,subprocess.CalledProcessError) as error:
        sys.exit(str(error))
