import unittest
from unittest.mock import patch
import numpy as np
from app import app
from review import History
from topic_detector import TopicSession
from speech_metrics import MetricsSession

def encode(t,**kwargs):
    return np.array([1.,0.]) if 'student' in t else np.array([0.,1.])

@patch('topic_detector.get_model')
class ReviewTests(unittest.TestCase):
    def test_audio_hold(self,model):
        model.return_value.encode.side_effect=encode
        h=History(TopicSession(),MetricsSession())
        h.append('student project',None,None)
        words=[dict(word='wrong',start=0,end=.4,prob=.2),dict(word='text',start=.5,end=1,prob=.3)]
        self.assertEqual(h.append('wrong text',(words,2,'r'),None)[0]['topic_status'],'review')
        self.assertEqual(h.snapshot()['review_count'],1)
        self.assertEqual(h.snapshot()['shifts'],0)
        self.assertEqual(h.append('student essay',None,None)[0]['topic_status'],'on_topic')
        fixed=h.correct(1,'student exam today')
        self.assertEqual(h.snapshot()['shifts'],0)
        self.assertEqual(h.snapshot()['review_count'],0)
        self.assertEqual(h.snapshot()['audio_words'],3)
        self.assertEqual(h.snapshot()['speech_seconds'],1)
        self.assertEqual(len(fixed),3)
        self.assertEqual(h.correct(1,'football club')[1]['topic_status'],'topic_shift')
        self.assertEqual(h.snapshot()['shifts'],2)

    def test_review_good_audio(self,model):
        model.return_value.encode.side_effect=encode
        h=History(TopicSession(),MetricsSession())
        h.append('student project',None,None)
        words=[dict(word=w,start=i,end=i+.3,prob=.95) for i,w in enumerate('football team'.split())]
        self.assertEqual(h.append('football team',(words,2,'r'),None)[0]['topic_status'],'topic_shift')
        self.assertEqual(h.append('football game',None,None)[0]['topic_status'],'on_topic')

    def test_replay(self,model):
        model.return_value.encode.side_effect=encode
        c=app.test_client()
        c.post('/api/session/reset',json={'initial_context':'student topic'})
        c.post('/api/topic-shift',json={'utterance':'wrong text. student work.'})
        r=c.post('/api/correct',json={'row_id':0,'text':'student essay'}).json
        self.assertEqual([e['topic_status'] for e in r['entries']],['on_topic','on_topic'])
        self.assertEqual(r['metrics']['session']['total_words'],4)
        self.assertEqual(c.post('/api/correct',json={'row_id':99,'text':'student essay'}).status_code,404)

if __name__=='__main__':
    unittest.main()
