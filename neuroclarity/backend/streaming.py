"""Local English streaming ASR. Each microphone run owns its recognizer."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve
from zipfile import ZipFile
from functools import lru_cache
from topic_detector import TopicSession

NAME = 'vosk-model-small-en-us-0.15'
SHA = '30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498'

@lru_cache(maxsize=1)
def load_voice():
    from vosk import Model, SetLogLevel
    SetLogLevel(-1)
    home = Path(os.getenv('LOCALAPPDATA') or Path.home()) / 'NeuroClarity'
    home.mkdir(parents=True, exist_ok=True)
    target = home / NAME
    if not target.is_dir():
        print('Downloading the local English speech model (40 MB)...', flush=True)
        with TemporaryDirectory(dir=home) as tmp:
            archive = Path(tmp) / 'model.zip'
            urlretrieve('https://alphacephei.com/vosk/models/'+NAME+'.zip', archive)
            if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
                raise RuntimeError('Incomplete speech model download. Restart NeuroClarity.')
            with ZipFile(archive) as z:
                z.extractall(tmp)
            (Path(tmp) / NAME).rename(target)
    return Model(str(target))

class Speech:
    def __init__(self, run):
        from vosk import KaldiRecognizer
        self.rec = KaldiRecognizer(load_voice(), 16000)
        self.rec.SetWords(True)
        self.run = run
        self.offset = 0.
        self.seq = 0
        self.preview_text = ''
        self.light = None

    def update(self, history, pcm, done):
        rows = []
        results = []
        if pcm and self.rec.AcceptWaveform(pcm):
            results.append(json.loads(self.rec.Result()))
        if done:
            results.append(json.loads(self.rec.FinalResult()))
        for result in results:
            words = result.get('result', [])
            if not words:
                continue
            # Vosk times are absolute within a run. Convert to per-event times.
            group = []
            for w in words:
                if group and (len(group)>=20 or w['start']-group[-1]['end']>=.4):
                    rows.extend(self.commit(history,group))
                    group = []
                group.append(w)
            rows.extend(self.commit(history,group))
        partial = '' if done or results else json.loads(self.rec.PartialResult()).get('partial','')
        if partial != self.preview_text or rows:
            self.preview_text = partial
            self.light = None
            if history.topic.enabled and len(partial.split())>=4:
                probe = TopicSession(encoder=history.topic.encode)
                probe.recent.extend(history.topic.recent)
                state = probe.analyze(partial)['topic_status']
                if state in ('topic_shift','initializing','on_topic'):
                    self.light = state
        self.seq += 1
        return dict(entries=rows,partial=partial,preview=self.light,
                    metrics=dict(session=history.snapshot()))

    def commit(self, history, group):
        end = max(self.offset,group[-1]['end'])
        timing = [dict(word=w['word'], start=max(0.,w['start']-self.offset),
                       end=max(0.,w['end']-self.offset), prob=w['conf']) for w in group]
        text = ' '.join(w['word'] for w in group)
        audio = (timing, end-self.offset, self.run)
        self.offset = end
        return history.append(text,audio,None,automatic=True)
