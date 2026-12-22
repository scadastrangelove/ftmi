import fs from 'node:fs';
import path from 'node:path';
import wav from 'wav-decoder';
import {MPEGDecoder} from 'mpg123-decoder';

// Analysis and audition share the very same samples. Keep one mono reference
// per source, even when two guides are derived from the same recording.
export const rate=16000;
// Multichannel and 24-bit bounces can use WAVE_FORMAT_EXTENSIBLE. The
// underlying decoder understands those samples with the basic PCM/float tag.
// Adapt only the private buffer. Never rewrite a source recording.
export function decodeWave(bytes){
  for(let i=12;i+8<=bytes.length;){
    const type=bytes.toString('ascii',i,i+4),size=bytes.readUInt32LE(i+4);
    if(type==='data'){
      if(i+8+size>bytes.length)throw Error('Truncated WAV data');
      break;
    }
    if(type==='fmt '&&size>=40&&bytes.readUInt16LE(i+8)===0xfffe){
      const subtype=bytes.readUInt32LE(i+32);
      if(![1,3].includes(subtype)||bytes.toString('hex',i+36,i+48)!=='00001000800000aa00389b71')
        throw Error('Unsupported extended WAV format');
      bytes.writeUInt16LE(subtype,i+8);
    }
    i+=8+size+(size%2);
  }
  return wav.decode.sync(bytes);
}

export async function decode(file) {
  if(!/\.(wav|mp3)$/i.test(file)||!fs.statSync(file).isFile())throw Error('Use a regular WAV or MP3 file');
  const bytes=fs.readFileSync(file);
  let audio;
  if (/\.wav$/i.test(file)) {
    audio=decodeWave(bytes);
  } else {
    const decoder=new MPEGDecoder({enableGapless:true});
    await decoder.ready;
    try { audio=decoder.decode(bytes); }
    finally { decoder.free(); }
    if(audio.errors?.length) throw Error('MP3 decode error in '+path.basename(file));
  }
  return toMono(audio);
}

export function toMono({channelData:channels,sampleRate}) {
  if(!channels.length || !(sampleRate>=8000) || !channels[0].length) throw Error('Empty or unsupported audio');
  // Average over input sample intervals when reducing the rate.
  const scale=sampleRate/rate;
  const mono=new Float32Array(Math.round(channels[0].length/scale));
  for(let i=0;i<mono.length;i++){
    const a=Math.floor(i*scale), b=Math.min(channels[0].length,Math.max(a+1,Math.floor((i+1)*scale)));
    let sum=0;
    for(const c of channels)for(let j=a;j<b;j++)sum+=c[j];
    mono[i]=sum/((b-a)*channels.length);
    if(!Number.isFinite(mono[i]))throw Error('Non-finite audio samples');
  }
  return mono;
}

export function encodeWave(samples,frames=samples.length) {
  const data=Buffer.alloc(44+frames*2);
  data.write('RIFF'); data.writeUInt32LE(data.length-8,4);
  data.write('WAVEfmt ',8); data.writeUInt32LE(16,16);
  data.writeUInt16LE(1,20); data.writeUInt16LE(1,22);
  data.writeUInt32LE(rate,24); data.writeUInt32LE(rate*2,28);
  data.writeUInt16LE(2,32); data.writeUInt16LE(16,34);
  data.write('data',36); data.writeUInt32LE(frames*2,40);

  for(let i=0;i<Math.min(samples.length,frames);i++){
    const value=Math.max(-1,Math.min(1,samples[i]));
    data.writeInt16LE(Math.round(32767*value),44+i*2);
  }
  return data;
}

export function preview(samples,frames) {
  const data=encodeWave(samples,frames);
  const peaks=new Array(720).fill(0);
  for(let i=0;i<Math.min(samples.length,frames);i++){
    const value=Math.max(-1,Math.min(1,samples[i]));
    const k=Math.floor(i*peaks.length/frames);
    peaks[k]=Math.max(peaks[k],Math.round(100*Math.abs(value)));
  }
  return {url:'data:audio/wav;base64,'+data.toString('base64'),peaks};
}
