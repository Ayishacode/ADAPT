import {useState} from 'react';
import {useLocation,useNavigate} from 'react-router-dom';
import LiveAnalysis,{useSessions} from './LiveAnalysis';
import {UtteranceRow} from './LiveConversation';
export default function PostSession(){
  const {state} = useLocation();
  const sessions=useSessions(), nav=useNavigate();
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const [updated,setUpdated]=useState(null);
  const session=updated || sessions.find(x=>x.id===state?.session?.id) || state?.session || sessions.at(-1);
  async function correct(index,text,ignore=false){
    setBusy(true);setError('');
    try{
      const res=await fetch('/api/sessions/'+session.id+'/correct',{
        method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({index,text,ignore})
      });
      if(!res.ok)throw Error('Could not save changes. Check the Anaconda terminal and try again.');
      setUpdated(await res.json());
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return <div>
    <div style={{display:'flex',justifyContent:'space-between',marginBottom:18}}>
      <h1>Session summary</h1><button className="btn btn-primary" onClick={()=>nav('/conversation')}>New conversation</button>
    </div>
    {session ? <div className="grid-2">
      <LiveAnalysis saved metrics={session.metrics} expanded enabled={session.metrics.tracking!==false}/>
      <div className="card"><h3>Transcript</h3>
        {busy && <p role="status">Updating score…</p>}
        {error && <p role="alert">{error}</p>}
        {session.utterances.map((entry,i)=><UtteranceRow key={i} entry={entry} locked={busy} correct={(_,text,ignore)=>correct(i,text,ignore)}/>)}
      </div>
    </div>:<p>No saved measurements yet.</p>}
  </div>
}
