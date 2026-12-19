// Browser resamples the microphone to 16 kHz. Each frame goes to the same
// recognizer for the whole run, including the last short frame on stop.
export async function capture(stream,push){
  const ctx=new AudioContext({sampleRate:16000});
  try {
    await ctx.resume();
    await ctx.audioWorklet.addModule('/capture.js');
    const src=ctx.createMediaStreamSource(stream);
    const node=new AudioWorkletNode(ctx,'capture');
    const run=crypto.randomUUID();
    let seq=0, closed=false, resolve, timer;
    const done=new Promise(r=>resolve=r);
    function finish(){
      if(closed)return;
      closed=true;
      clearTimeout(timer);
      push(new Int16Array(0),run,seq++,true);
      src.disconnect();node.disconnect();ctx.close();resolve();
    }
    node.port.onmessage=({data:f})=>{
      if(closed)return;
      if(!f){finish();return;}
      const pcm=Int16Array.from(f,x=>Math.round(32767*Math.max(-1,Math.min(1,x))));
      push(pcm,run,seq++,false);
    };
    src.connect(node);node.connect(ctx.destination);
    return ()=>{
      setTimeout(()=>node.port.postMessage('end'),200);
      timer=setTimeout(finish,2500);
      return done;
    };
  }catch(e){ctx.close();throw e;}
}
