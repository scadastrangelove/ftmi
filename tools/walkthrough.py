"""Build the 69-second FTMI film from the offline player and Gulyayu assets."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import base64
import json
import subprocess
import xml.etree.ElementTree as ET

import qrcode
import mido
import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT/'examples/gulyayu'
ASSETS = ROOT/'assets/brand'
FPS, SR = 24, 48000
FILM = ROOT/'assets/film'
REPO = 'https://github.com/scadastrangelove/ftmi'
SECONDS, BEAT = 69, .75
# Film start, length, take, position in the shared 80 BPM edit.
EDITS = [
    (0, 9, 'suno', 57), (9, 6, 'artist', 66), (15, 3, 'artist', 69),
    (18, 3, 'original', 108), (21, 3, 'heavy', 108), (24, 3, 'progressive', 108),
    (27, 3, 'haze', 111), (30, 3, 'suno', 114), (33, 3, 'original', 117),
    (36, 9, 'artist', 120), (51, 18, 'artist', 162)
]
# Only these numbers from the saved project are needed for the filmed MCP answer.
SNAPSHOT = {k:v for k,v in json.loads((DEMO/'logic.json').read_text()).items()
            if isinstance(v,int) and k in ('track_count','bpm','sample_rate_hz',
                                            'meter_numerator','meter_denominator')}


def read_audio(name, start, duration):
    directory = FILM if name.isdecimal() else DEMO/'audio'
    args = ['ffmpeg','-v','error','-ss',str(start),'-i',str(directory/f'{name}.mp3'),
            '-t',str(duration),'-ac','2','-ar',str(SR),'-f','f32le','-']
    pcm = np.frombuffer(subprocess.check_output(args),'<f4').reshape(-1,2).copy()
    assert len(pcm)==round(SR*duration), (name,len(pcm))
    return pcm


def ramp(signal, opening, closing):
    for view, length in [(signal,opening),(signal[::-1],closing)]:
        n = round(length*SR)
        view[:n] *= np.sin(np.linspace(0,np.pi/2,n))[:,None]**2


def soundtrack(folder):
    music = np.zeros((SECONDS*SR,2),dtype='<f4')
    for start,length,name,src in EDITS:
        segment = read_audio(name+'-band',src,length)
        ramp(segment,.003,.85 if start==51 else .009)
        music[start*SR:(start+length)*SR] = segment
    # Four field recordings, credited in assets/film/README.md. Cut the
    # plug-in backwards at the break, with the amp already starting to howl.
    def effect(sound, at, source, length, gain, attack, release, reverse=False):
        clip = read_audio(sound,source,length)
        if reverse:
            clip=clip[::-1].copy()
        ramp(clip,attack,release)
        i=round(at*SR)
        music[i:i+len(clip)] += clip*gain
    effect('240132',44.83,.08,.51,1.76,.006,.11,True)
    effect('211876',44.99,3.54,.43,.258,.007,.13,True)
    effect('22140',45,.05,5.91,4.35,.17,.052)
    effect('483828',45.51,0,5.41,1.54,4.99,.052)
    # A short gap leaves the first hit of the riff clear.
    assert np.abs(music[45*SR:51*SR]).max()<.94
    pcm = folder/'sound.f32'
    music.tofile(pcm)
    # Analyze the finished cut. Each LED column follows one measured band.
    mono = music.mean(axis=1)
    window = 4096
    frame = SR//FPS
    padded = np.pad(mono,window//2)
    chunks = np.lib.stride_tricks.sliding_window_view(padded,window)[::frame][:-1]
    bins = np.abs(np.fft.rfft(chunks*np.hanning(window),axis=1))
    edges = np.rint(np.array([35,110,380,1450,4500,14000])*window/SR).astype(int)
    energy = np.stack([np.linalg.norm(bins[:,a:b],axis=1) for a,b in zip(edges,edges[1:])],axis=1)
    levels = (20*np.log10(1e-8+energy/np.percentile(energy,98,axis=0))+30)/30
    levels = np.clip(levels,0,1)
    for i in range(1,len(levels)):
        levels[i]=np.maximum(levels[i],levels[i-1]-.125)
    return pcm, levels.round(3).tolist()


def stem_data():
    waves = []
    for stem in ('guitar','bass','drums'):
        data = read_audio('suno-'+stem,114,3)
        peak = np.max(np.abs(data.reshape(600,-1)),axis=1)
        waves.append(np.clip(peak/np.percentile(peak,99),0,1).round(3).tolist())
    parts = []
    for stem in ('rhythm','lead','bass','drums'):
        notes, active, pos = [], {}, 0
        for msg in mido.MidiFile(DEMO/'midi'/'original'/(stem+'.mid')):
            pos += msg.time
            if msg.type=='note_on' and msg.velocity:
                active[msg.note] = pos
            elif msg.type in ('note_off','note_on') and msg.note in active:
                start = active.pop(msg.note)
                if start<120 and pos>117:
                    notes.append([round(max(0,start-117),4),round(min(3,pos-117),4),msg.note])
        assert notes,stem
        parts.append(notes)
    return dict(waves=waves, parts=parts)


def logo_data():
    # Keep the supplied wordmark and slogan outlines. The four initials move
    # independently as the original expansion collapses to the logo.
    logo = ET.parse(ASSETS/'logo'/'FTMI.svg').getroot()
    group = logo.find('{*}g')
    words, slogan = group.findall('{*}g')
    letters, protocol = [p.get('d') for p in words]
    paths = ['M'+d for d in letters.split('M') if d]
    assert len(paths)==4
    return dict(letters=paths,protocol=protocol,
                slogan=[p.get('d') for p in slogan.iter('{http://www.w3.org/2000/svg}path')],
                offsets=[int(p.get('transform').split('(')[1].split(',')[0])
                         for p in slogan.iter('{http://www.w3.org/2000/svg}path')])


def frame_bytes(page, frame):
    data = page.evaluate('i=>film.draw(i)',frame)
    if data is None:
        # The first three answers show the actual HTML player, scrubbed on
        # exact video frames. All other shots are drawn on the 1080p canvas.
        return page.screenshot(type='jpeg',quality=96)
    return base64.b64decode(data.split(',')[1])


def make_movie(page, pcm, destination):
    command = ['ffmpeg','-v','error','-n','-f','image2pipe','-c:v','mjpeg','-framerate',str(FPS),
               '-i','pipe:0','-f','f32le','-ar',str(SR),'-ac','2','-i',str(pcm),
               '-map','0:v','-map','1:a','-c:v','libx264','-preset','veryfast','-crf','15',
               '-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
               '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
               '-c:a','aac','-b:a','256k','-movflags','+faststart',str(destination)]
    with subprocess.Popen(command,stdin=subprocess.PIPE) as encoder:
        for i in range(SECONDS*FPS):
            if i%(3*FPS)==0:
                print(f'{i//FPS:02d}s',flush=True)
            encoder.stdin.write(frame_bytes(page,i))
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError('Film encode failed')


def build(destination,preview):
    with TemporaryDirectory() as working, sync_playwright() as pw:
        pcm, bands = soundtrack(Path(working))
        browser = pw.chromium.launch(channel='chrome',headless=True,args=['--mute-audio'])
        ctx = browser.new_context(offline=True,viewport={'width':1200,'height':675},device_scale_factor=1.6)
        page = ctx.new_page()
        errors = []
        page.on('pageerror',lambda e: errors.append(str(e)))
        page.goto((ROOT/'index.html').as_uri()+'#backing=suno&skin=noir')
        page.wait_for_function('ready && audio.readyState>1')
        page.add_script_tag(path=str(ROOT/'tools/film.js'))
        if errors:
            raise RuntimeError(errors)
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,border=4)
        qr.add_data(REPO)
        shots=['data:image/jpeg;base64,'+base64.b64encode((FILM/name).read_bytes()).decode()
               for name in ('krichi-reaper.jpg','gulyayu-logic.jpg')]
        page.evaluate('args=>film.init(args)',dict(fps=FPS,beat=BEAT,bands=bands,
                      shots=shots,qr=qr.get_matrix(),repo=REPO,
                      logo=logo_data(),logic=SNAPSHOT,**stem_data()))
        if preview:
            destination.mkdir()
            for t in (0,.8,2.7,3.8,7.6,10,13,16,19,22,25,28.5,31.8,35,37,39.1,40.5,41.9,42.2,43.6,44.9,
                      45.1,45.55,46,46.6,47.5,48.5,49.75,50.5,51.25,52.9,55,56.9,57,59.9,63.4,68.9):
                (destination/f'{round(t*100):04d}.jpg').write_bytes(frame_bytes(page,round(t*FPS)))
            subprocess.run(['ffmpeg','-v','error','-f','f32le','-ar',str(SR),'-ac','2','-i',str(pcm),
                            '-b:a','160k',str(destination/'preview.mp3')],check=True)
        else:
            make_movie(page,pcm,destination)
        if errors:
            raise RuntimeError(errors)
        browser.close()


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--preview',action='store_true',help='Write sample frames and music in a new directory')
    args = parser.parse_args()
    if args.destination.exists():
        parser.error('Choose an unused path')
    args.destination.parent.mkdir(parents=True,exist_ok=True)
    build(args.destination,args.preview)
