"""Offline regression tests for quiet utterances and clip replacement."""
from types import SimpleNamespace as NS
from unittest.mock import patch
import unittest
import numpy as np
from transcription import decode
from review import History
from topic_detector import TopicSession
from speech_metrics import MetricsSession

def result(words):
    return iter([NS(text=' '.join(w[0] for w in words),avg_logprob=-.1,
        words=[NS(word=w,start=s,end=e,probability=.97) for w,s,e in words])]),None

class AudioTests(unittest.TestCase):
    def test_steady_hiss(self):
        x=np.random.default_rng(3).normal(0,.001,48000)
        self.assertEqual(decode(None,x)[2],'quiet')

    def test_dynamic_range(self):
        from transcription import level_speech
        x=np.sin(np.arange(48000)*.3)*.8
        x[16000:32000]*=.005
        y=level_speech(x)
        self.assertEqual(len(y),len(x))
        self.assertLessEqual(np.abs(y).max(),1.)
        self.assertGreater(np.abs(y[22000:26000]).max(),.10)

    def test_tail(self):
        class Model:
            def transcribe(self,x,**opts):
                assert len(x)>16000
                return result([('Last.',0,1.2)])
        text,words,_=decode(Model(),np.ones(16000)*.2)
        self.assertEqual(words[-1]['end'],1.)

    def test_silence(self):
        self.assertEqual(decode(None,np.zeros(32000))[2],'silence')

    def test_gap(self):
        class Model:
            def transcribe(self,x,**opts):
                a=[('One.',0,.9),('Three.',2.1,3.)]
                if not opts['vad_filter']: a.insert(1,('Two.',1.1,1.9))
                return result(a)
        x=np.sin(np.arange(48000)*.3)*.1
        text,words,state=decode(Model(),x)
        self.assertEqual(text,'One. Two. Three.')
        self.assertEqual(state,'recovered')
        self.assertTrue(all(w['verify'] for w in words))

    def test_no_destructive_merge(self):
        class Model:
            def transcribe(self,x,**opts):
                if opts['vad_filter']: return result([('Keep this.',0,1)])
                return result([('An unrelated noisy output.',0,3)])
        self.assertEqual(decode(Model(),np.ones(48000)*.05)[0],'Keep this.')

    @patch('topic_detector.get_model')
    def test_retry(self,model):
        model.return_value.encode.return_value=np.array([1.,0.])
        h=History(TopicSession(),MetricsSession())
        audio=([dict(word='a',start=.2,end=.8,prob=.95)],1.,'mic')
        h.append('',([],1.,'mic'),None)
        h.append('Next sentence.',audio,None)
        rows=h.replace_clip(0,'First sentence.',audio)
        self.assertEqual([r['text'] for r in rows],['First sentence.','Next sentence.'])
        self.assertEqual(h.snapshot()['audio_words'],4)
        self.assertEqual(h.snapshot()['speech_seconds'],1.6)
        self.assertEqual(h.snapshot()['review_count'],1)
        h.correct(rows[0]['row_id'],'Correct sentence.')
        with self.assertRaises(ValueError):
            h.replace_clip(0,'Lost edits.',audio)

if __name__=='__main__':unittest.main()
