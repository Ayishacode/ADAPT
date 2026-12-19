"""Local transcript history for correcting live turns without recording again."""
import re
from topic_detector import embed, TopicSession
from speech_metrics import MetricsSession, TOKEN, practice

def prepare(text, words=None):
    # Align by non-space characters so punctuation and token splitting are harmless.
    pieces = [p.strip() for p in re.split(r'(?<=[.!?])\s+',text) if p.strip()]
    if words is None:
        return [(t, False) for t in pieces]
    spans=[]
    j=0
    for w in words:
        end=j+len(''.join(w['word'].split()))
        spans.append((j,end,w))
        j=end
    aligned=''.join(text.split())==''.join(''.join(w['word'].split()) for w in words)
    start=0
    out=[]
    for t in pieces:
        end=start+len(''.join(t.split()))
        ws=[w for l,r,w in spans if r>start and l<end] if aligned else words
        probs=[w['prob'] for w in ws if w.get('prob') is not None]
        # These are experimental review triggers, not calibrated probabilities.
        uncertain=(any(w.get("verify") for w in ws) or not probs or sum(probs)/len(probs)<0.65 or
                   sum(p<0.45 for p in probs)>=2 or
                   any(w.get('logprob',0)<-1.0 for w in ws))
        out.append((t,uncertain))
        start=end
    return out

class History:
    def __init__(self,topic,metrics):
        self.topic=topic
        self.metrics=metrics
        self.seed=list(topic.recent)
        self.events=[]
        self.n=0
        self.pending=0

    def apply(self,event):
        parts,audio,limit=event
        if audio is not None:
            self.metrics.audio(' '.join(p['text'] for p in parts if not p.get('ignored')),*audio)
        rows=[]
        for p in parts:
            text,v=p['text'],p['v']
            if p.get('ignored'):
                rows.append(dict(text=text,row_id=p['id'],topic_status='ignored',topic_shift=False,
                                 similarity_score=None,source='audio' if audio else 'typed'))
                continue
            if p['pending'] and self.topic.enabled:
                self.pending+=1
                result=dict(topic_status='review',topic_shift=False,similarity_score=None)
            else:
                result=self.topic.analyze(text,threshold=limit,embedding=v)
            self.metrics.turn(text,v,result)
            rows.append(dict(text=text,row_id=p['id'],edited=p['edited'],source='audio' if audio else 'typed',**result))
        return rows

    def snapshot(self):
        m=self.metrics.snapshot()
        m['review_count']=self.pending
        m['score_provisional']=bool(self.pending)
        return m

    def append(self,text,audio,limit,automatic=False):
        parts=[]
        for t,pending in prepare(text,None if audio is None else audio[0]):
            if automatic: pending = False
            ignored = pending and bool(re.fullmatch(r'\d+[.!?]?', t))
            parts.append(dict(text=t,ignored=ignored,v=embed(t),id=self.n+len(parts),pending=pending,edited=False))
        event=(parts,audio,limit)
        rows=self.apply(event)
        self.events.append(event)
        self.n+=len(parts)
        return rows

    def replace_clip(self,index,text,audio):
        old,original,limit=self.events[index]
        if original is None or original[2]!=audio[2] or abs(original[1]-audio[1])>.05:
            raise ValueError("Recording does not match this clip.")
        if any(p["edited"] or p["ignored"] for p in old):
            raise ValueError("This clip has reviewed lines. Use Edit to preserve your changes.")
        parts=[]
        for t,pending in prepare(text,audio[0]):
            parts.append(dict(text=t,ignored=False,v=embed(t),id=self.n+len(parts),
                              pending=True,edited=False))
        self.events[index]=(parts,audio,limit)
        self.n+=len(parts)
        return self.replay()

    def correct(self,row_id,text,ignore=False):
        item=next((p for items,_,_ in self.events for p in items if p['id']==row_id),None)
        if item is None:
            raise KeyError(row_id)
        v=embed(text)
        item.update(text=text,v=v,pending=False,edited=True,ignored=ignore)
        return self.replay()

    def replay(self):
        self.topic.reset()
        self.topic.recent.extend(self.seed)
        self.topic.count=len(self.seed)
        self.metrics=MetricsSession()
        self.pending=0
        return [r for event in self.events for r in self.apply(event)]

def restore_score(m):
    """Calculate the formerly suppressed practice score from stored aggregates."""
    if not m or m.get('live_score') is not None or m.get('tracking') is False:
        return
    fields=['speaking_rate_wpm','filler_rate_pct','pause_frequency','topic_relevance','avg_coherence']
    if ((m.get('speech_seconds') or 0)>=10 and m.get('audio_words',0)>=10
            and m.get('relevance_pairs',0)>=2 and m.get('coherence_pairs',0)>=2
            and all(m.get(k) is not None for k in fields)):
        m['components']=practice([m[k] for k in fields])
        m['live_score']=round(sum(m['components'])/5,1)
        m['score_provisional']=bool(m.get('review_count'))

def revise(entry,index,text,ignore):
    """Replay semantic decisions. Saved sessions retain timing totals only."""
    old=entry['metrics']
    rows=entry['utterances']
    if old.get('audio_words')==old.get('total_words') and old.get('total_words',0)>0:
        for r in rows:
            r.setdefault('source','audio')
    row=rows[index]
    source=row.get('source')
    if not source:
        source='audio' if old.get('audio_words')==old.get('total_words') or row['topic_status']=='review' else 'unknown'
    delta=0
    if source=='audio':
        before=0 if row['topic_status']=='ignored' else len(TOKEN.findall(row['text']))
        delta=(0 if ignore else len(TOKEN.findall(text)))-before
    row.update(text=text,edited=True,source=source,topic_status='ignored' if ignore else 'accepted')
    t=TopicSession(enabled=old.get('tracking',True))
    if entry.get('initial_context') and t.enabled:
        t.analyze(entry['initial_context'])
    m=MetricsSession()
    m.timing_ok=old.get('timing_ok',True)
    m.elapsed=old.get('speech_seconds') or 0
    m.audio_words=max(0,old.get('audio_words',0)+delta)
    m.pauses=old.get('total_pauses') or 0
    m.long=old.get('long_pauses') or 0
    pending=0
    for r in rows:
        if r['topic_status']=='ignored':
            r.update(topic_shift=False,similarity_score=None)
            continue
        v=embed(r['text'])
        if r['topic_status']=='review':
            pending+=1
        else:
            r.update(t.analyze(r['text'],embedding=v,threshold=r.get('threshold')))
        m.turn(r['text'],v,r)
    if all(r.get('source') in ('audio','typed') for r in rows):
        m.audio_words=sum(len(TOKEN.findall(r['text'])) for r in rows
                          if r['source']=='audio' and r['topic_status']!='ignored')
    entry['metrics']=dict(m.snapshot(),tracking=t.enabled,review_count=pending,
                          score_provisional=bool(pending),saved_timing=True)
    return entry
