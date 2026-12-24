import unittest,asyncio,base64,os
from unittest.mock import patch
from cluster import RedisBridge
import push

class FakePubSub:
    def __init__(self,bus):self.bus=bus;self.inbox=asyncio.Queue()
    async def __aenter__(self):return self
    async def __aexit__(self,*args):self.bus.remove(self.inbox)
    async def subscribe(self,channel):
        self.bus.append(self.inbox)
        self.inbox.put_nowait({'type':'subscribe'})
    async def listen(self):
        while True:yield await self.inbox.get()
class FakeRedis:
    def __init__(self,bus):self.bus=bus
    def pubsub(self):return FakePubSub(self.bus)
    async def publish(self,channel,message):
        for q in self.bus:q.put_nowait({'type':'message','data':message})
    async def aclose(self):pass

class ClusterBridge(unittest.IsolatedAsyncioTestCase):
    async def test_two_workers_order_no_duplicate(self):
        bus=[];a=[];b=[];gaps=[]
        def factory(*args,**kwargs):return FakeRedis(bus)
        x=RedisBridge('redis://mock',a.append,lambda:gaps.append(1),factory=factory)
        y=RedisBridge('redis://mock',b.append,lambda:gaps.append(1),factory=factory)
        await x.start();await y.start()
        try:
            for i in range(5):x.send({'type':'ball','seq':i+1})
            await asyncio.wait_for(x.queue.join(),1)
            for _ in range(20):
                if len(b)==5:break
                await asyncio.sleep(.01)
            self.assertEqual([m['seq'] for m in b],[1,2,3,4,5])
            self.assertFalse(a)
            y.send({'type':'chat','text':'nice'})
            await asyncio.wait_for(y.queue.join(),1)
            for _ in range(20):
                if a:break
                await asyncio.sleep(.01)
            self.assertEqual(a,[{'type':'chat','text':'nice'}])
            self.assertFalse(gaps)
        finally:await x.stop();await y.stop()

class PushSafety(unittest.IsolatedAsyncioTestCase):
    def fake(self,endpoint):
        enc=lambda n:base64.urlsafe_b64encode(bytes([4])*n).decode().rstrip('=')
        return {'endpoint':endpoint,'keys':{'p256dh':enc(65),'auth':enc(16)}}
    async def test_notifications_and_endpoint_validation(self):
        s=push.validate(self.fake('https://fcm.googleapis.com/fcm/send/test'))
        for url in ['http://localhost/test','https://127.0.0.1/test','https://fcm.googleapis.com.evil.test/test','https://evil.test@fcm.googleapis.com/test']:
            with self.assertRaises(ValueError):push.validate(self.fake(url))
        sent=[]
        def deliver(sub,payload):
            sent.append((sub,payload))
            return 410
        result=await push.notify([s],{'title':'WICKET'},send=deliver)
        self.assertEqual(result,[(s['endpoint'],410)])
        self.assertEqual(sent[0][1]['title'],'WICKET')
