"""Decode a complete PCM clip, retrying only if material audio is uncovered."""
import numpy as np
import re

def level_speech(samples):
    """Smooth local gain with look-ahead. Keep timing and avoid hard clipping."""
    step = 800  # 50 ms at 16 kHz
    padded = np.pad(np.abs(samples), (0, -len(samples) % step))
    peaks = padded.reshape(-1, step).max(axis=1)
    # Include surrounding peaks to avoid pumping between syllables.
    env = np.lib.stride_tricks.sliding_window_view(np.pad(peaks, 4), 9).max(axis=1)
    gains = np.clip(.55 / np.maximum(env, 1e-6), 1., 32.)
    gains = np.convolve(np.pad(gains, 2, mode='edge'), np.ones(5)/5, mode='valid')
    curve = np.interp(np.arange(len(samples)), (np.arange(len(gains))+.5)*step, gains)
    return (samples * curve).astype('float32')


def uncovered(samples, words):
    # Inspect 20 ms frames outside the aligned words. This is a retry signal,
    # not a speech label. Ignore stationary background and short transients.
    n=len(samples)//320
    if n<6: return 0
    power=np.sqrt(np.mean(samples[:n*320].reshape(n,320)**2,axis=1))
    noise=float(np.quantile(power,.15))
    active=power>max(.001,min(.018,noise*2.8))
    for w in words:
        a,b=w["start"],w["end"]
        active[max(0,int(a*50)-6):int(b*50)+7]=False
    return int(active.sum())

def decode(model, samples, *, manual=False):
    duration=len(samples)/16000
    peak=float(np.max(np.abs(samples))) if len(samples) else 0.
    if duration<.08 or peak<.0001:
        return '', [], 'silence'
    # Do not amplify a steady low-level hiss into a word on the unfiltered
    # pass. Leave the original clip available for an explicit retry.
    if not manual and duration>=.5 and peak<.04:
        frames=samples[:len(samples)//320*320].reshape(-1,320)
        low,high=np.quantile(np.sqrt(np.mean(frames**2,axis=1)),[.10,.95])
        if low>0 and high<1.35*low:
            return '', [], 'quiet'
    x=level_speech(samples)
    # A short tail gives the decoder time to finish an abrupt final word.
    padded=np.pad(x,(0,6400))
    def run(filtered):
        opts=dict(language='en',beam_size=5,word_timestamps=True,
                  condition_on_previous_text=False,vad_filter=filtered)
        if filtered:
            opts['vad_parameters']=dict(threshold=.32,min_speech_duration_ms=80,
                                        min_silence_duration_ms=800,speech_pad_ms=400)
        else:
            opts['no_speech_threshold']=.8
        segments=list(model.transcribe(padded,**opts)[0])
        words=[]
        for seg in segments:
            for w in seg.words or []:
                words.append(dict(word=w.word.strip(),start=min(duration,w.start),end=min(duration,w.end),
                                  prob=getattr(w,'probability',None),logprob=seg.avg_logprob))
        text=' '.join(s.text.strip() for s in segments).strip()
        return text,words

    text,words=run(not manual)
    state='manual' if manual else 'standard'
    gap=uncovered(x,words)
    # Very long alignments can hide an omitted phrase inside a single word.
    stretched=any(w['end']-w['start']>1.8 for w in words)
    if not manual and ((not text and gap>=6) or gap>=14 or stretched):
        other,alt=run(False)
        old=re.findall(r"\w+",text.lower())
        new=re.findall(r"\w+",other.lower())
        # Require ordered overlap with existing words. Do not concatenate
        # hypotheses or count the same clip twice.
        from difflib import SequenceMatcher
        common=sum(b.size for b in SequenceMatcher(None,old,new).get_matching_blocks())
        if (alt and len(new)>len(old) and common>=.8*len(old)
                and (uncovered(x,alt)<gap or (stretched and uncovered(x,alt)<=gap and all(w["end"]-w["start"]<=1.8 for w in alt))) and np.mean([w['logprob'] for w in alt])> -1.2):
            text,words,state=other,alt,'recovered'
    if not text:
        return '',[], 'unrecognized' if gap>=6 else 'quiet'
    if state=='standard' and gap>=30:
        state='check_gap'
    if state in ('manual','recovered'):
        for w in words:w['verify']=True
    return text,words,state
