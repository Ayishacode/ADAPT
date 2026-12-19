"""Online topic events for English conversations. One session per conversation."""
from collections import deque
from functools import lru_cache
from threading import RLock
import numpy as np

MODEL_NAME = "all-MiniLM-L6-v2"
SIMILARITY_THRESHOLD = 0.22
WINDOW = 5
ACK = {"thank you", "i see", "of course", "oh okay", "all right", "got it",
       "yes please", "i agree", "you know", "uh huh", "okay okay"}

@lru_cache(maxsize=1)
def get_model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(MODEL_NAME)

def embed(text):
    return get_model().encode(text, convert_to_numpy=True, normalize_embeddings=True)

def unit(v):
    return v / max(float(np.linalg.norm(v)), 1e-9)

def score(a, b):
    return float(np.clip(np.dot(a, b), -1, 1))

class TopicSession:
    """A boundary starts a fresh topic. Only comparable turns carry a score."""
    def __init__(self, encoder=embed, enabled=True):
        self.encode, self.enabled = encoder, enabled
        self.lock = RLock()
        self.reset()

    def reset(self):
        with self.lock:
            self.recent = deque(maxlen=WINDOW)
            self.count = self.shifts = 0

    def analyze(self, utterance, threshold=None, embedding=None):
        with self.lock:
            limit = SIMILARITY_THRESHOLD if threshold is None else float(threshold)
            if not 0 <= limit <= 1:
                raise ValueError("Threshold must be between 0 and 1")
            text = utterance.strip()
            clean = " ".join(text.lower().strip(" .!?").split())
            sim = None
            status = "skipped" if self.enabled else "disabled"
            if self.enabled and len(clean.split()) >= 2 and clean not in ACK:
                v = unit(np.asarray(self.encode(text) if embedding is None else embedding, dtype=float))
                self.count += 1
                status = "initializing"
                if self.recent:
                    context = unit(np.mean(self.recent, axis=0))
                    sim = score(v, context)
                    status = "on_topic"
                    if sim < limit:
                        self.shifts += 1
                        self.recent.clear()
                        status = "topic_shift"
                self.recent.append(v)
            return dict(topic_status=status, topic_shift=status=="topic_shift",
                        similarity_score=sim, threshold=limit, topic_number=self.shifts+1,
                        utterance_count=self.count)
