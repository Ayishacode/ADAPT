// Keep a continuous PCM clock. Send small frames to the main thread.
class Capture extends AudioWorkletProcessor {
  constructor(){
    super();
    this.buf=new Float32Array(2048);
    this.n=0;
    this.done=false;
    this.port.onmessage=()=>{
      this.done=true;
      if(this.n) this.port.postMessage(this.buf.slice(0,this.n));
      this.port.postMessage(null);
    };
  }
  process(inputs){
    if(this.done) return false;
    const block=inputs[0][0];
    if(block) for(const x of block){
      this.buf[this.n++]=x;
      if(this.n===this.buf.length){this.port.postMessage(this.buf);this.n=0;}
    }
    return true;
  }
}
registerProcessor('capture',Capture);
