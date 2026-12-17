import unittest
from clipboard_guard import ClipboardGuard, CTRL, C

class Fake:
    def __init__(self):
        self.u=self
        self.keys=set()
        self.win=1
        self.seq=3
        self.calls=self.action=0
        self.fmt='fallback'
    def GetForegroundWindow(self):return self.win
    def GetClipboardSequenceNumber(self):return self.seq
    def affinity(self,h):return 5 if h==1 else 0
    def down(self,key):return key in self.keys
    def stamp(self):return self.action
    def status(self,pid):return self.fmt
    def copy(self):
        self.calls+=1
        self.seq+=1
        return True

class GuardTests(unittest.TestCase):
    def setUp(self):
        self.a=Fake()
        self.logs=[]
        self.g=ClipboardGuard(True,lambda m,w:self.logs.append((m,w)),self.a)
        self.g.tick(0)
    def trigger(self):
        self.a.keys.update([CTRL,C])
        self.a.seq+=1
        self.g.tick(.01)
        self.a.keys.clear()
        self.g.tick(.04)
    def test_limit(self):
        self.trigger()
        for n in range(5,170): self.g.tick(n/100)
        self.assertEqual(self.a.calls,3)
        self.assertTrue(self.logs[-1][1])
    def test_recovered(self):
        self.trigger()
        self.g.tick(.2)
        self.a.fmt='native'
        self.g.tick(.23)
        self.g.tick(.5)
        self.assertEqual(self.a.calls,1)
        self.assertFalse(self.logs[-1][1])
    def test_cancel(self):
        for field,val in [('win',2),('seq',12),('action',2),('fmt','native'),('fmt','other'),('keys',{86})]:
            with self.subTest(field=field,value=val):
                self.setUp()
                self.trigger()
                setattr(self.a,field,val)
                self.g.tick(.25)
                self.assertFalse(self.a.calls)
    def test_disabled(self):
        self.trigger()
        self.g.enabled=False
        self.g.tick(.5)
        self.assertFalse(self.a.calls)
    def test_unrelated(self):
        self.a.seq+=1
        self.g.tick(.1)
        self.g.tick(.6)
        self.assertFalse(self.a.calls)
    def test_no_response(self):
        self.trigger()
        self.g.tick(.2)
        self.a.seq-=1
        self.g.tick(2)
        self.assertEqual(self.a.calls,1)
        self.assertTrue(self.logs[-1][1])

if __name__=='__main__': unittest.main()
