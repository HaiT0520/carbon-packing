"""Gating fresh feedback before Move. Does not send or publish anything."""
import threading
class Gate:
    startup_ms=3000
    feedback_ms=200
    def __init__(self):
        self.lock=threading.Lock()
        self.startup=True
        self.arrival=self.stamp=self.valid=None
        self.good=0
        self.rejected=0
        self.error=''
    def check(self,now):
        if self.error:raise ValueError(self.error)
        if self.arrival is not None:
            limit=self.startup_ms if self.startup else self.feedback_ms
            if now-self.arrival>limit*10**6 or (self.valid is not None and now-self.valid>limit*10**6):
                raise ValueError('No fresh joint state within '+str(limit)+' ms')
    def receive(self,now,wall,stamp):
        with self.lock:
            self.check(now)
            if self.stamp is not None and stamp<self.stamp:raise ValueError('Backwards JointState stamp')
            if self.arrival is not None and now-self.arrival>self.feedback_ms*10**6:
                self.good=0
            self.arrival=now
            age=wall-stamp
            if age<0 or age>self.feedback_ms*10**6 or stamp==self.stamp:
                self.rejected+=1
                self.good=0
                if self.valid is None:self.valid=now
                if not self.startup:raise ValueError('Invalid feedback after startup')
                return
            self.stamp=stamp
            self.valid=now
            self.good+=1
    def ready(self,now,wall):
        with self.lock:
            self.check(now)
            if self.good>=2 and self.stamp and 0<=wall-self.stamp<=self.feedback_ms*10**6:
                self.startup=False
                return True
            return False
