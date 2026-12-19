import { useState } from 'react';
import {
  LineChart, Line, BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, CartesianGrid, Legend,
} from 'recharts';
import { ChevronLeft } from 'lucide-react';

import {useSessions, value, cosine} from './LiveAnalysis';
import {useNavigate} from 'react-router-dom';
const metricOptions = ['Speaking Rate', 'Filler Rate', 'Pauses per minute', 'Topic Relevance', 'Coherence'];
const metricKeys = ['speaking', 'filler', 'pauses', 'topic', 'coherence'];
const metricColors = ['#4a7fe5', '#f0a040', '#e05555', '#5cb85c', '#6c63ff'];

export default function Progress(){
  const sessions=useSessions();
  const nav=useNavigate();
  const [metricIdx,setMetricIdx]=useState(0);
  const commScoreData=sessions.slice(-12).map(x=>({week:'#'+x.id,score:x.metrics.live_score}));
  const metricData=sessions.slice(-12).map(({id,metrics:m})=>({week:'#'+id,speaking:m.speaking_rate_wpm,filler:m.filler_rate_pct,pauses:m.pause_frequency,topic:m.topic_relevance,coherence:m.avg_coherence}));
  return <div>
    <h1>Your progress</h1>
    <p style={{margin:'12px 0 24px'}}>{sessions.length?'Latest 12 sessions · Select a saved session to review its measurements.':'Finish a conversation to see your measured progress.'}</p>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 280px', gap: 24 }}>
        <div>
          {/* Communication score trend */}
          <div className="card" style={{ marginBottom: 20 }}>
            <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 16 }}>Practice score</h3>
            <ResponsiveContainer width="100%" height={200}>
              <LineChart data={commScoreData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ddd0be" />
                <XAxis dataKey="week" tick={{ fontSize: 12, fill: '#aaa' }} axisLine={false} tickLine={false} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: '#aaa' }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ borderRadius: 10, border: 'none', boxShadow: '0 4px 12px rgba(0,0,0,0.1)' }} />
                <Line type="monotone" dataKey="score" stroke="#4a7fe5" strokeWidth={3} dot={{ r: 6, fill: '#4a7fe5' }} activeDot={{ r: 8 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* Metric trend */}
          <div className="card">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }}>
              <h3 style={{ fontSize: 15, fontWeight: 700 }}>Metric Trends</h3>
              <select className="select" value={metricOptions[metricIdx]} onChange={e => setMetricIdx(metricOptions.indexOf(e.target.value))}>
                {metricOptions.map(o => <option key={o}>{o}</option>)}
              </select>
            </div>
            <ResponsiveContainer width="100%" height={180}>
              <BarChart data={metricData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ddd0be" />
                <XAxis dataKey="week" tick={{ fontSize: 12, fill: '#aaa' }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 12, fill: '#aaa' }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ borderRadius: 10, border: 'none', boxShadow: '0 4px 12px rgba(0,0,0,0.1)' }} />
                <Bar dataKey={metricKeys[metricIdx]} fill={metricColors[metricIdx]} radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <h3>Saved sessions</h3>
          {sessions.slice().reverse().map(x=><button className="btn btn-ghost" key={x.id} style={{display:'block',width:'100%',textAlign:'left',padding:12}} onClick={()=>nav('/summary',{state:{session:x}})}>
            <b>#{x.id} · {x.timestamp.replace('T',' ')}</b><br/>
            {value(x.metrics.live_score,' / 100')} · {x.metrics.shifts} shifts
          </button>)}
        </div>
      </div>
    </div>;
}
