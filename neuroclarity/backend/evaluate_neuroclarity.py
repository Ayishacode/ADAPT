"""Save in neuroclarity/backend and run python backend/evaluate_neuroclarity.py.
Uses the project's installed SentenceTransformers runtime. First run downloads
the public DialSeg711 JSON into this folder. No personal data is uploaded.
"""
from pathlib import Path
import csv, json, hashlib, logging, urllib.request
import numpy as np
logging.disable(logging.INFO)
from topic_detector import TopicSession, get_model
ROOT = Path(__file__).resolve().parent
URL = 'https://huggingface.co/datasets/Coldog2333/dialseg711/resolve/661e4b114f42671860f020f42f5c8c078ca1a7f9/test.json'
SHA = '35a8b3db3fa85e1c5c2817a99e256437ca03af55884b2f8ca3fbcd0a748f2448'

def metrics(gold, predicted, delay):
    # One prediction per reference. Never credit an early prediction.
    pending=set(predicted)
    hits=0
    for boundary in gold:
        for k in range(boundary,boundary+delay+1):
            if k in pending:
                pending.remove(k)
                hits+=1
                break
    return np.array([hits,len(predicted)-hits,len(gold)-hits])

def data():
    path=ROOT/'dialseg711_test.json'
    raw=path.read_bytes() if path.exists() else urllib.request.urlopen(URL,timeout=120).read()
    if hashlib.sha256(raw).hexdigest()!=SHA:
        raise ValueError("Unexpected dataset checksum. Check the file and revision.")
    if not path.exists(): path.write_bytes(raw)
    return json.loads(raw)['dial_data']['dialseg711']

def run(ds,cache):
    print("Stream, extra allowed turns, TP, FP, FN, precision, recall, F1")
    for role in ("both","user"):
        stats=np.zeros((2,3),int)
        for d in ds:
            seq=[t for t in d["turns"] if role=="both" or t["role"]=="user"]
            gold=[i for i in range(1,len(seq)) if seq[i]["topic_id"]!=seq[i-1]["topic_id"]]
            detector=TopicSession(encoder=cache.__getitem__)
            pred=[i for i,t in enumerate(seq) if detector.analyze(t["utterance"].strip())["topic_shift"]]
            for delay in (0,1):
                stats[delay]+=metrics(gold,pred,delay)
        for delay,(t,f,n) in enumerate(stats):
            print(role,delay,t,f,n,t/max(1,t+f),t/max(1,t+n),2*t/max(1,2*t+f+n))

if __name__=='__main__':
    ds=data()
    texts=sorted({t['utterance'].strip() for d in ds for t in d['turns']})
    vectors=get_model().encode(texts,batch_size=32,normalize_embeddings=True,show_progress_bar=True)
    run(ds,dict(zip(texts,vectors)))
