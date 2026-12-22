'use strict';

// FTMI Live is a second view of the existing transport. It never starts a voice.
function setupLive(){
  const stage=$('stage'), art=$('liveArt'), bars=$('liveBars'), tip=$('livePeak');
  const words=[...art.querySelectorAll(':scope > g')];
  const transforms=words.map(g=>g.getAttribute('transform'));
  const ease=x=>{x=clamp(x,0,1);return x*x*(3-2*x)};
  const edges=[0,5,9,14,19,24], rows=[9,9,16,9,7], floor=[2,0,0,0,2];
  const levels=new Float32Array(5);
  let icon=false, key='', lastTime=0, hideTimer, previousFocus, native=false;
  let input=null, meter=null, bins, hz, local, inactive=[];
  let stream=null, monitor=null;
  const setText=(id,text)=>{if($(id).textContent!==text)$(id).textContent=text};
  function resize(){
    const stacked=!icon&&stage.clientHeight>stage.clientWidth*.91;
    art.classList.toggle('icon',icon);
    art.setAttribute('viewBox',icon?'0 0 376 528':stacked?'0 0 1098 1152':'0 0 1538 528');
    for(const node of [bars,tip])node.setAttribute('transform',stacked?'translate(305 0) scale(1.3)':'translate(0 0)');
    words.forEach((g,i)=>g.setAttribute('transform',stacked?'translate(0 '+(i===0?809:1083)+')':transforms[i]));
    $('liveLogo').setAttribute('aria-pressed',!icon);
    $('liveIcon').setAttribute('aria-pressed',icon);
  }
  function wake(){
    if(stage.hidden)return;
    stage.classList.remove('idle');
    clearTimeout(hideTimer);
    hideTimer=setTimeout(()=>{
      if(playing&&!stage.querySelector(':focus-visible:not(#stage)')&&!stage.querySelector(':active'))
        stage.classList.add('idle');
    },2300);
  }
  function detach(){
    if(input&&meter)try{input.disconnect(meter)}catch{}
    input=meter=null;
  }
  function close(){
    if(stage.hidden)return;
    clearTimeout(hideTimer);
    detach();
    if(stream){
      stream.getTracks().forEach(track=>track.stop());
      monitor.close().catch(()=>{});
      stream=monitor=null;
    }
    if(document.fullscreenElement===stage)document.exitFullscreen().catch(()=>{});
    native=false;stage.hidden=true;
    inactive.forEach(el=>el.inert=false);inactive=[];
    previousFocus?.focus({preventScroll:true});
    requestAnimationFrame(follow);
  }
  function toggleStage(){
    if(!stage.hidden){close();return}
    previousFocus=document.activeElement;
    inactive=[...document.body.children].filter(el=>el!==stage&&!el.inert&&!el.matches('script,style'));
    inactive.forEach(el=>el.inert=true);
    stage.hidden=false;stage.focus({preventScroll:true});
    // Long files skip offline decoding. Capture only this media element,
    // with no microphone, destination or effect on the existing output.
    if(audioOnly&&!local&&audio?.captureStream&&window.AudioContext){
      try{
        stream=audio.captureStream();
        monitor=new AudioContext();
        monitor.resume().catch(()=>{});
      }catch{stream=null}
    }
    resize();wake();draw();
    // Fixed positioning also fills the viewport in webviews without Fullscreen.
    if(stage.requestFullscreen)stage.requestFullscreen({navigationUI:'hide'}).catch(()=>{});
  }
  document.addEventListener('fullscreenchange',()=>{
    if(document.fullscreenElement===stage){
      if(stage.hidden){document.exitFullscreen().catch(()=>{});return}
      native=true;resize();
    }
    else if(native)close();
  });
  window.addEventListener('resize',()=>{if(!stage.hidden)resize()});
  stage.onpointermove=stage.onpointerdown=stage.onfocusin=wake;
  stage.onkeydown=e=>{
    wake();
    if(e.key===' '&&e.target.matches('button'))e.stopPropagation();
  };
  $('live').onclick=toggleStage;
  $('leaveLive').onclick=close;
  $('liveIcon').onclick=()=>{icon=true;resize()};
  $('liveLogo').onclick=()=>{icon=false;resize()};
  $('liveFlip').onclick=art.onclick=flipLogo;
  $('livePlay').onclick=()=>{toggle();stage.focus()};
  $('liveLoop').onclick=()=>{toggleLoop();stage.focus()};
  $('cadence').onchange=()=>stage.focus();
  $('liveSeek').oninput=e=>seek(Number(e.target.value)*end/100000);
  $('liveSeek').onchange=()=>stage.focus();
  if(audioOnly&&!song.bpm){$('cadence').value='0';$('cadence').disabled=true}

  // In portable recordings compute five energy envelopes on the decoded PCM.
  // Leave native playback untouched, even when the file is opened offline.
  function analyze(pcm){
    const samples=pcm.getChannelData(0), step=Math.round(pcm.sampleRate/40);
    const coeff=[135,360,1140,4400].map(f=>1-Math.exp(-2*Math.PI*f/pcm.sampleRate));
    const lp=new Float64Array(4), power=new Float64Array(5);
    local=new Uint8Array(5*Math.ceil(samples.length/step));
    for(let n=0;n<samples.length;n++){
      const x=samples[n];
      let prev=0;
      for(let j=0;j<4;j++){
        lp[j]+=coeff[j]*(x-lp[j]);
        power[j]+=(lp[j]-prev)**2;
        prev=lp[j];
      }
      power[4]+=(x-prev)**2;
      if((n+1)%step===0||n===samples.length-1){
        for(let i=0;i<5;i++){
          local[Math.floor(n/step)*5+i]=clamp(Math.round(15*(1+Math.log10(power[i]/step+1e-10)/5)),0,15);
          power[i]=0;
        }
      }
    }
  }
  function monitorLevels(){
    // alphaTab 1.9 uses a new ScriptProcessorNode on each play. Tap its
    // rendered output in parallel so solo, rests and arrangement changes count.
    const node=audioOnly
      ? input||(stream?.getAudioTracks().length?monitor.createMediaStreamSource(stream):null)
      : Object.values(api?.player?.output||{}).find(n=>n instanceof AudioNode&&'onaudioprocess' in n);
    if((node||null)!==input){
      detach();
      if(node){
        meter=node.context.createAnalyser();
        meter.fftSize=2048;meter.smoothingTimeConstant=.5;
        bins=new Float32Array(meter.frequencyBinCount);
        hz=[32,135,360,1140,4400,15500].map(f=>Math.min(bins.length,Math.round(f*meter.fftSize/node.context.sampleRate)));
        node.connect(meter);input=node;
      }
    }
    if(!meter)return;
    meter.getFloatFrequencyData(bins);
    for(let i=0;i<5;i++){
      let max=-Infinity;
      for(let j=hz[i];j<hz[i+1];j++)max=Math.max(max,bins[j]);
      levels[i]=clamp((max+84)/63,0,1);
    }
  }
  function measure(){
    levels.fill(0);
    if(!recorded()||(audioOnly&&!local)){monitorLevels();return}
    if(input)detach();
    if(audioOnly){
      const n=Math.min(local.length/5-1,Math.floor(position*40));
      for(let i=0;i<5;i++)levels[i]=local[5*n+i]/15;
      return;
    }
    if(kit){
      const wave=song.peaks[version().id+'-band'];
      const j=Math.floor(secondsAt(position)/song.duration*wave.length);
      for(let i=0;i<5;i++)levels[i]=Math.sqrt((wave[j+i-2]||0)/100);
      return;
    }
    if(!bands)return;
    // Interpolate the actual 24-band listening copy at the media clock.
    const f=clamp(position/unit*10-.5,0,bands.length/12-1);
    const first=Math.floor(f), next=Math.min(first+1,bands.length/12-1);
    const amp=(k,j)=>(bands[12*k+(j>>1)]>>(j%2?0:4))&15;
    for(let i=0;i<5;i++){
      let sum=0;
      for(let j=edges[i];j<edges[i+1];j++){
        const a=amp(first,j);
        sum+=a+(amp(next,j)-a)*(f-first);
      }
      levels[i]=clamp(sum/(edges[i+1]-edges[i])/12,0,1);
    }
  }
  function draw(){
    if(stage.hidden)return;
    const now=performance.now();
    const moving=playing&&!reduceMotion.matches;
    const label=recorded()?(audioOnly?'Recording':version().name+' / '+partName[stem]):
      'Score synth / '+(solo?score().tracks[part]?.name:score().name);
    setText('liveSource',song.title+' · '+label);
    setText('liveTime',$('counter').textContent);
    setText('livePlay',playing?'Pause':'Play');
    $('livePlay').disabled=$('play').disabled;
    $('liveLoop').setAttribute('aria-pressed',looping);
    $('liveSeek').value=$('seek').value;
    $('liveSeek').setAttribute('aria-valuetext',$('counter').textContent);
    if(!playing&&stage.classList.contains('idle'))wake();
    if(now-lastTime<16&&moving)return;
    lastTime=now;
    if(moving)measure();else if(input)detach();
    const every=Number($('cadence').value);
    let pose=moving?0:1;
    if(moving&&every){
      let phase=position*song.bpm/60%(every*4),length=every*4;
      if(!audioOnly){
        const map=score().bars, first=Math.floor(at(map,position)/every)*every;
        phase=(position-map[first].start)/960;
        length=map[first+every]?(map[first+every].start-map[first].start)/960:Infinity;
      }
      pose=Math.max(1-ease((phase-1.42)/.3),ease((phase-length+.2)/.2));
    }
    const age=(now-forcedAt)/1000;
    if(age<1.32&&!reduceMotion.matches)
      pose=age<.15?ease(age/.15):Math.max(pose,1-ease((age-1.04)/.28));
    let path='',peak=false;
    for(let i=0;i<5;i++){
      const live=1+14*levels[i]**2;
      const top=Math.round(live+(rows[i]-live)*pose);
      for(let j=Math.round(floor[i]*pose);j<top;j++){
        if(j===15){peak=true;continue}
        path+='M'+(i*77)+' '+((15-j)*33.5)+'h68v25h-68Z';
      }
    }
    if(key!==path+peak){
      key=path+peak;bars.setAttribute('d',path);
      tip.style.display=peak?'':'none';
    }
  }
  return {draw,analyze,toggle:toggleStage,close,wake};
}
