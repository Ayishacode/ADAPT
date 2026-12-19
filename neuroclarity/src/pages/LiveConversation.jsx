import { useState, useEffect, useRef, useCallback } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Square, MessageCircle, BarChart2, Send, Mic, MicOff, Loader } from 'lucide-react';

import LiveAnalysis from './LiveAnalysis';
import {capture} from '../capture';
const API_BASE = '';
const NUM_BARS=14;

function describe(status) {
  if(status==='ignored')return ['Excluded from scoring',null,null];
  if(status==='review')return ['Check wording',null,null];
  if(status==='topic_shift')return ['Topic changed','#ac212a','#fee2e2'];
  if(status==='on_topic'||status==='initializing')return ['On topic','#10673e','#dcfce7'];
  return [status==='disabled'?'Tracking off':status==='skipped'?'Too short to compare':'Ready',null,null];
}

export function UtteranceRow({entry,correct,locked}) {
  const [editing,setEditing]=useState(false);
  const [draft,setDraft]=useState(entry.text);
  const [label,color,bg]=describe(entry.topic_status);
  return <div style={{borderBottom:'1px solid #e8e3dc',padding:'13px 0',lineHeight:1.5,overflowWrap:'anywhere'}}>
    {editing ? <form onSubmit={e=>{
      e.preventDefault();
      if(draft.trim()&&!locked){correct(entry.row_id,draft.trim());setEditing(false);}
    }}>
      <textarea aria-label="Correct wording" className="input" rows={3} style={{width:'100%',height:'auto'}} value={draft} onChange={e=>setDraft(e.target.value)}/>
      <button className="btn btn-primary" disabled={locked||!draft.trim()}>Apply correction</button>
      <button type="button" className="btn btn-ghost" onClick={()=>setEditing(false)}>Cancel</button>
    </form> : <div>{entry.text}</div>}
    <div style={{display:'flex',alignItems:'center',gap:10,marginTop:5,fontSize:12}}>
      <b style={{color:color||'inherit',background:bg||'none',padding:'3px 9px',borderRadius:12}}>{label}</b>
      {entry.edited && <small>Reviewed</small>}
      {correct && !editing && <span style={{marginLeft:'auto'}}>
        {entry.topic_status==='ignored' ? <button className="btn btn-ghost" disabled={locked} onClick={()=>correct(entry.row_id,entry.text)}>Restore</button> :
          <button className="btn btn-ghost" disabled={locked} onClick={()=>correct(entry.row_id,entry.text,true)}>Ignore</button>}
        <button className="btn btn-ghost" disabled={locked} onClick={()=>{setDraft(entry.text);setEditing(true);}}>Edit</button>
      </span>}
      {entry.similarity_score!=null && <span>Topic {entry.topic_number} · Prior context {entry.similarity_score.toFixed(3)}</span>}
    </div>
  </div>;
}

function TopicIndicator({status,backendReady}){
  const [label,color,bg]=describe(status);
  return <div role="status" style={{background:bg||'transparent',color:color||'inherit',borderRadius:16,padding:'10px 16px',fontWeight:700}}>
    {color && '● '}{backendReady?label:'Connecting…'}
  </div>
}

// ── Volume waveform ───────────────────────────────────────────────────────────
function VolumeWaveform({ stream }) {
  const [bars, setBars] = useState(Array(NUM_BARS).fill(4));
  const rafRef = useRef(null);
  const ctxRef = useRef(null);

  useEffect(() => {
    if (!stream) {
      cancelAnimationFrame(rafRef.current);
      if (ctxRef.current) { ctxRef.current.close(); ctxRef.current = null; }
      setBars(Array(NUM_BARS).fill(4));
      return;
    }
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      ctxRef.current = ctx;
      const src = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 64;
      src.connect(analyser);
      const data = new Uint8Array(analyser.frequencyBinCount);
      const step = Math.max(1, Math.floor(data.length / NUM_BARS));
      const tick = () => {
        analyser.getByteFrequencyData(data);
        setBars(Array.from({ length: NUM_BARS }, (_, i) => {
          const v = data[Math.min(i * step, data.length - 1)] / 255;
          return Math.max(4, Math.round(v * 44));
        }));
        rafRef.current = requestAnimationFrame(tick);
      };
      tick();
      return () => { cancelAnimationFrame(rafRef.current); ctx.close(); ctxRef.current = null; };
    } catch { /* no AudioContext */ }
  }, [stream]);

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 3, height: 48 }}>
      {bars.map((h, i) => (
        <div key={i} style={{
          width: 5, height: h, borderRadius: 3,
          background: stream ? 'var(--blue)' : '#ccc',
          transition: stream ? 'height 0.06s' : 'height 0.4s, background 0.3s',
        }} />
      ))}
    </div>
  );
}

// ── Main ──────────────────────────────────────────────────────────────────────
export default function LiveConversation() {
  const nav = useNavigate();
  const {state} = useLocation();
  const [conversation] = useState(() => crypto.randomUUID());
  const enabled = state?.enabled?.offtopic !== false;
  const initial = state?.topic || '';

  const [seconds,      setSeconds]      = useState(0);
  const [running,      setRunning]      = useState(false);
  const [recording,    setRecording]    = useState(false);
  const [stream,       setStream]       = useState(null);
  const [processing,   setProcessing]   = useState(false);
  const [micError,     setMicError]     = useState(null);
  const [topicStatus,  setTopicStatus]  = useState(enabled ? 'ready' : 'disabled');
  const [tab,setTab]=useState(location.pathname==='/analysis'?1:0);
  const [busy,setBusy]=useState(false);
  const [ending,setEnding]=useState(false);
  const [backendReady, setBackendReady] = useState(false);
  const [transcript,   setTranscript]   = useState([]);
  const [apiError,     setApiError]     = useState(null);
  const [inputText,    setInputText]    = useState('');
  // Live metrics — updated after every Whisper chunk
  const [liveMetrics,  setLiveMetrics]  = useState(null);

  const stopRef=useRef(null);
  const queue=useRef(Promise.resolve());
  
  const pending=useRef(0);
  const lightTimer=useRef(null);
  const lastLight=useRef('ready');

  useEffect(()=>()=>clearTimeout(lightTimer.current),[]);

  function showTopic(rows, replace){
    if(!enabled) return;
    const current=rows.at(-1)?.topic_status;
    if(!current && !replace) return;

    lastLight.current=current || 'ready';
    if(replace){
      clearTimeout(lightTimer.current);
      lightTimer.current=null;
    }else if(rows.some(r=>r.topic_status==='topic_shift')){
      clearTimeout(lightTimer.current);
      setTopicStatus('topic_shift');
      lightTimer.current=setTimeout(()=>{
        lightTimer.current=null;
        setTopicStatus(lastLight.current);
      },1500);
      return;
    }
    if(lightTimer.current===null) setTopicStatus(lastLight.current);
  }

  const latest=useRef({utterances:[],metrics:null});
  const errors=useRef(false);
  const bottomRef   = useRef(null);
  const streamRef   = useRef(null);   // keep ref in sync for callbacks

  // ── Timer ──────────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setSeconds(s => s + 1), 1000);
    return () => clearInterval(t);
  }, [running]);

  const fmt = s =>
    `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;

  // ── Backend session reset ──────────────────────────────────────────────────
  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/session/reset`, {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Conversation-ID': conversation }, body: JSON.stringify({initial_context:initial, enabled}),
    })
      .then(async r => {
        if (!r.ok) throw new Error((await r.json()).error || 'Session reset failed');
        if (active) {
          setBackendReady(true);
          
        }
      })
      .catch(e => { if (active) setApiError('Session setup failed. ' + e.message + ' — check the Python terminal and reopen the printed URL.'); });
    return () => { active = false; };
  }, []);

  const [partial,setPartial]=useState('');
  const [preview,setPreview]=useState(null);
  useEffect(()=>{
    const box=bottomRef.current?.parentElement;
    if(box)box.scrollTop=box.scrollHeight;
  },[transcript,partial]);

  function sendAudio(pcm,run,seq,end){
    enqueue('stream?run='+run+'&seq='+seq+'&end='+(end?1:0),pcm,false,true);
  }
  function enqueue(path,body,json=false,audio=false){
    pending.current++;
    if(!audio) setProcessing(true);
    queue.current=queue.current.then(async()=>{
      const headers={'X-Conversation-ID':conversation};
      if(json)headers['Content-Type']='application/json';
      const res=await fetch('/api/'+path,{method:'POST',headers,body});
      const data=await res.json();
      if(!res.ok)throw new Error(data.error || 'Analysis failed');
      if(audio){
        setPartial(data.partial);
        setPreview(data.preview);
        if(!data.entries.length) return;
      }
      const entries=data.entries;
      const measured=entries.filter(t=>['initializing','topic_shift','on_topic'].includes(t.topic_status));
      showTopic(measured,data.replace);
      const metrics={...data.metrics.session,tracking:enabled};
      latest.current={utterances:data.replace?entries:[...latest.current.utterances,...entries],metrics};
      setTranscript(latest.current.utterances);
      setLiveMetrics(metrics);
    }).catch(e=>{
      if(path==='correct'){setApiError('Correction failed. '+e.message);return;}
      errors.current=true;
      setApiError(e.message+' · Some input could not be processed. Restart for complete measurements.');
    }).finally(()=>{pending.current--;if(!pending.current)setProcessing(false);});
  }

  async function startRecording(){
    setBusy(true); setMicError(null);
    try{
      const mic=await navigator.mediaDevices.getUserMedia({audio:{
        channelCount:1,autoGainControl:true,noiseSuppression:false,echoCancellation:true
      },video:false});
      streamRef.current=mic;
      stopRef.current=await capture(mic,sendAudio);
      setStream(mic);setRunning(true);setRecording(true);
    }catch(e){
      streamRef.current?.getTracks().forEach(t=>t.stop());
      setMicError('Microphone unavailable · '+e.message);
    }finally{setBusy(false);}
  }

  async function stopRecording(){
    setBusy(true);
    const finish=stopRef.current;
    stopRef.current=null;
    if(finish)await finish();
    streamRef.current?.getTracks().forEach(t=>t.stop());
    streamRef.current=null;
    setStream(null);setRecording(false);setRunning(false);setBusy(false);
  }
  useEffect(()=>()=>{stopRef.current?.();streamRef.current?.getTracks().forEach(t=>t.stop());},[]);

  async function handleStop(){
    if(ending || busy)return;
    setEnding(true);
    await stopRecording();
    await queue.current;
    if(errors.current){
      setEnding(false);
      setApiError('Incomplete session. Some input failed. Start a new conversation to retry.');
      return;
    }
    if(!latest.current.utterances.length){
      setEnding(false);setApiError('No transcript yet. Check the microphone input, then start speaking again.');return;
    }
    const session={...latest.current,duration_seconds:seconds,initial_context:initial};
    try{
      const res=await fetch('/api/session/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(session)});
      if(!res.ok)throw new Error('Save failed');
      const saved=await res.json();
      nav('/summary',{state:{session:{...session,id:saved.session_id}}});
    }catch(e){setApiError(e.message);setEnding(false);}
  }

  function handleSubmit(e){
    e.preventDefault();
    if(!inputText.trim()||!backendReady||ending||recording||busy)return;
    enqueue('topic-shift',JSON.stringify({utterance:inputText.trim()}),true);
    setInputText('');
  }
  // ─────────────────────────────────────────────────────────────────────────
  return (
    <div>
      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 18 }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4 }}>
            {recording && <div className="pulse-dot" />}
            {processing && (
              <Loader size={12} style={{ color: 'var(--blue)', animation: 'spin 1s linear infinite' }} />
            )}
            <span style={{ fontSize: 13, fontWeight: 600, color: recording ? 'var(--red)' : '#888' }}>
              {recording ? 'Recording…' : 'Ready to start'}
              {processing ? ' · processing…' : ''}
            </span>
          </div>
          <h1 style={{ fontSize: 26, fontWeight: 800 }}>{fmt(seconds)}</h1>
        </div>
        <button className="btn btn-danger" style={{ fontSize: 15, padding: '12px 28px' }}
          disabled={ending||busy} onClick={handleStop}>{ending?'Finishing…':'■ Stop'}</button>
      </div>

      {/* Error banner */}
      {(apiError || micError) && (
        <div style={{
          background: '#fee2e2', border: '1.5px solid #fca5a5',
          borderRadius: 12, padding: '10px 16px', marginBottom: 14,
          fontSize: 13, color: 'var(--red)', fontWeight: 500,
        }}>
          ⚠ {micError || apiError}
        </div>
      )}

      {/* Tab bar */}
      <div style={{ display: 'flex', gap: 4, background: '#ddd0be', borderRadius: 12, padding: 4, width: 'fit-content', marginBottom: 18 }}>
        {[
          { label: 'Conversation', icon: <MessageCircle size={13} /> },
          { label: 'Live Analysis', icon: <BarChart2 size={13} /> },
        ].map((t, i) => (
          <button key={t.label} onClick={() => setTab(i)}
            style={{
              padding: '8px 20px', borderRadius: 9, border: 'none', cursor: 'pointer',
              fontSize: 13, fontWeight: 600,
              background: i === tab ? '#fff' : 'transparent',
              color: i === tab ? 'var(--blue)' : '#888',
              boxShadow: i === tab ? '0 2px 8px rgba(0,0,0,0.07)' : 'none',
              display: 'flex', alignItems: 'center', gap: 6,
            }}>
            {t.icon}{t.label}
          </button>
        ))}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: tab?'minmax(0, 1fr) minmax(320px, 45%)':'minmax(0, 1fr) 330px', gap: 24 }}>
        {/* Left */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {initial && enabled && <div style={{overflowWrap:'anywhere'}}>Starting topic · {initial}</div>}
          
          {backendReady && recording && !preview && topicStatus==='ready'
            ? <div role="status" style={{fontWeight:700,padding:12}}>
                {processing ? 'Analyzing speech...' : 'Listening...'}
              </div>
            : <TopicIndicator status={topicStatus==='topic_shift' && lightTimer.current ? topicStatus : preview || topicStatus} backendReady={backendReady} />}


          {/* Transcript box */}
          <div className="card" style={{ minHeight: 260, maxHeight: 420, overflowY: 'auto' }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: '#aaa', marginBottom: 12, textTransform: 'uppercase', letterSpacing: 0.5 }}>
              Live Transcript
              {processing && (
                <span style={{ marginLeft: 10, color: 'var(--blue)', fontWeight: 400, textTransform: 'none', fontSize: 11 }}>
                  ⏳ Updating…
                </span>
              )}
            </div>
            {!partial && transcript.length === 0 && (
              <div style={{ fontSize: 15, color: '#bbb', fontStyle: 'italic', textAlign: 'center', padding: '40px 0' }}>
                {processing ? 'Transcribing speech...' : recording ? 'Listening for speech...' : 'Tap the mic or type a sentence below'}
              </div>
            )}
            {transcript.map((e,i)=><UtteranceRow key={e.row_id??i} entry={e}/>)}
            {partial && <div style={{fontSize:18,lineHeight:1.6,padding:'12px 0'}}>{partial} …</div>}
            <div ref={bottomRef} />
          </div>

          {/* Mic controls */}
          <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 24 }}>
            <VolumeWaveform stream={stream} />

            <button
              disabled={!backendReady||ending||busy} onClick={() => recording ? stopRecording() : startRecording()}
              style={{
                width: 72, height: 72, borderRadius: '50%', border: 'none',
                cursor: 'pointer', flexShrink: 0,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                background: recording
                  ? 'linear-gradient(135deg,#e05555,#c0392b)'
                  : 'linear-gradient(135deg,#4a8eff,#6c63ff)',
                color: '#fff',
                boxShadow: recording
                  ? '0 0 0 8px rgba(224,85,85,0.18), 0 4px 20px rgba(224,85,85,0.4)'
                  : '0 4px 20px rgba(74,142,255,0.35)',
                transition: 'all 0.25s',
              }}>
              {recording ? <MicOff size={28} /> : <Mic size={28} />}
            </button>

            <button disabled={ending||busy} onClick={handleStop}
              style={{
                width: 52, height: 52, borderRadius: '50%', border: 'none',
                cursor: 'pointer', background: '#fee2e2', flexShrink: 0,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
              }}>
              <Square size={18} fill="var(--red)" color="var(--red)" />
            </button>
          </div>

          <div style={{ textAlign: 'center', fontSize: 12, color: '#aaa' }}>
            {recording
              ? 'Live transcription · tap to pause'
              : 'Tap the mic to start live transcription'}
          </div>

          {/* Manual input */}
          <form onSubmit={handleSubmit}>
            <div style={{ display: 'flex', gap: 8 }}>
              <input className="input" value={inputText}
                onChange={e => setInputText(e.target.value)}
                placeholder="Or type an utterance manually…"
                disabled={!backendReady||ending||busy||recording} style={{ flex: 1 }} />
              <button type="submit" className="btn btn-primary"
                disabled={!backendReady||busy||ending||recording||!inputText.trim()}
                style={{ padding: '10px 16px', flexShrink: 0 }}>
                <Send size={16} />
              </button>
            </div>
          </form>
        </div>

        <div><LiveAnalysis metrics={liveMetrics} expanded={tab===1} enabled={enabled} /></div>
      </div>
    </div>
  );
}
