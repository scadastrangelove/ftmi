"""Muted offline acceptance tests. Run after npm run build with Playwright and Chrome."""
from pathlib import Path
import json
import subprocess
import tempfile
import wave
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
errors = []


def open_page(browser, filename, width=1280):
    context = browser.new_context(offline=True, viewport={'width': width, 'height': 850})
    page = context.new_page()
    page.set_default_timeout(9500)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: errors.append('network request') if r.url.startswith(('http:', 'https:')) else None)
    page.goto(filename.resolve().as_uri())
    page.wait_for_selector('#play:enabled')
    assert page.locator('.brand svg:visible').count()==1
    assert page.locator('link[rel=icon][href^="data:image/png"]').count()==3
    assert page.locator('link[rel=apple-touch-icon][href^="data:image/png"]').count()==1
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    return page


def demo(browser, width):
    p = open_page(browser, root / 'index.html', width)
    wait = p.wait_for_function
    wait('ready && document.querySelectorAll("#score svg").length > 0')
    assert p.locator('#sections button').count() == 15
    symbol=p.locator('.brand svg:visible > path')
    resting=symbol.get_attribute('d')
    p.keyboard.press('f')
    wait('lastPulse>=100')
    wait('lastPulse===-1')
    assert symbol.get_attribute('d')==resting
    p.click('#play')
    wait('playing && position > 320')
    wait('lastPulse>=0 && brandPaths[0].getAttribute("d")!==brandRest')
    p.emulate_media(reduced_motion='reduce')
    wait('lastPulse===-1')
    assert symbol.get_attribute('d')==resting
    p.emulate_media(reduced_motion='no-preference')
    p.select_option('#speed', '0.75')
    p.locator('#sections button').nth(5).click()
    p.click('#solo')
    p.click('#loop')
    wait('api.isLooping && api.playbackRange.startTick===76800 && api.playbackSpeed===.75 && solo')
    p.select_option('#layout', '0')
    p.locator('#parts button').nth(3).click()
    wait('api.tracks.length===1 && api.tracks[0].name==="Bass"')
    p.locator('#editions button').last.click()
    wait('ready && edition===1 && api.score.title.includes("Progressive") && playing')
    wait('api.tracks[0].name.includes("Drop C") && api.isLooping && current===5')
    p.click('#practice')
    wait('audioMode && playing && !audio.paused && audio.readyState>1 && audio.currentTime>=60 && audio.currentTime<72')
    p.evaluate('for(const i of [1,2,3,5,0])switchTrack(i)')
    wait('take===0 && playing && !audio.paused && audio.readyState>1')
    for theme in ['noir','tracker','paper','steel']:
        p.select_option('#skin',theme)
        assert p.evaluate('document.documentElement.dataset.skin')==theme
        assert p.locator('.brand svg:visible').count()==1
        assert p.locator('.brand svg:visible').get_attribute('class')==(
            'logo-steel' if theme=='steel' else 'logo-tracker')
        assert p.evaluate('playing && current===5 && looping && !audio.paused')
        assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
    p.select_option('#speed','1')
    for idx in [1,2,3,4,5,0]:
        before=p.evaluate('audio.currentTime')
        p.keyboard.press(str(idx+1))
        wait(f'take==={idx} && playing && audio.readyState>1 && !audio.paused')
        assert abs(before-p.evaluate('audio.currentTime')) < 1.5
        print('mix', idx+1, p.evaluate('audio.currentTime'))
    p.locator('#audioParts button').nth(2).click()
    wait('stem==="drums" && playing && audio.readyState>1')
    p.click('#markIn')
    wait('markA!==null && position-markA>=.45*unit')
    p.click('#markOut')
    wait('looping && markB>markA && position>markA+(markB-markA)/2')
    wait('looping && position>=markA && position<markA+(markB-markA)/2')
    p.click('#clear')
    p.click('#play')
    wait('!playing')
    p.locator('#takes .wave').nth(2).click()
    wait('take===2 && !playing && Math.abs(audio.currentTime-90)<2')
    assert p.evaluate('bands.length===21600 && lastFrame>850')
    p.click('#notation')
    wait('ready && !playing && !audioMode && !api.isLooping')
    p.click('#files')
    assert p.locator('#modal a').count()==32
    p.click('#close')
    assert p.is_hidden('#error')
    p.context.close()
    print('Demo OK',width)


def score_backing(browser,width):
    p=open_page(browser,root/'index.html',width)
    wait=p.wait_for_function
    p.locator('#sections button').nth(5).click()
    p.click('#play')
    wait('playing && position>76800')
    p.select_option('#backing','artist')
    wait('backing && playing && audio.currentTime>60.3 && api.playerState===0')
    wait('Math.abs(api.tickPosition/unit-audio.currentTime)<.1')
    assert p.is_hidden('#sourcePart') and p.is_hidden('#solo')
    assert p.locator('.at-cursor-beat').first.bounding_box()['width']>1
    p.select_option('#speed','0.75')
    for key in ['1','2','3','4','5','6','1']:
        p.keyboard.press(key)
        wait(f'!audioMode && take==={int(key)-1} && playing && !audio.paused && audio.readyState>1')
        wait('api.playerState===0 && audio.playbackRate===.75 && Math.abs(api.tickPosition/unit-audio.currentTime)<.12')
        assert p.evaluate('[...audioCache.values()].filter(a=>!a.paused).length===1')
    p.select_option('#sourcePart','guitar')
    wait('stem==="guitar" && playing && audio.readyState>1')
    p.click('#markIn')
    wait('markA!==null && position-markA>=.45*unit')
    p.click('#markOut')
    wait('looping && markB>markA')
    p.evaluate('window.mediaBefore=audio')
    p.click('#practice')
    p.click('#notation')
    p.wait_for_timeout(950)
    wait('playing && backing && audio===window.mediaBefore && looping && position>=markA && position<=markB+80')
    p.click('#clear')
    p.click('#play')
    wait('!playing')
    p.locator('#sections button').nth(2).click()
    wait('Math.abs(audio.currentTime-24)<.1 && Math.abs(api.tickPosition/unit-24)<.1')
    # Use a rendered beat to seek the external recording.
    target=wait("""()=>{
        const beat=api.tracks[0].staves[0].bars[8].voices[0].beats[2];
        const rect=api.renderer.boundsLookup.findBeat(beat).visualBounds;
        const origin=$('score').getBoundingClientRect();
        const x=origin.x+rect.x+rect.w/2, y=origin.y+rect.y+rect.h/2;
        const bar=$('paper').querySelector('.at-cursor-bar').getBoundingClientRect();
        return x>=bar.left && x<bar.right && y>=bar.top && y<bar.bottom &&
            $('score').contains(document.elementFromPoint(x,y)) && [x,y];
    }""").json_value()
    p.mouse.click(*target)
    wait('audio.currentTime>24.2 && audio.currentTime<27 && !playing')
    p.keyboard.press('0')
    p.click('#play')
    wait('!backing && playing && api.playerState===1 && audio.paused')
    p.click('#play')
    p.context.close()
    print('Score backing and loop OK',width)


def integrated_live(browser, width):
    p=open_page(browser,root/'index.html',width)
    wait=p.wait_for_function
    wait('ready')
    p.click('#play')
    wait('playing && position>300')
    p.click('#live')
    wait("!$('stage').hidden && $('liveSource').textContent.includes('Score synth')")
    assert p.evaluate("""()=>{
        const rect=$('stage').getBoundingClientRect();
        return rect.width===innerWidth && rect.height===innerHeight && !!$('paper').closest('[inert]');
    }""")
    p.select_option('#cadence','0')
    # The five LEDs actually move with the synthesizer even with Auto Flip off.
    wait("$('liveBars').getAttribute('d').length>150")
    p.evaluate("window.oldBars=$('liveBars').getAttribute('d')")
    wait("$('liveBars').getAttribute('d')!==window.oldBars")
    p.click('#liveIcon')
    assert p.locator('#liveArt').get_attribute('viewBox')=='0 0 376 528'
    p.keyboard.press('f')
    wait("$('livePeak').style.display===''")
    p.click('#liveLogo')
    p.keyboard.press('3')
    wait("playing && backing && take===2 && !audio.paused && $('liveSource').textContent.includes('Artist mix')")
    p.keyboard.press('1')
    wait("playing && take===0 && audio.readyState>1")
    p.keyboard.press('z')
    wait("$('stage').hidden && !document.fullscreenElement")
    p.select_option('#sourcePart','drums')
    wait("playing && stem==='drums' && audio.readyState>1")
    p.click('#practice')
    p.select_option('#speed','0.75')
    p.click('#loop')
    p.evaluate("window.sameAudio=audio")
    p.keyboard.press('z')
    wait("!$('stage').hidden && $('liveSource').textContent.includes('Drums')")
    p.click('#livePlay')
    wait('!playing && audio.paused')
    assert p.evaluate("audio===window.sameAudio && audio.playbackRate===.75 && looping")
    p.click('#liveLoop')
    p.locator('#liveSeek').click()
    wait('!looping && Math.abs(audio.currentTime-90)<3')
    p.click('#livePlay')
    wait('playing && !audio.paused')
    p.emulate_media(reduced_motion='reduce')
    wait("$('livePeak').style.display===''")
    p.keyboard.press('Escape')
    wait("$('stage').hidden && !document.fullscreenElement")
    assert p.evaluate("audio===window.sameAudio && !audio.paused && stem==='drums' && !document.querySelector('[inert]')")
    assert p.is_hidden('#error')
    p.context.close()
    print('Integrated Live OK',width)


def visualizer(browser):
    context=browser.new_context(offline=True,viewport={'width':1080,'height':750})
    p=context.new_page()
    p.on('pageerror', lambda e: errors.append(str(e)))
    p.on('request', lambda r: errors.append('network request') if r.url.startswith(('http:', 'https:')) else None)
    p.goto((root/'docs/FTMI-live.html').as_uri())
    wait=p.wait_for_function
    wait('track && !loading && track.demo && track.bpm===128')
    p.click('#play')
    wait('playing && position()>.1')
    p.keyboard.press('f')
    wait('paintLevels[2]===16 && paintBase[0]===2')
    p.click('#icon')
    assert p.locator('#icon').get_attribute('aria-pressed')=='true'
    p.click('#play')
    wait('!playing')
    p.set_input_files('#file',str(root/'examples/gulyayu/audio/artist-band.mp3'))
    wait('track && !loading && !track.demo && playing && track.duration>179')
    p.click('#reset')
    wait('track.demo && !loading')
    context.close()
    print('FTMI Live, Flip and local file playback OK')


def exported_pages(browser):
    with tempfile.TemporaryDirectory() as work:
        folder=Path(work)/'Café + practice'
        folder.mkdir()
        wav=folder/'silence.wav'
        with wave.open(str(wav),'wb') as f:
            f.setparams((1,2,8000,0,'NONE',''))
            f.writeframes(bytes(8000*2*6))
        cues=folder/'time.json'
        cues.write_text('[{"name":"First","start":0},{"name":"Second","start":3}]')
        for mode,src,options in [
          ('rehearsal',wav,['--cues',str(cues)]),
          ('score',root/'examples/gulyayu/scores/original.gp5',['--part','Bass','--speed','0.75'])]:
            out=folder/mode
            subprocess.run(['node','packages/player/cli.mjs',mode,'--input',str(src),'--out',str(out),*options],
                           cwd=root,check=True)
            file=out/'practice.html'
            standalone=folder/(mode+'.html')
            file.rename(standalone)
            p=open_page(browser,standalone)
            p.click('#play')
            p.wait_for_function('playing && position>0')
            if mode=='score':
                p.wait_for_function('api.tracks[0].name==="Bass" && api.playbackSpeed===.75')
            else:
                p.wait_for_selector('.wave svg')
                p.locator('#sections button').last.click()
                p.wait_for_function('position>=3')
            p.click('#loop')
            p.wait_for_function('looping')
            p.keyboard.press('z')
            p.wait_for_function("!$('stage').hidden && $('liveSource').textContent.length>0")
            if mode=='rehearsal':
                # The silent test recording must have only the bottom LEDs.
                p.wait_for_function("$('liveBars').getAttribute('d').split('M').length===6")
            p.click('#leaveLive')
            p.wait_for_function("$('stage').hidden && playing && looping")
            assert p.is_hidden('#error')
            p.context.close()
            print(mode, 'portable export OK')


def kit_page(browser):
    with tempfile.TemporaryDirectory() as work:
        out=Path(work)/'kit'
        # Deliberately move the second downbeat to check variable-tempo seeking.
        # The musical test uses the unmodified example at its actual tempo.
        example=root/'examples/gulyayu/kit.json'
        spec=json.loads(example.read_text())
        spec['barSeconds']=[0,3.15,6.1,9.3,12.25,15.2,18.1,21,24]
        for source in spec['sources']:
            if 'file' in source:
                source['file']=str(example.parent/source['file'])
        plan=Path(work)/'plan.json'
        plan.write_text(json.dumps(spec))
        subprocess.run(['node','packages/player/cli.mjs','kit','--input',str(plan),'--out',str(out)],cwd=root,check=True)
        page=out.joinpath('practice.html').rename(Path(work)/'band.html')
        for width in [1280,390]:
            p=open_page(browser,page,width)
            wait=p.wait_for_function
            wait('ready && api.tracks[0].name==="Upper guitar"')
            p.select_option('#backing','take1')
            p.locator('#sections button').last.click()
            wait('Math.abs(audio.currentTime-12.25)<.01 && Math.abs(api.tickPosition-15360)<5')
            assert p.evaluate('Math.abs(secondsAt(tickAt(13))-13)<.001')
            p.select_option('#backing','synth')
            p.locator('#sections button').first.click()
            p.click('#solo')
            p.click('#play')
            wait('playing && solo && position>20')
            p.select_option('#speed','0.75')
            p.select_option('#backing','take2')
            wait('backing && playing && !audio.paused && audio.readyState>1')
            p.locator('#sections button').last.click()
            p.click('#loop')
            wait('current===1 && looping && audio.currentTime>=12 && audio.currentTime<23')
            for skin in ['noir','tracker','paper','steel']:
                p.select_option('#skin',skin)
                wait('document.documentElement.dataset.skin==="'+skin+'" && playing && looping')
                assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
            p.click('#practice')
            wait('audioMode && playing && position>=15360')
            p.keyboard.press('5')
            wait('take===4 && version().name==="Minus guitars" && !audio.paused && audio.currentTime>=12')
            p.click('#notation')
            wait('!audioMode && backing && playing && current===1 && rate()===.75')
            p.keyboard.press('0')
            wait('!backing && playing && solo')
            p.click('#files')
            assert p.locator('#modal a[download$=".mid"]').count()==4
            assert p.locator('#modal a[download$=".gp"]').count()==1
            assert p.is_hidden('#error')
            p.context.close()
            print('Portable band kit OK',width)


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--mute-audio'])
        try:
            kit_page(browser)
            for width in [1280,390]:
                demo(browser,width)
                score_backing(browser,width)
                integrated_live(browser,width)
            exported_pages(browser)
            visualizer(browser)
            assert not errors,errors
        finally:
            print('Page errors',errors)
            browser.close()
