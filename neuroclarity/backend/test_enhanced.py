"""Offline checks for live scoring and topics. Run python backend/test_enhanced.py."""
import unittest
from unittest.mock import patch
import numpy as np
from app import app
from topic_detector import TopicSession
from speech_metrics import MetricsSession, practice

def word(a,b):
    return dict(word='test', start=a, end=b)

class Tests(unittest.TestCase):
    def setUp(self):
        self.m=MetricsSession()
        self.s=TopicSession()

    def turn(self,text,x):
        v=np.array(x,dtype=float)
        r=self.s.analyze(text,embedding=v)
        self.m.turn(text,v,r)
        return r['topic_status']

    def test_switch_adopts_context(self):
        sequence=[self.turn('home workout',v) for v in [(1,0),(1,0),(0,1),(0,1),(1,0),(1,0)]]
        self.assertEqual(sequence,['initializing','on_topic','topic_shift','on_topic','topic_shift','on_topic'])
        self.assertEqual(self.m.snapshot()['shifts'],2)

    def test_semantic_mean(self):
        self.turn('one turn',[1,0])
        self.assertIsNone(self.m.snapshot()['topic_relevance'])
        self.turn('another turn',[0,1])
        self.turn('third turn',[0,1])
        self.assertEqual(self.m.snapshot()['topic_relevance'],.5)
        self.assertEqual(self.m.snapshot()['avg_coherence'],.5)
        self.assertEqual(self.turn('yes',[1,0]),'skipped')
        self.assertEqual(self.m.snapshot()['coherence_pairs'],2)

    def test_fillers(self):
        self.turn('Um I like that uh, well done umm!',[1,0])
        self.assertEqual(self.m.snapshot()['filler_rate_pct'],37.5)
        self.assertIsNone(self.m.snapshot()['speaking_rate_wpm'])

    def test_clock(self):
        self.m.audio('one two',[word(1,1.5),word(2,2.5)],3,'x')
        self.m.audio('',[],1,'x')
        self.m.audio('three four',[word(0,.6),word(.7,1)],5,'x')
        s=self.m.snapshot()
        self.assertEqual((s['speech_seconds'],s['speaking_rate_wpm']),(4,60))
        self.assertEqual((s['total_pauses'],s['long_pauses'],s['pause_frequency']),(2,1,30))

    def test_restart(self):
        for run in ['a','b']:
            self.m.audio('test',[word(1,2)],6,run)
        self.assertEqual(self.m.snapshot()['total_pauses'],0)
        self.assertEqual(self.m.snapshot()['speech_seconds'],2)
        self.assertIsNone(self.m.snapshot()['live_score'])

    def test_empty_and_missing(self):
        self.m.audio('',[],5,'a')
        self.assertIsNone(self.m.snapshot()['pause_frequency'])
        self.m.audio('test',[],5,'a')
        self.assertIsNone(self.m.snapshot()['speaking_rate_wpm'])

    def test_score(self):
        self.assertEqual(practice([140,2,12,.75,.5]),[100,80,50,75,50])
        self.assertEqual(practice([500,50,80,-1,-1]),[0]*5)
        for _ in range(3):
            self.turn('ten simple words',[1,0])
        self.m.audio('word '*20,[word(i/2,(i+1)/2) for i in range(20)],10,'a')
        self.assertEqual(self.m.snapshot()['live_score'],100)

    @patch('topic_detector.get_model')
    def test_api(self,model):
        model.return_value.encode.side_effect=lambda x,**kw:np.array([1.,0.]) if 'fitness' in x else np.array([0.,1.])
        c=app.test_client()
        def post(key,path,**body):
            return c.post('/api/'+path,json=body,headers={'X-Conversation-ID':key})
        post('a','session/reset',initial_context='fitness goals')
        post('b','session/reset',initial_context='financial planning')
        r=post('a','topic-shift',utterance='New budget. Saving money.').json
        self.assertEqual([t['topic_shift'] for t in r['entries']],[True,False])
        self.assertEqual(r['metrics']['session']['shifts'],1)
        self.assertFalse(post('b','topic-shift',utterance='New budget').json['topic_shift'])
        post('a','session/reset',enabled=False)
        self.assertEqual(post('a','topic-shift',utterance='New budget').json['topic_status'],'disabled')

if __name__=='__main__':
    unittest.main()
