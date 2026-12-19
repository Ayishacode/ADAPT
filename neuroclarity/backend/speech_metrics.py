"""Running metrics. Speech timing uses audio sample time, never network time."""
import re
import numpy as np

TOKEN = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*", re.UNICODE)
FILLER = re.compile(r"(?:u+m+|u+h+|e+r+m*|a+h+|h+m+|m+h+m+)", re.I)
PAUSE = 0.5

def cosine(a,b):
    return float(np.clip(np.dot(a,b)/max(float(np.linalg.norm(a)*np.linalg.norm(b)),1e-12),-1,1))

def practice(parts):
    """Transparent equal-weight practice rubric, not a validated assessment."""
    rate, filler, pauses, relevance, coherence = parts
    raw = [1-max(0,120-rate,rate-160)/100, 1-filler/10,
           1-max(0,pauses-6)/12, relevance, coherence]
    return [round(100*max(0,min(1,x)),2) for x in raw]

class MetricsSession:
    def __init__(self):
        self.audio_words = self.words = self.fillers = self.pauses = self.long = 0
        self.offset = self.elapsed = 0.
        self.last = None
        self.run = None
        self.previous = None
        self.timing_ok = True
        self.rel = []
        self.coh = []
        self.shifts = 0
        self.turns = 0

    def audio(self, text, words, duration, run):
        # Silence advances the same clock as speech. Count a gap only once
        # the next word arrives. A manual restart begins a separate span.
        if self.run != run:
            self.run, self.last = run, None
        self.audio_words += len(TOKEN.findall(text))
        valid = []
        for w in words:
            if not TOKEN.search(w["word"]):
                continue
            a,b = w["start"],w["end"]
            if a is None or b is None or not (0 <= a <= b <= duration + .1):
                self.timing_ok = False
                continue
            valid.append((self.offset+min(a,duration), self.offset+min(b,duration)))
        if TOKEN.search(text) and not valid:
            self.timing_ok = False
        for a,b in valid:
            if self.last is None:
                self.last = a
            gap = a - self.last
            self.pauses += int(gap >= PAUSE-1e-7)
            self.long += int(gap >= 1.5-1e-7)
            self.elapsed += max(0,b-self.last)
            self.last = max(self.last,b)
        self.offset += duration

    def turn(self,text,v,result):
        tokens = TOKEN.findall(text)
        self.words += len(tokens)
        self.fillers += sum(bool(FILLER.fullmatch(t)) for t in tokens)
        if result['topic_status'] in ('skipped','review') or len(tokens)<2:
            return
        self.turns += 1
        self.shifts += int(result['topic_shift'])
        if result['similarity_score'] is not None:
            self.rel.append(result['similarity_score'])
        if self.previous is not None:
            self.coh.append(cosine(self.previous,v))
        self.previous = v

    def snapshot(self):
        seconds = self.elapsed
        timed = self.timing_ok and seconds>0
        wpm = 60*self.audio_words/seconds if timed else None
        ppm = 60*self.pauses/seconds if timed else None
        fill = 100*self.fillers/self.words if self.words else None
        def mean(xs):
            return sum(xs)/len(xs) if xs else None
        rel,coh = mean(self.rel),mean(self.coh)
        parts = None
        if timed and seconds>=10 and self.audio_words>=10 and len(self.rel)>=2 and len(self.coh)>=2:
            parts = practice([wpm,fill,ppm,rel,coh])
        def fmt(x,d=2):
            return round(x,d) if x is not None else None
        return dict(version=2, speaking_rate_wpm=fmt(wpm,1), filler_rate_pct=fmt(fill),
                    pause_frequency=fmt(ppm), total_pauses=self.pauses if timed else None,
                    long_pauses=self.long if timed else None, audio_words=self.audio_words,
                    total_words=self.words, total_fillers=self.fillers, speech_seconds=fmt(seconds) if timed else None,
                    timing_ok=self.timing_ok, topic_relevance=fmt(rel,4), avg_coherence=fmt(coh,4),
                    relevance_pairs=len(self.rel), coherence_pairs=len(self.coh), shifts=self.shifts,
                    turns=self.turns, components=parts, live_score=round(sum(parts)/5,1) if parts else None)
