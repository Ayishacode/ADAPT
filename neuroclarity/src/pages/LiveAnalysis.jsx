import { useEffect, useState } from 'react';

export function useSessions() {
  const [sessions,setSessions] = useState([]);
  useEffect(() => {
    fetch('/api/sessions').then(r=>r.json()).then(data=>setSessions(data.filter(x=>x.metrics?.version===2))).catch(()=>setSessions([]));
  },[]);
  return sessions;
}

export const value = (n,unit='') => n == null ? '—' : n + unit;
export const cosine = n => n == null ? '—' : n.toFixed(3);

export default function LiveAnalysis({metrics, expanded=false, enabled=true, saved=false}) {
  const m=metrics || {};
  const time = m.timing_ok === false ? 'Missing word timestamps' : 'Needs timed speech';
  const rows = [
    ['Speaking rate',value(m.speaking_rate_wpm,' wpm'),m.speech_seconds ? m.audio_words+' spoken words in '+m.speech_seconds+' s' : time],
    ['Filler rate',value(m.filler_rate_pct,'%'),m.total_words ? m.total_fillers+' of '+m.total_words+' words' : 'Needs a transcript'],
    ['Pause frequency',value(m.pause_frequency,' / min'),m.total_pauses==null ? time : m.total_pauses+' pauses ≥ 0.5 s · '+m.long_pauses+' ≥ 1.5 s'],
    ['Topic relevance',cosine(m.topic_relevance),!enabled ? 'Tracking off' : m.relevance_pairs ? 'Mean of '+m.relevance_pairs+' topic comparisons' : 'Needs topic context and a new turn'],
    ['Semantic coherence',cosine(m.avg_coherence),m.coherence_pairs ? 'Mean of '+m.coherence_pairs+' adjacent pairs' : 'Needs two meaningful turns']
  ];
  return <section className="card" style={{padding:20}}>
    <div style={{fontSize:12,letterSpacing:1,fontWeight:700,color:'#58645e'}}>{saved?'SESSION SCORE':'LIVE SCORE'}</div>
    <div style={{display:'flex',alignItems:'center',gap:14,margin:'12px 0'}}>
      <div style={{flexShrink:0,borderRadius:'50%',background:'conic-gradient(#18744a '+(m.live_score??0)+'%, #e9eee9 0)',padding:6}}>
        <div style={{background:'white',height:78,width:78,borderRadius:'50%',display:'grid',placeContent:'center',textAlign:'center'}}>
          <b style={{fontSize:23}}>{value(m.live_score)}</b><small>/ 100</small>
        </div>
      </div>
      <div style={{fontSize:12,lineHeight:1.5,color:'#48544e'}}>{!enabled?'Topic tracking is off':m.live_score!=null?(m.review_count>0?'Provisional score · check '+m.review_count+' flagged line(s)':'Practice estimate · five equally weighted measures'):m.timing_ok===false?'Word timing unavailable': 'Needs 10 s of timed speech, 10 spoken words and 3 meaningful turns.'}</div>
    </div>
    {m.saved_timing && <p style={{fontSize:12,lineHeight:1.5}}>Updated from the saved transcript. Original speech duration and pause timing retained.</p>}
    {rows.map(([label,note,hint],i)=><div key={label} style={{borderTop:'1px solid #e7e5de',padding:'12px 0'}}>
      <div style={{display:'flex',justifyContent:'space-between',gap:8,alignItems:'baseline',fontSize:14}}>
        <span>{label}</span><b style={{whiteSpace:'nowrap'}}>{note}</b>
      </div>
      <div style={{color:'#606862',fontSize:12,marginTop:5}}>{hint}</div>
      {expanded && m.components && <div style={{fontSize:12,marginTop:5}}>Practice points · {m.components[i]} / 100</div>}
    </div>)}
    <div style={{paddingTop:12,borderTop:'1px solid #e7e5de',fontSize:13}}>{m.turns||0} meaningful turns · {m.shifts||0} topic {m.shifts===1?'shift':'shifts'}</div>
    <details open={expanded} style={{fontSize:12,lineHeight:1.6,marginTop:12,color:'#46534d'}}>
      <summary style={{cursor:'pointer',fontWeight:700}}>How this is calculated</summary>
      <p>Speed and pauses use the time between the first and last timed words of each recording, including internal silence. Typing contributes only to transcript measures. Filler words are audible hesitations such as um and uh that appear in the transcript.</p>
      <p>Relevance compares each turn with the active topic before updating it. Coherence compares neighbouring turns. Both are average cosine similarities from −1 to 1. A topic change can lower both.</p>
      <p>Practice targets are adjustable in the Python code. Each measure contributes 20%. Pace loses 1 point per wpm outside 120–160. Fillers lose 10 points per percentage point. Pauses above 6/min lose 100/12 points per additional pause/min. Similarities are multiplied by 100. Each part stays within 0–100.</p>
      <p>This is an experimental practice score. Natural pauses and intentional topic changes are normal.</p>
    </details>
  </section>;
}
