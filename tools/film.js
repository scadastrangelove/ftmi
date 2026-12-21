// Offline film compositor. Each call is addressed by frame, including the
// actual score and waveform display. Rendering speed never changes timing.
window.film = (()=>{
  const canvas=document.createElement('canvas');
  canvas.width=1920;
  canvas.height=1080;
  const c=canvas.getContext('2d',{alpha:true});
  const bg='#0D1016', ink='#FCFCFF', teal='#00EBD0', orange='#FF572B', soft='#A1ACB7';
  const questions=[
    ['NO','TABS?'],
    ['REHEARSAL','TONIGHT?'],
    ['WRONG','GENRE?'],
    ['A HUNDRED STEMS','NO SESSION?'],
    ['YOUR DAW WON’T','TALK TO YOUR AGENT?']
  ];
  const answers=[
    ['Play along', 'Suno edit   /   Lead guitar'],
    ['Loop the hard part', 'Artist mix   /   Bar 24'],
    ['Follow the drums', 'Artist mix   /   Same loop'],
    ['Go heavier', 'Heavy   /   Drop C'],
    ['Move the accents', 'Progressive   /   Same bar']
  ];
  const px=(x,y,w,h,color)=>{c.fillStyle=color;c.fillRect(x,y,w,h)};
  const norm=x=>Math.min(1,Math.max(0,x));
  const ease=x=>1-Math.pow(1-norm(x),4);
  const smooth=x=>norm(x)**2*(3-2*norm(x));
  const mix=(a,b,k)=>a+(b-a)*k;
  const mono=(s,x,y,sz=26,color=ink,align='left')=>{
    c.font='bold '+sz+'px Menlo, monospace';
    c.textAlign=align;c.fillStyle=color;c.fillText(s,x,y);c.textAlign='left';
  };
  const path=(p,x,y,k,color)=>{
    c.save();c.translate(x,y);c.scale(k,k);c.fillStyle=color;c.fill(p,'evenodd');c.restore();
  };
  const type=(s,x,y,w,h,color,slant=.23)=>{
    c.save();c.fillStyle=color;c.font='900 260px "Arial Black", sans-serif';
    c.letterSpacing='-13px';
    const m=c.measureText(s);
    c.translate(x,y+h);c.transform(1,0,-slant,1,0,0);
    c.scale(w/m.width,h/m.actualBoundingBoxAscent);
    c.fillText(s,0,0);c.restore();
  };
  function title(s,x,y,sz=94,color=ink){
    c.save();c.fillStyle=color;c.translate(x,y);c.transform(1,0,-.21,1,0,0);
    c.font='900 '+sz+'px "Arial Black", sans-serif';c.letterSpacing=(-.047*sz)+'px';
    c.fillText(s,0,0);c.restore();
  }
  let info,letters,protocol,slogan,sec,levels,pulse,view=-1;
  async function init(data){
    info=data;
    info.shots=await Promise.all(data.shots.map(async url=>{
      const img=new Image();img.src=url;await img.decode();return img;
    }));
    letters=info.logo.letters.map(d=>new Path2D(d));
    protocol=new Path2D(info.logo.protocol);
    slogan=info.logo.slogan.map(d=>new Path2D(d));
    canvas.style.cssText='position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:500;';
    document.documentElement.appendChild(canvas);
    const style=document.createElement('style');
    style.textContent=[
      'html body{position:absolute!important;left:57px;right:57px;top:125px;height:509px!important;margin:0!important;--edge:9px!important}',
      'html body header{height:44px!important}',
      'html body #session{min-height:56px!important;padding-top:5px!important}',
      'html body #session .song,html body #session #spectrum{height:46px!important}',
      'html body #session #recLabel{line-height:42px!important}',
      'html body #facts{gap:4px!important;font-size:12px!important}',
      'html body #facts span+span:before{margin-right:4px!important}',
      'html body .transport{padding-block:3px 6px!important;min-height:48px!important}',
      'html body #session h1{font-size:21px!important}',
      'html body #session #backingTools{flex-basis:auto!important}',
      'html body #session{flex-wrap:nowrap!important}',
      'html body #session #spectrum{display:none!important}',
      'html body #session #editions button{padding-inline:7px!important}',
      'html body main{grid-template-columns:1fr!important;margin:0 8px 8px!important}',
      'html body main aside,html body footer,html body #note,html body #mixNote{display:none!important}',
      'html body main .toolbar{min-height:42px!important;padding:4px 8px!important}',
      'html body .take .wave{height:31px!important}',
      'html body button.take{min-height:38px!important;height:38px!important;margin-bottom:3px!important;padding-block:2px!important;grid-template-columns:22px 176px 1fr 22px!important}',
      'html body .take .copy small{display:none}',
      'html body .mixHeader{min-height:31px!important;padding:1px 3px 4px!important}',
      'html body #mixer{padding-bottom:0!important}',
      'html body #paper,html body #mixer{scrollbar-width:none!important}',
      'html body #paper{margin-bottom:5px!important}',
      'html body #score .at-cursor-beat{background:#ff572b!important;transition:none!important}',
      'html body #score .at-cursor-bar{background:rgba(0,235,208,.16)!important}'
    ].join('');
    document.head.appendChild(style);
  }
  function mark(x,y,size,color,tip,pose){
    // FTMI Live's Flip motion. Interpolate both ends of each measured
    // column into the exact rows of the supplied vector mark.
    c.save();c.translate(x,y);c.scale(size,size);
    const rows=[9,9,16,9,7],base=[2,0,0,0,2];
    for(let i=0;i<5;i++){
      const live=1+14*levels[i]**2.5;
      const height=Math.round(mix(live,rows[i],pose));
      for(let j=Math.round(base[i]*pose);j<height;j++)
        px(i*77,(15-j)*33.5,68,25,height===16&&j===15?tip:color);
    }
    c.restore();
  }
  function wordmark(x,y,k,color,symbol,protocolOpacity=1){
    letters.forEach(p=>path(p,x,y,k,color));
    c.save();c.globalAlpha*=protocolOpacity;path(protocol,x,y,k,symbol);c.restore();
  }
  function texture(){
    px(0,0,1920,1080,bg);
    const g=c.createRadialGradient(1510,420,0,1510,420,1050);
    g.addColorStop(0,'rgba(24,56,60,.37)');g.addColorStop(1,'rgba(13,16,22,0)');
    px(0,0,1920,1080,g);
    for(let x=90;x<1920;x+=48)for(let y=72;y<1070;y+=48)px(x,y,2,2,'#283139');
  }
  function question(q,t){
    const [top,bottom]=questions[q];
    texture();
    const widths=[[463,1020],[1215,1085],[1165,1130],[1225,1070],[1150,1230]][q];
    const heights=[[202,231],[146,166],[185,212],[106,137],[108,100]][q];
    const start=(1080-heights[0]-heights[1]-31)/2;
    const dx=(1-ease(t/.18))*22;
    for(let i=0;i<5;i++)px(105+72*i,99,59,9,i===q?teal:'#38424B');
    mono('0'+(q+1)+'   /   05',105,170,28);
    type(top,88-dx,start,widths[0],heights[0],ink);
    c.save();
    const pct=ease((t-.05)/.21);
    c.globalAlpha=.85+.15*pct;
    type(bottom,92+55*(1-pct),start+heights[0]+37,widths[1],heights[1],teal);
    c.restore();
    // Five response bands at the right echo the symbol before each sting.
    for(let i=0;i<5;i++){
      const h=Math.round(3+levels[i]*9+pulse*2.7);
      for(let j=0;j<16;j++){
        const color=j>=h?'#1B2B30':j===h-1&&h>=12?orange:j===h-1?teal:'#067C76';
        px(1430+83*i,887-j*46,72,34,color);
      }
    }
    mono('GULYAYU',105,986,29,soft);
    px(284,975,1107,2,'#35424B');
    for(let i=0;i<4;i++)px(1430+104*i,963,92,23,i===Math.floor(sec/info.beat)%4?teal:'#264145');
  }
  function sting(t){
    px(0,0,1920,1080,teal);
    const k=1.025+.05*pulse;
    c.save();c.translate(960,540);c.scale(k,k);c.translate(-768,-264);
    mark(0,0,1,bg,orange,smooth(t/.19));
    wordmark(440,147,1,bg,bg,ease(t/.2));
    c.restore();
  }
  const raf=()=>new Promise(r=>requestAnimationFrame(r));
  async function livePlayer(n,t){
    const first=view!==n;
    if(first){
      view=n;
      refreshPlay(false);
      const mix=[0,2,2,3,5][n], notation=n===0||n===2;
      if(notation===audioMode)changeMode(!notation);
      setSkin(['noir','steel','steel','tracker','tracker'][n]);
      markA=markB=null;looping=false;
      switchTrack(mix,'band',false);
      if(notation){
        api.settings.display.barsPerRow=2;
        api.settings.display.startBar=n===0?21:23;
        api.settings.display.barCount=2;
        api.settings.display.lastSystemFillThreshold=0;
        api.settings.display.scale=n===0?1.36:1.87;
        api.settings.display.padding=[19,n===0?23:27,19,6];
        api.updateSettings();
        pickPart(n===0?1:3);
      }
      if(n===1||n===2){markA=69*unit;markB=72*unit;looping=true}
      if(n>=3){markA=108*unit;markB=111*unit;looping=true}
      updateLoop();
      seek([60,69,69,108,108][n]*unit);
      await new Promise(r=>setTimeout(r,310));
      refreshPlay(true);
    }
    const source=[60,69,69,108,108][n];
    updatePosition((source+t)*unit);
    if(!audioMode){
      await raf();await raf();
      const pane=$('paper'), bar=pane.querySelector('.at-cursor-bar');
      if(!bar)throw Error('Missing notation cursor');
      const rect=bar.getBoundingClientRect();
      const delta=rect.top-pane.getBoundingClientRect().top;
      const margin=(pane.clientHeight-rect.height)/2;
      if(Math.abs(delta-margin)>2)pane.scrollTop+=delta-margin;
    }
    const [answer,detail]=answers[n];
    texture();
    title(answer,91,137,94);
    mono(detail.toUpperCase(),1826,119,30,teal,'right');
    px(91,167,1738,3,'#334049');
    px(91,167,1738*t/(n===0?6:3),3,teal);
    c.clearRect(91,200,1738,814);
  }
  function sceneTitle(label,right,accent=teal){
    texture();
    title(label,94,152,94);
    mono(right,1818,133,30,accent,'right');
    px(96,194,1728,3,'#35424B');
  }
  function multitrack(t){
    const midi=t>=3;
    const x0=445,w=1354,phase=(t%3)/3;
    const rows=midi?info.parts:info.waves;
    const names=midi?['RHYTHM','LEAD','BASS','DRUMS']:['GUITARS','BASS','DRUMS'];
    const height=midi?152:202;
    const colors=midi?['#00EBD0','#80D2FF','#FFC466','#FF7758']:['#00EBD0','#FFC466','#FF7758'];
    sceneTitle(midi?'Four editable parts':'Three source stems',midi?'GULYAYU   /   MIDI':'GULYAYU   /   AUDIO');
    for(let j=0;j<4;j++)mono(String(j+1).padStart(2,'0'),x0+w*j/4,275,26,soft);
    for(let i=0;i<rows.length;i++){
      const top=300+i*height,mid=top+height/2-5,tint=colors[i];
      px(98,top,1720,height-10,'#161F27');
      px(98,top,7,height-10,tint);
      mono('0'+(i+1),136,mid+11,31,tint);
      mono(names[i],208,mid+12,36);
      for(let j=0;j<=16;j++)px(x0+j*w/16,top,2,height-10,j%4?'#26303A':'#3B4954');
      const row=rows[i];
      if(midi){
        const pitches=Array.from(new Set(row.map(n=>n[2]))).sort((a,b)=>a-b);
        const size=Math.min(23,(height-44)/pitches.length);
        for(const [a,b,p] of row){
          const y=mid+((pitches.length-1)/2-pitches.indexOf(p))*size;
          const current=a<=phase*3&&b>=phase*3;
          px(x0+a*w/3,y-size*.41,Math.max(10,(b-a)*w/3-4),size*.82,current?ink:tint);
        }
      }else{
        for(let j=0;j<row.length;j++){
          const h=Math.max(2,row[j]*(height-32));
          px(x0+j*w/row.length,mid-h/2,1.9,h,tint);
        }
      }
    }
    const x=x0+w*phase;
    px(x-2,292,4,height*rows.length+4,ink);
    px(x-8,292,16,10,ink);
    mono(midi?'01:57 — 02:00':'01:54 — 01:57',98,997,28,soft);
    mono('80 BPM    /    4/4',1818,997,28,soft,'right');
  }
  function daw(t){
    const isLogic=t>=3;
    const img=info.shots[isLogic?1:0];
    const dt=t%3;
    sceneTitle(isLogic?'Ask your agent':'Edit MIDI and WAV',
      isLogic?'GULYAYU   /   LOGIC PRO + MCP':'KRICHI   /   REAPER');
    // Pan across each real arrange view. Keep the track controls readable.
    const x=96,y=222,w=1728,h=660;
    const a=smooth(dt/3);
    const scale=w/img.width*(isLogic?1+.13*(1-a):1+.09*a);
    const travel=img.height*scale-h;
    const scroll=travel*(isLogic?.04+.58*a:.04+.50*a);
    c.save();c.beginPath();c.rect(x,y,w,h);c.clip();
    c.drawImage(img,x-(isLogic?0:12*a),y-scroll,img.width*scale,img.height*scale);
    c.restore();
    const s=info.logic;
    px(96,905,1728,100,'#172129');
    px(96,905,8,100,teal);
    if(isLogic&&dt<1.125){
      mono('YOU',137,970,38,teal);
      mono('How many tracks? What tempo?',357,970,42,ink);
    }else{
      mono(isLogic?'logic_project':'Krichi.rpp',137,970,41,teal);
      const msg=isLogic?s.track_count+' TRACKS    /    '+s.bpm+' BPM    /    '+s.sample_rate_hz/1000+
        ' kHz    /    '+s.meter_numerator+'/'+s.meter_denominator:'2 WAV TRACKS    /    11 MIDI PARTS';
      mono(msg,1780,968,35,ink,'right');
    }
    px(96,1005,1728*dt/3,4,teal);
  }
  function credits(t){
    texture();
    const rows=['Interactive tabs & scores','Rehearsal loops & stems','MIDI arrangements','Logic Pro MCP','FTMI Live'];
    const selected=Math.min(rows.length-1,Math.floor(t/2.25));
    // Keep both the URL and the QR completely still, including the quiet zone.
    const size=info.qr.length, cell=Math.floor(488/size);
    const side=cell*size, left=1819-side, top=408-Math.round(side/2);
    px(left,top,side,side,'#fff');
    info.qr.forEach((row,i)=>row.forEach((bit,j)=>{
      if(bit)px(left+j*cell,top+i*cell,cell,cell,'#070a0d');
    }));
    mono('SCAN TO OPEN',left+side/2,top+side+58,30,teal,'center');
    const k=.405;
    const flip=Math.max(1-smooth((t%3-1.03)/.22),smooth((t%3-2.85)/.15),smooth((t-11.12)/.15));
    mark(105,72,k,teal,orange,flip);
    wordmark(105+440*k,72+147*k,k,ink,teal);
    for(let i=0;i<rows.length;i++){
      const y=390+i*90,on=i===selected;
      for(let j=0;j<5;j++){
        const count=on?Math.round(1+levels[j]*3+pulse):1;
        for(let l=0;l<count;l++)px(108+14*j,y-9-l*10,10,7,on?(l===4?orange:teal):'#53616a');
      }
      title(rows[i],213,y,66,on?teal:ink);
    }
    px(104,835,1714,3,'#334049');
    mono(info.repo.replace('https://',''),98,956,77,teal);
  }
  function ending(t){
    px(0,0,1920,1080,bg);
    if(t<2.625){
      // Three attacks over the unplug and the first rise in the amp.
      const shock=1-smooth(t/.35);
      const nudge=shock*Math.sin(t*84)*80;
      const lines=[['THEY SAY',.00,189,190,1030,133],['YOU CAN’T',.375,175,383,1500,184],
                   ['DO THAT',.75,175,628,1440,208]];
      for(let i=0;i<3;i++){
        const [txt,start,x,y,w,h]=lines[i];
        if(t<start)continue;
        const kick=1-ease((t-start)/.155);
        type(txt,x+kick*50+nudge,y,w,h,i===2?orange:i===1?ink:teal);
      }
      if(shock>.01){
        for(let j=0;j<9;j++){
          const y=175+j*52;
          c.drawImage(canvas,0,y,1920,9,shock*125*Math.sin(j+37*t),y,1920,9);
        }
      }
      const energy=levels.reduce((a,b)=>a+b)/5;
      for(let j=0;j<5;j++){
        const n=Math.floor(1+levels[j]*10+energy*4);
        for(let m=0;m<n;m++)px(1721+20*j,835-m*31,15,23,m===n-1?orange:'#284848');
      }
      return;
    }
    // Start and destination of each initial. Resolve into the kit outlines
    // before bringing in the mark, punctuation and exact two-part tagline.
    const from=[104,478,774,1263], offsets=[0,243,382,649], widths=[245,195,322,145];
    const tails=['K','HE','USIC','NDUSTRY'];
    const lens=[76,156,302,509];
    const lead=[90,88,122,50];
    const k=1.02,ox=(1920-1537*k)/2,oy=(1080-527.5*k)/2;
    const wx=ox+440*k,wy=oy+112*k;
    if(t<6){
      const blend=smooth((t-4.05)/.44);
      const spread=smooth((t-4.50)/1.44);
      for(let i=0;i<4;i++){
        const x=from[i];
        c.save();c.globalAlpha=1-blend;
        if(i===0){
          c.save();c.translate(x+65,610);c.transform(1,0,-.196,1,0,0);
          px(0,-145,135,145,ink);c.restore();
          type(tails[i],x+207,465,89,145,ink,.196);
        }else type(tails[i],x+lead[i]-18,465,lens[i],145,ink,.196);
        c.restore();
        const a=smooth((t-4.5-i*.055)/1.25);
        const left=mix(x,wx+offsets[i]*k,a),top=mix(465,wy,a);
        c.save();c.translate(left,top);
        c.scale(mix((lead[i]-7)/widths[i],k,a),mix(145/234,k,a));
        c.translate(-offsets[i],0);
        c.fillStyle=spread>.8?ink:teal;c.fill(letters[i]);
        c.restore();
      }
      return;
    }
    const dt=t-6;
    // Hit the phrase entries before the signature moves to the end card.
    const flip=at=>smooth((dt-at+.15)/.15)*(1-smooth((dt-at-1.08)/.22));
    const pose=Math.max(smooth(dt/.21)*flip(.15),flip(3),smooth((dt-5.85)/.15));
    mark(ox,oy,k,teal,orange,pose);
    wordmark(wx,wy,k,ink,teal,ease(dt/.3));
    for(let i=0;i<slogan.length;i++){
      const dx=info.logo.offsets[i];
      const reveal=ease((dt-(dx<649?1.5:3)-dx%590/4200)/.18);
      if(!reveal)continue;
      c.save();c.globalAlpha=reveal;
      path(slogan[i],wx+k*dx,oy+k*386+22*(1-reveal),k,ink);
      c.restore();
    }
  }
  // Two bars of the artist mix. The opening and closing poses also provide
  // a complete poster when motion is disabled or a client shows frame one.
  function cover(frame){
    if(canvas.width!==1440){canvas.width=1440;canvas.height=464}
    const t=frame/info.fps;
    levels=info.bands[frame];
    px(0,0,1440,464,bg);
    const g=c.createRadialGradient(216,236,0,216,236,620);
    g.addColorStop(0,'#0D2328');g.addColorStop(1,bg);
    px(0,0,1440,464,g);
    for(let x=28;x<1440;x+=32)for(let y=24;y<464;y+=32)px(x,y,2,2,'#203036');
    const pose=Math.max(1-smooth((t-1.10)/.30),smooth((t-5.73)/.23));
    mark(73,50,.69,teal,orange,pose);
    wordmark(380,114,.68,ink,teal);
    slogan.forEach((p,i)=>path(p,380+info.logo.offsets[i]*.68,301,.68,ink));
    const x=1277,y=200,r=74;
    c.fillStyle=teal;c.beginPath();c.arc(x,y,r,0,2*Math.PI);c.fill();
    c.fillStyle=bg;c.beginPath();c.moveTo(x-19,y-32);c.lineTo(x+33,y);
    c.lineTo(x-19,y+32);c.closePath();c.fill();
    mono('1:09',x,340,36,ink,'center');
    return canvas.toDataURL('image/png');
  }
  async function draw(frame){
    sec=frame/info.fps;
    levels=info.bands[frame];
    pulse=Math.exp(-5*(sec/info.beat%1));
    c.resetTransform();c.globalAlpha=1;
    const t=sec%9,q=Math.floor(sec/9);
    if(sec>=57)credits(sec-57);
    else if(sec>=45)ending(sec-45);
    else if(t<2.25)question(q,t);
    else if(t<3)sting(t-2.25);
    else if(q<3){
      const n=q===0?0:q===1?(t<6?1:2):(t<6?3:4);
      await livePlayer(n,n===0?t-3:t%3);
      return null;
    }else if(q===3)multitrack(t-3);
    else daw(t-3);
    return canvas.toDataURL('image/jpeg',.965);
  }
  return {init,draw,cover};
})();
